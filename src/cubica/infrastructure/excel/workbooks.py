"""Excel workbooks produced by CUBICA.

* :func:`write_project_workbook` - full take-off of a project package (parametric engine).
* :func:`write_quick_takeoff_workbook` - quantities read straight from the plans (GUI).
"""

from __future__ import annotations

from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font

from cubica import APP_NAME
from cubica.domain.models import ConsolidatedLine, ProjectTakeoff
from cubica.domain.tables import ASSUMPTIONS
from cubica.infrastructure.excel.styles import FONT, MEASURED_FILL, PROJECT_STYLE, QUICK_STYLE


def write_project_workbook(takeoff: ProjectTakeoff, path: str | Path) -> tuple[int, int]:
    """Write the project take-off. Returns ``(detail lines, consolidated items)``."""
    s = PROJECT_STYLE
    wb = openpyxl.Workbook()

    # ---- Project -------------------------------------------------------
    ws = wb.active
    ws.title = "Project"
    ws["A1"] = f"{APP_NAME} - CONSTRUCTION QUANTITIES"
    ws["A1"].font = s.title(14)
    s.header(ws, 3, ["FIELD", "VALUE"], [26, 60])
    for i, (key, value) in enumerate(takeoff.project.items(), 4):
        ws.cell(row=i, column=1, value=key.replace("_", " ").capitalize()).font = s.bold
        ws.cell(row=i, column=2, value=value).font = s.normal
        for j in (1, 2):
            ws.cell(row=i, column=j).border = s.border

    # ---- Measurement criteria ------------------------------------------
    w2 = wb.create_sheet("Measurement criteria")
    w2["A1"] = "MEASUREMENT AND PAYMENT CRITERIA"
    w2["A1"].font = s.title(13)
    w2["A2"] = (
        "Configured once per project and applied in cascade. They come from the tender "
        "documents or the contract, not from the plans."
    )
    w2["A2"].font = s.italic
    s.header(w2, 4, ["CODE", "CONTRACT DECISION", "VALUE APPLIED", "AFFECTS"], [26, 52, 20, 34])
    for i, (criterion, value) in enumerate(takeoff.criteria, 5):
        w2.cell(row=i, column=1, value=criterion.code).font = s.normal
        w2.cell(row=i, column=2, value=criterion.question).font = s.normal
        cell = w2.cell(row=i, column=3, value=value)
        cell.font = s.input
        cell.fill = s.accent_fill
        w2.cell(row=i, column=4, value=", ".join(criterion.affects)).font = s.italic
        for j in range(1, 5):
            w2.cell(row=i, column=j).border = s.border

    # ---- Detail per element --------------------------------------------
    w3 = wb.create_sheet("Detail per element")
    w3["A1"] = "DETAIL PER ELEMENT - WITH TRACEABILITY"
    w3["A1"].font = s.title(13)
    s.header(
        w3,
        3,
        [
            "MARK",
            "ASSEMBLY",
            "PLAN",
            "REV.",
            "ORIGIN",
            "COST CODE",
            "DESCRIPTION",
            "UNIT",
            "QUANTITY",
            "FORMULA APPLIED",
        ],
        [24, 16, 9, 7, 18, 12, 40, 10, 14, 52],
    )
    for i, line in enumerate(takeoff.detail, 4):
        values = (
            line.mark,
            line.assembly,
            line.plan,
            line.revision,
            line.origin,
            line.cost_code,
            line.description,
            line.unit,
            line.quantity,
            line.formula,
        )
        for j, value in enumerate(values, 1):
            cell = w3.cell(row=i, column=j, value=value)
            cell.border = s.border
            cell.font = s.italic if j == 10 else s.normal
            if j == 9:
                cell.number_format = "#,##0.00"
        w3.cell(row=i, column=5).fill = (
            MEASURED_FILL if line.origin == "measured_on_plan" else s.accent_fill
        )

    # ---- Consolidated quantities ---------------------------------------
    w4 = wb.create_sheet("Quantities", 1)
    w4["A1"] = "CONSOLIDATED CONSTRUCTION QUANTITIES"
    w4["A1"].font = s.title(13)
    s.header(
        w4,
        3,
        ["COST CODE", "DESCRIPTION", "UNIT", "QUANTITY", "UNIT PRICE", "TOTAL"],
        [14, 46, 10, 16, 18, 20],
    )
    row = 4
    for item in takeoff.items:
        w4.cell(row=row, column=1, value=item.cost_code).font = s.normal
        w4.cell(row=row, column=2, value=item.description).font = s.normal
        w4.cell(row=row, column=3, value=item.unit).font = s.normal
        cell = w4.cell(row=row, column=4, value=item.quantity)
        cell.number_format = "#,##0.00"
        cell.font = s.normal
        price = w4.cell(row=row, column=5, value=0)
        price.number_format = "$#,##0"
        price.fill = s.accent_fill
        price.font = s.input
        w4.cell(row=row, column=6, value=f"=D{row}*E{row}").number_format = "$#,##0"
        for j in range(1, 7):
            w4.cell(row=row, column=j).border = s.border
        row += 1
    w4.cell(row=row, column=2, value="DIRECT COST").font = s.bold
    w4.cell(row=row, column=6, value=f"=SUM(F4:F{row - 1})").number_format = "$#,##0"
    for j in range(1, 7):
        w4.cell(row=row, column=j).fill = s.band_fill
        w4.cell(row=row, column=j).border = s.border
        w4.cell(row=row, column=j).font = s.bold
    w4.cell(
        row=row + 2,
        column=2,
        value="Unit prices come from the cost item library. Every cost item must record its "
        "validity date and source.",
    ).font = s.alert

    wb.save(path)
    return len(takeoff.detail), len(takeoff.items)


