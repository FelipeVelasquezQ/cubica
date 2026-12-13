"""Quantities that used to be wrong or silently lost, and must now be right or warned about."""

from __future__ import annotations

import math

import pytest

from cubica.domain.takeoff import build_line_items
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


def _item(items, description):
    return next(i for i in items if i.description == description)


def test_area_of_closed_outlines_is_the_polygon_area(make_plan):
    def draw(doc, msp):
        for i in range(4):
            _square(msp, i * 5, 0, 1.5, "ZAPATAS")

    layer = _footing_layer(make_plan(draw))
    assert layer.area == pytest.approx(4 * 1.5**2)  # was the perimeter (18 m, open polylines)
    assert layer.length == pytest.approx(4 * 4 * 1.5)  # closing segment included
    assert layer.pieces == 4


def test_footing_concrete_uses_the_real_area(make_plan, library):
    def draw(doc, msp):
        for i in range(4):
            _square(msp, i * 5, 0, 1.5, "ZAPATAS")

    items, _ = build_line_items([_footing_layer(make_plan(draw))], library)
    concrete = _item(items, "Footing concrete")
    assert concrete.quantity == pytest.approx(4 * 1.5 * 1.5 * 0.35)
    assert concrete.assembly == "STR-FTG-ISO" and concrete.cost_code
    assert "footing_depth" in concrete.assumptions


def test_footings_drawn_as_blocks_are_quantified(make_plan, library):
    def draw(doc, msp):
        block = doc.blocks.new("ZAP-1")
        block.add_lwpolyline([(0, 0), (1, 0), (1, 1), (0, 1)], close=True)
        for i in range(3):  # inserted at scale 1.2: a 1.2 x 1.2 m footing
            msp.add_blockref(
                "ZAP-1", (i * 4, 0), dxfattribs={"layer": "ZAPATAS", "xscale": 1.2, "yscale": 1.2}
            )

    layer = _footing_layer(make_plan(draw))
    assert layer.behaviour == "point"
    assert layer.area == pytest.approx(3 * 1.44)  # was 0: the footings disappeared
    items, warnings = build_line_items([layer], library)
    assert _item(items, "Footing concrete").quantity == pytest.approx(3 * 1.44 * 0.35, abs=0.01)
    assert not any("nothing was computed" in w for w in warnings)


def test_millimetre_drawings_are_converted_to_metres(make_plan):
    def draw(doc, msp):
        for i in range(10):
            msp.add_line((0, i * 1000), (6000, i * 1000), dxfattribs={"layer": "VIGAS"})
        msp.add_line((0, 0), (40_000, 0), dxfattribs={"layer": "EJES"})

    drawing = read_drawing(make_plan(draw, insunits=4))
    assert drawing.units.name == "millimetres" and not drawing.units.inferred
    beams = next(layer for layer in classify(drawing, {}) if layer.layer == "VIGAS")
    assert beams.length == pytest.approx(60.0)  # was 60 000 "metres"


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
    assert arc.length == pytest.approx(math.radians(20))  # was 340 degrees


def test_area_concept_without_outlines_warns(make_plan, library):
    def draw(doc, msp):
        for i in range(4):
            msp.add_line((0, i), (8, i), dxfattribs={"layer": "LOSA"})

    layers = classify(read_drawing(make_plan(draw)), {"LOSA": "slab"})
    items, warnings = build_line_items(layers, library)
    assert items == []
    assert any("LOSA" in w and "nothing was computed" in w for w in warnings)


def test_counts_need_blocks_not_loose_lines(make_plan, library):
    def draw(doc, msp):
        for i in range(12):
            msp.add_line((0, i), (1.5, i), dxfattribs={"layer": "VENTANAS"})

    layers = classify(read_drawing(make_plan(draw)), {"VENTANAS": "window"})
    items, warnings = build_line_items(layers, library)
    assert items == []
    assert any("loose lines" in w for w in warnings)


def test_concepts_without_rule_are_reported(library):
    from cubica.domain.models import LayerClassification

    layer = LayerClassification("MALLA", "area", "m2", 3, 30.0, 12.0, 3, 10.0, "mesh", None, 3, ())
    items, warnings = build_line_items([layer], library)
    assert items == []
    assert any("no take-off rule" in w for w in warnings)


def test_assembly_range_errors_are_warnings(make_plan, library):
    def draw(doc, msp):  # 10 cm "footings" are below the assembly minimum (0.4 m)
        for i in range(3):
            _square(msp, i, 0, 0.1, "ZAPATAS")

    items, warnings = build_line_items([_footing_layer(make_plan(draw))], library)
    assert items == []
    assert any("could not be computed" in w and "minimum" in w for w in warnings)
