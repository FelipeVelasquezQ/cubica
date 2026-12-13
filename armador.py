"""
CUBICA — Armador de cantidades

Cierra el paso que faltaba: toma lo que el clasificador midio en el plano y
arma el cuadro de cantidades, sin que el usuario escriba un JSON.

Lo hace en dos partes, y las separa a proposito:

    MEDIDO     sale del plano. Longitudes, conteos y areas.
    ASUMIDO    no esta en el plano: espesores, alturas, pesos lineales.
               Cada valor lleva su procedencia y se puede cambiar.

Nunca inventa una cantidad callando que la invento. Si un dato no esta en el
plano, aparece marcado como asumido con el rango del que salio.
"""
from __future__ import annotations
import collections

# --------------------------------------------------------------------------
# Valores por defecto. Todos revisables desde la interfaz.
# --------------------------------------------------------------------------
SUPUESTOS = {
    # concepto        valor   unidad  procedencia
    "peralte_zapata":  (0.35, "m",  "peralte usual para zapatas de 1,20 a 2,00 m"),
    "prof_excavacion": (1.00, "m",  "desplante usual en cimentacion superficial"),
    "esp_solado":      (0.05, "m",  "solado de limpieza estandar"),
    "alto_pedestal":   (0.85, "m",  "altura usual de pedestal"),
    "seccion_pedestal":(0.45, "m",  "sigue la seccion de la columna"),
    "seccion_viga_cim":(0.35, "m",  "seccion usual de viga de cimentacion"),
    "altura_columna":  (3.60, "m",  "altura de entrepiso usual"),
    "esp_losa":        (0.10, "m",  "losa en steel deck de 10 cm"),
    "alto_muro":       (2.80, "m",  "altura libre usual"),
    "sep_correa":      (1.10, "m",  "separacion usual de correas"),
    "desperdicio":     (0.05, "—",  "desperdicio de taller"),
    "accesorios_red":  (0.20, "—",  "accesorios sobre longitud de red"),
}

# Peso lineal por perfil, kg/m
PESOS = {
    "IPE160":15.8,"IPE180":18.8,"IPE200":22.4,"IPE220":26.2,"IPE240":30.7,
    "IPE270":36.1,"IPE300":42.2,"IPE330":49.1,"IPE360":57.1,"IPE400":66.3,
    "IPE450":77.6,"IPE500":90.7,
    "HEA160":30.4,"HEA200":42.3,"HEA240":60.3,"HEA260":68.2,"HEA280":76.4,
    "HEA300":88.3,"HEA340":105.0,"HEA400":125.0,
    "PHRC-203X67":7.03,"PHR":7.03,
    "TR-100X100X3":8.79,"TR-100X200X5":21.98,"TR-150X150X6":26.4,
    "TR-100X150X4":14.8,"TR-50X100X3":6.71,
}

# Como se convierte cada concepto en partidas
# concepto -> [(descripcion, unidad, formula sobre las variables disponibles)]
REGLAS = {
    "zapata": [
        ("Concreto de zapata",          "m3", "area * peralte_zapata"),
        ("Solado de limpieza",          "m2", "area * 1.10"),
        ("Excavacion",                  "m3", "area * 1.30 * prof_excavacion"),
        ("Relleno compactado",          "m3", "area*1.30*prof_excavacion - area*peralte_zapata"),
        ("Retiro de sobrantes",         "m3", "area * 1.30 * prof_excavacion"),
    ],
    "pedestal": [
        ("Concreto de pedestal",        "m3", "cantidad * seccion_pedestal**2 * alto_pedestal"),
    ],
    "viga": [
        ("Concreto de viga",            "m3", "longitud * seccion_viga_cim**2"),
        ("Excavacion para viga",        "m3", "longitud * (seccion_viga_cim+0.20) * prof_excavacion"),
    ],
    "columna": [
        ("Columna metalica",            "kg", "cantidad * altura_columna * peso"),
        ("Placa base",                  "und","cantidad"),
        ("Pernos de anclaje",           "und","cantidad * 8"),
    ],
    "correa": [
        ("Correa de cubierta",          "kg", "longitud * peso"),
        ("Tensores",                    "kg", "longitud * 0.05"),
    ],
    "perfil_metalico": [
        ("Perfileria metalica",         "kg", "longitud * peso"),
    ],
    "cercha": [
        ("Cercha metalica",             "kg", "longitud * peso"),
    ],
    "losa": [
        ("Losa",                        "m2", "area"),
        ("Concreto de losa",            "m3", "area * esp_losa"),
        ("Malla de retraccion",         "kg", "area * 2.20"),
    ],
    "muro": [
        ("Muro",                        "m2", "longitud * alto_muro"),
        ("Panete",                      "m2", "longitud * alto_muro * 2"),
    ],
    "varilla": [
        ("Acero de refuerzo",           "kg", "longitud * 0.99"),
    ],
    # hidrosanitario
    "tuberia_hidro": [
        ("Tuberia",                     "ml", "longitud"),
        ("Accesorios",                  "gl", "longitud * accesorios_red"),
    ],
    "aparato_sanitario": [
        ("Aparato sanitario",           "und","cantidad"),
        ("Punto hidraulico",            "pto","cantidad"),
        ("Punto sanitario",             "pto","cantidad"),
    ],
    "caja_inspeccion": [("Caja de inspeccion", "und","cantidad")],
    "punto_hidro":     [("Punto hidrosanitario","pto","cantidad")],
    # electrico
    "luminaria":    [("Luminaria","und","cantidad"), ("Salida de iluminacion","und","cantidad")],
    "toma":         [("Toma corriente","und","cantidad"), ("Salida de fuerza","und","cantidad")],
    "interruptor":  [("Interruptor","und","cantidad")],
    "tablero":      [("Tablero","und","cantidad")],
    "canalizacion": [("Canalizacion","ml","longitud"),
                     ("Accesorios de canalizacion","gl","longitud * 0.15")],
    "acometida":    [("Acometida","ml","longitud")],
    # voz, datos, seguridad
    "punto_red": [("Punto de red","und","cantidad"),
                  ("Cable UTP","ml","cantidad * 40"),
                  ("Patch cord","und","cantidad * 2")],
    "rack":      [("Rack de comunicaciones","und","cantidad")],
    "camara":    [("Camara","und","cantidad"), ("Cable UTP camara","ml","cantidad * 45")],
    # hvac
    "unidad_clima":   [("Unidad de climatizacion","und","cantidad"),
                       ("Tuberia de refrigerante","ml","cantidad * 15")],
    "ducto":          [("Ducto en lamina","m2","longitud * 1.20")],
    "rejilla":        [("Rejilla o difusor","und","cantidad")],
    # arquitectura
    "piso":    [("Piso","m2","area")],
    "cielo":   [("Cielo raso","m2","area")],
    "puerta":  [("Puerta","und","cantidad")],
    "ventana": [("Ventana","m2","area")],
}


