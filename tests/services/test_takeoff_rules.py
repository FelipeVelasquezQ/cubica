"""From classified layers to line items: library rules, named assumptions and warnings."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from cubica.domain.models import LayerClassification
from cubica.domain.takeoff import build_line_items, profile_weight, required_assumptions
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.services.classification import classify


def _layer(name, concept, count=0, length=0.0, behaviour="point"):
    return LayerClassification(
        name, behaviour, "ea", count, length, 0.0, count, 1.0, concept, None, 3, (), count=count
    )


def _item(items, description):
    return next(i for i in items if i.description == description)


def _square(msp, x, y, side, layer):
    msp.add_lwpolyline(
        [(x, y), (x + side, y), (x + side, y + side), (x, y + side)],
        close=True,
        dxfattribs={"layer": layer},
    )


def _footing_layer(path):
    layers = classify(read_drawing(path), {"ZAPATAS": "footing"})
    return next(layer for layer in layers if layer.layer == "ZAPATAS")


@pytest.mark.parametrize(
    ("layer", "description", "assumption", "quantity"),
    [
        (_layer("RED", "data_point", 10), "UTP cable", "utp_per_data_point", 400),  # 10 x 40 m
        (_layer("RED", "data_point", 10), "Patch cord", "patch_cords_per_point", 20),  # 10 x 2
        (_layer("CAM", "camera", 4), "Camera UTP cable", "utp_per_camera", 180),  # 4 x 45 m
        (_layer("AA", "hvac_unit", 3), "Refrigerant piping", "refrigerant_per_unit", 45),  # 3 x 15
        (_layer("COL IPE200", "column", 6), "Anchor bolts", "anchor_bolts_per_column", 48),  # 6 x 8
        # 50 m of duct x 1.20 m of perimeter = 60 m2
        (
            _layer("DUC", "duct", 10, 50.0, "linear_regular"),
            "Sheet-metal duct",
            "duct_perimeter",
            60,
        ),
        # 50 m of conduit x 0.15 = 7.5
        (
            _layer("EMT", "conduit", 10, 50.0, "linear_regular"),
            "Conduit fittings",
            "conduit_fittings",
            7.5,
        ),
        # 100 m of #4 bar x 0.994 kg/m = 99.4 kg
        (
            _layer("VAR", "rebar", 10, 100.0, "linear_regular"),
            "Reinforcing steel",
            "rebar_kg_per_m",
            99.4,
        ),
    ],
)
def test_constants_of_direct_rules_are_named_assumptions(
    library, layer, description, assumption, quantity
):
    items, _ = build_line_items([layer], library)
    item = _item(items, description)
    assert item.quantity == pytest.approx(quantity)
    # the rate (e.g. 40 m of cable per data point) is not on the plan: it is a named assumption
    assert item.origin == "measured + assumed" and assumption in item.assumptions


def test_a_changed_assumption_changes_the_quantity(library):
    items, _ = build_line_items(
        [_layer("RED", "data_point", 10)], library, {"utp_per_data_point": 25}
    )
    assert _item(items, "UTP cable").quantity == pytest.approx(250)  # 10 x 25 m


def test_library_defaults_are_listed_where_they_are_used(library):
    beams = _layer("VIGAS", "beam", 10, 100.0, "linear_regular")
    items, _ = build_line_items([beams], library)
    steel = _item(items, "Grade beam reinforcing steel")
    # 4 bars #5 and #3 stirrups every 0.20 m are library defaults, not plan data
    assert {"n_long=4", "bar_long=5", "bar_stirrup=3", "stirrup_spacing=0.2"} <= set(
        steel.assumptions
    )
    concrete = _item(items, "Grade beam concrete")  # L x b x h: no reinforcement default in it
    assert not any(a.startswith(("n_long", "bar_", "stirrup")) for a in concrete.assumptions)


def test_unclassified_layers_are_one_warning_longest_first():
    layers = [
        _layer("A-SHORT", None, 2, length=5.0, behaviour="linear"),
        _layer("B-LONG", None, 2, length=500.0, behaviour="linear"),
        _layer("C-MID", None, 2, length=50.0, behaviour="linear"),
    ]
    _, warnings = build_line_items(layers, {})
    (warning,) = [w for w in warnings if w.startswith("Unclassified")]  # one grouped warning
    assert warning.index("B-LONG") < warning.index("C-MID") < warning.index("A-SHORT")
    assert "3 layer" in warning


def test_elements_with_pending_values_are_not_computed(library):
    from cubica.services.quantities import compute_project

    package = {
        "measurement_criteria": {},
        "elements": [
            {"mark": "Z-1", "assembly": "STR-FTG-ISO", "parameters": {}, "pending": ["L"]},
        ],
    }
    with pytest.raises(ValueError, match="Z-1"):  # never computed with missing parameters
        compute_project(package, library)


def test_pedestals_counted_twice_are_flagged(library):
    footings = LayerClassification(
        "ZAPATAS", "area", "m2", 4, 24.0, 9.0, 4, 1.0, "footing", None, 4, ()
    )
    pedestals = _layer("PEDESTALES", "pedestal", 4)
    items, warnings = build_line_items([footings, pedestals], library)
    # footing assembly: 4 x 0.45 x 0.45 x 0.85 = 0.69 m3; pedestal layer: the same 0.69 m3 again
    assert sum(i.quantity for i in items if i.description == "Pedestal concrete") == (
        pytest.approx(2 * 0.69, abs=0.01)
    )
    assert any(w.startswith("PEDESTALES: pedestal concrete is also computed") for w in warnings)


def test_discarded_outliers_leave_the_take_off(make_plan):
    """Answering 'discard' to an atypical-length decision removes those lines, with a note."""
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify
    from cubica.services.diagnosis import analyze, discard_outliers

    def draw(doc, msp):
        for i in range(5):  # five 4 m beams and one 400 m leftover
            msp.add_line((0, i * 2.0), (4, i * 2.0), dxfattribs={"layer": "VIGAS"})
        msp.add_line((0, 40), (400, 40), dxfattribs={"layer": "VIGAS"})
        msp.add_line((0, 50), (0, 50), dxfattribs={"layer": "VIGAS"})  # zero length: ignored

    drawing = read_drawing(make_plan(draw))
    (decision,) = [d for d in analyze(drawing).decisions if d.rule == "OUTLIER_ENTITY"]
    kept, notes = discard_outliers(drawing, {decision.layer})
    (beams,) = [x for x in classify(kept) if x.layer == "VIGAS"]
    assert beams.length == pytest.approx(20.0)  # 5 x 4 m; the 400 m line is gone
    assert notes == ["VIGAS: 1 line discarded as drawing leftovers (your answer)"]
    assert discard_outliers(drawing, set()) == (drawing, [])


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
    assert layer.area == pytest.approx(3 * 1.44)  # three footings drawn as blocks
    items, warnings = build_line_items([layer], library)
    assert _item(items, "Footing concrete").quantity == pytest.approx(3 * 1.44 * 0.35, abs=0.01)
    assert not any("nothing was computed" in w for w in warnings)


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


def test_layer_with_a_single_outline_is_quantified(make_plan, library):
    def draw(doc, msp):  # one 20 x 10 m slab, alone on its layer
        msp.add_lwpolyline(
            [(0, 0), (20, 0), (20, 10), (0, 10)], close=True, dxfattribs={"layer": "LOSA"}
        )

    layers = classify(read_drawing(make_plan(draw)), {})
    slab = next(layer for layer in layers if layer.layer == "LOSA")  # a single outline is enough
    assert (slab.concept, slab.pieces, slab.area) == ("slab", 1, pytest.approx(200.0))
    items, _ = build_line_items(layers, library)
    assert any(i.layer == "LOSA" and i.assembly == "STR-SLAB-SOG" for i in items)


def test_every_unrecognised_layer_is_reported(make_plan, library):
    def draw(doc, msp):  # a single 5 m line on a layer no signal recognises
        msp.add_line((0, 0), (5, 0), dxfattribs={"layer": "XYZ"})
        msp.add_line((0, 0), (30, 0), dxfattribs={"layer": "EJES"})

    _, warnings = build_line_items(classify(read_drawing(make_plan(draw)), {}), library)
    # reported even with very few entities
    assert any(w.startswith("Unclassified layers") and "XYZ (" in w for w in warnings)


def test_pedestal_drawn_inside_the_footing_is_not_another_footing(make_plan, library):
    def draw(doc, msp):  # 4 footings 1.50 x 1.50 m, each with its 0.45 m pedestal inside
        for i in range(4):
            _square(msp, i * 5, 0, 1.5, "ZAPATAS")
            _square(msp, i * 5 + 0.525, 0.525, 0.45, "ZAPATAS")

    layer = _footing_layer(make_plan(draw))
    assert layer.pieces == 4  # the pedestals inside the footings are not footings
    assert layer.area == pytest.approx(4 * 1.5**2)  # 9.00 m2
    assert layer.nested == 4
    items, warnings = build_line_items([layer], library)
    # 4 x 1.50 x 1.50 x 0.35 = 3.15 m3
    assert _item(items, "Footing concrete").quantity == pytest.approx(3.15)
    # 4 x 0.45 x 0.45 x 0.85 = 0.6885 m3
    assert _item(items, "Pedestal concrete").quantity == pytest.approx(0.69)
    assert any("ZAPATAS" in w and "inside other outlines" in w for w in warnings)


def test_windows_drawn_as_frame_and_glass_count_once(make_plan, library):
    def draw(doc, msp):  # 5 windows: a frame outline with the glass outline inside it
        for i in range(5):
            x = i * 5
            msp.add_lwpolyline(
                [(x, 0), (x + 1.2, 0), (x + 1.2, 0.15), (x, 0.15)],
                close=True,
                dxfattribs={"layer": "VENTANAS"},
            )
            msp.add_lwpolyline(
                [(x + 0.05, 0.05), (x + 1.15, 0.05), (x + 1.15, 0.1), (x + 0.05, 0.1)],
                close=True,
                dxfattribs={"layer": "VENTANAS"},
            )
        msp.add_line((0, -5), (30, -5), dxfattribs={"layer": "EJES"})

    layers = classify(read_drawing(make_plan(draw)), {"VENTANAS": "window"})
    items, _ = build_line_items(layers, library)
    assert _item(items, "Window").quantity == 5  # not the 10 outlines


def test_leader_lines_on_a_fixture_layer_are_not_fixtures(make_plan, library):
    def draw(doc, msp):  # 10 fixtures, 5 of them pointed at by a leader line on the same layer
        doc.blocks.new("LUM").add_lwpolyline(
            [(-0.3, -0.3), (0.3, -0.3), (0.3, 0.3), (-0.3, 0.3)], close=True
        )
        for i in range(10):
            msp.add_blockref("LUM", (i * 3, 0), dxfattribs={"layer": "LUMINARIAS"})
        for i in range(5):
            msp.add_line((i * 3, 0), (i * 3 + 2, 2), dxfattribs={"layer": "LUMINARIAS"})
        msp.add_line((0, -5), (30, -5), dxfattribs={"layer": "EJES"})

    layers = classify(read_drawing(make_plan(draw)), {})
    fixtures = next(layer for layer in layers if layer.layer == "LUMINARIAS")
    assert (fixtures.entities, fixtures.count) == (15, 10)
    items, _ = build_line_items(layers, library)
    assert _item(items, "Light fixture").quantity == 10


@pytest.mark.parametrize(
    ("layer", "weight"),
    [
        ("IPE200", 22.4),
        ("S-VIGAS IPE 200", 22.4),
        ("VIGA-IPE-200", 22.4),
        ("CORREAS PHR C 203x67", 7.03),
        ("IPE2000", None),  # another number, not IPE 200
        ("TIPE200", None),  # inside a longer word
        ("PHR C 100X50X2", None),  # a PHR channel of another size
        ("CORREAS", None),
    ],
)
def test_profile_weight_needs_the_whole_designation(layer, weight):
    assert profile_weight(layer) == weight


def test_purlin_weight_not_on_the_layer_is_an_assumption(make_plan, library):
    def draw(doc, msp):  # 10 purlins of 20 m on a layer that names no profile
        for i in range(10):
            msp.add_line((0, i * 1.1), (20, i * 1.1), dxfattribs={"layer": "CORREAS"})

    layers = classify(read_drawing(make_plan(draw)), {"CORREAS": "purlin"})
    assert "purlin_weight" in required_assumptions(layers)
    items, _ = build_line_items(layers, library)
    purlin = _item(items, "Roof purlin")
    assert purlin.quantity == pytest.approx(200 * 7.03)  # 200 m x 7.03 kg/m = 1406 kg
    assert purlin.origin == "measured + assumed" and "purlin_weight" in purlin.assumptions
    items, _ = build_line_items(layers, library, {"purlin_weight": 4.0})
    assert _item(items, "Roof purlin").quantity == pytest.approx(800)  # 200 m x 4.0 kg/m


def test_purlin_weight_named_on_the_layer_is_not_assumed(library):
    purlins = _layer("CORREAS IPE 200", "purlin", 10, 200.0, "linear_regular")
    assert "purlin_weight" not in required_assumptions([purlins])
    items, _ = build_line_items([purlins], library)
    purlin = _item(items, "Roof purlin")
    assert purlin.quantity == pytest.approx(200 * 22.4)  # 4480 kg
    assert "purlin_weight" not in purlin.assumptions


def test_columns_without_a_steel_profile_get_no_base_plates(library):
    # concrete columns drawn as squares on "COLUMNAS": a base plate and anchor bolts would be
    # invented; nothing is computed and the warning says why
    items, warnings = build_line_items([_layer("COLUMNAS", "column", 6)], library)
    assert items == []
    assert any("may be concrete" in w and "'Base plate'" in w for w in warnings)


def test_columns_drawn_as_outlines_without_a_profile_are_concrete(library):
    # 6 columns of 0.30 x 0.30 m (0.54 m2 of outlines) and the usual 3.60 m column height
    columns = LayerClassification(
        "COLUMNAS", "area", "m2", 6, 7.2, 0.54, 6, 0.3, "column", None, 3, (), count=6
    )
    items, warnings = build_line_items([columns], library)
    by_name = {i.description: i for i in items}
    # concrete: 6 x 0.30 x 0.30 x 3.60 = 1.944 m3
    assert by_name["Column concrete"].quantity == 1.94
    assert by_name["Column concrete"].assembly == "STR-COL-RECT"
    assert "column_height" in by_name["Column concrete"].assumptions
    assert "Column reinforcing steel" in by_name
    assert not {"Steel column", "Base plate", "Anchor bolts"} & by_name.keys()
    assert any("quantified as concrete" in w for w in warnings)


def test_the_profile_the_column_warnings_suggest_is_recognised(library):
    # the warnings tell the user how to name a steel profile; that name must then work
    lines = _layer("COLUMNAS", "column", 6)
    outlines = LayerClassification(
        "COLUMNAS", "area", "m2", 6, 7.2, 0.54, 6, 0.3, "column", None, 3, (), count=6
    )
    for layer in (lines, outlines):
        _, warnings = build_line_items([layer], library)
        suggested = re.search(r"for example '([^']+)'", " ".join(warnings)).group(1)
        assert profile_weight(suggested) is not None, suggested


def test_a_suspended_slab_is_flagged(library):
    slab = LayerClassification(
        "LOSA DE ENTREPISO", "area", "m2", 1, 36.0, 80.0, 1, 36.0, "slab", None, 3, (), count=1
    )
    items, warnings = build_line_items([slab], library)
    assert any("suspended slab" in w and "ENTREPISO" in w for w in warnings)
    # 80 m2 x 0.10 m = 8.00 m3 of concrete; no subbase; formwork is in the concrete item
    assert [(i.description, i.quantity, i.assembly) for i in items] == [
        ("Solid suspended slab concrete", 8.0, "STR-SLAB-SUS")
    ]
    items, _ = build_line_items([slab], library, criteria={"MC_FORMWORK_ITEM": "separate_item"})
    assert ("Slab formwork and shoring", 80.0) in [(i.description, i.quantity) for i in items]
    for name in ("LOSA DE CONTRAPISO", "LOSA N+0.15", "PLACA NIVEL 1", "CONTRAPISO AREA 2"):
        # level marks are normal on a slab on grade; "contrapiso" wins over a stray word
        _items, warnings = build_line_items([replace(slab, layer=name)], library)
        assert not any("suspended slab" in w for w in warnings), name


def test_one_weight_for_a_number_4_bar():
    from cubica.domain.tables import ASSUMPTIONS, REBAR_WEIGHT

    assert ASSUMPTIONS["rebar_kg_per_m"].value == REBAR_WEIGHT[4]
