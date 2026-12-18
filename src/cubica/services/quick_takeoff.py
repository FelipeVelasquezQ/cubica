"""Quick take-off: from plan files to line items, consolidated lines and points to review.

Shared by the desktop application and ``cubica takeoff``. Every plan is analysed with the answers
given to its decisions; an unanswered decision that changes a quantity becomes a point to review,
and the plan is measured as drawn.
"""

from __future__ import annotations

import datetime
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path, PurePath

from cubica.domain.diagnostics import RULES
from cubica.domain.engine import Assembly
from cubica.domain.models import Decision, LineItem, PlanAnalysis, QuickTakeoff
from cubica.domain.takeoff import build_line_items, consolidate
from cubica.infrastructure import dwg_converter
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.infrastructure.excel.workbooks import write_project_workbook
from cubica.services.plan_analysis import analyse_plan
from cubica.services.quantities import takeoff_from_line_items


def open_decision_warnings(decisions: Iterable[Decision]) -> list[str]:
    """One point to review per open decision that changes a quantity: until it is decided, the
    take-off measures the plan as drawn (a 400 m drawing leftover included)."""
    return [
        f"{d.layer}: {RULES[d.rule].title.lower()} ({d.detail}) is included in the quantities "
        f"as drawn, {d.impact_m:,.1f} m. Check it on the plan."
        for d in decisions
        if d.impact_m
    ]


def analyse_files(
    paths: Sequence[str],
    learned: dict[str, str] | None = None,
    notify: Callable[[str], None] | None = None,
) -> list[PlanAnalysis]:
    """Read and analyse DWG or DXF plans, converting DWG first. No decision is answered."""
    return [
        analyse_plan(path, read_drawing(path), learned)
        for path in dwg_converter.prepare(list(paths), notify)
    ]


def compute(
    plans: Sequence[PlanAnalysis],
    library: dict[str, Assembly],
    assumptions: dict[str, float] | None = None,
) -> QuickTakeoff:
    """Line items of every plan, consolidated, with the points to review.

    ``assumptions`` override the usual values; the rest keep the defaults, and every line that
    uses one names it.
    """
    items: list[LineItem] = []
    first: list[str] = []
    late: list[str] = []
    for plan in plans:
        plan_items, plan_warnings = build_line_items(plan.layers, library, assumptions)
        items += [replace(item, plan=plan.name) for item in plan_items]
        # what changes every quantity comes first: an inferred scale, then open decisions
        opening = plan.drawing.warnings + open_decision_warnings(plan.open_decisions)
        first += [f"{plan.name}: {w}" for w in opening]
        # what the user's own answers changed comes last: it was a conscious choice
        late += [f"{plan.name}: {w}" for w in plan_warnings + plan.notes]
    return QuickTakeoff(items, consolidate(items), first + late)


def write_workbook(
    takeoff: QuickTakeoff,
    library: dict[str, Assembly],
    plan_paths: Sequence[str],
    values: dict[str, float],
    target: str | Path,
    translate: Callable[[str], str] | None = None,
) -> int:
    """Write ``takeoff`` to the Excel workbook ``target``; return the consolidated item count.
    ``values`` are every assumption as used, listed on their own sheet; ``translate`` words the
    workbook in another language (see ``write_project_workbook``)."""
    project = {
        "name": "Quantities taken from the plans",
        "plans": ", ".join(PurePath(p).name for p in plan_paths),
        "date": datetime.date.today().isoformat(),
    }
    project_takeoff = takeoff_from_line_items(takeoff.items, library, project)
    _detail, count = write_project_workbook(
        project_takeoff, target, values, takeoff.warnings, translate
    )
    return count
