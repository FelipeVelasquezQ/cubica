"""
CUBICA — Lector de planos DXF

Extrae mediciones de un archivo DXF y precarga los parametros de las tipologias.

IMPORTANTE
El lector entrega DIMENSIONES, no cantidades de obra. Los criterios de medida
del contrato los define el usuario en el paquete del proyecto; no estan en el plano.

Uso:
    python lector.py <plano.dxf> <mapeo.json> [salida.json]

Los archivos DWG deben convertirse antes a DXF. ODA File Converter es gratuito
y produce DXF limpio: https://www.opendesign.com/guestfiles/oda_file_converter
"""
from __future__ import annotations
import json, sys, math, collections

try:
    import ezdxf
    from ezdxf import recover
except ImportError:
    print("Falta la libreria ezdxf.  Instalela con:  pip install ezdxf")
    sys.exit(1)

VERSION = "0.1"


# --------------------------------------------------------------------------
# Reparacion previa
# --------------------------------------------------------------------------

def reparar_dxf(entrada: str, salida: str) -> int:
    """Une valores multilinea que rompen la estructura de pares del DXF.

    Algunos conversores escriben textos con saltos de linea sin escapar, lo que
    desalinea la secuencia codigo/valor y hace ilegible el archivo completo.
    """
    lineas = open(entrada, "r", encoding="latin-1", newline="").read().split("\n")
    out, esperando_codigo, n = [], True, 0
    for l in lineas:
        if esperando_codigo:
            try:
                int(l.strip()); out.append(l); esperando_codigo = False
            except ValueError:
                if out:
                    out[-1] += "\\P" + l; n += 1
                else:
                    out.append(l)
        else:
            out.append(l); esperando_codigo = True
    open(salida, "w", encoding="latin-1", newline="").write("\n".join(out))
    return n


# --------------------------------------------------------------------------
# Medicion geometrica
# --------------------------------------------------------------------------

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
    if t == "POLYLINE":
        p = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
        return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
    if t == "ARC":
        return abs(math.radians(e.dxf.end_angle - e.dxf.start_angle)) * e.dxf.radius
    return 0.0


def _es_contorno(e) -> bool:
    """Detecta polilineas cerradas de pocos vertices: el elemento esta dibujado
    por su contorno y no por su eje, asi que su longitud es el perimetro."""
    if e.dxftype() != "LWPOLYLINE":
        return False
    p = [(x, y) for x, y, *_ in e.get_points()]
    if not (4 <= len(p) <= 5):
        return False
    xs = [q[0] for q in p]; ys = [q[1] for q in p]
    ancho, alto = max(xs) - min(xs), max(ys) - min(ys)
    menor = min(ancho, alto)
    mayor = max(ancho, alto)
    return menor > 0 and mayor / menor > 4     # muy alargado = elemento lineal


