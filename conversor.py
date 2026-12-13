"""
CUBICA — Conversion automatica de DWG a DXF

El DWG es un formato cerrado de Autodesk y ninguna libreria abierta lo lee.
ODA File Converter, gratuito, si lo hace y acepta linea de comandos, de modo
que la aplicacion puede llamarlo sin que el usuario lo note.

Descarga: https://www.opendesign.com/guestfiles/oda_file_converter
"""
from __future__ import annotations
import os, sys, glob, shutil, subprocess, tempfile

# Rutas donde ODA se instala normalmente. Se busca en orden.
PATRONES = [
    r"C:\Program Files\ODA\*\ODAFileConverter.exe",
    r"C:\Program Files\ODA\*\*\ODAFileConverter.exe",
    r"C:\Program Files (x86)\ODA\*\ODAFileConverter.exe",
    r"C:\Program Files (x86)\ODA\*\*\ODAFileConverter.exe",
    r"C:\ODA\*\ODAFileConverter.exe",
    "/usr/bin/ODAFileConverter",
    "/opt/ODAFileConverter/ODAFileConverter",
]

URL = "https://www.opendesign.com/guestfiles/oda_file_converter"


def buscar_oda(ruta_manual: str | None = None) -> str | None:
    """Devuelve la ruta del conversor, o None si no esta instalado."""
    if ruta_manual and os.path.exists(ruta_manual):
        return ruta_manual
    env = os.environ.get("ODA_CONVERTER")
    if env and os.path.exists(env):
        return env
    for pat in PATRONES:
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[-1]          # la version mas reciente
    w = shutil.which("ODAFileConverter")
    return w


def convertir(dwg: str, destino: str | None = None,
              oda: str | None = None, version: str = "ACAD2010") -> str:
    """Convierte un DWG a DXF y devuelve la ruta del DXF resultante.

    Levanta RuntimeError con un mensaje claro si ODA no esta disponible o si
    la conversion no produjo salida.
    """
    dwg = os.path.abspath(dwg)
    if not os.path.exists(dwg):
        raise RuntimeError(f"No se encontro el archivo:\n{dwg}")

    exe = buscar_oda(oda)
    if not exe:
        raise RuntimeError(
            "No se encontro ODA File Converter, necesario para leer archivos DWG.\n\n"
            "Descarguelo gratis en:\n" + URL + "\n\n"
            "Una vez instalado, la aplicacion lo detecta sola. "
            "Como alternativa, convierta el plano a DXF manualmente.")

    destino = destino or os.path.join(os.path.dirname(dwg), "_dxf")
    os.makedirs(destino, exist_ok=True)

    # ODA convierte carpetas completas, no archivos sueltos: se aisla el DWG
    # en una carpeta temporal para no convertir de mas.
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy2(dwg, tmp)
        cmd = [exe, tmp, destino, version, "DXF", "0", "1"]
        try:
            subprocess.run(cmd, timeout=600,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise RuntimeError("La conversion supero el tiempo limite (10 minutos).")
        except Exception as e:
            raise RuntimeError(f"Fallo la conversion:\n{e}")

    base = os.path.splitext(os.path.basename(dwg))[0]
    salida = os.path.join(destino, base + ".dxf")
    if os.path.exists(salida):
        return salida
    # algunos builds cambian el nombre: se toma el DXF mas reciente
    hits = sorted(glob.glob(os.path.join(destino, "*.dxf")),
                  key=os.path.getmtime, reverse=True)
    if hits:
        return hits[0]
    raise RuntimeError(
        "ODA File Converter no produjo un archivo DXF.\n"
        "Verifique que el DWG no este danado ni protegido.")


def preparar(rutas: list[str], aviso=None) -> list[str]:
    """Recibe rutas mezcladas de DWG y DXF y devuelve solo DXF.

    Los DXF pasan tal cual. Los DWG se convierten y se reutiliza la conversion
    si ya existe y es mas reciente que el original.
    """
    out = []
    for r in rutas:
        if r.lower().endswith(".dxf"):
            out.append(r); continue
        if not r.lower().endswith(".dwg"):
            continue
        destino = os.path.join(os.path.dirname(r), "_dxf")
        previo = os.path.join(destino, os.path.splitext(os.path.basename(r))[0] + ".dxf")
        if os.path.exists(previo) and os.path.getmtime(previo) >= os.path.getmtime(r):
            if aviso: aviso(f"    {os.path.basename(r)} — conversion existente")
            out.append(previo); continue
        if aviso: aviso(f"    {os.path.basename(r)} — convirtiendo a DXF…")
        out.append(convertir(r, destino))
    return out


if __name__ == "__main__":
    exe = buscar_oda()
    print("ODA File Converter:", exe or "NO ENCONTRADO")
    if not exe:
        print("Descarguelo en:", URL)
    for a in sys.argv[1:]:
        print(convertir(a))