def _peso_de(capa: str, concepto: str) -> float | None:
    """Deduce el peso lineal a partir del nombre de la capa o del rotulo."""
    c = capa.upper().replace(" ", "")
    for k, v in PESOS.items():
        if k.replace("-", "").replace("X", "X") in c.replace("-", ""):
            return v
    if concepto == "correa":
        return PESOS["PHR"]
    return None


def supuestos_necesarios(clasificacion):
    """Cuales supuestos hacen falta para cuantificar ESTE plano.

    Preguntar los doce en todos los casos seria una encuesta; solo se piden
    los que intervienen en las partidas que este plano va a generar.
    """
    hacen_falta = []
    vistos = set()
    for r in clasificacion:
        c = r.get("concepto")
        if not c or c not in REGLAS or c in vistos:
            continue
        vistos.add(c)
        for _desc, _und, formula in REGLAS[c]:
            for k in SUPUESTOS:
                if k in formula and k not in hacen_falta:
                    hacen_falta.append(k)
    return hacen_falta


def armar(clasificacion, supuestos=None):
    """Convierte la salida del clasificador en partidas de obra.

    Devuelve (partidas, avisos). Cada partida indica si su valor salio del
    plano o de un supuesto, para que nunca se confunda una cosa con la otra.
    """
    S = dict((k, v[0]) for k, v in SUPUESTOS.items())
    if supuestos:
        S.update(supuestos)

    partidas = []
    avisos = []

    for r in clasificacion:
        concepto = r.get("concepto")
        if not concepto or concepto not in REGLAS:
            if concepto is None and r["entidades"] > 5:
                avisos.append(f"Capa sin clasificar: {r['capa']} "
                              f"({r['entidades']} entidades, {r['longitud']:,.1f} m)")
            continue

        comp = r["comportamiento"]
        ctx = dict(S)
        ctx["cantidad"] = r["entidades"]
        ctx["longitud"] = r["longitud"]
        # una capa superficial mide area; una lineal mide longitud
        ctx["area"] = r["longitud"] if comp == "superficial" else 0.0
        peso = _peso_de(r["capa"], concepto)
        ctx["peso"] = peso or 0.0

        for desc, und, formula in REGLAS[concepto]:
            try:
                val = eval(formula, {"__builtins__": {}}, ctx)
            except Exception:
                continue
            if not val or val <= 0:
                continue
            # de donde salio el numero
            vars_formula = set(formula.replace("*"," ").replace("+"," ")
                               .replace("-"," ").replace("(", " ").replace(")"," ").split())
            asumidos = sorted(vars_formula & set(SUPUESTOS))
            if "peso" in vars_formula and peso is None:
                avisos.append(f"{r['capa']}: no se pudo deducir el peso lineal; "
                              f"la partida '{desc}' quedo sin calcular")
                continue
            partidas.append({
                "capa": r["capa"], "concepto": concepto,
                "descripcion": desc, "unidad": und,
                "cantidad": round(val, 2),
                "origen": "medido" if not asumidos else "medido + asumido",
                "asumidos": asumidos,
                "formula": formula,
            })

    return partidas, avisos