def write_quick_takeoff_workbook(
    consolidated: list[ConsolidatedLine],
    warnings: list[str],
    assumptions: dict,
    path: str | Path,
    project: str = "",
) -> int:
    """Write the quantities computed from the plans plus their assumptions and warnings."""
    s = QUICK_STYLE
    wb = openpyxl.Workbook()

    ws = wb.active
    ws.title = "Quantities"
    ws["A1"] = "CONSTRUCTION QUANTITIES"
    ws["A1"].font = s.title(14)
    ws["A2"] = project or "Taken from the design drawings"
    ws["A2"].font = s.italic
    s.header(
        ws, 4, ["DESCRIPTION", "UNIT", "QUANTITY", "ORIGIN", "DRAWING LAYERS"], [42, 8, 14, 26, 46]
    )
    row = 5
    for item in consolidated:
        ws.cell(row=row, column=1, value=item.description).font = s.normal
        ws.cell(row=row, column=2, value=item.unit).font = s.normal
        cell = ws.cell(row=row, column=3, value=item.quantity)
        cell.number_format = "#,##0.00"
        cell.font = s.normal
        origin = (
            "measured on the plan"
            if not item.assumptions
            else "assumes: " + ", ".join(item.assumptions)
        )
        origin_cell = ws.cell(row=row, column=4, value=origin)
        origin_cell.font = s.italic
        if item.assumptions:
            origin_cell.fill = s.accent_fill
        ws.cell(row=row, column=5, value=", ".join(item.layers)).font = s.italic
        for j in range(1, 6):
            ws.cell(row=row, column=j).border = s.border
        row += 1
    ws.cell(
        row=row + 1,
        column=1,
        value="Highlighted rows depend on a value that is not on the plan. "
        "Review it in the Assumptions sheet before pricing.",
    ).font = s.alert

    w2 = wb.create_sheet("Assumptions")
    w2["A1"] = "VALUES THAT ARE NOT ON THE PLAN"
    w2["A1"].font = s.title(13)
    w2["A2"] = "Change them if the project defines others. Quantities are recomputed."
    w2["A2"].font = s.italic
    s.header(w2, 4, ["CONCEPT", "VALUE", "UNIT", "SOURCE"], [28, 12, 8, 56])
    for i, (key, default) in enumerate(ASSUMPTIONS.items(), 5):
        w2.cell(row=i, column=1, value=key).font = s.normal
        cell = w2.cell(row=i, column=2, value=assumptions.get(key, default.value))
        cell.number_format = "0.00"
        cell.fill = s.accent_fill
        cell.font = s.input
        w2.cell(row=i, column=3, value=default.unit).font = s.normal
        w2.cell(row=i, column=4, value=default.source).font = s.italic
        for j in range(1, 5):
            w2.cell(row=i, column=j).border = s.border

    if warnings:
        w3 = wb.create_sheet("Review")
        w3["A1"] = "POINTS TO REVIEW"
        w3["A1"].font = Font(name=FONT, bold=True, size=13, color="B3382C")
        s.header(w3, 3, ["OBSERVATION"], [104])
        for i, text in enumerate(warnings, 4):
            cell = w3.cell(row=i, column=1, value=text)
            cell.font = s.normal
            cell.border = s.border
            cell.alignment = Alignment(wrap_text=True)

    wb.save(path)
    return len(consolidated)
