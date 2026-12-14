"""Third audit: every value that is not on the plan is named, and nothing is lost silently."""

from __future__ import annotations

import math

import pytest

from cubica.domain.models import LayerClassification
from cubica.domain.takeoff import build_line_items


def _layer(name, concept, count=0, length=0.0, behaviour="point"):
    return LayerClassification(
        name, behaviour, "ea", count, length, 0.0, count, 1.0, concept, None, 3, ()
    )


def _item(items, description):
    return next(i for i in items if i.description == description)


@pytest.mark.parametrize(
    ("layer", "description", "assumption", "quantity"),
    [
        (_layer("RED", "data_point", 10), "UTP cable", "utp_per_data_point", 400),  # 10 x 40 m
        (_layer("RED", "data_point", 10), "Patch cord", "patch_cords_per_point", 20),  # 10 x 2
        (_layer("CAM", "camera", 4), "Camera UTP cable", "utp_per_camera", 180),  # 4 x 45 m
        (_layer("AA", "hvac_unit", 3), "Refrigerant piping", "refrigerant_per_unit", 45),  # 3 x 15
        (_layer("COL", "column", 6), "Anchor bolts", "anchor_bolts_per_column", 48),  # 6 x 8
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
        # 100 m of #4 bar x 0.99 kg/m = 99 kg
        (
            _layer("VAR", "rebar", 10, 100.0, "linear_regular"),
            "Reinforcing steel",
            "rebar_kg_per_m",
            99,
        ),
    ],
)
def test_constants_of_direct_rules_are_named_assumptions(
    library, layer, description, assumption, quantity
):
    items, _ = build_line_items([layer], library)
    item = _item(items, description)
    assert item.quantity == pytest.approx(quantity)  # same number as before
    # was origin "measured" with no assumption: 40 m per data point is not on any plan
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
    assert sum(w.length for w in walls) == pytest.approx(100.0)  # was one insert of no size
    assert any("SHEET" in w and "measured by its contents" in w for w in drawing.warnings)


def test_unclassified_layers_are_one_warning_longest_first():
    layers = [
        _layer("A-SHORT", None, 2, length=5.0, behaviour="linear"),
        _layer("B-LONG", None, 2, length=500.0, behaviour="linear"),
        _layer("C-MID", None, 2, length=50.0, behaviour="linear"),
    ]
    _, warnings = build_line_items(layers, {})
    (warning,) = [w for w in warnings if w.startswith("Unclassified")]  # was three warnings
    assert warning.index("B-LONG") < warning.index("C-MID") < warning.index("A-SHORT")
    assert "3 layer" in warning


# --- items carried from the first audit ------------------------------------------------


def test_labels_are_searched_at_the_usual_size_of_the_layer(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # a stray 0.3 m tick first, then six 3 x 3 m footings with their label
        msp.add_line((500, 500), (500.3, 500), dxfattribs={"layer": "L-X"})
        for i in range(6):
            x = i * 20
            square = [(x, 0), (x + 3, 0), (x + 3, 3), (x, 3)]
            msp.add_lwpolyline(square, close=True, dxfattribs={"layer": "L-X"})
            msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (x + 2.5, 2.5), "height": 0.2})

    (layer,) = [x for x in classify(read_drawing(make_plan(draw)), {}) if x.layer == "L-X"]
    # the radius came from the first entity (0.3 m tick): no label was ever near
    assert any(e.signal == "label" and e.concept == "footing" for e in layer.evidence)


def test_one_consolidation_rule_for_screen_and_workbook():
    from cubica.domain.models import LineItem
    from cubica.domain.takeoff import consolidate

    def item(code, description, quantity):
        return LineItem("L", "c", description, "m3", quantity, "measured", (), "", cost_code=code)

    lines = consolidate(
        [
            item("2.1", "Footing concrete", 1.0),
            item("2.1", "Footing concrete 21 MPa", 2.0),
            item(None, "Fixture", 3.0),
            item(None, "Outlet", 4.0),
        ]
    )
    # the screen showed two lines for cost code 2.1; the workbook, one
    assert [(x.cost_code, x.quantity) for x in lines] == [("2.1", 3.0), (None, 3.0), (None, 4.0)]


def test_elements_with_pending_values_are_not_computed(library):
    from cubica.services.quantities import compute_project

    package = {
        "measurement_criteria": {},
        "elements": [
            {"mark": "Z-1", "assembly": "STR-FTG-ISO", "parameters": {}, "pending": ["L"]},
        ],
    }
    with pytest.raises(ValueError, match="Z-1"):  # was computed with missing parameters
        compute_project(package, library)


def test_learned_layer_memory_survives_a_failed_write(tmp_path, monkeypatch):
    import json

    from cubica.infrastructure import json_files

    memory = tmp_path / "learned_layers.json"
    json_files.save_learned_layers({"MUROS": "wall"}, memory)

    def broken_dump(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(json, "dump", broken_dump)
    with pytest.raises(OSError):
        json_files.save_learned_layers({"VIGAS": "beam"}, memory)
    monkeypatch.undo()
    assert json_files.load_learned_layers(memory) == {"MUROS": "wall"}  # was an empty file


def test_a_damaged_layer_memory_is_reported_not_fatal(tmp_path):
    from cubica.infrastructure.json_files import load_learned_layers

    memory = tmp_path / "learned_layers.json"
    memory.write_text('{"MUROS": "wall",', encoding="utf-8")
    warnings: list[str] = []
    assert load_learned_layers(memory, warnings) == {}  # was a JSONDecodeError crash
    assert any("learned_layers.json" in w for w in warnings)


def test_a_large_outline_does_not_take_the_labels_of_distant_pieces(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # a 20 x 10 m slab 10 m away from four labelled footings
        for i in range(4):
            x = i * 6
            square = [(x, 0), (x + 1.5, 0), (x + 1.5, 1.5), (x, 1.5)]
            msp.add_lwpolyline(square, close=True, dxfattribs={"layer": "ZAPATAS"})
            msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (x + 0.2, 0.4), "height": 0.2})
        slab = [(0, 10), (20, 10), (20, 20), (0, 20)]
        msp.add_lwpolyline(slab, close=True, dxfattribs={"layer": "LOSA"})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    # the search radius came from the 60 m perimeter: 36 m around a corner, so it was a footing
    assert layers["LOSA"].concept == "slab"
    assert layers["ZAPATAS"].concept == "footing"


