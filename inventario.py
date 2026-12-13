"""
CUBICA — Inventario de completitud

Responde tres preguntas sobre un paquete de planos:

    1. Que hay              — elementos detectados y medidos
    2. Que se deduce        — elementos que existen por relacion estructural
    3. Que no se puede saber — con el rango de incertidumbre y su impacto

Esta pensado para cotizar sobre planos ajenos, donde muchas veces no hay
memoria, ni despieces, ni presupuesto contra que contrastar.

Uso:
    python inventario.py <plano.dxf> [<plano2.dxf> ...] [-o informe.json]
"""
from __future__ import annotations
import json, sys, os, math, collections, re

try:
    import ezdxf
    from ezdxf import recover
except ImportError:
    print("Falta la libreria ezdxf.  Instalela con:  pip install ezdxf")
    sys.exit(1)

VERSION = "0.2"


def carpeta_base() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))

from especialidades import ESPECIALIDADES, detectar_especialidad


# ==========================================================================
# CONOCIMIENTO DEL DOMINIO
# --------------------------------------------------------------------------
# Relaciones fijas de cualquier estructura. No dependen del proyecto: si hay
# pedestales hay columnas, si hay zapatas hay excavacion. Es lo que permite
# saber que falta cuando solo se recibe un plano.
# ==========================================================================

DEDUCCIONES = [
    # (si existe, entonces existe, razon, como se calcula)
    ("pedestal", "columna", "cada pedestal recibe una columna",
     "conteo de pedestales"),
    ("zapata", "excavacion", "toda zapata requiere excavacion",
     "huella x profundidad de desplante"),
    ("zapata", "solado", "toda zapata se funde sobre solado de limpieza",
     "huella + sobreancho"),
    ("zapata", "relleno", "el volumen excavado no ocupado se rellena",
     "excavacion menos volumenes ocupados"),
    ("zapata", "retiro", "el material sobrante se retira",
     "excavacion menos relleno, por esponjamiento"),
    ("viga_cimentacion", "excavacion", "la viga de cimentacion requiere excavacion",
     "seccion x longitud x profundidad"),
    ("columna", "placa_base", "toda columna metalica apoya sobre placa base",
     "una por columna"),
    ("columna", "pernos", "toda placa base lleva pernos de anclaje",
     "4 a 14 por placa segun perfil"),
    ("correa", "tensor", "las correas se arriostran con tensores",
     "1 a 2 lineas por vano"),
    ("viga_cubierta", "correa", "la cubierta se apoya en correas sobre las vigas",
     "ancho / separacion tipica"),
    ("cercha", "correa", "la cubierta sobre cerchas lleva correas",
     "ancho / separacion tipica"),
    ("steel_deck", "malla", "la losa en steel deck lleva malla de retraccion",
     "area x kg/m2"),
    ("steel_deck", "conector", "la seccion compuesta requiere conectores de cortante",
     "longitud de viga / separacion"),
]

# Que hace falta para poder cuantificar cada partida
REQUISITOS = {
    "acero_refuerzo":  ("despiece o cuadro de hierros",
                        "sin el no hay kg de refuerzo de ningun elemento"),
    "altura_columna":  ("elevacion, corte o tabla de niveles",
                        "la columna se ve en planta como un cuadrado; su longitud es vertical"),
    "peralte_zapata":  ("corte de cimentacion o cuadro de zapatas",
                        "la planta da la huella, no el espesor"),
    "profundidad_exc": ("corte de cimentacion o nota de desplante",
                        "el nivel de terreno natural no aparece en planta"),
    "despiece_cercha": ("detalle de cercha o tabla de elementos",
                        "sin el no se puede pesar cordones, montantes ni diagonales"),
    "espesor_correa":  ("rotulo completo o detalle de correa",
                        "el calibre define el peso lineal"),
    "area_entrepiso":  ("planta de entrepiso",
                        "define el area de steel deck, malla y conectores"),
}

# Rangos tipicos para estimar lo no determinable
RANGOS = {
    "altura_columna": {
        "1 piso":        (3.00, 4.00),
        "1 piso + cubierta a dos aguas": (4.50, 6.50),
        "2 pisos":       (6.00, 8.00),
        "polideportivo / gran luz": (7.00, 11.00),
    },
    "peralte_zapata": {
        "zapata hasta 1,20 m de lado": (0.30, 0.40),
        "zapata de 1,20 a 2,00 m":     (0.35, 0.50),
        "zapata mayor de 2,00 m":      (0.45, 0.70),
    },
    "profundidad_exc": {
        "cimentacion superficial": (0.80, 1.50),
    },
    "separacion_correa": {
        "cubierta liviana": (0.90, 1.20),
    },
}

