"""Demonstration plans: a small single-storey warehouse, drawn the way real plans are.

The ground floor carries foundations, walls, a floor slab, doors, windows and electrical
devices, in metres, with labels in Spanish as found on real plans and one stray line left far
from the building (a drawing leftover the diagnosis asks about). The roof plan is drawn in
millimetres. Nothing here comes from a real project.
"""

from __future__ import annotations

import itertools
from pathlib import Path

import ezdxf
from ezdxf.layouts import Modelspace

GROUND_FLOOR = "Warehouse_ground_floor.dxf"
ROOF = "Warehouse_roof.dxf"

GRID_X = (0.0, 6.0, 12.0, 18.0, 24.0)
GRID_Y = (0.0, 5.0, 10.0, 15.0)
INSUNITS_METRES = 6
INSUNITS_MILLIMETRES = 4


def write_demo_plans(folder: str | Path) -> list[Path]:
    """Write the two demonstration plans into ``folder``; return their paths."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    return [_ground_floor(folder / GROUND_FLOOR), _roof(folder / ROOF)]


def _text(msp: Modelspace, text: str, x: float, y: float, height: float = 0.25) -> None:
    msp.add_text(text, dxfattribs={"layer": "TEXTOS", "insert": (x, y), "height": height})


def _square(half: float) -> list[tuple[float, float]]:
    return [(-half, -half), (half, -half), (half, half), (-half, half)]


def _ground_floor(path: Path) -> Path:
    doc = ezdxf.new("R2010", setup=False)
    doc.header["$INSUNITS"] = INSUNITS_METRES
    msp = doc.modelspace()

    # Grid axes and their bubbles
    for i, x in enumerate(GRID_X):
        msp.add_line((x, -2), (x, 17), dxfattribs={"layer": "EJES"})
        _text(msp, "ABCDE"[i], x - 0.1, 17.4, 0.5)
    for j, y in enumerate(GRID_Y):
        msp.add_line((-2, y), (26, y), dxfattribs={"layer": "EJES"})
        _text(msp, str(j + 1), -2.8, y - 0.2, 0.5)

    # Foundations: a footing, a pedestal and a column on every grid node
    doc.blocks.new("PED-40").add_lwpolyline(_square(0.2), close=True)
    doc.blocks.new("COL-30").add_lwpolyline(_square(0.15), close=True)
    for x in GRID_X:
        for y in GRID_Y:
            edge = x in (GRID_X[0], GRID_X[-1]) or y in (GRID_Y[0], GRID_Y[-1])
            half = 0.8 if edge else 1.0
            outline = [(x + dx, y + dy) for dx, dy in _square(half)]
            msp.add_lwpolyline(outline, close=True, dxfattribs={"layer": "E-ZAPATAS"})
            msp.add_blockref("PED-40", (x, y), dxfattribs={"layer": "E-PEDESTALES"})
            msp.add_blockref("COL-30", (x, y), dxfattribs={"layer": "E-COLUMNAS"})
    _text(msp, "ZAPATA Z-2 2.00x2.00", 6.3, 4.3)
    _text(msp, "PEDESTAL 0.40x0.40", 12.4, 10.4)

    # Grade beams between grid nodes, and one leftover line far from the building
    for y in GRID_Y:
        for a, b in itertools.pairwise(GRID_X):
            msp.add_line((a, y), (b, y), dxfattribs={"layer": "VIGAS DE CIMENTACION"})
    for x in GRID_X:
        for a, b in itertools.pairwise(GRID_Y):
            msp.add_line((x, a), (x, b), dxfattribs={"layer": "VIGAS DE CIMENTACION"})
    _text(msp, "VIGA DE CIMENTACION VC-1 0.30x0.40", 8.5, 5.2)
    msp.add_line((0, 30), (310, 30), dxfattribs={"layer": "VIGAS DE CIMENTACION"})

    # Floor slab and masonry walls
    slab = [(0, 0), (24, 0), (24, 15), (0, 15)]
    msp.add_lwpolyline(slab, close=True, dxfattribs={"layer": "LOSA DE PISO"})
    _text(msp, "LOSA DE PISO E=0.12 CONCRETO 3000 PSI", 9, 7.4)
    walls = [
        ((0, 0), (24, 0)),
        ((24, 0), (24, 15)),
        ((24, 15), (0, 15)),
        ((0, 15), (0, 0)),
        ((18, 0), (18, 15)),
        ((18, 7.5), (24, 7.5)),
        ((18, 10), (21, 10)),
        ((21, 10), (21, 15)),
    ]
    for start, end in walls:
        msp.add_line(start, end, dxfattribs={"layer": "MUROS EN MAMPOSTERIA"})
    _text(msp, "MURO EN MAMPOSTERIA H=4.50", 6, 15.3)

    # Doors and windows
    door = doc.blocks.new("P-1")
    door.add_line((0, 0), (1, 0))
    door.add_arc((0, 0), 1, 0, 90)
    for point in ((9, 0), (18, 4), (19.5, 7.5), (22, 10), (5, 15)):
        msp.add_blockref("P-1", point, dxfattribs={"layer": "PUERTAS"})
    window = [(0, 0), (1.5, 0), (1.5, 0.15), (0, 0.15)]
    doc.blocks.new("VENT-150").add_lwpolyline(window, close=True)
    for point in ((2, 0), (13, 0), (20.5, 0), (2, 14.85), (12, 14.85)):
        msp.add_blockref("VENT-150", point, dxfattribs={"layer": "VENTANAS"})

    # Electrical devices
    doc.blocks.new("LUM-LED-60").add_circle((0, 0), 0.3)
    lamps = [(3 + i * 6, 2.5 + j * 5) for i in range(3) for j in range(3)]
    lamps += [(21, 3.75), (21, 12.5), (19.5, 12.5), (22.5, 12.5)]
    for point in lamps:
        msp.add_blockref("LUM-LED-60", point, dxfattribs={"layer": "E-ILU LUMINARIAS LED"})
    doc.blocks.new("TC-DOBLE").add_circle((0, 0), 0.12)
    sockets = [(0.2, 3), (0.2, 9), (6, 0.2), (12, 0.2), (17.8, 6), (23.8, 2), (23.8, 12)]
    sockets += [(19, 14.8), (22, 14.8), (8, 14.8)]
    for point in sockets:
        msp.add_blockref("TC-DOBLE", point, dxfattribs={"layer": "TOMACORRIENTES"})
    doc.blocks.new("INT-S").add_circle((0, 0), 0.08)
    for point in ((9.6, 0.3), (17.7, 4.5), (20, 7.8), (22.6, 10.3)):
        msp.add_blockref("INT-S", point, dxfattribs={"layer": "INTERRUPTORES"})
    panel = [(0, 0), (0.6, 0), (0.6, 0.2), (0, 0.2)]
    doc.blocks.new("TD-1").add_lwpolyline(panel, close=True)
    msp.add_blockref("TD-1", (18.2, 1), dxfattribs={"layer": "TABLERO TD-1"})

    # Dimension lines and title
    for i in range(4):
        msp.add_line((0, -1 - i * 0.6), (24, -1 - i * 0.6), dxfattribs={"layer": "COTAS"})
    _text(msp, "PLANTA ARQUITECTONICA Y DE CIMENTACION - BODEGA ESC 1:100", 0, -4.5, 0.4)
    doc.saveas(path)
    return path


def _roof(path: Path) -> Path:
    doc = ezdxf.new("R2010", setup=False)
    doc.header["$INSUNITS"] = INSUNITS_MILLIMETRES
    msp = doc.modelspace()
    purlins = "CUBIERTA-CORREAS PHR C 160x60"
    for i in range(11):
        msp.add_line((0, i * 1500), (18000, i * 1500), dxfattribs={"layer": purlins})
    for x in (0, 6000, 12000, 18000):
        msp.add_line((x, 0), (x, 15000), dxfattribs={"layer": "CERCHAS"})
    attribs = {"layer": "TEXTOS", "height": 250}
    msp.add_text("CERCHA METALICA CM-1", dxfattribs={**attribs, "insert": (6300, 7000)})
    msp.add_text("CORREA PHR C 160x60x2.0", dxfattribs={**attribs, "insert": (500, 700)})
    doc.saveas(path)
    return path
