"""The Excel workbook produced by CUBICA, from the CLI or the desktop application.

Sheets: Project, Quantities (consolidated by cost code, with unit price and total columns),
Measurement criteria, Detail per element (traceability) and, for take-offs read from plans,
Assumptions and Review.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font

from cubica import APP_NAME
from cubica.domain.models import ProjectTakeoff
from cubica.domain.tables import ASSUMPTIONS
from cubica.infrastructure.excel.styles import FONT, MEASURED_FILL, MEASURED_ORIGINS, PROJECT_STYLE


def write_project_workbook(
    takeoff: ProjectTakeoff,
    path: str | Path,
    assumptions: dict[str, float] | None = None,
    warnings: list[str] | None = None,
    translate: Callable[[str], str] | None = None,
) -> tuple[int, int]:
    """Write the project take-off. Returns ``(detail lines, consolidated items)``.

    ``assumptions`` adds a sheet with the values that are not on the plan (quick take-off);
    ``warnings`` adds a sheet with the points to review. ``translate`` receives every text the
    workbook shows (sheet names, headings, descriptions, warnings...) in English and returns
    the text to write; the default writes English.
    """
    t = translate or _same
    s = PROJECT_STYLE
    wb = openpyxl.Workbook()

    # Project
    ws = wb.active
    ws.title = t("Project")
    ws["A1"] = f"{APP_NAME} - {t('CONSTRUCTION QUANTITIES')}"
    ws["A1"].font = s.title(14)
    s.header(ws, 3, [t("FIELD"), t("VALUE")], [26, 60])
    for i, (key, value) in enumerate(takeoff.project.items(), 4):
        ws.cell(row=i, column=1, value=t(key.replace("_", " ").capitalize())).font = s.bold
        ws.cell(
            row=i, column=2, value=t(value) if isinstance(value, str) else value
        ).font = s.normal
        for j in (1, 2):
            ws.cell(row=i, column=j).border = s.border

    # Measurement criteria
    w2 = wb.create_sheet(t("Measurement criteria"))
    w2["A1"] = t("MEASUREMENT AND PAYMENT CRITERIA")
    w2["A1"].font = s.title(13)
    w2["A2"] = t(
        "Configured once per project and applied in cascade. They come from the tender "
        "documents or the contract, not from the plans."
    )
    w2["A2"].font = s.italic
    s.header(
        w2,
        4,
        [t("CODE"), t("CONTRACT DECISION"), t("VALUE APPLIED"), t("AFFECTS")],
        [26, 52, 20, 34],
    )
    for i, (criterion, value) in enumerate(takeoff.criteria, 5):
        w2.cell(row=i, column=1, value=criterion.code).font = s.normal
        w2.cell(row=i, column=2, value=t(criterion.question)).font = s.normal
        cell = w2.cell(row=i, column=3, value=t(value))
        cell.font = s.input
        cell.fill = s.accent_fill
        w2.cell(row=i, column=4, value=", ".join(criterion.affects)).font = s.italic
        for j in range(1, 5):
            w2.cell(row=i, column=j).border = s.border

    # Detail per element
    w3 = wb.create_sheet(t("Detail per element"))
    w3["A1"] = t("DETAIL PER ELEMENT - WITH TRACEABILITY")
    w3["A1"].font = s.title(13)
    s.header(
        w3,
        3,
        [
            t(text)
            for text in (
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
                "ASSUMPTIONS",
            )
        ],
        [24, 16, 9, 7, 18, 12, 40, 10, 14, 52, 30],
    )
    for i, line in enumerate(takeoff.detail, 4):
        values = (
            line.mark,
            line.assembly,
            line.plan,
            line.revision,
            t(line.origin),
            line.cost_code,
            t(line.description),
            line.unit,
            line.quantity,
            line.formula,
            ", ".join(t(name) for name in line.assumptions),
        )
        for j, value in enumerate(values, 1):
            cell = w3.cell(row=i, column=j, value=value)
            cell.border = s.border
            cell.font = s.italic if j >= 10 else s.normal
            if j == 9:
                cell.number_format = "#,##0.00"
        w3.cell(row=i, column=5).fill = (
            MEASURED_FILL if line.origin in MEASURED_ORIGINS else s.accent_fill
        )

    # Consolidated quantities
    w4 = wb.create_sheet(t("Quantities"), 1)
    w4["A1"] = t("CONSOLIDATED CONSTRUCTION QUANTITIES")
    w4["A1"].font = s.title(13)
    s.header(
        w4,
        3,
        [
            t(text)
            for text in ("COST CODE", "DESCRIPTION", "UNIT", "QUANTITY", "UNIT PRICE", "TOTAL")
        ],
        [14, 46, 10, 16, 18, 20],
    )
    # Each total adds its detail lines, so a correction made in the detail reaches the cost.
    last = max(len(takeoff.detail) + 3, 4)
    detail = {col: f"'{w3.title}'!${col}$4:${col}${last}" for col in "FGHI"}
    row = 4
    for item in takeoff.items:
        w4.cell(row=row, column=1, value=item.cost_code).font = s.normal
        w4.cell(row=row, column=2, value=t(item.description)).font = s.normal
        w4.cell(row=row, column=3, value=item.unit).font = s.normal
        # same key as the consolidation: cost code and unit, or description and unit if no code
        # exact text comparison: SUMIFS would read "12.1" and "12.10" as the same number
        match = (
            f"({detail['F']}=A{row})"
            if item.cost_code
            else (f'({detail["F"]}="")*({detail["G"]}=B{row})')
        )
        cell = w4.cell(
            row=row,
            column=4,
            value=f"=SUMPRODUCT({match}*({detail['H']}=C{row})*{detail['I']})",
        )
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
    w4.cell(row=row, column=2, value=t("DIRECT COST")).font = s.bold
    w4.cell(row=row, column=6, value=f"=SUM(F4:F{row - 1})").number_format = "$#,##0"
    for j in range(1, 7):
        w4.cell(row=row, column=j).fill = s.band_fill
        w4.cell(row=row, column=j).border = s.border
        w4.cell(row=row, column=j).font = s.bold
    w4.cell(
        row=row + 2,
        column=2,
        value=t(
            "Unit prices come from the cost item library. Every cost item must record its "
            "validity date and source."
        ),
    ).font = s.alert

    if assumptions is not None:
        _assumptions_sheet(wb, s, assumptions, t)
    if warnings:
        _review_sheet(wb, s, warnings, t)
    wb.save(path)
    return len(takeoff.detail), len(takeoff.items)


def _same(text: str) -> str:
    return text


def _assumptions_sheet(wb, s, assumptions: dict[str, float], t: Callable[[str], str]) -> None:
    ws = wb.create_sheet(t("Assumptions"))
    ws["A1"] = t("VALUES THAT ARE NOT ON THE PLAN")
    ws["A1"].font = s.title(13)
    ws["A2"] = t("Change them in the application if the project defines others.")
    ws["A2"].font = s.italic
    s.header(ws, 4, [t("CONCEPT"), t("VALUE"), t("UNIT"), t("SOURCE")], [28, 12, 8, 56])
    for i, (key, default) in enumerate(ASSUMPTIONS.items(), 5):
        ws.cell(row=i, column=1, value=t(key)).font = s.normal
        cell = ws.cell(row=i, column=2, value=assumptions.get(key, default.value))
        cell.number_format = "0.00"
        cell.fill = s.accent_fill
        cell.font = s.input
        ws.cell(row=i, column=3, value=default.unit).font = s.normal
        ws.cell(row=i, column=4, value=t(default.source)).font = s.italic
        for j in range(1, 5):
            ws.cell(row=i, column=j).border = s.border


def _review_sheet(wb, s, warnings: list[str], t: Callable[[str], str]) -> None:
    ws = wb.create_sheet(t("Review"))
    ws["A1"] = t("POINTS TO REVIEW")
    ws["A1"].font = Font(name=FONT, bold=True, size=13, color="C00000")
    s.header(ws, 3, [t("OBSERVATION")], [110])
    for i, text in enumerate(warnings, 4):
        cell = ws.cell(row=i, column=1, value=t(text))
        cell.font = s.normal
        cell.border = s.border
        cell.alignment = Alignment(wrap_text=True)
