"""Step 1: the plans that were opened, how they were read, and the activity log."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

from cubica.interfaces.gui import presenters
from cubica.interfaces.gui.theme import AMBER_DARK, CANVAS, DIM, GREEN_DARK, INK, PAPER, SMALL
from cubica.interfaces.gui.views.base import View
from cubica.interfaces.gui.widgets import caption, card, report_text, strong

CARDS_PER_ROW = 3


class PlansView(View):
    title = "Plans"

    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, app)
        top = ttk.Frame(self, style="Canvas.TFrame")
        top.pack(fill="x", padx=28, pady=(22, 0))
        ttk.Label(top, text="Plans", style="Heading.TLabel").pack(side="left")
        ttk.Button(top, text="Save the log…", style="Light.TButton", command=app.save_text).pack(
            side="right"
        )
        ttk.Button(
            top, text="Open output folder", style="Light.TButton", command=app.open_output_folder
        ).pack(side="right", padx=(0, 8))
        self.cards = tk.Frame(self, bg=CANVAS)
        self.cards.pack(fill="x", padx=28, pady=(14, 0))
        ttk.Label(self, text="ACTIVITY", style="Caption.TLabel").pack(
            anchor="w", padx=28, pady=(18, 6)
        )
        log = tk.Frame(self, bg=CANVAS)
        log.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        self.text = report_text(log)

    def subtitle(self) -> str:
        count = len(self.app.plans)
        if not count:
            return "Open one or more DWG or DXF plans to start"
        return f"{count} plan(s) · {self.app.library_note()}"

    def refresh(self) -> None:
        for child in self.cards.winfo_children():
            child.destroy()
        if not self.app.plans:
            empty = card(self.cards, padding=22)
            empty.pack(fill="x")
            strong(empty, "No plan yet").pack(anchor="w")
            tk.Label(
                empty,
                text="Add DWG or DXF plans: CUBICA reads them, recognises their layers and "
                "asks only for what the plan does not give.",
                bg=PAPER,
                fg=DIM,
                font=SMALL,
                anchor="w",
                justify="left",
                wraplength=640,
            ).pack(anchor="w", pady=(4, 10))
            ttk.Button(
                empty, text="Add plans…", style="Action.TButton", command=self.app.open_plans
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

    def _plan_card(self, path: str) -> tk.Frame:
        box = card(self.cards, padding=14)
        state = self.app.states.get(path)
        strong(box, Path(path).name).pack(anchor="w")
        if state is None:
            tk.Label(box, text="Reading…", bg=PAPER, fg=DIM, font=SMALL).pack(anchor="w")
            return box
        inferred = state.drawing.units.inferred
        tk.Label(
            box,
            text=presenters.units_text(state.drawing),
            bg=PAPER,
            fg=AMBER_DARK if inferred else GREEN_DARK,
            font=SMALL,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))
        tk.Label(
            box, text=presenters.plan_summary(state), bg=PAPER, fg=INK, font=SMALL, anchor="w"
        ).pack(anchor="w")
        open_decisions = len(state.open_decisions)
        warnings = len(state.drawing.warnings)
        notes = []
        if open_decisions:
            notes.append(f"{open_decisions} decision(s) to answer")
        if warnings:
            notes.append(f"{warnings} reading note(s)")
        if notes:
            caption(box, " · ".join(notes)).pack(anchor="w", pady=(6, 0))
        return box
