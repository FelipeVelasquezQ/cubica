"""Step 3: the values the plan does not give. The ones this take-off uses come first, grouped by
discipline, with how many line items each one feeds; the others are folded away. A wrong value
is marked on its own field and nothing is saved."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cubica.domain.tables import ASSUMPTIONS
from cubica.interfaces.gui import presenters
from cubica.interfaces.gui.theme import (
    AMBER_DARK,
    AMBER_SOFT,
    CANVAS,
    DATA,
    DIM,
    INK,
    PAPER,
    RED_DARK,
    RED_SOFT,
    SMALL,
)
from cubica.interfaces.gui.views.base import View
from cubica.interfaces.gui.widgets import ScrolledFrame, caption, card

COLUMNS = ("Value", "Your value", "", "Usual value and source", "Used by")
COLUMN_WIDTHS = (260, 130, 30, 360, 120)


class ValuesView(View):
    title = "Values not on the plan"

    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, app)
        self.fields: dict[str, tuple[ttk.Entry, tk.Label]] = {}
        self.to_confirm: list[str] = []
        self._show_unused = False
        area = ScrolledFrame(self)
        area.pack(fill="both", expand=True)
        body = tk.Frame(area.inner, bg=CANVAS)
        body.pack(fill="x", padx=48, pady=(22, 28))

        top = tk.Frame(body, bg=CANVAS)
        top.pack(fill="x")
        ttk.Label(top, text="Values this plan does not give", style="Heading.TLabel").pack(
            side="left"
        )
        self.btn_save = ttk.Button(
            top, text="Save and compute", style="Action.TButton", command=self.save
        )
        self.btn_save.pack(side="right")
        self.btn_usual = ttk.Button(
            top, text="Usual values", style="Light.TButton", command=self.usual_values
        )
        self.btn_usual.pack(side="right", padx=(0, 8))
        ttk.Label(
            body,
            text="Each one is named on every line item that uses it, in the application and in "
            "the workbook. Change a value and the quantities are computed again; nothing "
            "exported keeps the old value.",
            style="Dim.TLabel",
            wraplength=760,
            justify="left",
        ).pack(anchor="w", pady=(4, 12))
        self.banner = tk.Label(body, font=SMALL, anchor="w", justify="left", padx=14, pady=9)
        self.groups = tk.Frame(body, bg=CANVAS)
        self.groups.pack(fill="x")
        self.toggle = ttk.Button(body, style="Light.TButton", command=self._toggle_unused)
        self.toggle.pack(anchor="w", pady=(14, 0))
        self.unused = tk.Frame(body, bg=CANVAS)
        self.unused.pack(fill="x")

    # ------------------------------------------------------------------
    def subtitle(self) -> str:
        used = len(self.app.used_values())
        return f"{used} used by this take-off · {len(ASSUMPTIONS) - used} others available"

    def ask(self, keys: list[str]) -> None:
        """Show the view asking to confirm ``keys`` before computing."""
        self.to_confirm = list(keys)
        self.refresh()
        self._say(
            f"{len(keys)} value(s) of this take-off are not on the plan: confirm each one or "
            f"change it, then Save and compute.",
            AMBER_SOFT,
            AMBER_DARK,
        )

    def refresh(self) -> None:
        self._say(None)
        for frame in (self.groups, self.unused):
            for child in frame.winfo_children():
                child.destroy()
        self.fields = {}
        used = self.app.used_values()
        items = self.app.value_items()
        counts = presenters.usage(items)
        layers = [x for state in self.app.analysed() for x in state.layers]
        for discipline, keys in presenters.values_by_discipline(used, items, layers):
            self._group(self.groups, f"{discipline} · used by this take-off", keys, counts)
        others = [key for key in ASSUMPTIONS if key not in used]
        if others:
            self._group(self.unused, "Not used by these plans", others, counts)
        which = "this plan" if len(self.app.plans) == 1 else "these plans"
        arrow = "▾" if self._show_unused else "▸"
        self.toggle.config(text=f"{arrow} {len(others)} value(s) not used by {which}")
        if self._show_unused:
            self.unused.pack(fill="x")
        else:
            self.unused.pack_forget()
        if not used and not self.app.plans:
            tk.Label(
                self.groups,
                text="Open a plan to see which of these values its take-off uses.",
                bg=CANVAS,
                fg=DIM,
                font=SMALL,
            ).pack(anchor="w")

    def set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.btn_save.config(state=state)
        self.btn_usual.config(state=state)

    # ------------------------------------------------------------------
    def _group(self, parent: tk.Frame, title: str, keys: list[str], counts) -> None:
        tk.Label(parent, text=title, bg=CANVAS, fg=DIM, font=("Segoe UI Semibold", 11)).pack(
            anchor="w", pady=(14, 6)
        )
        box = card(parent, padding=0)
        box.pack(fill="x")
        for column, width in enumerate(COLUMN_WIDTHS):  # the same columns in every group
            box.columnconfigure(column, minsize=width, weight=int(column == 3))
        for column, text in enumerate(COLUMNS):
            caption(box, text).grid(row=0, column=column, sticky="w", padx=14, pady=(10, 8))
        values = self.app.values()
        for row, key in enumerate(keys, 1):
            default = ASSUMPTIONS[key]
            name = tk.Frame(box, bg=PAPER)
            name.grid(row=row, column=0, sticky="w", padx=14, pady=6)
            tk.Label(
                name, text=presenters.assumption_label(key), bg=PAPER, fg=INK, font=SMALL
            ).pack(side="left")
            if key in self.to_confirm and key not in self.app.assumptions:
                tk.Label(
                    name, text="to confirm", bg=AMBER_SOFT, fg=AMBER_DARK, font=SMALL, padx=6
                ).pack(side="left", padx=(8, 0))
            cell = tk.Frame(box, bg=PAPER)
            cell.grid(row=row, column=1, sticky="w", padx=14, pady=6)
            entry = ttk.Entry(cell, width=9, font=DATA, style="Value.TEntry")
            entry.insert(0, presenters.number_text(values[key], default.unit))
            entry.pack(anchor="w")
            error = tk.Label(cell, bg=PAPER, fg=RED_DARK, font=SMALL)
            tk.Label(box, text=default.unit, bg=PAPER, fg=DIM, font=SMALL).grid(
                row=row, column=2, sticky="w"
            )
            tk.Label(box, text=presenters.usual_value(key), bg=PAPER, fg=DIM, font=SMALL).grid(
                row=row, column=3, sticky="w", padx=14
            )
            used_by = counts.get(key, 0)
            tk.Label(
                box,
                text=f"{used_by} line item(s)" if used_by else "—",
                bg=PAPER,
                fg=INK if used_by else DIM,
                font=SMALL,
            ).grid(row=row, column=4, sticky="w", padx=14)
            entry.bind("<Return>", lambda _e: self.save())
            self.fields[key] = (entry, error)

    def _toggle_unused(self) -> None:
        self._show_unused = not self._show_unused
        self.refresh()

    def _say(self, text: str | None, background: str = RED_SOFT, colour: str = RED_DARK) -> None:
        if not text:
            self.banner.pack_forget()
            return
        self.banner.config(text=text, bg=background, fg=colour)
        self.banner.pack(fill="x", pady=(0, 8), before=self.groups)

    # ------------------------------------------------------------------
    def read(self) -> dict[str, float] | None:
        """Every value typed, or None after marking each wrong field (nothing is kept)."""
        values: dict[str, float] = {}
        wrong: list[str] = []
        for key, (entry, error) in self.fields.items():
            unit = ASSUMPTIONS[key].unit
            value = presenters.parse_value(entry.get(), unit)
            if value is None:
                entry.config(style="Invalid.TEntry")
                error.config(text=presenters.value_rule(unit).capitalize())
                error.pack(anchor="w")
                wrong.append(key)
                continue
            entry.config(style="Value.TEntry")
            error.pack_forget()
            values[key] = value
        if wrong:
            first = wrong[0]
            rule = presenters.value_rule(ASSUMPTIONS[first].unit)
            self._say(
                f"{presenters.assumption_label(first)} must be a number {rule}; got "
                f"'{self.fields[first][0].get()}'. Nothing was saved."
            )
            self.fields[first][0].focus_set()
            return None
        return values

    def save(self) -> None:
        values = self.read()
        if values is None:
            return
        self.to_confirm = []
        self.app.save_values(values)

    def usual_values(self) -> None:
        for key, (entry, _error) in self.fields.items():
            default = ASSUMPTIONS[key]
            entry.delete(0, "end")
            entry.insert(0, presenters.number_text(default.value, default.unit))
