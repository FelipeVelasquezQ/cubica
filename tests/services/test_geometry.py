"""Plan geometry measured on small drawings: outlines, arcs, drawing units and blocks."""

from __future__ import annotations

import math

import pytest

from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.services.classification import classify


def _square(msp, x, y, side, layer):
    msp.add_lwpolyline(
        [(x, y), (x + side, y), (x + side, y + side), (x, y + side)],
        close=True,
        dxfattribs={"layer": layer},
    )


def _footing_layer(path):
    layers = classify(read_drawing(path), {"ZAPATAS": "footing"})
    return next(layer for layer in layers if layer.layer == "ZAPATAS")


def test_polyline_arcs_are_measured_as_arcs(make_plan):
    def draw(doc, msp):
        # a semicircular wall of 10 m diameter: one segment with bulge 1 (half a circle)
        msp.add_lwpolyline([(0, 0, 0, 0, 1), (10, 0)], format="xyseb", dxfattribs={"layer": "M"})
        # a closed disc made of two half circles
        msp.add_lwpolyline(
            [(20, 0, 0, 0, 1), (30, 0, 0, 0, 1)],
            format="xyseb",
            close=True,
            dxfattribs={"layer": "D"},
        )
        msp.add_line((0, 0), (40, 0), dxfattribs={"layer": "EJES"})

    shapes = {s.layer: s for s in read_drawing(make_plan(draw)).entities}
    assert shapes["M"].length == pytest.approx(
        math.pi * 5
    )  # 15.71 m along the arc, not the 10 m chord
    assert shapes["D"].length == pytest.approx(math.pi * 10)  # circumference 31.42 m
    assert shapes["D"].area == pytest.approx(math.pi * 25)  # 78.54 m2


def test_bulge_inward_reduces_the_area(make_plan):
    def draw(doc, msp):  # 10 x 10 square whose top edge curves inwards by a half circle
        pts = [(0, 0, 0, 0, 0), (10, 0, 0, 0, 0), (10, 10, 0, 0, -1), (0, 10, 0, 0, 0)]
        msp.add_lwpolyline(pts, format="xyseb", close=True, dxfattribs={"layer": "S"})
        msp.add_line((0, 0), (40, 0), dxfattribs={"layer": "EJES"})

    (square,) = [s for s in read_drawing(make_plan(draw)).entities if s.layer == "S"]
    # counter-clockwise ring; the top edge runs right to left and bulges down, into the square
    assert square.area == pytest.approx(100 - math.pi * 25 / 2)  # 60.73 m2


def test_plan_pasted_as_a_block_is_measured(make_plan):
    from cubica.domain.models import BlockInsert

    def draw(doc, msp):
        door = doc.blocks.new("DOOR-90")  # a symbol: stays a countable insert
        door.add_lwpolyline([(0, 0), (0.9, 0), (0.9, 0.1), (0, 0.1)], close=True)
        plan = doc.blocks.new("FLOOR-PLAN")  # a whole floor plan pasted as one 20 x 16 m block
        for i in range(5):
            plan.add_line((0, i * 4), (20, i * 4), dxfattribs={"layer": "MURO"})
        plan.add_line((0, 0), (0, 16))  # layer 0 inside a block takes the insert's layer
        plan.add_blockref("DOOR-90", (2, 0), dxfattribs={"layer": "PUERTAS"})
        msp.add_blockref("FLOOR-PLAN", (100, 0), dxfattribs={"layer": "PLANO"})

    drawing = read_drawing(make_plan(draw))
    walls = [e for e in drawing.entities if getattr(e, "layer", "") == "MURO"]
    assert sum(w.length for w in walls) == pytest.approx(100.0)  # the lines inside the block
    assert sum(e.length for e in drawing.entities if e.layer == "PLANO") == pytest.approx(16.0)
    (door,) = [e for e in drawing.entities if isinstance(e, BlockInsert)]
    assert (door.layer, door.block, door.position) == ("PUERTAS", "DOOR-90", (102.0, 0.0))
    assert any("FLOOR-PLAN" in w and "measured by their contents" in w for w in drawing.warnings)


def test_small_blocks_stay_countable(make_plan):
    from cubica.domain.models import BlockInsert

    def draw(doc, msp):
        footing = doc.blocks.new("Z-1")
        footing.add_lwpolyline([(0, 0), (1.5, 0), (1.5, 1.5), (0, 1.5)], close=True)
        for i in range(3):
            msp.add_blockref("Z-1", (i * 5, 0), dxfattribs={"layer": "ZAPATAS"})
        msp.add_line((0, 0), (30, 0), dxfattribs={"layer": "EJES"})

    drawing = read_drawing(make_plan(draw))
    assert sum(isinstance(e, BlockInsert) for e in drawing.entities) == 3
    assert not any("contents" in w for w in drawing.warnings)