def _bbox(e):
    t = e.dxftype()
    if t == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)
    if t == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
    elif t == "POLYLINE":
        p = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
    else:
        return None
    xs = [q[0] for q in p]; ys = [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def _en_zona(e, zona) -> bool:
    if not zona:
        return True
    b = _bbox(e)
    if b is None:
        return False
    x0, y0, x1, y1 = zona
    return x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1


# Como se convierte la geometria en una longitud util.
#   longitud -> la entidad es el eje del elemento; se suma tal cual
#   contorno -> la entidad recorre las dos caras; se divide entre dos
#   eje      -> se toma el lado mayor del rectangulo que envuelve cada entidad.
#               Es la mas segura cuando el elemento esta dibujado por sus caras,
#               porque no depende de si la polilinea cierra o no.
#   conteo   -> solo interesa el numero de entidades
REGLAS = ("longitud", "contorno", "eje", "conteo")


def medir(dxf_path: str, mapeo: dict) -> dict:
    try:
        doc = ezdxf.readfile(dxf_path)
    except Exception:
        tmp = dxf_path + ".reparado"
        n = reparar_dxf(dxf_path, tmp)
        doc, aud = recover.readfile(tmp)
        print(f"  aviso: se repararon {n} lineas del DXF antes de leerlo")

    ms = doc.modelspace()
    zona = mapeo.get("zona")  # [x0, y0, x1, y1] opcional
    porcapa = collections.defaultdict(
        lambda: {"n": 0, "L": 0.0, "eje": 0.0, "largos": [], "contornos": 0})

    for e in ms:
        if e.dxftype() not in ("LINE", "LWPOLYLINE", "POLYLINE", "ARC"):
            continue
        if not _en_zona(e, zona):
            continue
        c = e.dxf.layer
        L = _largo(e)
        if L <= 0:
            continue
        b = _bbox(e)
        porcapa[c]["eje"] += max(b[2] - b[0], b[3] - b[1]) if b else L
        porcapa[c]["n"] += 1
        porcapa[c]["L"] += L
        porcapa[c]["largos"].append(round(L, 3))
        if _es_contorno(e):
            porcapa[c]["contornos"] = porcapa[c].get("contornos", 0) + 1

    # inventario completo, sirva o no para el mapeo, con diagnostico por capa
    inventario = {}
    for c, dd in sorted(porcapa.items(), key=lambda x: -x[1]["L"]):
        largos = sorted(dd["largos"])
        mediana = largos[len(largos) // 2] if largos else 0
        atipicos = [x for x in largos if mediana and x > 10 * mediana]
        info = {"entidades": dd["n"], "longitud": round(dd["L"], 2),
                "longitud_eje": round(dd["eje"], 2),
                "longitud_mitad": round(dd["L"] / 2, 2),
                "mediana": round(mediana, 2),
                "minimo": round(largos[0], 2) if largos else 0,
                "maximo": round(largos[-1], 2) if largos else 0}
        avisos = []
        if atipicos:
            avisos.append(
                f"{len(atipicos)} entidad(es) con longitud atipica "
                f"(hasta {max(atipicos):.1f} m frente a una mediana de {mediana:.1f} m). "
                f"Revise si son elementos reales o restos de dibujo.")
        if dd["contornos"]:
            avisos.append(
                f"{dd['contornos']} de {dd['n']} entidades parecen contornos cerrados. "
                f"Si el elemento esta dibujado por sus dos caras, use la regla 'eje'.")
        if avisos:
            info["avisos"] = avisos
        inventario[c] = info

    mediciones = []
    for reg in mapeo.get("elementos", []):
        capa = reg["capa"]
        d = porcapa.get(capa)
        if not d or d["n"] == 0:
            mediciones.append({
                "marca": reg.get("marca", capa), "capa": capa,
                "estado": "CAPA VACIA",
                "aviso": "La capa existe en el mapeo pero no tiene geometria en la zona. "
                         "Verifique el plano antes de continuar.",
            })
            continue
        regla = reg.get("regla", "longitud")
        if regla not in REGLAS:
            raise ValueError(f"Regla '{regla}' no valida. Use una de: {', '.join(REGLAS)}")
        if regla == "contorno":
            L = d["L"] / 2.0
        elif regla == "eje":
            L = d["eje"]
        else:
            L = d["L"]
        mediciones.append({
            "marca": reg.get("marca", capa),
            "capa": capa,
            "tipologia": reg.get("tipologia"),
            "parametro": reg.get("parametro"),
            "regla": regla,
            "cantidad": d["n"],
            "longitud_total": round(L, 2),
            "longitud_unitaria": round(L / d["n"], 2) if d["n"] else 0,
            "largos_individuales": sorted(d["largos"])[:20],
            "estado": "MEDIDO",
        })

    return {"inventario_capas": inventario, "mediciones": mediciones}


# --------------------------------------------------------------------------

def main():
    print(f"CUBICA — Lector de planos v{VERSION}")
    if len(sys.argv) < 3:
        print("Uso:  python lector.py <plano.dxf> <mapeo.json> [salida.json]")
        sys.exit(1)
    dxf, mapa = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else "medicion.json"
    mapeo = json.load(open(mapa, encoding="utf-8"))
    r = medir(dxf, mapeo)

    con_avisos = {c: i for c, i in r["inventario_capas"].items() if i.get("avisos")}
    print(f"\n  Capas con geometria: {len(r['inventario_capas'])}")
    if con_avisos:
        print(f"\n  DIAGNOSTICO — {len(con_avisos)} capa(s) requieren revision:")
        for c, i in list(con_avisos.items())[:8]:
            print(f"    {c}")
            for a in i["avisos"]:
                print(f"       - {a}")
        if len(con_avisos) > 8:
            print(f"    ... y {len(con_avisos)-8} mas (ver el archivo de salida)")
    print("  " + "-" * 62)
    print(f"  {'MARCA':22s}{'REGLA':10s}{'CANT':>6s}{'LONG. TOTAL':>14s}")
    print("  " + "-" * 62)
    vacias = 0
    for m in r["mediciones"]:
        if m["estado"] == "CAPA VACIA":
            print(f"  {m['marca'][:21]:22s}{'—':10s}{'—':>6s}{'CAPA VACIA':>14s}")
            vacias += 1
        else:
            print(f"  {m['marca'][:21]:22s}{m['regla']:10s}{m['cantidad']:6d}"
                  f"{m['longitud_total']:14,.2f}")
    json.dump(r, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("  " + "-" * 62)
    if vacias:
        print(f"\n  ATENCION: {vacias} capa(s) del mapeo no tienen geometria.")
        print("  Revise el inventario de capas en el archivo de salida.")
    print(f"\n  Medicion guardada en: {out}")
    print("  Los criterios de medida del contrato se definen en el paquete del proyecto.")


if __name__ == "__main__":
    main()
