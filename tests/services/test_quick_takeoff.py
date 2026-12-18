"""Quick take-off of whole plans, on the demonstration plans."""

from __future__ import annotations

import openpyxl
import pytest

from cubica.domain.tables import ASSUMPTIONS
from cubica.infrastructure.dxf.demo_plans import write_demo_plans
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.services import quick_takeoff
from cubica.services.plan_analysis import analyse_plan


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    paths = [str(p) for p in write_demo_plans(tmp_path_factory.mktemp("demo"))]
    return paths, quick_takeoff.analyse_files(paths, learned={})


def quantity(takeoff, description):
    return next(line.quantity for line in takeoff.consolidated if line.description == description)


def test_counts_and_areas_come_from_the_plan(demo, library):
    _paths, plans = demo
    takeoff = quick_takeoff.compute(plans, library)
    assert quantity(takeoff, "Light fixture") == 13  # 9 in the warehouse, 4 in the offices
    assert quantity(takeoff, "Door") == 5
    assert quantity(takeoff, "Slab on grade") == pytest.approx(24 * 15)
    assert {item.plan for item in takeoff.items} == {
        "Warehouse_ground_floor.dxf",
        "Warehouse_roof.dxf",
    }


def test_an_open_decision_is_the_first_point_to_review(demo, library):
    _paths, plans = demo
    warnings = quick_takeoff.compute(plans, library).warnings
    assert "atypical length" in warnings[0] and "310.0 m" in warnings[0]


def test_discarding_the_leftover_shortens_the_grade_beams(demo, library):
    _paths, plans = demo
    ground = plans[0]
    decision = next(d for d in ground.open_decisions if d.rule == "OUTLIER_ENTITY")
    answered = analyse_plan(
        ground.path, read_drawing(ground.path), {}, {(decision.rule, decision.layer): "discard"}
    )
    before = quantity(quick_takeoff.compute([ground], library), "Grade beam concrete")
    after = quick_takeoff.compute([answered], library)
    # 481 m of beam lines less the 310 m leftover: 171 m at the same section
    assert quantity(after, "Grade beam concrete") == pytest.approx(before * 171 / 481, abs=0.01)
    assert not any("atypical length" in w for w in after.warnings)


def test_user_values_replace_the_usual_ones(demo, library):
    _paths, plans = demo
    usual = quick_takeoff.compute(plans, library)
    height = ASSUMPTIONS["wall_height"].value
    taller = quick_takeoff.compute(plans, library, {"wall_height": height * 2})
    assert quantity(taller, "Block wall") == pytest.approx(quantity(usual, "Block wall") * 2)


def test_workbook_lists_values_and_points_to_review(demo, library, tmp_path):
    paths, plans = demo
    takeoff = quick_takeoff.compute(plans, library)
    values = {key: a.value for key, a in ASSUMPTIONS.items()}
    count = quick_takeoff.write_workbook(takeoff, library, paths, values, tmp_path / "q.xlsx")
    assert count == len(takeoff.consolidated)
    sheets = openpyxl.load_workbook(tmp_path / "q.xlsx").sheetnames
    assert {"Quantities", "Assumptions", "Review"} <= set(sheets)


def test_workbook_words_every_text_through_translate(demo, library, tmp_path):
    paths, plans = demo
    takeoff = quick_takeoff.compute(plans, library)
    values = {key: a.value for key, a in ASSUMPTIONS.items()}
    names = {
        "Quantities": "Cantidades",
        "Footing concrete": "Concreto de zapatas",
        "wall_height": "Altura de muro",
    }
    seen: set[str] = set()

    def translate(text: str) -> str:
        seen.add(text)
        return names.get(text, text)

    target = tmp_path / "es.xlsx"
    quick_takeoff.write_workbook(takeoff, library, paths, values, target, translate)
    book = openpyxl.load_workbook(target)
    assert "Cantidades" in book.sheetnames and "Quantities" not in book.sheetnames
    column = [c.value for c in book["Cantidades"]["B"]]
    assert "Concreto de zapatas" in column and "Footing concrete" not in column
    # headings, warnings, assumption names and sources go through it too
    assert {"DESCRIPTION", "POINTS TO REVIEW", takeoff.warnings[0]} <= seen
    used = [c.value or "" for c in book["Detail per element"]["K"]]
    assert any("Altura de muro" in text for text in used)
    assert not any("wall_height" in text for text in used)
    # the totals still add the renamed detail sheet
    assert "Detail per element" in book["Cantidades"]["D4"].value