def test_pasted_plan_with_a_wrong_header_is_measured(make_plan):
    def draw(doc, msp):  # drawn in metres, saved with the millimetre template
        plan = doc.blocks.new("FLOOR-PLAN")
        for i in range(5):
            plan.add_line((0, i * 4), (20, i * 4), dxfattribs={"layer": "MURO"})
        msp.add_blockref("FLOOR-PLAN", (0, 0), dxfattribs={"layer": "PLANO"})

    drawing = read_drawing(make_plan(draw, insunits=4))
    assert drawing.units.name == "metres" and drawing.units.inferred  # the block sets the extent
    walls = [e for e in drawing.entities if getattr(e, "layer", "") == "MURO"]
    assert sum(w.length for w in walls) == pytest.approx(
        100.0
    )  # the lines inside the nested blocks


def test_plan_pasted_as_a_block_of_blocks_is_measured(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing

    def draw(doc, msp):  # the 20 x 16 m plan is itself wrapped in a block, as XREF binds do
        plan = doc.blocks.new("FLOOR-PLAN")
        for i in range(5):
            plan.add_line((0, i * 4), (20, i * 4), dxfattribs={"layer": "MURO"})
        wrapper = doc.blocks.new("SHEET")
        wrapper.add_blockref("FLOOR-PLAN", (0, 0))
        msp.add_blockref("SHEET", (0, 0), dxfattribs={"layer": "PLANO"})

    drawing = read_drawing(make_plan(draw))
    walls = [e for e in drawing.entities if getattr(e, "layer", "") == "MURO"]
    assert sum(w.length for w in walls) == pytest.approx(100.0)  # the lines inside the block
    assert any("SHEET" in w and "measured by their contents" in w for w in drawing.warnings)


def test_layer_length_keeps_millimetres(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # half circle of radius 5 m: 15.708 m
        msp.add_lwpolyline([(0, 0, 0, 0, 1), (10, 0)], format="xyseb", dxfattribs={"layer": "M"})

    (layer,) = classify(read_drawing(make_plan(draw)), {"M": "wall"})
    assert layer.length == pytest.approx(5 * math.pi, abs=0.001)  # not rounded


def test_unmeasured_geometry_is_reported_not_dropped(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing

    def draw(doc, msp):  # walls drawn as splines and a slab drawn only as a hatch
        msp.add_line((0, 0), (30, 0), dxfattribs={"layer": "EJES"})
        for i in range(4):
            fit = [(0, i * 3), (5, i * 3 + 1), (10, i * 3)]
            msp.add_spline(fit, dxfattribs={"layer": "MUROS"})
        hatch = msp.add_hatch(dxfattribs={"layer": "LOSA"})
        hatch.paths.add_polyline_path([(0, 20), (10, 20), (10, 30), (0, 30)], is_closed=True)

    warnings = read_drawing(make_plan(draw)).warnings
    (warning,) = [w for w in warnings if "not measured" in w]  # one warning names both
    assert "MUROS: 4 SPLINE" in warning and "LOSA: 1 HATCH" in warning


def test_area_of_closed_outlines_is_the_polygon_area(make_plan):
    def draw(doc, msp):
        for i in range(4):
            _square(msp, i * 5, 0, 1.5, "ZAPATAS")

    layer = _footing_layer(make_plan(draw))
    assert layer.area == pytest.approx(
        4 * 1.5**2
    )  # closed outlines give an area, not an 18 m perimeter
    assert layer.length == pytest.approx(4 * 4 * 1.5)  # closing segment included
    assert layer.pieces == 4


def test_millimetre_drawings_are_converted_to_metres(make_plan):
    def draw(doc, msp):
        for i in range(10):
            msp.add_line((0, i * 1000), (6000, i * 1000), dxfattribs={"layer": "VIGAS"})
        msp.add_line((0, 0), (40_000, 0), dxfattribs={"layer": "EJES"})

    drawing = read_drawing(make_plan(draw, insunits=4))
    assert drawing.units.name == "millimetres" and not drawing.units.inferred
    beams = next(layer for layer in classify(drawing, {}) if layer.layer == "VIGAS")
    assert beams.length == pytest.approx(60.0)  # 60 000 mm drawn


def test_wrong_header_is_detected_and_reported(make_plan):
    def draw(doc, msp):  # drawn in metres with a millimetre template
        for i in range(10):
            msp.add_line((0, i), (30, i), dxfattribs={"layer": "VIGAS"})

    drawing = read_drawing(make_plan(draw, insunits=4))
    assert drawing.units.name == "metres" and drawing.units.inferred
    assert any("declares millimetres" in w for w in drawing.warnings)


def test_arc_crossing_zero_degrees(make_plan):
    def draw(doc, msp):
        msp.add_arc((0, 0), 1.0, 350, 10, dxfattribs={"layer": "A"})

    (arc,) = read_drawing(make_plan(draw)).entities
    assert arc.length == pytest.approx(math.radians(20))  # 20 degrees across 0, not 340


def test_outline_drawn_twice_counts_once(make_plan):
    def draw(doc, msp):
        for i in range(3):
            _square(msp, i * 5, 0, 1.5, "ZAPATAS")
        _square(msp, 0, 0, 1.5, "ZAPATAS")  # duplicate of the first footing

    layer = _footing_layer(make_plan(draw))
    assert (layer.pieces, layer.nested) == (3, 1)
    assert layer.area == pytest.approx(3 * 1.5**2)
