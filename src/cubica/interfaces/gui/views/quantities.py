"""Step 4: the quantities. Figures at a glance, a table grouped by chapter with the origin of
every line, the trace of the selected line (what was measured, which values were assumed, the
formula) and the points to review, most important first."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cubica.domain.models import ConsolidatedLine, LineItem
from cubica.domain.wording import count
from cubica.interfaces.gui import presenters
from cubica.interfaces.gui.styles import ui_scale
from cubica.interfaces.gui.theme import (
    AMBER_DARK,
    AMBER_SOFT,
    CANVAS,
    DATA,
    DIM,
    GRID,
    INK,
    PAPER,
    PAPER_2,
    RED_DARK,
    SMALL,
)
from cubica.interfaces.gui.views.base import View
from cubica.interfaces.gui.widgets import (
    KpiTile,
    ScrolledFrame,
    caption,
    card,
    fit_column,
    strong,
    table,
)
from cubica.interfaces.language import t
from cubica.services.classification import CONFIDENT_SCORE

REVIEW_SHOWN = 4
FILTERS = (("all", "All"), ("assumed", "Assumed"), ("measured", "Measured"))
PANEL_WIDTH = 330
WRAP = PANEL_WIDTH - 48


class QuantitiesView(View):
    title = "Quantities"

    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, app)
        self.lines: list[ConsolidatedLine] = []
        self.items: list[LineItem] = []
        self.warnings: list[str] = []
        self._flagged: set[int] = set()
        self.origin = "all"
        self.query = tk.StringVar()
        self.query.trace_add("write", lambda *_a: self._fill_table())

        panel = ScrolledFrame(self)
        panel.configure(width=int(PANEL_WIDTH * ui_scale(self)))
        panel.pack(side="right", fill="y", pady=(22, 0))
        panel.pack_propagate(False)
        self.trace_box = tk.Frame(panel.inner, bg=CANVAS)
        self.trace_box.pack(fill="x", padx=(0, 16))
        self.review_box = tk.Frame(panel.inner, bg=CANVAS)
        self.review_box.pack(fill="x", padx=(0, 16), pady=(16, 0))

        main = tk.Frame(self, bg=CANVAS)
        main.pack(side="left", fill="both", expand=True, padx=(28, 16), pady=(22, 20))
        tiles = tk.Frame(main, bg=CANVAS)
        tiles.pack(fill="x")
        self.tiles = {
            key: KpiTile(tiles, text)
            for key, text in (
                ("lines", "line items"),
                ("measured", "measured only"),
                ("assumed", "assumed"),
                ("review", "to review"),
            )
        }
        for n, tile in enumerate(self.tiles.values()):
            tile.grid(row=0, column=n, sticky="nsew", padx=(0 if n == 0 else 10, 0))
            tiles.columnconfigure(n, weight=1, uniform="tiles")

        bar = tk.Frame(main, bg=CANVAS)
        bar.pack(fill="x", pady=(14, 10))
        self.filters: dict[str, ttk.Button] = {}
        for key, text in FILTERS:
            button = ttk.Button(bar, text=text, command=lambda k=key: self.filter(k))
            button.pack(side="left", padx=(0, 6))
            self.filters[key] = button
        ttk.Label(bar, text=t("Search"), style="Dim.TLabel").pack(side="left", padx=(14, 6))
        ttk.Entry(bar, textvariable=self.query, width=22).pack(side="left")

        box = card(main, padding=0)
        box.pack(fill="both", expand=True)
        self.table = table(
            box,
            [
                ("code", "Code", 82, "w"),
                ("description", "Description", 260, "w"),
                ("unit", "Unit", 52, "center"),
                ("quantity", "Quantity", 104, "e"),
                ("origin", "Origin", 104, "w"),
                ("layer", "Layer", 130, "w"),
            ],
            height=16,
        )
        self.table.tag_configure("chapter", background=PAPER_2, font=("Segoe UI Semibold", 10))
        self.table.tag_configure("flag", foreground=RED_DARK)
        self.table.bind("<<TreeviewSelect>>", lambda _e: self._trace_selected())
        self.empty = ttk.Label(
            main,
            text=t("Compute the quantities to see them here."),
            style="Dim.TLabel",
        )
        self.filter("all")

    def subtitle(self) -> str:
        if not self.lines:
            return "Not computed yet"
        plans = len({i.plan for i in self.items})
        lines = count(len(self.lines), "line item")
        return f"{lines} · {count(plans, 'plan')} · {self.app.library_note()}"

    def show(self, lines: list[ConsolidatedLine], items: list[LineItem], warnings: list[str]):
        self.lines, self.items, self.warnings = lines, items, warnings
        self._flagged = presenters.flagged_lines(lines, items)
        figures = presenters.figures(lines, warnings)
        for key, tone in (
            ("lines", ""),
            ("measured", "ok"),
            ("assumed", "warn"),
            ("review", "bad"),
        ):
            value = getattr(figures, key)
            self.tiles[key].set(str(value) if lines else "—", tone=tone if value else "")
        counts = {"all": figures.lines, "assumed": figures.assumed, "measured": figures.measured}
        for key, text in FILTERS:
            self.filters[key].config(text=f"{t(text)} {counts[key]}")
        self._fill_table()
        self._fill_review()

    def clear(self) -> None:
        self.show([], [], [])

    def filter(self, origin: str) -> None:
        self.origin = origin
        for key, button in self.filters.items():
            button.config(style="Chosen.TButton" if key == origin else "Light.TButton")
        self._fill_table()

    def _fill_table(self) -> None:
        tree = self.table
        tree.delete(*tree.get_children())
        if not self.lines:
            self.empty.pack(anchor="w", pady=(10, 0))
            self._trace(None)
            return
        self.empty.pack_forget()
        query = self.query.get()
        first = None
        for chapter, lines in presenters.by_chapter(self.lines, self.items, self.app.library):
            shown = [x for x in lines if presenters.matches(x, query, self.origin)]
            if not shown:
                continue
            tree.insert("", "end", values=("", t(chapter), "", "", "", ""), tags=("chapter",))
            for line in shown:
                n = self.lines.index(line)
                flagged = n in self._flagged
                row = tree.insert(
                    "",
                    "end",
                    iid=f"line:{n}",
                    values=(
                        line.cost_code or "—",
                        t(line.description)
                        + (" · " + t("may be counted twice") if flagged else ""),
                        line.unit,
                        f"{line.quantity:,.2f}",
                        t(presenters.origin_label(line)),
                        ", ".join(line.layers),
                    ),
                    tags=("flag",) if flagged else (),
                )
                first = first or row
        layers = [", ".join(line.layers) for line in self.lines]
        fit_column(tree, "layer", layers, minimum=130, maximum=280)
        if first:
            tree.selection_set(first)
            tree.yview_moveto(0)  # the chapter heading above the first line stays in view
        else:
            self._trace(None)

    def _trace_selected(self) -> None:
        selected = self.table.selection()
        if selected and selected[0].startswith("line:"):
            self._trace(self.lines[int(selected[0].split(":")[1])])

    def _trace(self, line: ConsolidatedLine | None) -> None:
        """The selected line: where its quantity comes from."""
        top = self.trace_box
        for child in top.winfo_children():
            child.destroy()
        if line is None:
            return
        ttk.Label(
            top,
            text=f"{t('SELECTED LINE')} · {line.cost_code or t('no cost code')}",
            style="Caption.TLabel",
        ).pack(anchor="w")
        tk.Label(
            top,
            text=t(line.description),
            bg=CANVAS,
            fg=INK,
            font=("Segoe UI Semibold", 12),
            wraplength=WRAP,
            justify="left",
        ).pack(anchor="w", pady=(2, 0))
        tk.Label(
            top,
            text=f"{line.quantity:,.2f} {line.unit}",
            bg=CANVAS,
            fg=INK,
            font=("Consolas", 18),
        ).pack(anchor="w", pady=(0, 10))

        sources = presenters.contributing_items(line, self.items)
        symbols = presenters.symbol_names(self.app.library, {i.assembly for i in sources})
        measured = card(top, padding=12)
        measured.pack(fill="x")
        strong(measured, "Measured on the plan").pack(anchor="w")
        layers = {x.layer: x for s in self.app.analysed() for x in s.layers}
        for name in line.layers:
            layer = layers.get(name)
            text = f"Layer {name} · {presenters.found_on_plan(layer)}" if layer else f"Layer {name}"
            tk.Label(
                measured, text=text, bg=PAPER, fg=INK, font=SMALL, wraplength=WRAP, justify="left"
            ).pack(anchor="w", pady=(4, 0))
            if layer:
                how = presenters.evidence_strength(layer, CONFIDENT_SCORE)
                tk.Label(
                    measured,
                    text=t(
                        f"Recognised as {presenters.concept_label(layer.concept).lower()} · {how}"
                    ),
                    bg=PAPER,
                    fg=DIM,
                    font=SMALL,
                    wraplength=WRAP,
                    justify="left",
                ).pack(anchor="w")

        if line.assumptions:
            values = self.app.values()
            assumed = card(top, padding=12)
            assumed.pack(fill="x", pady=(10, 0))
            strong(assumed, "Assumed values").pack(anchor="w")
            grid = tk.Frame(assumed, bg=PAPER)
            grid.pack(fill="x", pady=(4, 0))
            grid.columnconfigure(0, weight=1)
            for row, key in enumerate(line.assumptions):
                name, value = presenters.assumption_entry(key, values, symbols)
                tk.Label(
                    grid,
                    text=t(name),
                    bg=PAPER,
                    fg=INK,
                    font=SMALL,
                    wraplength=WRAP - 110,
                    justify="left",
                ).grid(row=row, column=0, sticky="w", pady=(0, 2))
                tk.Label(grid, text=t(value), bg=PAPER, fg=INK, font=DATA).grid(
                    row=row, column=1, sticky="ne", padx=(8, 0)
                )
            ttk.Button(
                assumed,
                text=t("Change values"),
                style="Link.TButton",
                command=lambda: self.app.show_view("values"),
            ).pack(anchor="w", pady=(6, 0))

        formulas = list(dict.fromkeys(i.formula for i in sources if i.formula))[:3]
        if formulas:
            box = tk.Frame(
                top, bg=PAPER_2, padx=10, pady=8, highlightthickness=1, highlightbackground=GRID
            )
            box.pack(fill="x", pady=(10, 0))
            tk.Label(
                box,
                text="\n".join(formulas),
                bg=PAPER_2,
                fg=INK,
                font=("Consolas", 10),
                wraplength=WRAP - 20,
                justify="left",
                anchor="w",
            ).pack(anchor="w")
            legend = tk.Frame(box, bg=PAPER_2)
            legend.pack(fill="x", pady=(6, 0))
            for row, (symbol, name) in enumerate(presenters.formula_legend(formulas, symbols)):
                tk.Label(legend, text=symbol, bg=PAPER_2, fg=DIM, font=("Consolas", 9)).grid(
                    row=row, column=0, sticky="nw"
                )
                tk.Label(
                    legend,
                    text=t(name),
                    bg=PAPER_2,
                    fg=DIM,
                    font=SMALL,
                    wraplength=WRAP - 150,
                    justify="left",
                ).grid(row=row, column=1, sticky="w", padx=(8, 0))

    def _fill_review(self) -> None:
        box = self.review_box
        for child in box.winfo_children():
            child.destroy()
        if not self.warnings:
            return
        caption(box, f"Points to review · {len(self.warnings)}", background=CANVAS).pack(
            anchor="w", pady=(0, 6)
        )
        for warning in self.warnings[:REVIEW_SHOWN]:
            subject, text = presenters.review_point(t(warning))
            background = AMBER_SOFT
            point = tk.Frame(box, bg=background, padx=10, pady=8)
            point.pack(fill="x", pady=(0, 6))
            if subject:
                tk.Label(
                    point,
                    text=subject,
                    bg=background,
                    fg=AMBER_DARK,
                    font=("Segoe UI Semibold", 10),
                    wraplength=WRAP - 20,
                    justify="left",
                ).pack(anchor="w")
            tk.Label(
                point,
                text=text,
                bg=background,
                fg=INK,
                font=SMALL,
                wraplength=WRAP - 20,
                justify="left",
            ).pack(anchor="w")
        rest = len(self.warnings) - REVIEW_SHOWN
        if rest > 0:
            tk.Label(
                box,
                text=f"{rest} " + t("more · all listed in the Review sheet of the workbook"),
                bg=CANVAS,
                fg=DIM,
                font=SMALL,
            ).pack(anchor="w")
