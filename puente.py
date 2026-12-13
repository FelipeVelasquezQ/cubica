"""
CUBICA — Puente entre la medicion del plano y el paquete del proyecto

Toma la salida del lector (medicion.json) y genera un paquete de proyecto listo
para cubica.py, dejando marcado el origen de cada dato.

Regla de oro: lo que sale del plano queda como 'medido_en_plano'. Lo que la
tipologia necesita y el plano no da queda como 'PENDIENTE' y hay que completarlo
a mano antes de correr las cantidades.

Uso:
    python puente.py <medicion.json> <enlace.json> [paquete.json]
"""
from __future__ import annotations
import json, sys
from biblioteca import cargar

BIBLIOTECA = cargar()

VERSION = "0.1"
APP = "CUBICA"


def construir(medicion: dict, enlace: dict) -> tuple[dict, list]:
    med = {m["marca"]: m for m in medicion.get("mediciones", [])
           if m.get("estado") == "MEDIDO"}
    vacias = [m["marca"] for m in medicion.get("mediciones", [])
              if m.get("estado") != "MEDIDO"]

    paquete = {
        "proyecto": enlace.get("proyecto", {}),
        "criterios_medida": enlace.get("criterios_medida", {}),
        "elementos": [],
    }
    avisos = []
    for m in vacias:
        avisos.append(f"CAPA VACIA: '{m}' no tiene geometria en el plano. "
                      f"Verifique el mapeo de capas antes de continuar.")

    for el in enlace.get("elementos", []):
        tid = el["tipologia"]
        t = BIBLIOTECA.get(tid)
        if t is None:
            avisos.append(f"TIPOLOGIA DESCONOCIDA: '{tid}'")
            continue

        params = dict(el.get("parametros_fijos", {}))
        pendientes = []

        # parametros que se toman de la medicion del plano
        for destino, origen in el.get("desde_medicion", {}).items():
            # se corta por el ULTIMO punto: la marca puede contener puntos
            # (por ejemplo "PHR C 203x67x2.5")
            if "." not in origen:
                pendientes.append(f"{destino} (referencia '{origen}' sin campo; "
                                  f"use 'Marca.campo')")
                continue
            marca, campo = origen.rsplit(".", 1)
            m = med.get(marca)
            if m is None:
                disp = ", ".join(sorted(med)) or "ninguna"
                pendientes.append(f"{destino} (no existe la medicion '{marca}'. "
                                  f"Disponibles: {disp})")
                continue
            valor = m.get(campo)
            if valor is None:
                pendientes.append(f"{destino} (la medicion '{marca}' no tiene '{campo}')")
                continue
            params[destino] = valor

        # verificacion contra la tipologia
        for p in t.parametros:
            if p.obligatorio and p.codigo not in params and p.defecto is None:
                pendientes.append(f"{p.codigo} — {p.nombre} ({p.unidad})")

        elemento = {
            "marca": el.get("marca", tid),
            "tipologia": tid,
            "origen": "medido_en_plano" if el.get("desde_medicion") else "ingresado_manual",
            "plano": medicion.get("plano") or enlace.get("plano", ""),
            "revision": medicion.get("revision") or enlace.get("revision", ""),
            "parametros": params,
        }
        if pendientes:
            elemento["PENDIENTE"] = pendientes
            avisos.append(f"'{elemento['marca']}' requiere {len(pendientes)} dato(s) "
                          f"que el plano no entrega")
        paquete["elementos"].append(elemento)

    return paquete, avisos


def main():
    print(f"{APP} — Puente medicion → paquete v{VERSION}")
    if len(sys.argv) < 3:
        print("Uso:  python puente.py <medicion.json> <enlace.json> [paquete.json]")
        sys.exit(1)
    medicion = json.load(open(sys.argv[1], encoding="utf-8"))
    enlace = json.load(open(sys.argv[2], encoding="utf-8"))
    out = sys.argv[3] if len(sys.argv) > 3 else "paquete.json"

    paquete, avisos = construir(medicion, enlace)
    json.dump(paquete, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    listos = [e for e in paquete["elementos"] if "PENDIENTE" not in e]
    print(f"\n  Elementos generados: {len(paquete['elementos'])}")
    print(f"  Completos:           {len(listos)}")
    print(f"  Con datos faltantes: {len(paquete['elementos']) - len(listos)}")

    for e in paquete["elementos"]:
        estado = "OK" if "PENDIENTE" not in e else "FALTA"
        print(f"    [{estado:5s}] {e['marca']}")
        for p in e.get("PENDIENTE", []):
            print(f"             → {p}")

    if avisos:
        print("\n  AVISOS:")
        for a in avisos:
            print(f"    - {a}")

    print(f"\n  Paquete guardado en: {out}")
    if len(listos) < len(paquete["elementos"]):
        print("  Complete los campos marcados como PENDIENTE antes de correr cubica.py")
    else:
        print(f"  Listo para:  python cubica.py {out} Cantidades.xlsx")


if __name__ == "__main__":
    main()
