"""
CUBICA — Clasificador por evidencia

Reconoce que hay en un plano sin depender de como se llamen las capas.

El nombre de capa es solo una de cinco senales, y la mas debil: cada oficina
nombra distinto. Las otras cuatro son universales porque dependen de como se
dibuja, no de como se nombra:

    1. COMPORTAMIENTO GEOMETRICO  lineal, puntual, superficial, repetitivo
    2. ROTULOS CERCANOS           el disenador siempre etiqueta sus elementos
    3. NOMBRES DE BLOQUE          los dispositivos se insertan como bloques
    4. DIMENSION Y REPETICION     un bloque de 0,45 m repetido 40 veces
    5. NOMBRE DE CAPA             solo confirma, nunca decide

Lo aprendido se guarda y se reutiliza entre proyectos.

Uso:
    python clasificador.py <plano.dxf> [-a aprendido.json]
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
APRENDIDO = "aprendido.json"


# ==========================================================================
# 1. VOCABULARIO — que dicen los rotulos, no como se llaman las capas
# --------------------------------------------------------------------------
# Un rotulo es lo que el disenador escribio junto al elemento. Es mucho mas
# estable que el nombre de capa porque va dirigido al constructor.
# ==========================================================================

VOCABULARIO = {
    # perfiles y secciones metalicas
    "perfil_metalico":  r"\b(IPE|HEA|HEB|HEM|UPN|IPN|W\d|HSS|PHR|PTE|TR-?\d)\s?\d",
    "tubo":             r"\bTUBO\b|\bTUB\b|\bØ?\s?\d+\s?[\"']\s?x",
    "varilla":          r"\bVARILLA\b|\b#\s?\d\b|\bN\.?\s?\d\b|Ø\s?\d+/\d+",
    "malla":            r"\bMALLA\b|ELECTROSOLDADA",
    # concreto
    "zapata":           r"\bZAPATA\b|\bZ-?\d",
    "pedestal":         r"\bPEDESTAL\b|\bDADO\b",
    "viga":             r"\bVIGA\b|\bVG-?\d|\bV-?\d+\b|\bVC-?\d",
    "columna":          r"\bCOLUMNA\b|\bCOL\b|\bC-?\d+\b",
    "losa":             r"\bLOSA\b|\bPLACA\b|STEEL ?DECK|ALIGERADA|MACIZA",
    "muro":             r"\bMURO\b|MAMPOST|\bTABIQUE\b|PANTALLA",
    "cercha":           r"\bCERCHA\b|ARMADURA|CORDON (SUPERIOR|INFERIOR)",
    "correa":           r"\bCORREA\b|\bPERLIN\b",
    # arquitectura
    "puerta":           r"\bPUERTA\b|\bP-?\d+\b(?!.*PERNO)",
    "ventana":          r"\bVENTANA\b|\bV-?\d+\b|VENTANERIA",
    "piso":             r"\bPISO\b|ENCHAPE|BALDOSA|PORCELANATO|GUARDAESCOBA",
    "cielo":            r"CIELO ?RASO|\bDRYWALL\b|SUPERBOARD",
    # hidrosanitario
    "aparato_sanitario":r"SANITARIO|LAVAMANOS|ORINAL|LAVAPLATOS|\bDUCHA\b|LAVADERO|POCETA",
    "tuberia_hidro":    r"\bPVC\b|\bCPVC\b|PF ?\+? ?UAD|PRESION|SANITARIA|AGUAS? (LLUVIAS?|NEGRAS?|SERVIDAS?)",
    "punto_hidro":      r"\bPUNTO\b.*(HIDRAUL|SANITARI)|\bPTO\b",
    "caja_inspeccion":  r"CAJA ?DE ?INSPEC|\bSIFON\b|REGISTRO",
    # electrico
    "luminaria":        r"LUMINARIA|\bLAMPARA\b|\bLED\b|BOMBILL|REFLECTOR",
    "toma":             r"TOMA ?CORRIENTE|\bTOMA\b|\bTOMACORR",
    "interruptor":      r"INTERRUPTOR|\bSUICHE\b|CONMUTABLE",
    "tablero":          r"\bTABLERO\b|\bTD-?\d|\bTG-?\d|\bBREAKER\b|TOTALIZADOR",
    "acometida":        r"ACOMETIDA|ALIMENTADOR|\b\d+x\d+\+\d",
    "canalizacion":     r"\bEMT\b|\bIMC\b|CONDUIT|BANDEJA ?PORTA|CANALETA",
    "puesta_tierra":    r"PUESTA ?A ?TIERRA|\bSPT\b|MALLA ?DE ?TIERRA|COPPERWELD",
    # voz, datos y seguridad
    "punto_red":        r"PUNTO ?DE ?RED|\bRJ ?45\b|CAT ?6|CAT ?5|UTP",
    "rack":             r"\bRACK\b|PATCH ?PANEL|GABINETE ?DE ?COMUN",
    "camara":           r"\bCAMARA\b|\bCCTV\b|\bDOMO\b|\bPTZ\b|\bNVR\b|\bDVR\b",
    "control_acceso":   r"CONTROL ?DE ?ACCESO|LECTORA|BIOMETR|TORNIQUETE",
    "deteccion":        r"DETECTOR|\bHUMO\b|\bALARMA\b|PULSADOR|\bSIRENA\b",
    # hvac
    "unidad_clima":     r"UNIDAD ?(INTERIOR|EXTERIOR)|EVAPORAD|CONDENSAD|MINISPLIT|CASSETTE|FAN ?COIL|\bVRF\b|CHILLER",
    "ducto":            r"\bDUCTO\b|LAMINA ?GALVAN|\bDUCT\b",
    "rejilla":          r"\bREJILLA\b|\bDIFUSOR\b|\bLOUVER\b",
    "extractor":        r"EXTRACTOR|VENTILADOR ?MECANICO",
}

# A que especialidad pertenece cada concepto del vocabulario
DOMINIO = {
    "perfil_metalico":"estructura","tubo":"estructura","varilla":"estructura",
    "malla":"estructura","zapata":"estructura","pedestal":"estructura",
    "viga":"estructura","columna":"estructura","losa":"estructura",
    "muro":"arquitectura","cercha":"estructura","correa":"estructura",
    "puerta":"arquitectura","ventana":"arquitectura","piso":"arquitectura",
    "cielo":"arquitectura",
    "aparato_sanitario":"hidrosanitario","tuberia_hidro":"hidrosanitario",
    "punto_hidro":"hidrosanitario","caja_inspeccion":"hidrosanitario",
    "luminaria":"electrico","toma":"electrico","interruptor":"electrico",
    "tablero":"electrico","acometida":"electrico","canalizacion":"electrico",
    "puesta_tierra":"electrico",
    "punto_red":"voz_datos","rack":"voz_datos",
    "camara":"cctv","control_acceso":"cctv","deteccion":"cctv",
    "unidad_clima":"hvac","ducto":"hvac","rejilla":"hvac","extractor":"hvac",
}


# ==========================================================================
# 2. COMPORTAMIENTO GEOMETRICO
# ==========================================================================

def comportamiento(d):
    """Clasifica una capa por como se comporta su geometria, sin mirar el nombre."""
    n = d["n"]
    if n == 0:
        return "vacia"
    Ls = sorted(d["largos"])
    med = Ls[len(Ls)//2]
    disp = (Ls[-1] - Ls[0]) / med if med else 0
    if d["inserts"] > n * 0.6:
        return "puntual"          # dispositivos, aparatos, simbolos
    if d["cerrados"] > n * 0.6:
        return "superficial"      # areas, ambientes, losas
    if med > 1.0 and disp < 3:
        return "lineal_regular"   # correas, viguetas, tuberia de red
    if med > 1.0:
        return "lineal_variable"  # vigas, canalizacion, ductos
    return "detalle"              # geometria menuda: detalles, hatch, simbolos


UNIDAD_POR_COMPORTAMIENTO = {
    "puntual": "und", "superficial": "m2",
    "lineal_regular": "ml", "lineal_variable": "ml",
    "detalle": "—", "vacia": "—",
}


# ==========================================================================
# 3. Lectura
# ==========================================================================

def _largo(e):
    t = e.dxftype()
    if t == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return math.dist((a.x, a.y), (b.x, b.y))
    if t in ("LWPOLYLINE",):
        p = [(x, y) for x, y, *_ in e.get_points()]
        return sum(math.dist(p[i], p[i+1]) for i in range(len(p)-1))
    if t == "ARC":
        return abs(math.radians(e.dxf.end_angle - e.dxf.start_angle)) * e.dxf.radius
    if t == "CIRCLE":
        return 2 * math.pi * e.dxf.radius
    return 0.0


def _pos(e):
    t = e.dxftype()
    try:
        if t == "LINE":  return (e.dxf.start.x, e.dxf.start.y)
        if t == "LWPOLYLINE":
            p = list(e.get_points());  return (p[0][0], p[0][1]) if p else None
        if t in ("INSERT","MTEXT","TEXT"): return (e.dxf.insert.x, e.dxf.insert.y)
        if t in ("CIRCLE","ARC"): return (e.dxf.center.x, e.dxf.center.y)
    except Exception:
        pass
    return None


def leer(ruta):
    try:
        doc = ezdxf.readfile(ruta)
    except Exception:
        doc, _ = recover.readfile(ruta)
    ms = doc.modelspace()

    capas = collections.defaultdict(lambda: {"n":0,"largos":[],"inserts":0,
                                             "cerrados":0,"pos":[],"bloques":set()})
    textos = []   # (texto, x, y)
    for e in ms:
        t = e.dxftype()
        if t in ("MTEXT","TEXT"):
            try: s = (e.text if t=="MTEXT" else e.dxf.text) or ""
            except Exception: s = ""
            s = re.sub(r"\{?\\[A-Za-z][^;]*;","",s).replace("\\P"," ").strip()
            p = _pos(e)
            if s and p: textos.append((s, p[0], p[1]))
            continue
        c = e.dxf.layer
        d = capas[c]
        p = _pos(e)
        if t == "INSERT":
            d["n"] += 1; d["inserts"] += 1; d["largos"].append(0.0)
            d["bloques"].add(e.dxf.name)
            if p: d["pos"].append(p)
            continue
        L = _largo(e)
        if L <= 0: continue
        d["n"] += 1; d["largos"].append(L)
        if t == "LWPOLYLINE" and e.closed: d["cerrados"] += 1
        if t == "CIRCLE": d["cerrados"] += 1
        if p: d["pos"].append(p)
    return doc, capas, textos


# ==========================================================================
# 4. Clasificacion por evidencia
# ==========================================================================

def clasificar(ruta, aprendido=None):
    doc, capas, textos = leer(ruta)
    aprendido = aprendido or {}
    res = []

    for c, d in sorted(capas.items(), key=lambda z: -sum(z[1]["largos"])):
        if d["n"] < 2:
            continue
        comp = comportamiento(d)
        if comp in ("vacia","detalle") and d["inserts"] == 0:
            continue
        # capas de anotacion: no representan obra
        if re.search(r"^(EJES?|COTAS?|TEXTOS?|DIMS?|LEjes|G-ANNO|Defpoints|"
                     r"VARIOS|MACHETA|0)$|ANNO|_ANOT|HATCH", c, re.I):
            continue

        ev = []          # evidencias con su peso
        votos = collections.Counter()

        # --- senal 1: rotulos junto a cada entidad ---------------------
        # La proximidad se mide por entidad y con radio corto. Usar la caja de
        # toda la capa haria que cualquier texto del plano cuente como cercano,
        # y todas las capas recibirian los mismos votos.
        if d["pos"] and textos:
            muestra = d["pos"][:: max(1, len(d["pos"]) // 40)][:40]
            RADIO = max(1.0, (d["largos"][0] if d["largos"] else 1.0) * 0.6)
            cerca = collections.Counter()
            for px, py in muestra:
                for t, tx, ty in textos:
                    if abs(tx-px) <= RADIO and abs(ty-py) <= RADIO:
                        cerca[t] += 1
            for concepto, pat in VOCABULARIO.items():
                hits = [t for t in cerca if re.search(pat, t, re.I)]
                if hits:
                    # el voto crece con cuantas entidades comparten ese rotulo
                    peso = 3 if sum(cerca[h] for h in hits) >= len(muestra) * 0.3 else 2
                    votos[concepto] += peso
                    ev.append(("rotulo", concepto, hits[0][:34]))

        # --- senal 2: nombres de bloque -------------------------------
        for b in d["bloques"]:
            for concepto, pat in VOCABULARIO.items():
                if re.search(pat, b, re.I):
                    votos[concepto] += 2
                    ev.append(("bloque", concepto, b[:26]))

        # --- senal 3: nombre de capa (la mas debil) -------------------
        for concepto, pat in VOCABULARIO.items():
            if re.search(pat, c, re.I):
                votos[concepto] += 1
                ev.append(("capa", concepto, c[:26]))

        # --- senal 4: memoria de proyectos anteriores -----------------
        clave = c.strip().upper()
        recordado = None
        for k, v in aprendido.items():
            if k.strip().upper() == clave:
                recordado = v; break
        if recordado == "_ignorar":
            continue
        if recordado:
            votos[recordado] += 6      # la decision del usuario manda sobre todo
            ev.append(("aprendido", recordado, "decision previa"))

        concepto = votos.most_common(1)[0][0] if votos else None
        confianza = votos[concepto] if concepto else 0
        Ls = sorted(d["largos"])
        res.append({
            "capa": c,
            "comportamiento": comp,
            "unidad": UNIDAD_POR_COMPORTAMIENTO[comp],
            "entidades": d["n"],
            "longitud": round(sum(d["largos"]), 1),
            "unitario": round(Ls[len(Ls)//2], 2) if Ls else 0,
            "concepto": concepto,
            "especialidad": DOMINIO.get(concepto),
            "confianza": confianza,
            "evidencia": ev[:4],
        })
    return res, textos


def resumen_especialidad(res):
    p = collections.Counter()
    for r in res:
        if r["especialidad"]:
            p[r["especialidad"]] += r["confianza"]
    return dict(p.most_common())


# ==========================================================================

def main():
    print(f"CUBICA — Clasificador por evidencia v{VERSION}")
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not args:
        print("Uso:  python clasificador.py <plano.dxf> [-a aprendido.json]")
        sys.exit(1)
    apf = os.path.join(carpeta_base(), APRENDIDO)
    if "-a" in sys.argv:
        i = sys.argv.index("-a")
        if i+1 < len(sys.argv): apf = sys.argv[i+1]
    apr = {}
    if os.path.exists(apf):
        apr = json.load(open(apf, encoding="utf-8"))
        print(f"  memoria: {len(apr)} capas aprendidas de proyectos anteriores")

    res, _ = clasificar(args[0], apr)
    esp = resumen_especialidad(res)

    print(f"\n  ESPECIALIDAD: {', '.join(f'{k} ({v})' for k,v in list(esp.items())[:3]) or 'sin determinar'}")
    print(f"\n  {'CAPA':26s}{'COMPORTA.':16s}{'UND':5s}{'CANT':>7s}{'MEDIDA':>11s}  QUE ES")
    print("  " + "-"*88)
    dudosas = []
    for r in res:
        med = f"{r['longitud']:,.1f}" if r["longitud"] else f"{r['entidades']}"
        q = r["concepto"] or "?"
        marca = "" if r["confianza"] >= 3 else "  <-- confirmar"
        if r["confianza"] < 3: dudosas.append(r)
        print(f"  {r['capa'][:25]:26s}{r['comportamiento']:16s}{r['unidad']:5s}"
              f"{r['entidades']:7d}{med:>11s}  {q}{marca}")

    if dudosas:
        print(f"\n  {len(dudosas)} capa(s) sin evidencia suficiente. Confirme que son:")
        for r in dudosas[:10]:
            ev = r["evidencia"][0] if r["evidencia"] else None
            print(f"    {r['capa'][:30]:32s} comportamiento {r['comportamiento']}"
                  + (f" · pista: {ev[2]}" if ev else ""))
        print("\n    Registre la respuesta en el archivo de memoria y no se volvera a preguntar.")

    print(f"\n  Para guardar una decision, agregue al archivo {apf}:")
    print('      { "NOMBRE-DE-CAPA": "concepto" }')
    print()


if __name__ == "__main__":
    main()
