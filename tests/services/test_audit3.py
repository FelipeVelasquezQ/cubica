"""Third audit: every value that is not on the plan is named, and nothing is lost silently."""

from __future__ import annotations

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
