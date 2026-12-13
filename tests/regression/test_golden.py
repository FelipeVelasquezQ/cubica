"""Regression tests: freeze the numbers CUBICA computes.

They do not claim every number is right; they make sure refactoring does not change any of them
by accident. Intended changes regenerate the golden files with ``pytest --update-golden`` and
explain the numeric difference in the commit message.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import openpyxl
import pytest

from cubica.domain.takeoff import build_line_items, consolidate
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.infrastructure.excel.workbooks import write_project_workbook
from cubica.infrastructure.library_repository import load_library
from cubica.services import classification, diagnosis, inventory
from cubica.services.quantities import compute_project, takeoff_from_line_items

# --------------------------------------------------------------------------
# Parametric engine (library + example project)
# --------------------------------------------------------------------------


def test_engine_example_project(library, example_project, golden):
    rows = []
    for index, element in enumerate(example_project["elements"]):
        result = library[element["assembly"]].compute(
            element["parameters"], example_project["measurement_criteria"]
        )
        remap = element.get("cost_code_remap") or {}
        for code, q in result.items():
            rows.append(
                [index, q["value"], q["unit"], remap.get(code, q["cost_code"]), q["billable"]]
            )
    golden("engine_example_project", rows)


def test_engine_workbook(library, example_project, tmp_path, golden):
    out = tmp_path / "quantities.xlsx"
    detail, items = write_project_workbook(compute_project(example_project, library), out)
    wb = openpyxl.load_workbook(out)
    lines = list(wb["Detail per element"].iter_rows(min_row=4, values_only=True))
    totals = []
    for r in wb["Quantities"].iter_rows(min_row=4, values_only=True):
        if r[3] is None:
            continue
        assert r[3].startswith("=SUMPRODUCT(")  # totals are linked to the detail lines
        # what the formula adds: the detail lines of its cost code and unit
        added = sum(d[8] for d in lines if (d[5], d[7]) == (r[0], r[2]))
        totals.append([r[0], _excel_round(added)])
    golden("engine_workbook", {"detail_rows": detail, "items": items, "totals": totals})


def _excel_round(value: float) -> float:
    """Two decimals, halves away from zero, as Excel shows them (19.115 -> 19.12)."""
    return float(Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP))


# --------------------------------------------------------------------------
# Quick take-off pipeline (GUI) on the synthetic plan
# --------------------------------------------------------------------------


def _quick_takeoff(path, learned=None, assumptions=None):
    library = load_library()
    layers = classification.classify(read_drawing(path), learned or {})
    items, warnings = build_line_items(layers, library, assumptions)
    return layers, items, warnings, consolidate(items)


def test_quick_takeoff_synthetic(synthetic_plan, golden):
    layers, items, warnings, consolidated = _quick_takeoff(synthetic_plan)
    golden(
        "quick_takeoff_synthetic",
        {
            "layers": [
                [c.layer, c.entities, c.length, c.area, c.pieces, c.confidence] for c in layers
            ],
            "items": [
                [i.layer, i.cost_code, i.description, i.quantity, i.unit, len(i.assumptions)]
                for i in items
            ],
            "consolidated": [[c.quantity, c.unit] for c in consolidated],
            "warnings": warnings,
        },
    )


def test_quick_takeoff_workbook(synthetic_plan, library, tmp_path):
    _, items, warnings, _ = _quick_takeoff(synthetic_plan)
    takeoff = takeoff_from_line_items(items, library, {"name": "test"})
    out = tmp_path / "quick.xlsx"
    detail, consolidated = write_project_workbook(takeoff, out, {}, warnings)
    assert detail == len(items)
    assert consolidated == len(takeoff.items)
    assert openpyxl.load_workbook(out).sheetnames == [
        "Project",
        "Quantities",
        "Measurement criteria",
        "Detail per element",
        "Assumptions",
        "Review",
    ]


def test_diagnosis_synthetic(synthetic_plan, golden):
    result = diagnosis.analyze(read_drawing(synthetic_plan))
    golden(
        "diagnosis_synthetic",
        sorted([d.impact_m, len(d.detail) > 0] for d in result.decisions),
    )


def test_inventory_synthetic(synthetic_plan, golden):
    inv = inventory.build_inventory([inventory.summarize_plan(read_drawing(synthetic_plan))])
    golden(
        "inventory_synthetic",
        {
            "detected": len(inv.detected),
            "deduced": len(inv.deduced),
            "unknown": len(inv.undeterminable),
        },
    )


# --------------------------------------------------------------------------
# Sample plans (opt-in: CUBICA_SAMPLES_DIR)
# --------------------------------------------------------------------------


@pytest.mark.samples
def test_quick_takeoff_samples(sample_plans, golden):
    summary = {}
    for plan in sample_plans:
        layers, _items, warnings, consolidated = _quick_takeoff(plan)
        units = read_drawing(plan).units
        summary[plan.stem] = {
            "units": [units.declared, units.name],
            "layers": len(layers),
            "items": sorted(round(c.quantity, 2) for c in consolidated),
            "warnings": len(warnings),
        }
    golden("quick_takeoff_samples", summary)


@pytest.mark.samples
def test_analysis_samples(sample_plans, golden):
    summary = {}
    for plan in sample_plans:
        drawing = read_drawing(plan)
        decisions = diagnosis.analyze(drawing).decisions
        inv = inventory.build_inventory([inventory.summarize_plan(drawing)])
        summary[plan.stem] = [len(decisions), len(inv.detected), len(inv.deduced)]
    golden("analysis_samples", summary)