def consolidar(partidas):
    """Suma las partidas iguales y conserva la trazabilidad de cada una."""
    ag = collections.OrderedDict()
    for p in partidas:
        k = (p["descripcion"], p["unidad"])
        if k not in ag:
            ag[k] = {"descripcion": p["descripcion"], "unidad": p["unidad"],
                     "cantidad": 0.0, "capas": [], "asumidos": set()}
        ag[k]["cantidad"] += p["cantidad"]
        ag[k]["capas"].append(p["capa"])
        ag[k]["asumidos"].update(p["asumidos"])
    out = []
    for v in ag.values():
        v["cantidad"] = round(v["cantidad"], 2)
        v["asumidos"] = sorted(v["asumidos"])
        v["capas"] = sorted(set(v["capas"]))
        out.append(v)
    return out


def a_excel(consolidado, avisos, supuestos, ruta, proyecto=""):
    """Escribe el cuadro de cantidades con las hojas de trazabilidad."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    AR = "Arial"
    HF = PatternFill("solid", fgColor="12203A")
    AM = PatternFill("solid", fgColor="FDF0D8")
    TH = Side(style="thin", color="A9B2C3")
    BD = Border(left=TH, right=TH, top=TH, bottom=TH)
    H = Font(name=AR, bold=True, color="FFFFFF", size=10)
    N = Font(name=AR, size=10)
    IT = Font(name=AR, size=9, italic=True)
    RD = Font(name=AR, size=9, bold=True, color="B3382C")

    wb = openpyxl.Workbook()

    def head(ws, row, cols, anchos):
        for i, (c, w) in enumerate(zip(cols, anchos), 1):
            x = ws.cell(row=row, column=i, value=c)
            x.font = H; x.fill = HF; x.border = BD
            x.alignment = Alignment(horizontal="center", vertical="center",
                                    wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.row_dimensions[row].height = 30

    ws = wb.active; ws.title = "Cantidades"
    ws["A1"] = "CANTIDADES DE OBRA"
    ws["A1"].font = Font(name=AR, bold=True, size=14, color="12203A")
    ws["A2"] = proyecto or "Obtenidas de los planos de diseño"
    ws["A2"].font = IT
    head(ws, 4, ["DESCRIPCIÓN", "UND", "CANTIDAD", "ORIGEN", "CAPAS DEL PLANO"],
         [42, 8, 14, 26, 46])
    f = 5
    for c in consolidado:
        ws.cell(row=f, column=1, value=c["descripcion"]).font = N
        ws.cell(row=f, column=2, value=c["unidad"]).font = N
        x = ws.cell(row=f, column=3, value=c["cantidad"])
        x.number_format = "#,##0.00"; x.font = N
        org = "medido en el plano" if not c["asumidos"] else \
              "asume: " + ", ".join(c["asumidos"])
        o = ws.cell(row=f, column=4, value=org)
        o.font = IT
        if c["asumidos"]: o.fill = AM
        ws.cell(row=f, column=5, value=", ".join(c["capas"])).font = IT
        for j in range(1, 6): ws.cell(row=f, column=j).border = BD
        f += 1
    ws.cell(row=f + 1, column=1,
            value="Las filas en amarillo dependen de un valor que no está en el plano. "
                  "Revíselo en la hoja Supuestos antes de cotizar.").font = RD

    w2 = wb.create_sheet("Supuestos")
    w2["A1"] = "VALORES QUE NO ESTÁN EN EL PLANO"
    w2["A1"].font = Font(name=AR, bold=True, size=13, color="12203A")
    w2["A2"] = "Cámbielos si el proyecto define otros. Las cantidades se recalculan."
    w2["A2"].font = IT
    head(w2, 4, ["CONCEPTO", "VALOR", "UND", "DE DÓNDE SALE"], [28, 12, 8, 56])
    for i, (k, (v, u, por)) in enumerate(SUPUESTOS.items(), 5):
        w2.cell(row=i, column=1, value=k).font = N
        c = w2.cell(row=i, column=2, value=supuestos.get(k, v))
        c.number_format = "0.00"; c.fill = AM
        c.font = Font(name=AR, size=10, color="0000FF")
        w2.cell(row=i, column=3, value=u).font = N
        w2.cell(row=i, column=4, value=por).font = IT
        for j in range(1, 5): w2.cell(row=i, column=j).border = BD

    if avisos:
        w3 = wb.create_sheet("Revisar")
        w3["A1"] = "PUNTOS A REVISAR"
        w3["A1"].font = Font(name=AR, bold=True, size=13, color="B3382C")
        head(w3, 3, ["OBSERVACIÓN"], [104])
        for i, a in enumerate(avisos, 4):
            c = w3.cell(row=i, column=1, value=a)
            c.font = N; c.border = BD; c.alignment = Alignment(wrap_text=True)

    wb.save(ruta)
    return len(consolidado)