PERFIL = re.compile(r"^(IPE|HEA|HEB|PHR|TR-|PTE|TUB|HSS|W\d)", re.I)
TITULO = re.compile(r"^(PLANTA|CORTE|ELEVACI|ALZADO|DETALLE|DESPIECE|SECCI|LISTA)", re.I)

CLASIF = [
    ("cimentacion",   r"CIMENTACI|ZAPATA|PEDESTAL"),
    ("entrepiso",     r"ENTREPISO|VIGAS INTERMEDIAS|N\+[1-4]\."),
    ("cubierta",      r"CUBIERTA|N\+[5-9]\.|CERCHA"),
    ("elevacion",     r"ELEVACI|ALZADO|CORTE|SECCI|P[OÓ]RTICO"),
    ("despiece",      r"DESPIECE|LISTA DE HIERROS|CUADRO"),
    ("detalle",       r"DETALLE"),
]


# ==========================================================================

def _largo(e):
    t = e.dxftype()
    if t == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return math.dist((a.x, a.y), (b.x, b.y))
    if t == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
        return sum(math.dist(p[i], p[i+1]) for i in range(len(p)-1))
    return 0.0


def _bbox_ent(e):
    t = e.dxftype()
    if t == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return min(a.x,b.x), min(a.y,b.y), max(a.x,b.x), max(a.y,b.y)
    if t == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
        xs=[q[0] for q in p]; ys=[q[1] for q in p]
        return min(xs),min(ys),max(xs),max(ys)
    return None


def leer(ruta):
    try:
        doc = ezdxf.readfile(ruta)
    except Exception:
        doc, _ = recover.readfile(ruta)
    ms = doc.modelspace()

    vistas, capas, bloques, bdim, rot = [], collections.defaultdict(lambda:{"n":0,"L":0.0}), \
                                        collections.Counter(), {}, collections.Counter()
    for e in ms:
        t = e.dxftype()
        if t in ("MTEXT", "TEXT"):
            try: s = (e.text if t=="MTEXT" else e.dxf.text) or ""
            except Exception: s = ""
            s = re.sub(r"\{?\\[A-Za-z][^;]*;","",s).replace("\\P"," ").strip()
            if not s: continue
            if TITULO.match(s) and len(s) < 80:
                vistas.append(s)
            if PERFIL.match(s) and len(s) < 40:
                rot[s] += 1
            continue
        if t == "INSERT":
            bloques[e.dxf.name] += 1
            if e.dxf.name not in bdim:
                try:
                    xs, ys = [], []
                    for be in doc.blocks[e.dxf.name]:
                        b = _bbox_ent(be)
                        if b: xs += [b[0],b[2]]; ys += [b[1],b[3]]
                    if xs: bdim[e.dxf.name] = (round(max(xs)-min(xs),3),
                                               round(max(ys)-min(ys),3))
                except Exception: pass
            continue
        if t in ("LINE","LWPOLYLINE","ARC"):
            L = _largo(e)
            if L > 0:
                capas[e.dxf.layer]["n"] += 1
                capas[e.dxf.layer]["L"] += L
    return {"vistas": vistas, "capas": dict(capas), "bloques": dict(bloques),
            "bloques_dim": bdim, "rotulos": dict(rot)}


def clasificar_vistas(vistas):
    r = collections.defaultdict(list)
    for v in vistas:
        for k, pat in CLASIF:
            if re.search(pat, v, re.I):
                r[k].append(v); break
    return dict(r)


