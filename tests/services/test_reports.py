"""Diagnosis, inventory, consolidation and workbook: what is drawn reaches every report."""

from __future__ import annotations

import pytest

from cubica.domain.takeoff import build_line_items
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.services.diagnosis import analyze


def _quick_workbook(synthetic_plan, library, tmp_path):
    import openpyxl

    from cubica.infrastructure.excel.workbooks import write_project_workbook
    from cubica.services.classification import classify
    from cubica.services.quantities import takeoff_from_line_items

    items, warnings = build_line_items(classify(read_drawing(synthetic_plan), {}), library)
    takeoff = takeoff_from_line_items(items, library, {"name": "test"})
    out = tmp_path / "quick.xlsx"
    write_project_workbook(takeoff, out, {}, warnings)
    return takeoff, openpyxl.load_workbook(out)


@pytest.mark.parametrize("stacked", ["x", "y"])
def test_layer_in_two_views_is_reported_whatever_the_layout(make_plan, stacked):
    def draw(doc, msp):  # the same profile layer in two views, 200 m apart
        for offset in (0, 200):
            for i in range(10):
                x0, y0 = (offset, i) if stacked == "x" else (0, offset + i)
                msp.add_line((x0, y0), (x0 + 6, y0), dxfattribs={"layer": "IPE 300"})

    rules = [d.rule for d in analyze(read_drawing(make_plan(draw))).decisions]
    assert "MULTI_VIEW_SUM" in rules  # views stacked vertically


def test_detail_sheet_names_the_assumptions_of_each_line(synthetic_plan, library, tmp_path):
    takeoff, wb = _quick_workbook(synthetic_plan, library, tmp_path)
    sheet = wb["Detail per element"]
    assert sheet.cell(row=3, column=11).value == "ASSUMPTIONS"
    rows = list(sheet.iter_rows(min_row=4, values_only=True))
    assumed = [(r[0], r[6], r[10]) for r in rows if r[4] == "measured + assumed"]
    assert assumed and all(r[2] for r in assumed)  # each assumption is named
    first = next(line for line in takeoff.detail if line.assumptions)
    assert ", ".join(first.assumptions) in [r[2] for r in assumed]


def test_consolidated_quantities_follow_the_detail(synthetic_plan, library, tmp_path):
    takeoff, wb = _quick_workbook(synthetic_plan, library, tmp_path)
    quantities, detail = (
        wb["Quantities"],
        list(wb["Detail per element"].iter_rows(min_row=4, values_only=True)),
    )
    for row, item in enumerate(takeoff.items, 4):
        formula = quantities.cell(row=row, column=4).value
        assert formula.startswith("=SUMPRODUCT(")  # edits in the detail reach the totals
        # what the formula adds: detail lines of the same cost code (or description) and unit
        same = [
            r[8]
            for r in detail
            if r[7] == item.unit
            and (
                r[5] == item.cost_code
                if item.cost_code
                else (not r[5] and r[6] == item.description)
            )
        ]
        assert sum(same) == pytest.approx(item.quantity, abs=0.005)


def test_inventory_and_takeoff_agree_on_what_is_drawn(make_plan):
    from cubica.services import inventory
    from cubica.services.classification import classify

    def draw(doc, msp):
        for i in range(8):
            msp.add_line((0, 5 + i * 4), (20, 5 + i * 4), dxfattribs={"layer": "MUROS"})

    drawing = read_drawing(make_plan(draw))
    assert "wall" in inventory.build_inventory([inventory.summarize_plan(drawing)]).detected
    (walls,) = classify(drawing, {})
    assert walls.concept == "wall"  # the inventory saw walls; the take-off said "unclassified"


def test_inventory_reports_every_discipline_in_the_package(make_plan):
    from cubica.services import inventory

    def draw(doc, msp):  # an architectural plan and an electrical plan in one package
        for i, layer in enumerate(["MUROS", "PUERTAS", "LUMINARIAS", "TOMAS"]):
            for j in range(4):
                msp.add_line((0, i * 10 + j), (8, i * 10 + j), dxfattribs={"layer": layer})

    inv = inventory.build_inventory([inventory.summarize_plan(read_drawing(make_plan(draw)))])
    assert inv.discipline == "Architecture + Electrical"
    # every discipline in the package is reported, not only the top-scoring one
    assert {"wall", "door", "light_fixture", "outlet"} <= set(inv.detected)
    assert {"wall_height", "load_schedule"} <= {m.data for m in inv.undeterminable}


def test_totals_never_mix_cost_codes_excel_reads_as_the_same_number(library, tmp_path):
    import openpyxl

    from cubica.domain.models import ConsolidatedItem, DetailLine, ProjectTakeoff
    from cubica.infrastructure.excel.workbooks import write_project_workbook

    def line(code, quantity):
        return DetailLine("M", "A", "", "", "", code, "Item " + code, "m", quantity, "x")

    takeoff = ProjectTakeoff(
        project={},
        criteria=[],
        detail=[line("12.1", 1.0), line("12.10", 10.0)],
        items=[
            ConsolidatedItem("12.1", "Item 12.1", "m", 1.0),
            ConsolidatedItem("12.10", "Item 12.10", "m", 10.0),
        ],
    )
    out = tmp_path / "codes.xlsx"
    write_project_workbook(takeoff, out)
    formulas = [
        r[3]
        for r in openpyxl.load_workbook(out)["Quantities"].iter_rows(
            min_row=4, max_row=5, values_only=True
        )
    ]
    # SUMIFS compares "12.1" and "12.10" as the number 12.1 and adds both lines to each total
    assert all(f.startswith("=SUMPRODUCT(") and "=A" in f for f in formulas), formulas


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
