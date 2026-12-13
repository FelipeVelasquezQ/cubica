"""Shared workbook styles: one palette per workbook family, same building blocks."""

from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

FONT = "Arial"


class WorkbookStyle:
    def __init__(self, header: str, accent: str, band: str, border: str, title: str, alert: str):
        side = Side(style="thin", color=border)
        self.border = Border(left=side, right=side, top=side, bottom=side)
        self.header_fill = PatternFill("solid", fgColor=header)
        self.accent_fill = PatternFill("solid", fgColor=accent)
        self.band_fill = PatternFill("solid", fgColor=band)
        self.header_font = Font(name=FONT, bold=True, color="FFFFFF", size=10)
        self.bold = Font(name=FONT, bold=True, size=10)
        self.normal = Font(name=FONT, size=10)
        self.italic = Font(name=FONT, size=9, italic=True)
        self.alert = Font(name=FONT, size=9, bold=True, color=alert)
        self.input = Font(name=FONT, size=10, color="0000FF")
        self.title_color = title

    def title(self, size: int) -> Font:
        return Font(name=FONT, bold=True, size=size, color=self.title_color)

    def header(self, ws, row: int, columns: list[str], widths: list[int]) -> None:
        for i, (text, width) in enumerate(zip(columns, widths, strict=True), 1):
            cell = ws.cell(row=row, column=i, value=text)
            cell.font = self.header_font
            cell.fill = self.header_fill
            cell.border = self.border
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.row_dimensions[row].height = 30


MEASURED_ORIGINS = ("measured_on_plan", "measured")  # origins painted green: no assumption
PROJECT_STYLE = WorkbookStyle("1F3864", "FFFF00", "D9E2F3", "808080", "1F3864", "C00000")
MEASURED_FILL = PatternFill("solid", fgColor="E2EFDA")
