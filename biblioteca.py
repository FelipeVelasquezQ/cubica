"""
CUBICA — Cargador y validador de la biblioteca de tipologias

Las tipologias viven en 'biblioteca.json', un archivo de datos editable sin
programar. Este modulo lo carga, lo valida y lo convierte en objetos del motor.

Uso como validador:
    python biblioteca.py [biblioteca.json]
"""
from __future__ import annotations
import json, os, sys, re
from motor import Tipologia, Parametro, Criterio, Cantidad, Catalogo, ENTORNO_BASE

ARCHIVO_POR_DEFECTO = "biblioteca.json"


def carpeta_base() -> str:
    """Carpeta donde buscar biblioteca.json.

    Al empaquetar con PyInstaller, __file__ apunta a un directorio temporal.
    En ese caso la biblioteca se busca junto al ejecutable, para que siga
    siendo editable sin volver a compilar.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _tipologia(d: dict) -> Tipologia:
    return Tipologia(
        id=d["id"], nombre=d["nombre"], capitulo=d.get("capitulo", ""),
        version=str(d.get("version", "1.0")),
        parametros=[Parametro(**p) for p in d.get("parametros", [])],
        criterios=[Criterio(**c) for c in d.get("criterios", [])],
        cantidades=[
            Cantidad(**{**q, "item_apu_alt": tuple(q["item_apu_alt"])
                        if q.get("item_apu_alt") else None})
            for q in d.get("cantidades", [])
        ],
        catalogos=[
            Catalogo(parametro=c["parametro"], unidad=c["unidad"],
                     factor=c.get("factor", 1.0),
                     items={k: tuple(v) for k, v in c["items"].items()})
            for c in d.get("catalogos", [])
        ],
    )


def cargar(ruta: str | None = None) -> dict[str, Tipologia]:
    ruta = ruta or os.path.join(carpeta_base(), ARCHIVO_POR_DEFECTO)
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    bib = {}
    for d in datos.get("tipologias", []):
        t = _tipologia(d)
        if t.id in bib:
            raise ValueError(f"Tipologia duplicada: {t.id}")
        bib[t.id] = t
    return bib


# --------------------------------------------------------------------------
# Validacion
# --------------------------------------------------------------------------

def validar(ruta: str | None = None) -> list[str]:
    """Revisa la biblioteca y devuelve la lista de problemas encontrados."""
    problemas = []
    ruta = ruta or os.path.join(carpeta_base(), ARCHIVO_POR_DEFECTO)
    try:
        with open(ruta, encoding="utf-8") as f:
            datos = json.load(f)
    except FileNotFoundError:
        return [f"No se encontro el archivo '{ruta}'"]
    except json.JSONDecodeError as e:
        return [f"Error de sintaxis JSON, linea {e.lineno}: {e.msg}. Revise comas y comillas."]

    vistos = set()
    for d in datos.get("tipologias", []):
        tid = d.get("id", "(sin id)")
        if tid in vistos:
            problemas.append(f"[{tid}] esta declarada dos veces")
        vistos.add(tid)

        for campo in ("id", "nombre"):
            if not d.get(campo):
                problemas.append(f"[{tid}] falta el campo obligatorio '{campo}'")

        try:
            t = _tipologia(d)
        except Exception as e:
            problemas.append(f"[{tid}] no se pudo construir: {e}")
            continue

        codigos = {p.codigo for p in t.parametros}
        codigos |= {c.codigo for c in t.criterios}
        codigos |= set(ENTORNO_BASE)
        cods_cant = []

        for q in t.cantidades:
            if q.codigo in cods_cant:
                problemas.append(f"[{tid}] cantidad '{q.codigo}' declarada dos veces")
            # nombres usados en la formula, ignorando literales de texto
            # y las variables locales de las expresiones generadoras
            expr = re.sub(r"'[^']*'|\"[^\"]*\"", " ", q.formula)
            locales = set(re.findall(r"\bfor\s+([A-Za-z_][A-Za-z_0-9]*)", expr))
            usados = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", expr))
            usados -= {"if", "else", "and", "or", "not", "in", "for",
                       "None", "True", "False", "is"} | locales
            faltan = usados - codigos - set(cods_cant)
            if faltan:
                problemas.append(
                    f"[{tid}] la formula de '{q.codigo}' usa {sorted(faltan)}, "
                    f"que no son parametros, criterios ni cantidades anteriores")
            if q.item_apu_alt:
                cod = q.item_apu_alt[0]
                if cod not in {c.codigo for c in t.criterios}:
                    problemas.append(
                        f"[{tid}] '{q.codigo}' apunta al criterio '{cod}' que no esta declarado")
            cods_cant.append(q.codigo)

        for cat in t.catalogos:
            if cat.parametro not in {p.codigo for p in t.parametros}:
                problemas.append(
                    f"[{tid}] el catalogo '{cat.parametro}' no tiene un parametro con ese nombre")
            for k, v in cat.items.items():
                if len(v) != 2:
                    problemas.append(
                        f"[{tid}] el item '{k}' del catalogo '{cat.parametro}' "
                        f"debe ser [nombre, codigo_apu]")

        for c in t.criterios:
            if c.defecto not in c.opciones:
                problemas.append(
                    f"[{tid}] el criterio '{c.codigo}' tiene defecto '{c.defecto}' "
                    f"que no esta entre sus opciones {c.opciones}")
    return problemas


def main():
    ruta = sys.argv[1] if len(sys.argv) > 1 else os.path.join(carpeta_base(), ARCHIVO_POR_DEFECTO)
    print(f"CUBICA — Validador de biblioteca\n  archivo: {ruta}")
    p = validar(ruta)
    if not p:
        bib = cargar(ruta)
        print(f"\n  SIN ERRORES — {len(bib)} tipologias cargadas correctamente\n")
        cap = {}
        for t in bib.values():
            cap.setdefault(t.capitulo, []).append(t.id)
        for c in sorted(cap):
            print(f"  {c}")
            for i in sorted(cap[c]):
                print(f"      {i}")
    else:
        print(f"\n  {len(p)} PROBLEMA(S):\n")
        for x in p:
            print(f"   - {x}")
        sys.exit(1)


if __name__ == "__main__":
    main()
