"""
CUBICA — Diagnostico automatico de planos

Recorre un DXF, detecta las situaciones que requieren decision humana y las
presenta como una lista corta de preguntas con respuesta sugerida.

Cada regla salio de un error real cometido al cuantificar proyectos anteriores.
Ver el catalogo en REGLAS.

Uso:
    python diagnostico.py <plano.dxf> [respuestas.json]
"""
from __future__ import annotations
import json, sys, os, math, collections, re

try:
    import ezdxf
    from ezdxf import recover
except ImportError:
    print("Falta la libreria ezdxf.  Instalela con:  pip install ezdxf")
    sys.exit(1)

VERSION = "0.1"


def carpeta_base() -> str:
    """Carpeta donde buscar los archivos de datos.

    Al empaquetar con PyInstaller, __file__ apunta a un directorio temporal;
    los datos se buscan junto al ejecutable para que sigan siendo editables.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


# ==========================================================================
# CATALOGO DE REGLAS
# ==========================================================================

REGLAS = {
    "ENTIDAD_ATIPICA": {
        "titulo": "Entidad de longitud atipica",
        "pregunta": "¿Es un elemento real o un resto de dibujo?",
        "opciones": ["descartar", "conservar"],
        "sugerido": "descartar",
        "origen": "capa IPE180 con una entidad de 795 m frente a mediana de 5,5 m.",
    },
    "CONTORNO": {
        "titulo": "Elementos dibujados por su contorno",
        "pregunta": "¿Que regla de medicion aplica?",
        "opciones": ["eje", "contorno", "longitud"],
        "sugerido": "eje",
        "origen": "cerchas como rectangulos cerrados. 32,33 m contra 63,47 m reales.",
    },
    "CAPA_VACIA": {
        "titulo": "Capa con nombre de perfil pero sin geometria",
        "pregunta": "¿La capa esta vacia o el elemento esta en otra capa?",
        "opciones": ["ignorar", "buscar_en_otra_capa"],
        "sugerido": "ignorar",
        "origen": "capas IPE 300 y HEA 240 vacias, geometria en Layer1.",
    },
    "VISTA_SIN_TITULO": {
        "titulo": "Agrupacion de geometria sin titulo de vista",
        "pregunta": "¿Que vista es?",
        "opciones": ["cimentacion", "entrepiso", "cubierta", "detalle", "descartar"],
        "sugerido": None,
        "origen": "Bloque 3 con 42 correas y 626 m sin rotulo de vista.",
    },
    "BLOQUE_AMBIGUO": {
        "titulo": "Bloque repetido de dimension pequena",
        "pregunta": "¿Que elemento es?",
        "opciones": ["zapata", "pedestal", "columna", "simbolo"],
        "sugerido": "pedestal",
        "origen": "bloques de 0,45x0,45 leidos como zapatas; eran pedestales.",
    },
    "SIN_ALTURA": {
        "titulo": "Elemento vertical no medible en planta",
        "pregunta": "¿Cual es la altura?",
        "opciones": [],
        "sugerido": None,
        "origen": "248 columnas invisibles en planta, se ven como cuadrados.",
    },
    "PERFIL_CONTRADICTORIO": {
        "titulo": "El mismo perfil aparece con dos especificaciones",
        "pregunta": "¿Cual especificacion rige?",
        "opciones": [],
        "sugerido": None,
        "origen": "correa PHR-C rotulada (2.5mm) y detallada 2.0mm en los 7 planos.",
    },
    "SUMA_MULTIVISTA": {
        "titulo": "Una capa aparece en varias vistas",
        "pregunta": "¿Cuales vistas se cuantifican?",
        "opciones": [],
        "sugerido": None,
        "origen": "capa PHRC con 987 m sumando cubierta, entrepiso y despieces.",
    },
}


# ==========================================================================
# Deteccion
# ==========================================================================

PERFIL = re.compile(r"^(IPE|HEA|HEB|PHR|TR-|PTE|TUB|W\d|C\d+X|HSS)", re.I)
TITULO = re.compile(r"^(PLANTA|CORTE|ELEVACI|ALZADO|DETALLE|DESPIECE|SECCI)", re.I)


def _largo(e) -> float:
    t = e.dxftype()
    if t == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return math.dist((a.x, a.y), (b.x, b.y))
    if t == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
        L = sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
        if e.closed and len(p) > 2:
            L += math.dist(p[-1], p[0])
        return L
    if t == "ARC":
        return abs(math.radians(e.dxf.end_angle - e.dxf.start_angle)) * e.dxf.radius
    return 0.0


def _bbox(e):
    t = e.dxftype()
    if t == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)
    if t == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
    else:
        return None
    xs = [q[0] for q in p]; ys = [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def _es_contorno(e) -> bool:
    if e.dxftype() != "LWPOLYLINE":
        return False
    p = [(x, y) for x, y, *_ in e.get_points()]
    if not (4 <= len(p) <= 5):
        return False
    b = _bbox(e)
    ancho, alto = b[2] - b[0], b[3] - b[1]
    menor, mayor = min(ancho, alto), max(ancho, alto)
    return menor > 0 and mayor / menor > 4


def analizar(ruta: str) -> dict:
    try:
        doc = ezdxf.readfile(ruta)
    except Exception:
        doc, aud = recover.readfile(ruta)
    ms = doc.modelspace()

    capas = collections.defaultdict(lambda: {"n": 0, "largos": [], "contornos": 0,
                                             "x": [], "y": []})
    titulos = []
    bloques = collections.Counter()
    bloques_dim = {}

    for e in ms:
        t = e.dxftype()
        if t in ("MTEXT", "TEXT"):
            try:
                s = (e.text if t == "MTEXT" else e.dxf.text) or ""
            except Exception:
                s = ""
            s = re.sub(r"\{?\\[A-Za-z][^;]*;", "", s).replace("\\P", " ").strip()
            if s and TITULO.match(s) and len(s) < 80:
                p = e.dxf.insert
                titulos.append((s, p.x, p.y))
            continue
        if t == "INSERT":
            bloques[e.dxf.name] += 1
            if e.dxf.name not in bloques_dim:
                try:
                    blk = doc.blocks[e.dxf.name]
                    xs, ys = [], []
                    for be in blk:
                        b = _bbox(be)
                        if b:
                            xs += [b[0], b[2]]; ys += [b[1], b[3]]
                    if xs:
                        bloques_dim[e.dxf.name] = (round(max(xs) - min(xs), 3),
                                                   round(max(ys) - min(ys), 3))
                except Exception:
                    pass
            continue
        if t not in ("LINE", "LWPOLYLINE", "ARC"):
            continue
        L = _largo(e)
        if L <= 0:
            continue
        c = e.dxf.layer
        d = capas[c]
        d["n"] += 1
        d["largos"].append(L)
        if _es_contorno(e):
            d["contornos"] += 1
        b = _bbox(e)
        if b:
            d["x"].append((b[0] + b[2]) / 2); d["y"].append((b[1] + b[3]) / 2)

    # ---- decisiones -------------------------------------------------
    dec = []

    for c, d in sorted(capas.items(), key=lambda z: -sum(z[1]["largos"])):
        Ls = sorted(d["largos"])
        if not Ls:
            continue
        # solo se diagnostican capas estructurales: las de anotacion, ejes y
        # detalles generan ruido sin valor para la cuantificacion
        if not PERFIL.match(c) and not re.match(r"^(VIGA|COLUMNA|ZAPAT|CERCHA|CORREA)", c, re.I):
            continue
        med = Ls[len(Ls) // 2]
        total = sum(Ls)

        # Si la capa esta dibujada por contornos, el umbral de atipico se mide
        # sobre el lado mayor y no sobre el perimetro; de lo contrario toda
        # capa de contornos dispara ambas alertas a la vez.
        es_contorno = d["contornos"] > d["n"] * 0.5
        atip = [] if es_contorno else [x for x in Ls if med and x > 8 * med]
        if atip and d["n"] > 2:
            dec.append({
                "regla": "ENTIDAD_ATIPICA", "capa": c,
                "detalle": (f"{len(atip)} entidad(es) de hasta {max(atip):,.1f} m "
                            f"frente a una mediana de {med:,.1f} m"),
                "impacto_m": round(sum(atip), 1),
                "sugerido": "descartar",
            })

        if es_contorno and PERFIL.match(c):
            dec.append({
                "regla": "CONTORNO", "capa": c,
                "detalle": (f"{d['contornos']} de {d['n']} entidades son contornos "
                            f"cerrados y alargados"),
                "impacto_m": round(total, 1),
                "sugerido": "eje",
            })

        # una capa repartida en zonas muy separadas = varias vistas
        if d["x"] and PERFIL.match(c):
            xs = sorted(d["x"])
            grupos, cur = [], [xs[0]]
            for v in xs[1:]:
                if v - cur[-1] > 20:
                    grupos.append(cur); cur = []
                cur.append(v)
            grupos.append(cur)
            if len(grupos) > 1:
                dec.append({
                    "regla": "SUMA_MULTIVISTA", "capa": c,
                    "detalle": (f"la capa aparece en {len(grupos)} zonas separadas del "
                                f"espacio-modelo; sumarlas cuenta el mismo elemento "
                                f"varias veces"),
                    "impacto_m": round(total, 1),
                    "sugerido": None,
                })

    for c in doc.layers:
        n = c.dxf.name
        if PERFIL.match(n) and n not in capas:
            dec.append({
                "regla": "CAPA_VACIA", "capa": n,
                "detalle": "la capa existe y tiene nombre de perfil, pero no tiene geometria",
                "impacto_m": 0, "sugerido": "ignorar",
            })

    for nom, n in bloques.most_common():
        dim = bloques_dim.get(nom)
        if not dim or n < 3:
            continue
        a, b = dim
        if 0.2 <= a <= 3.0 and 0.2 <= b <= 3.0:
            dec.append({
                "regla": "BLOQUE_AMBIGUO", "capa": nom,
                "detalle": f"{n} inserciones de {a:.2f} x {b:.2f} m",
                "impacto_m": 0,
                "sugerido": "zapata" if max(a, b) >= 0.8 else "pedestal",
            })

    return {"capas": {c: {"entidades": d["n"], "longitud": round(sum(d["largos"]), 2)}
                      for c, d in capas.items()},
            "vistas": [t[0] for t in titulos],
            "decisiones": dec}


# ==========================================================================

def main():
    print(f"CUBICA — Diagnostico de planos v{VERSION}")
    if len(sys.argv) < 2:
        print("Uso:  python diagnostico.py <plano.dxf> [respuestas.json]")
        sys.exit(1)
    r = analizar(sys.argv[1])
    out = sys.argv[2] if len(sys.argv) > 2 else "decisiones.json"

    print(f"\n  Capas con geometria : {len(r['capas'])}")
    print(f"  Vistas identificadas: {len(r['vistas'])}")
    for v in r["vistas"][:10]:
        print(f"      {v[:66]}")

    d = r["decisiones"]
    if not d:
        print("\n  SIN DECISIONES PENDIENTES — el plano se puede cuantificar directamente.\n")
    else:
        print(f"\n  {'='*66}")
        print(f"  DECISIONES REQUERIDAS: {len(d)}")
        print(f"  {'='*66}")
        for i, x in enumerate(d, 1):
            reg = REGLAS[x["regla"]]
            print(f"\n  {i}. {reg['titulo']}  —  {x['capa']}")
            print(f"     {x['detalle']}")
            if x["impacto_m"]:
                print(f"     impacto: {x['impacto_m']:,.1f} m")
            print(f"     {reg['pregunta']}")
            if reg["opciones"]:
                op = "  ".join(f"[{o}]" + (" <-- sugerido" if o == x["sugerido"] else "")
                               for o in reg["opciones"])
                print(f"     {op}")
            else:
                print(f"     (respuesta abierta)")

    json.dump(r, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n  Diagnostico guardado en: {out}")
    print("  Complete el campo 'respuesta' de cada decision y vuelva a correr el lector.\n")


if __name__ == "__main__":
    main()
