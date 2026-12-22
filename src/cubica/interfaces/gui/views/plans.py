"""Step 1: the plans that were opened, how they were read, what the package lets you quantify
and the activity log."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from cubica.domain.wording import count
from cubica.interfaces.gui import presenters
from cubica.interfaces.gui.theme import (
    AMBER_DARK,
    CANVAS,
    DIM,
    GREEN_DARK,
    INK,
    LABEL,
    PAPER,
    RED_DARK,
    SMALL,
)
from cubica.interfaces.gui.views.base import View
from cubica.interfaces.gui.widgets import caption, card, report_text, strong
from cubica.interfaces.language import t

CARDS_PER_ROW = 3


class PlansView(View):
    title = "Plans"

    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, app)
        top = ttk.Frame(self, style="Canvas.TFrame")
        top.pack(fill="x", padx=28, pady=(22, 0))
        ttk.Label(top, text=t("Plans"), style="Heading.TLabel").pack(side="left")
        ttk.Button(top, text=t("Save the log…"), style="Light.TButton", command=app.save_text).pack(
            side="right"
        )
        ttk.Button(
            top, text=t("Open output folder"), style="Light.TButton", command=app.open_output_folder
        ).pack(side="right", padx=(0, 8))
        self.cards = tk.Frame(self, bg=CANVAS)
        self.cards.pack(fill="x", padx=28, pady=(14, 0))
        self.package = tk.Frame(self, bg=CANVAS)
        self.package.pack(fill="x", padx=28)
        ttk.Label(self, text=t("ACTIVITY"), style="Caption.TLabel").pack(
            anchor="w", padx=28, pady=(18, 6)
        )
        log = tk.Frame(self, bg=CANVAS)
        log.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        self.text = report_text(log)
        self.text.configure(height=8)

    def subtitle(self) -> str:
        plans = len(self.app.plans)
        if not plans:
            return "Open one or more DWG or DXF plans to start"
        return f"{count(plans, 'plan')} · {self.app.library_note()}"

    def refresh(self) -> None:
        self._fill_package()
        for child in self.cards.winfo_children():
            child.destroy()
        if not self.app.plans:
            empty = card(self.cards, padding=22)
            empty.pack(fill="x")
            strong(empty, "No plan yet").pack(anchor="w")
            tk.Label(
                empty,
                text=t(
                    "Add DWG or DXF plans: CUBICA reads them, recognises their layers and "
                    "asks only for what the plan does not give."
                ),
                bg=PAPER,
                fg=DIM,
                font=SMALL,
                anchor="w",
                justify="left",
                wraplength=640,
            ).pack(anchor="w", pady=(4, 10))
            ttk.Button(
                empty, text=t("Add plans…"), style="Action.TButton", command=self.app.open_plans
            ).pack(anchor="w")
            return
        for n, path in enumerate(self.app.plans):
            self._plan_card(path).grid(
                row=n // CARDS_PER_ROW,
                column=n % CARDS_PER_ROW,
                sticky="nsew",
                padx=(0, 12),
                pady=(0, 12),
            )
        for column in range(CARDS_PER_ROW):
            self.cards.columnconfigure(column, weight=1, uniform="plans")

    def _fill_package(self) -> None:
        """What the open plans let you quantify, in three columns; the full report is in the
        activity log."""
        for child in self.package.winfo_children():
            child.destroy()
        if self.app.inventory is None or not self.app.plans:
            return
        box = card(self.package, padding=14)
        box.pack(fill="x", pady=(2, 0))
        caption(box, f"The package · {self.app.inventory.discipline}").pack(anchor="w")
        columns = tk.Frame(box, bg=PAPER)
        columns.pack(fill="x", pady=(8, 0))
        tones = {"ok": GREEN_DARK, "warn": AMBER_DARK, "bad": RED_DARK}
        for n, column in enumerate(presenters.package_columns(self.app.inventory)):
            frame = tk.Frame(columns, bg=PAPER)
            frame.grid(row=0, column=n, sticky="nw", padx=(0 if n == 0 else 16, 0))
            columns.columnconfigure(n, weight=1, uniform="package")
            title = f"{t(column.title)} · {len(column.entries)}"
            tk.Label(frame, text=title, bg=PAPER, fg=tones[column.tone], font=LABEL).pack(
                anchor="w"
            )
            text = ", ".join(map(t, column.entries)) if column.entries else t("None")
            tk.Label(
                frame,
                text=text,
                bg=PAPER,
                fg=INK,
                font=SMALL,
                justify="left",
                anchor="w",
                wraplength=300,
            ).pack(anchor="w", pady=(2, 0))

    def _plan_card(self, path: str) -> tk.Frame:
        box = card(self.cards, padding=14)
        state = self.app.states.get(path)
        strong(box, Path(path).name).pack(anchor="w")
        if state is None:
            tk.Label(box, text=t("Reading…"), bg=PAPER, fg=DIM, font=SMALL).pack(anchor="w")
            return box
        inferred = state.drawing.units.inferred
        tk.Label(
            box,
            text=t(presenters.units_text(state.drawing)),
            bg=PAPER,
            fg=AMBER_DARK if inferred else GREEN_DARK,
            font=SMALL,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))
        tk.Label(
            box, text=t(presenters.plan_summary(state)), bg=PAPER, fg=INK, font=SMALL, anchor="w"
        ).pack(anchor="w")
        open_decisions = len(state.open_decisions)
        warnings = len(state.drawing.warnings)
        notes = []
        if open_decisions:
            notes.append(f"{count(open_decisions, 'decision')} to answer")
        if warnings:
            notes.append(count(warnings, "reading note"))
        if notes:
            caption(box, " · ".join(notes)).pack(anchor="w", pady=(6, 0))
        return box
