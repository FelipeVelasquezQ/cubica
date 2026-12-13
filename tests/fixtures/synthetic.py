"""Deterministic synthetic DXF plan used by the test-suite (drawing units: metres)."""

from __future__ import annotations

from pathlib import Path

import ezdxf


def build_synthetic_plan(path: Path) -> Path:
    """Write a small structural plan that exercises every pipeline.

    Contents: footings as closed polylines, pedestals as blocks, purlins, beams with one outlier,
    light fixtures as blocks, walls, an empty profile layer and annotation layers that must be
    ignored.
    """
    doc = ezdxf.new("R2010", setup=False)
    doc.header["$INSUNITS"] = 6  # metres
    msp = doc.modelspace()
    for name in (
        "ZAPATAS",
        "PEDESTALES",
        "PHRC-203X67",
        "VIGAS",
        "LUMINARIAS",
        "MUROS",
        "COTAS",
        "IPE300",
        "TEXTOS",
    ):
        doc.layers.add(name)

    # footings: 4 closed squares 1.5 x 1.5 with a label next to each
    for i in range(4):
        x = i * 6.0
        msp.add_lwpolyline(
            [(x, 0), (x + 1.5, 0), (x + 1.5, 1.5), (x, 1.5)],
            close=True,
            dxfattribs={"layer": "ZAPATAS"},
        )
        msp.add_text("ZAPATA Z-1", dxfattribs={"layer": "TEXTOS", "insert": (x + 0.2, 0.4)})

    # pedestal block 0.45 x 0.45 inserted 6 times
    pedestal = doc.blocks.new("PED45")
    pedestal.add_lwpolyline([(0, 0), (0.45, 0), (0.45, 0.45), (0, 0.45)], close=True)
    for i in range(6):
        msp.add_blockref("PED45", (i * 4.0, 10.0), dxfattribs={"layer": "PEDESTALES"})

    # purlins: 10 lines of 6 m
    for i in range(10):
        msp.add_line((0, 20 + i * 1.1), (6, 20 + i * 1.1), dxfattribs={"layer": "PHRC-203X67"})
    msp.add_text("CORREA PHR C 203x67x2.5", dxfattribs={"layer": "TEXTOS", "insert": (1, 20.3)})

    # beams: 8 lines of 4..5.4 m and one 400 m outlier
    for i in range(8):
        msp.add_line((30, i * 2.0), (34 + i * 0.2, i * 2.0), dxfattribs={"layer": "VIGAS"})
    msp.add_line((30, 40), (430, 40), dxfattribs={"layer": "VIGAS"})

    # light fixtures: 12 block inserts
    lamp = doc.blocks.new("LAMPARA_LED")
    lamp.add_circle((0, 0), 0.15)
    for i in range(12):
        msp.add_blockref(
            "LAMPARA_LED", (50 + (i % 4) * 3.0, (i // 4) * 3.0), dxfattribs={"layer": "LUMINARIAS"}
        )

    # walls: rectangle 8 x 5 as four lines
    for a, b in (((60, 0), (68, 0)), ((68, 0), (68, 5)), ((68, 5), (60, 5)), ((60, 5), (60, 0))):
        msp.add_line(a, b, dxfattribs={"layer": "MUROS"})
    msp.add_text("MURO EN MAMPOSTERIA", dxfattribs={"layer": "TEXTOS", "insert": (61, 1)})

    # annotation that must be ignored
    for i in range(3):
        msp.add_line((0, -5 - i), (20, -5 - i), dxfattribs={"layer": "COTAS"})
    msp.add_text(
        "PLANTA DE CIMENTACION ESC 1:75", dxfattribs={"layer": "TEXTOS", "insert": (0, -10)}
    )
    msp.add_arc((80, 0), 2.0, 0, 90, dxfattribs={"layer": "VIGAS"})

    doc.saveas(path)
    return path