def inventariar_especialidad(esp_key, C, R, cls):
    """Inventario segun el catalogo de la especialidad detectada."""
    esp = ESPECIALIDADES[esp_key]
    det = {}
    universo = list(C) + list(R) + [v for l in cls.values() for v in l]
    for elem, pat in esp["patrones"].items():
        hits = [x for x in universo if re.search(pat, x, re.I)]
        if not hits: continue
        L = sum(C[h]["L"] for h in hits if h in C)
        n = sum(C[h]["n"] for h in hits if h in C)
        det[elem] = {"unidad": esp["unidades"].get(elem, "und"),
                     "referencias": hits[:6],
                     "entidades": n, "longitud": round(L, 1)}
    ded = [{"elemento": e, "porque": r, "se_calcula": c, "a_partir_de": s}
           for s, e, r, c in esp["deducciones"] if s in det and e not in det]
    falta = []
    for k, (req, por) in esp["requisitos"].items():
        falta.append({"dato": k, "requiere": req, "porque": por})
    return det, ded, falta, esp


def inventariar(datos_planos):
    V, C, B, BD, R = [], collections.defaultdict(lambda:{"n":0,"L":0.0}), \
                     collections.Counter(), {}, collections.Counter()
    for d in datos_planos:
        V += d["vistas"]
        for c, v in d["capas"].items():
            C[c]["n"] += v["n"]; C[c]["L"] += v["L"]
        for b, n in d["bloques"].items(): B[b] += n
        BD.update(d["bloques_dim"])
        for r, n in d["rotulos"].items(): R[r] += n
    cls = clasificar_vistas(V)

    # --- 0. ESPECIALIDAD -------------------------------------------------
    punt = detectar_especialidad(list(C), list(R), V)
    esp_key = max(punt, key=punt.get) if punt and max(punt.values()) > 0 else "estructura"

    # --- 1. DETECTADO ---------------------------------------------------
    det = {}
    zap, ped = [], []
    for nom, n in B.items():
        dim = BD.get(nom)
        if not dim or n < 3: continue
        a, b = dim
        # El pedestal sigue la seccion de la columna que recibe (0,25 a 0,55 m
        # de lado); la zapata reparte la carga al suelo y es siempre mayor.
        # Verificado en un proyecto real: pedestales 0,35 y 0,45; zapatas 0,80 a 2,00.
        if min(a,b) < 0.15: continue          # simbolos, flechas, marcas de eje
        if max(a,b) <= 0.60: ped.append((n,a,b))
        elif 0.70 <= min(a,b) and max(a,b) <= 4.0: zap.append((n,a,b))
    if zap: det["zapata"] = {"cantidad": sum(z[0] for z in zap),
                             "tipos": [f"{z[0]} de {z[1]:.2f}x{z[2]:.2f}" for z in zap]}
    if ped: det["pedestal"] = {"cantidad": sum(p[0] for p in ped),
                               "tipos": [f"{p[0]} de {p[1]:.2f}x{p[2]:.2f}" for p in ped]}
    for c, v in C.items():
        if not PERFIL.match(c): continue
        if re.match(r"^PHR", c, re.I):
            det.setdefault("correa", {"longitud_bruta": 0})["longitud_bruta"] += round(v["L"],1)
        else:
            det.setdefault("perfileria", {})[c] = {"entidades": v["n"], "longitud": round(v["L"],1)}
    if any(re.search(r"VIGA", c, re.I) for c in C):
        det["viga_cimentacion"] = {"nota": "capa de vigas presente"}
    if any(re.search(r"COLABORANTE|DECK", r, re.I) for r in R):
        det["steel_deck"] = {"nota": "rotulada en el plano"}
    if any(re.search(r"CERCHA", v, re.I) for v in V):
        det["cercha"] = {"nota": "referida en titulos de vista"}
    if "cubierta" in cls: det["viga_cubierta"] = {"nota": "planta de cubierta presente"}

    # --- 2. DEDUCIDO ----------------------------------------------------
    ded = []
    for si, ent, razon, como in DEDUCCIONES:
        if si in det and ent not in det:
            ded.append({"elemento": ent, "porque": razon, "se_calcula": como,
                        "a_partir_de": si})

    # --- 3. NO DETERMINABLE ---------------------------------------------
    falta = []
    def add(k, cond):
        if cond:
            req, por = REQUISITOS[k]
            falta.append({"dato": k, "requiere": req, "porque": por})
    add("altura_columna",  "elevacion" not in cls and "pedestal" in det)
    add("peralte_zapata",  "elevacion" not in cls and "despiece" not in cls and "zapata" in det)
    add("profundidad_exc", "elevacion" not in cls and "zapata" in det)
    add("acero_refuerzo",  "despiece" not in cls)
    add("despiece_cercha", "cercha" in det and "detalle" not in cls)
    add("area_entrepiso",  "steel_deck" in det and "entrepiso" not in cls)
    if "correa" in det and not any(re.search(r"\(?\d[.,]\d\s*mm", r) for r in R):
        req, por = REQUISITOS["espesor_correa"]
        falta.append({"dato": "espesor_correa", "requiere": req, "porque": por})

    # --- especialidad detectada: complementa el analisis estructural ------
    det_e, ded_e, falta_e, esp = inventariar_especialidad(esp_key, C, R, cls)
    if esp_key != "estructura":
        det, ded, falta = det_e, ded_e, falta_e

    return {"especialidad": esp["nombre"], "puntaje": punt,
            "vistas": cls, "detectado": det, "deducido": ded,
            "no_determinable": falta, "rotulos": dict(R.most_common(20)),
            "_esp_key": esp_key}


