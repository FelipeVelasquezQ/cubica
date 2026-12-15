"""What the views show, computed without a screen."""

from __future__ import annotations

import pytest

from cubica.domain.models import ConsolidatedLine, Decision, LineItem
from cubica.domain.tables import ASSUMPTIONS
from cubica.interfaces.gui import presenters


def _item(layer, concept, description, quantity, assumptions=(), cost_code=None, plan="A.dxf"):
    return LineItem(
        layer,
        concept,
        description,
        "m3",
        quantity,
        "measured",
        assumptions,
        "",
        cost_code,
        plan=plan,
    )


def _line(description, assumptions=(), layers=("L",), cost_code=None):
    return ConsolidatedLine(cost_code, description, "m3", 1.0, layers, assumptions)


def test_every_assumption_is_named_and_written_one_way():
    assert presenters.assumption_label("wall_height") == "Wall height"
    assert presenters.format_value(2.8, "m") == "2.80 m"
    assert presenters.format_value(8, "ea") == "8 ea"
    assert presenters.format_value(0.05, "-") == "0.05"  # a fraction has no unit
    assert presenters.usual_value("wall_height") == "2.80 m · usual clear height"
    values = {"wall_height": 3.1}
    assert presenters.assumption_entry("wall_height", values) == ("Wall height", "3.10 m")
    assert presenters.assumption_entry("footing_depth", {}) == ("Footing depth", "0.35 m")
    # a library parameter left at its default is recorded as name=value
    assert presenters.assumption_entry("_b_exc=0.0", values) == (
        "B exc · library",
        "0.0",
    )


def test_library_symbols_are_named_as_the_library_names_them(library):
    names = presenters.symbol_names(library, ["ARC-WALL-MAS", None, "NOT-IN-LIBRARY"])
    assert presenters.assumption_entry("tie_col_count=0", {}, names) == (
        "Number of tie columns · library",
        "0 ea",
    )
    assert presenters.formula_legend(["MASONRY * bond_rate", "count * wall_height"], names) == [
        ("MASONRY", "Block wall"),
        ("bond_rate", "Bedding mortar per m2"),
        ("count", "Pieces on the plan"),
        ("wall_height", "Wall height"),
    ]


@pytest.mark.parametrize(
    ("text", "unit", "expected"),
    [
        ("2,5", "m", 2.5),
        ("0", "-", 0.0),
        ("0", "m", None),
        ("-1", "m", None),
        ("abc", "m", None),
        ("", "m", None),
        ("inf", "m", None),
        ("0,15", "-", 0.15),
    ],
)
def test_a_typed_value_is_read_or_refused(text, unit, expected):
    value = presenters.parse_value(text, unit)
    assert value == (pytest.approx(expected) if expected is not None else None)


