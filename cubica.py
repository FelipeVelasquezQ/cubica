"""
CUBICA — Generador de cantidades de obra

Uso:
    python cubica.py <paquete.json> [salida.xlsx]
"""

VERSION = "0.1"
APP = "CUBICA"
import json, sys, collections
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from biblioteca import cargar

BIBLIOTECA = cargar()

AR = "Arial"
HF = PatternFill("solid", fgColor="1F3864"); SF = PatternFill("solid", fgColor="D9E2F3")
YEL = PatternFill("solid", fgColor="FFFF00"); GRN = PatternFill("solid", fgColor="E2EFDA")
TH = Side(style="thin", color="808080"); BD = Border(left=TH, right=TH, top=TH, bottom=TH)
H = Font(name=AR, bold=True, color="FFFFFF", size=10)
B = Font(name=AR, bold=True, size=10); N = Font(name=AR, size=10)
IT = Font(name=AR, size=9, italic=True); RD = Font(name=AR, size=9, bold=True, color="C00000")


def head(ws, row, cols, widths):
    for i, (c, w) in enumerate(zip(cols, widths), 1):
        x = ws.cell(row=row, column=i, value=c)
        x.font = H; x.fill = HF; x.border = BD
        x.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.row_dimensions[row].height = 30


def generar(config_path, salida):
    cfg = json.load(open(config_path, encoding="utf-8"))
    crit = cfg["criterios_medida"]
    wb = openpyxl.Workbook()

    # ---- Proyecto -------------------------------------------------------
    ws = wb.active; ws.title = "Proyecto"
    ws["A1"] = f"{APP} — CANTIDADES DE OBRA"
    ws["A1"].font = Font(name=AR, bold=True, size=14, color="1F3864")
    head(ws, 3, ["CAMPO", "VALOR"], [26, 60])
    for i, (k, v) in enumerate(cfg["proyecto"].items(), 4):
        ws.cell(row=i, column=1, value=k.capitalize()).font = B
        ws.cell(row=i, column=2, value=v).font = N
        for j in (1, 2): ws.cell(row=i, column=j).border = BD

    # ---- Criterios de medida -------------------------------------------
    w2 = wb.create_sheet("Criterios de medida")
    w2["A1"] = "CRITERIOS DE MEDIDA Y PAGO"
    w2["A1"].font = Font(name=AR, bold=True, size=13, color="1F3864")
    w2["A2"] = ("Se configuran una sola vez por proyecto y se aplican en cascada. "
                "Provienen del pliego o del contrato, no de los planos.")
    w2["A2"].font = IT
    head(w2, 4, ["CÓDIGO", "DECISIÓN DEL CONTRATO", "VALOR APLICADO", "AFECTA A"], [26, 52, 20, 34])
    vistos = {}
    for t in BIBLIOTECA.values():
        for c in t.criterios: vistos[c.codigo] = c
    for i, (cod, c) in enumerate(sorted(vistos.items()), 5):
        w2.cell(row=i, column=1, value=cod).font = N
        w2.cell(row=i, column=2, value=c.pregunta).font = N
        v = w2.cell(row=i, column=3, value=crit.get(cod, c.defecto))
        v.font = Font(name=AR, size=10, color="0000FF"); v.fill = YEL
        w2.cell(row=i, column=4, value=", ".join(c.afecta)).font = IT
        for j in range(1, 5): w2.cell(row=i, column=j).border = BD

    # ---- Cálculo --------------------------------------------------------
    detalle, consolidado = [], collections.defaultdict(
        lambda: {"nombre": "", "unidad": "", "valor": 0.0})
    for el in cfg["elementos"]:
        t = BIBLIOTECA[el["tipologia"]]
        res = t.calcular(el["parametros"], crit)
        # Una misma tipologia puede alimentar capitulos distintos (por ejemplo la
        # porteria o la subestacion, que repiten la estructura del edificio con su
        # propia codificacion). El remapeo cambia el codigo de APU sin tocar la
        # tipologia.
        remapeo = el.get("remapeo_apu") or {}
        for cod, q in res.items():
            if cod in remapeo:
                q["item_apu"] = remapeo[cod]
        for cod, q in res.items():
            if not q["facturable"]: continue
            # un criterio de medida puede anular un item (formaleta dentro del APU,
            # caseton incluido). No se lleva al consolidado con cantidad cero.
            if not q["valor"]: continue
            detalle.append((el["marca"], t.id, el.get("plano", ""), el.get("revision", ""),
                            el.get("origen", ""), q["item_apu"], q["nombre"],
                            q["unidad"], q["valor"], q["formula"]))
            # La consolidacion es por codigo de APU: un mismo item puede recibir
            # aportes de tipologias distintas (el solado va bajo zapatas y bajo
            # vigas, el acero global viene de todos los elementos).
            k = q["item_apu"]
            if not consolidado[k]["nombre"]:
                consolidado[k]["nombre"] = q["nombre"]
                consolidado[k]["unidad"] = q["unidad"]
            consolidado[k]["valor"] += q["valor"]

    # ---- Detalle por elemento ------------------------------------------
    w3 = wb.create_sheet("Detalle por elemento")
    w3["A1"] = "DETALLE POR ELEMENTO — CON TRAZABILIDAD"
    w3["A1"].font = Font(name=AR, bold=True, size=13, color="1F3864")
    head(w3, 3, ["MARCA", "TIPOLOGÍA", "PLANO", "REV.", "ORIGEN", "ÍTEM APU",
                 "DESCRIPCIÓN", "UND", "CANTIDAD", "FÓRMULA APLICADA"],
         [24, 16, 9, 7, 18, 12, 40, 10, 14, 52])
    for i, r in enumerate(detalle, 4):
        for j, v in enumerate(r, 1):
            c = w3.cell(row=i, column=j, value=v); c.border = BD
            c.font = IT if j == 10 else N
            if j == 9: c.number_format = "#,##0.00"
        w3.cell(row=i, column=5).fill = GRN if r[4] == "medido_en_plano" else YEL

    # ---- Cantidades consolidadas ---------------------------------------
    w4 = wb.create_sheet("Cantidades", 1)
    w4["A1"] = "CANTIDADES DE OBRA CONSOLIDADAS"
    w4["A1"].font = Font(name=AR, bold=True, size=13, color="1F3864")
    head(w4, 3, ["ÍTEM APU", "DESCRIPCIÓN", "UND", "CANTIDAD", "VR. UNITARIO", "VR. TOTAL"],
         [14, 46, 10, 16, 18, 20])
    fila = 4
    for apu, d in sorted(consolidado.items(), key=lambda x: str(x[0])):
        w4.cell(row=fila, column=1, value=apu).font = N
        w4.cell(row=fila, column=2, value=d["nombre"]).font = N
        w4.cell(row=fila, column=3, value=d["unidad"]).font = N
        c = w4.cell(row=fila, column=4, value=round(d["valor"], 2))
        c.number_format = "#,##0.00"; c.font = N
        p = w4.cell(row=fila, column=5, value=0); p.number_format = "$#,##0"
        p.fill = YEL; p.font = Font(name=AR, size=10, color="0000FF")
        w4.cell(row=fila, column=6, value=f"=D{fila}*E{fila}").number_format = "$#,##0"
        for j in range(1, 7): w4.cell(row=fila, column=j).border = BD
        fila += 1
    w4.cell(row=fila, column=2, value="COSTO DIRECTO").font = B
    w4.cell(row=fila, column=6, value=f"=SUM(F4:F{fila-1})").number_format = "$#,##0"
    for j in range(1, 7):
        w4.cell(row=fila, column=j).fill = SF; w4.cell(row=fila, column=j).border = BD
        w4.cell(row=fila, column=j).font = B
    w4.cell(row=fila + 2, column=2,
            value="Los valores unitarios se cargan desde la biblioteca de APU. "
                  "Cada APU debe registrar fecha de vigencia y fuente.").font = RD

    wb.save(salida)
    return len(detalle), len(consolidado)


def main():
    print(f"{APP} v{VERSION} — generador de cantidades de obra")
    cfg = sys.argv[1] if len(sys.argv) > 1 else "proyecto_ejemplo.json"
    out = sys.argv[2] if len(sys.argv) > 2 else "Cantidades.xlsx"
    try:
        n, m = generar(cfg, out)
    except FileNotFoundError:
        print(f"  ERROR: no se encontro el archivo '{cfg}'")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"  ERROR de sintaxis en el JSON, linea {e.lineno}: {e.msg}")
        print("  Revise comas y comillas.")
        sys.exit(1)
    except (ValueError, KeyError) as e:
        print(f"  ERROR: {e}")
        sys.exit(1)
    print(f"  OK — {n} lineas de detalle, {m} items consolidados")
    print(f"  Archivo generado: {out}")


if __name__ == "__main__":
    main()