# ==========================================================================

def imprimir(inv):
    cls = inv["vistas"]
    print(f"\n  ESPECIALIDAD DETECTADA: {inv.get('especialidad','—')}")
    p = inv.get("puntaje", {})
    otras = [f"{k} ({v})" for k, v in list(p.items())[1:4] if v > 0]
    if otras:
        print(f"    otras coincidencias: {', '.join(otras)}")
    print("\n  VISTAS DEL PAQUETE")
    for k in ("cimentacion","entrepiso","cubierta","elevacion","despiece","detalle"):
        v = cls.get(k, [])
        marca = "OK   " if v else "FALTA"
        print(f"    [{marca}] {k:14s} {len(v) if v else ''}")

    print("\n  DETECTADO Y MEDIBLE")
    for k, v in inv["detectado"].items():
        if k == "perfileria":
            for c, d in sorted(v.items(), key=lambda z:-z[1]["longitud"])[:8]:
                print(f"    {c[:26]:28s} {d['entidades']:5d} ent   {d['longitud']:10,.1f} m")
        elif k == "correa":
            print(f"    {'correa':28s} {'':5s}       {v['longitud_bruta']:10,.1f} m  (bruto)")
        elif "unidad" in v:
            ref = " · ".join(v["referencias"])[:40]
            med = f"{v['longitud']:,.1f} m" if v["longitud"] > 0 else f"{v['entidades']} ent"
            print(f"    {k:28s} {med:>14s}   {ref}")
        elif "cantidad" in v:
            print(f"    {k:28s} {v['cantidad']:5d} und   {' · '.join(v['tipos'])[:38]}")
        else:
            print(f"    {k:28s}       {v.get('nota','')}")

    if inv["deducido"]:
        print("\n  DEDUCIDO — existe por relacion de la especialidad, aunque no se dibuje")
        for d in inv["deducido"]:
            print(f"    {d['elemento']:20s} {d['porque']}")
            print(f"    {'':20s} se calcula: {d['se_calcula']}")

    if inv["no_determinable"]:
        print("\n  NO DETERMINABLE CON ESTE PAQUETE")
        for f in inv["no_determinable"]:
            print(f"    {f['dato']:20s} requiere: {f['requiere']}")
            print(f"    {'':20s} {f['porque']}")
        print("\n  RANGOS DE REFERENCIA")
        for f in inv["no_determinable"]:
            rg = RANGOS.get(f["dato"])
            if not rg: continue
            print(f"    {f['dato']}:")
            for caso, (a, b) in rg.items():
                print(f"        {caso:34s} {a:5.2f} – {b:5.2f} m")


def main():
    print(f"CUBICA — Inventario de completitud v{VERSION}")
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not args:
        print("Uso:  python inventario.py <plano.dxf> [<plano2.dxf> ...] [-o informe.json]")
        sys.exit(1)
    out = "inventario.json"
    if "-o" in sys.argv:
        i = sys.argv.index("-o")
        if i + 1 < len(sys.argv): out = sys.argv[i+1]; args = [a for a in args if a != out]

    datos = []
    for r in args:
        if not os.path.exists(r):
            print(f"  no se encontro: {r}"); continue
        print(f"  leyendo {os.path.basename(r)}")
        datos.append(leer(r))
    if not datos:
        sys.exit(1)

    inv = inventariar(datos)
    imprimir(inv)
    json.dump(inv, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n  Inventario guardado en: {out}\n")


if __name__ == "__main__":
    main()