def test_values_are_grouped_by_the_discipline_that_uses_them(synthetic_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    layers = classify(read_drawing(synthetic_plan), {})
    items = [
        _item("ZAPATAS", "footing", "Footing concrete", 1, ("footing_depth",)),
        _item("MUROS", "wall", "Block wall", 1, ("wall_height", "footing_depth")),
    ]
    groups = dict(presenters.values_by_discipline(["footing_depth", "wall_height"], items, layers))
    assert groups == {"Structure": ["footing_depth"], "Architecture": ["wall_height"]}
    assert presenters.usage(items) == {"footing_depth": 2, "wall_height": 1}


def test_lines_are_grouped_by_chapter_and_flag_double_counted_pedestals(library):
    items = [
        _item("ZAPATAS", "footing", "Footing concrete", 3.15, ("footing_depth",), "02.03.01"),
        _item(
            "PEDESTALES", "pedestal", "Pedestal concrete", 0.69, ("pedestal_height",), "02.03.02"
        ),
        _item("MUROS", "wall", "Block wall", 10, ("wall_height",)),
    ]
    items = [
        LineItem(**{**i.__dict__, "assembly": "STR-FTG-ISO" if i.cost_code else None})
        for i in items
    ]
    lines = [
        ConsolidatedLine(
            "02.03.01", "Footing concrete", "m3", 3.15, ("ZAPATAS",), ("footing_depth",)
        ),
        ConsolidatedLine("02.03.02", "Pedestal concrete", "m3", 0.69, ("PEDESTALES",), ()),
        ConsolidatedLine(None, "Block wall", "m3", 10, ("MUROS",), ("wall_height",)),
    ]
    groups = presenters.by_chapter(lines, items, library)
    assert [chapter for chapter, _lines in groups] == [
        library["STR-FTG-ISO"].chapter,
        presenters.OTHER_CHAPTER,  # no assembly: last
    ]
    assert presenters.flagged_lines(lines, items) == {1}
    # on another plan, without footings, the same pedestals are not double counted
    alone = [LineItem(**{**items[1].__dict__, "plan": "B.dxf"})]
    assert presenters.flagged_lines(lines[1:2], alone) == set()


def test_figures_and_filters():
    lines = [_line("Excavation", ("excavation_depth",), ("ZAPATAS",), "02.01.01"), _line("Purlin")]
    figures = presenters.figures(lines, ["one", "two"])
    assert (figures.lines, figures.measured, figures.assumed, figures.review) == (2, 1, 1, 2)
    assert presenters.origin_label(lines[0]) == "Assumed · 1"
    assert presenters.origin_label(lines[1]) == "Measured"
    assert presenters.matches(lines[0], "zapatas", "all")
    assert presenters.matches(lines[0], "02.01", "assumed")
    assert not presenters.matches(lines[0], "", "measured")
    assert not presenters.matches(lines[1], "excav", "all")


def test_a_point_to_review_is_split_into_subject_and_text():
    assert presenters.review_point("Plan.dxf: VIGAS: one 400 m line: check it") == (
        "Plan.dxf · VIGAS",
        "one 400 m line: check it",
    )
    assert presenters.review_point("Unclassified layers, not quantified") == (
        "",
        "Unclassified layers, not quantified",
    )


def test_changes_put_what_moved_most_first():
    base = [_item("Z", "footing", "Excavation", 10), _item("Z", "footing", "Concrete", 50)]
    trial = [_item("Z", "footing", "Excavation", 14), _item("Z", "footing", "Concrete", 50)]
    first, second = presenters.changes(base, trial)
    assert (first.description, first.delta) == ("Excavation", 4.0)
    assert (second.description, second.delta) == ("Concrete", 0.0)
    assert presenters.delta_text(4.0) == "+4.00 vs the take-off"
    assert presenters.delta_text(0) == "as in the take-off"


def test_trial_steps_stay_above_zero():
    assert presenters.trial_steps(1.0) == [0.6, 0.8, 1.0, 1.2, 1.4]
    assert presenters.trial_steps(0.3) == [0.1, 0.3, 0.5, 0.7]
    assert ASSUMPTIONS["wall_height"].value in presenters.trial_steps(2.8)


def test_a_decision_without_buttons_says_what_to_do():
    block = Decision("AMBIGUOUS_BLOCK", "E-PED", "12 inserts", 0, "pedestal")
    assert "correct the layer in the table" in presenters.review_hint(block)
    other = Decision("MISSING_HEIGHT", "COLS", "248 squares", 0, None)
    assert presenters.review_hint(other) == presenters.DEFAULT_REVIEW_HINT


def test_a_far_leftover_does_not_shrink_the_preview():
    building = [(x, y, x + 2.0, y + 2.0) for x in range(0, 25, 6) for y in range(0, 16, 5)]
    leftover = (0.0, 30.0, 310.0, 30.0)
    assert presenters.preview_extent([*building, leftover]) == (0, 0, 26.0, 17.0)
    assert presenters.preview_extent(building) == (0, 0, 26.0, 17.0)
    assert presenters.preview_extent([leftover]) == leftover


def test_the_package_summary_has_three_columns():
    from cubica.domain.models import DeducedElement, InventoryResult, MissingData

    inventory = InventoryResult(
        "Structure",
        "structure",
        {},
        {},
        {"grade_beam": {}, "wall": {}},
        [DeducedElement("excavation", "", "", "")],
        [MissingData("wall_height", "a section", "")],
        {},
    )
    columns = presenters.package_columns(inventory)
    assert [(c.tone, c.entries) for c in columns] == [
        ("ok", ["Grade beam", "Wall"]),
        ("warn", ["Excavation"]),
        ("bad", ["Wall height"]),
    ]
