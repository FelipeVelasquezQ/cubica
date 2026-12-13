"""Second audit: plan geometry and reports that used to lose or hide quantities."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.services.diagnosis import analyze

ROOT = Path(__file__).resolve().parents[2]


def test_shipped_layer_memory_is_empty():
    # decisions of one project (L1 = rebar, P = ignore...) must not apply to every user's plans
    memory = json.loads((ROOT / "data" / "learned_layers.json").read_text(encoding="utf-8"))
    assert memory == {}


def test_rebuild_keeps_the_users_layer_memory():
    script = (ROOT / "packaging" / "build.bat").read_text(encoding="utf-8")
    assert "if not exist dist\\learned_layers.json" in script


@pytest.mark.parametrize("stacked", ["x", "y"])
def test_layer_in_two_views_is_reported_whatever_the_layout(make_plan, stacked):
    def draw(doc, msp):  # the same profile layer in two views, 200 m apart
        for offset in (0, 200):
            for i in range(10):
                x0, y0 = (offset, i) if stacked == "x" else (0, offset + i)
                msp.add_line((x0, y0), (x0 + 6, y0), dxfattribs={"layer": "IPE 300"})

    rules = [d.rule for d in analyze(read_drawing(make_plan(draw))).decisions]
    assert "MULTI_VIEW_SUM" in rules  # views stacked vertically were not detected


def _quick_workbook(synthetic_plan, library, tmp_path):
    import openpyxl

    from cubica.domain.takeoff import build_line_items
    from cubica.infrastructure.excel.workbooks import write_project_workbook
    from cubica.services.classification import classify
    from cubica.services.quantities import takeoff_from_line_items

    items, warnings = build_line_items(classify(read_drawing(synthetic_plan), {}), library)
    takeoff = takeoff_from_line_items(items, library, {"name": "test"})
    out = tmp_path / "quick.xlsx"
    write_project_workbook(takeoff, out, {}, warnings)
    return takeoff, openpyxl.load_workbook(out)


def test_detail_sheet_names_the_assumptions_of_each_line(synthetic_plan, library, tmp_path):
    takeoff, wb = _quick_workbook(synthetic_plan, library, tmp_path)
    sheet = wb["Detail per element"]
    assert sheet.cell(row=3, column=11).value == "ASSUMPTIONS"
    rows = list(sheet.iter_rows(min_row=4, values_only=True))
    assumed = [(r[0], r[6], r[10]) for r in rows if r[4] == "measured + assumed"]
    assert assumed and all(r[2] for r in assumed)  # was only "measured + assumed", no names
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
        assert formula.startswith(
            "=SUMPRODUCT("
        )  # was a fixed number: edits in the detail were lost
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
    assert shapes["M"].length == pytest.approx(math.pi * 5)  # 15.71 m; was the 10 m chord
    assert shapes["D"].length == pytest.approx(math.pi * 10)  # circumference 31.42 m
    assert shapes["D"].area == pytest.approx(math.pi * 25)  # 78.54 m2; was 0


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
    assert sum(w.length for w in walls) == pytest.approx(100.0)  # was one point, 0 m
    assert sum(e.length for e in drawing.entities if e.layer == "PLANO") == pytest.approx(16.0)
    (door,) = [e for e in drawing.entities if isinstance(e, BlockInsert)]
    assert (door.layer, door.block, door.position) == ("PUERTAS", "DOOR-90", (102.0, 0.0))
    assert any("FLOOR-PLAN" in w and "measured by its contents" in w for w in drawing.warnings)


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
    # the electrical elements were dropped: only the top-scoring discipline was reported
    assert {"wall", "door", "light_fixture", "outlet"} <= set(inv.detected)
    assert {"wall_height", "load_schedule"} <= {m.data for m in inv.undeterminable}


def test_pasted_plan_with_a_wrong_header_is_measured(make_plan):
    def draw(doc, msp):  # drawn in metres, saved with the millimetre template
        plan = doc.blocks.new("FLOOR-PLAN")
        for i in range(5):
            plan.add_line((0, i * 4), (20, i * 4), dxfattribs={"layer": "MURO"})
        msp.add_blockref("FLOOR-PLAN", (0, 0), dxfattribs={"layer": "PLANO"})

    drawing = read_drawing(make_plan(draw, insunits=4))
    assert drawing.units.name == "metres" and drawing.units.inferred  # the block sets the extent
    walls = [e for e in drawing.entities if getattr(e, "layer", "") == "MURO"]
    assert sum(w.length for w in walls) == pytest.approx(100.0)  # was one 0.02 m insert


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