def test_layer_length_keeps_millimetres(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # half circle of radius 5 m: 15.708 m
        msp.add_lwpolyline([(0, 0, 0, 0, 1), (10, 0)], format="xyseb", dxfattribs={"layer": "M"})

    (layer,) = classify(read_drawing(make_plan(draw)), {"M": "wall"})
    assert layer.length == pytest.approx(5 * math.pi, abs=0.001)  # was rounded to 15.7


# --- beams: grade or suspended ------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("VIGAS DE CIMENTACION", "foundation"),
        ("VIGA DE AMARRE VC-1", "foundation"),
        ("GRADE BEAMS", "foundation"),
        ("VIGAS AEREAS", "suspended"),
        ("VIGAS ENTREPISO N+3.20", "suspended"),
        ("S-BEAM-LEVEL 2", "suspended"),
        ("VIGAS", None),  # nothing says the level
        ("VIGAS CUBIERTAS VC", None),  # negative: "VC" without a number is not a mark
    ],
)
def test_beam_level_vocabulary(text, level):
    from cubica.domain.vocabulary import beam_level

    assert beam_level([text]) == level


def _beam(name, evidence_text=None):
    from cubica.domain.models import Evidence

    evidence = (Evidence("label", "beam", evidence_text),) if evidence_text else ()
    return LayerClassification(
        name, "linear_regular", "m", 4, 20.0, 0.0, 4, 1.0, "beam", None, 3, evidence
    )


def test_suspended_beams_have_no_earthworks(library):
    items, _ = build_line_items([_beam("VIGAS AEREAS")], library)
    descriptions = {i.description for i in items}
    assert not any("xcavation" in d or "ackfill" in d for d in descriptions)  # were invented
    concrete = _item(items, "Suspended beam concrete")
    assert concrete.quantity == pytest.approx(20 * 0.30 * 0.45)  # L x b x h = 2.70 m3
    assert {"beam_width", "beam_depth"} <= set(concrete.assumptions)


def test_suspended_choice_is_visible(library):
    # a level mark on a grade beam label ("NIVEL +0.40") would drop excavation, blinding and
    # backfill: the choice must reach the user, with the text that made it
    _, warnings = build_line_items([_beam("VIGAS", "VIGA 30X40 NIVEL +0.40")], library)
    assert any(
        w.startswith("VIGAS: quantified as suspended beams") and "NIVEL +0.40" in w
        for w in warnings
    )


def test_foundation_label_makes_a_grade_beam(library):
    items, warnings = build_line_items([_beam("VIGAS", "VIGA DE CIMENTACION VC-1")], library)
    assert _item(items, "Grade beam concrete").quantity == pytest.approx(20 * 0.35 * 0.35)
    assert not any("grade beams" in w for w in warnings)


def test_beam_level_unknown_is_a_grade_beam_with_a_warning(library):
    items, warnings = build_line_items([_beam("VIGAS")], library)
    assert _item(items, "Grade beam concrete")  # unchanged default, but now visible:
    assert any(w.startswith("VIGAS: quantified as grade beams") for w in warnings)


def test_suspended_beams_ask_for_their_own_section():
    from cubica.domain.takeoff import required_assumptions

    assert required_assumptions([_beam("VIGAS AEREAS")]) == ["beam_width", "beam_depth"]
    assert "grade_beam_section" in required_assumptions([_beam("VIGAS DE CIMENTACION")])


# --- geometry CUBICA does not measure is reported -------------------------------------------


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
    (warning,) = [w for w in warnings if "not measured" in w]  # both were dropped silently
    assert "MUROS: 4 SPLINE" in warning and "LOSA: 1 HATCH" in warning


def test_block_attributes_are_labels(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # footing blocks on a generic layer, marked by an attribute
        block = doc.blocks.new("B1")
        block.add_lwpolyline([(0, 0), (1.5, 0), (1.5, 1.5), (0, 1.5)], close=True)
        block.add_attdef("MARK", (0.2, 0.2))
        for i in range(3):
            insert = msp.add_blockref("B1", (i * 5, 0), dxfattribs={"layer": "CAPA-7"})
            insert.add_auto_attribs({"MARK": "ZAPATA Z-1"})
        msp.add_line((0, 0), (30, 0), dxfattribs={"layer": "EJES"})

    (layer,) = [x for x in classify(read_drawing(make_plan(draw)), {}) if x.layer == "CAPA-7"]
    assert layer.concept == "footing"  # the attribute text was never read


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
    assert notes == ["VIGAS: 1 line(s) discarded as drawing leftovers (your answer)"]
    assert discard_outliers(drawing, set()) == (drawing, [])
