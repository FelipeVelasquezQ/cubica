"""Step 2: what is on the plan. Recognised layers with their evidence, confirmation in place,
the decisions to answer before measuring, and a preview of the plan coloured by concept."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cubica.domain.diagnostics import RULES
from cubica.domain.models import BlockInsert, Decision, PlanAnalysis, Shape
from cubica.domain.vocabulary import CONCEPT_PATTERNS, IGNORE_CONCEPT
from cubica.domain.wording import count
from cubica.interfaces.gui import presenters
from cubica.interfaces.gui.styles import ui_scale
from cubica.interfaces.gui.theme import (
    AMBER_SOFT,
    CANVAS,
    DIM,
    GREEN_SOFT,
    GRID,
    INK,
    PAPER,
    PAPER_2,
    SMALL,
)
from cubica.interfaces.gui.views.base import View
from cubica.interfaces.gui.widgets import ScrolledFrame, caption, card, fit_column, strong, table
from cubica.interfaces.language import t
from cubica.services.classification import CONFIDENT_SCORE

CONCEPT_COLOURS = ["#E09B2D", "#3FA96B", "#5B84C4", "#9C6ADE", "#C98A64", "#2C9CA8", "#D9584A"]
MAX_PREVIEW_ENTITIES = 5000
PREVIEW_HEIGHT = 230
PREVIEW_MARGIN = 12
LEGEND_COLUMNS = 3
SIDE_WIDTH = 350


class LayersView(View):
    title = "What is on the plan"

    def __init__(self, parent: tk.Misc, app) -> None:
        super().__init__(parent, app)
        self.answers: dict[str, str] = {}  # layer name -> concept, not saved yet
        self._rows: dict[str, tuple[PlanAnalysis, str]] = {}  # row id -> (plan, layer)
        self._decision_buttons: list[ttk.Button] = []
        labels = [presenters.concept_label(c) for c in sorted(CONCEPT_PATTERNS)]
        self._concepts = dict(zip(labels, sorted(CONCEPT_PATTERNS), strict=True))
        self._concepts["Not quantified (ignore)"] = IGNORE_CONCEPT

        side = ScrolledFrame(self)
        side.configure(width=int(SIDE_WIDTH * ui_scale(self)))
        side.pack(side="left", fill="y", padx=(28, 0), pady=22)
        side.pack_propagate(False)
        preview = card(side.inner, padding=12)
        preview.pack(fill="x", padx=(0, 12))
        self.preview_title = caption(preview, "Plan")
        self.preview_title.pack(anchor="w")
        self.preview = tk.Canvas(preview, height=PREVIEW_HEIGHT, bg=PAPER, highlightthickness=0)
        self.preview.pack(fill="x", pady=(6, 6))
        self.preview.bind("<Configure>", lambda _e: self._draw_preview())
        self.legend = tk.Frame(preview, bg=PAPER)
        self.legend.pack(fill="x")
        self.decisions = card(side.inner, padding=14)
        self.decisions.pack(fill="x", padx=(0, 12), pady=(12, 0))

        main = tk.Frame(self, bg=CANVAS)
        main.pack(side="left", fill="both", expand=True, padx=(16, 28), pady=22)
        head = tk.Frame(main, bg=CANVAS)
        head.pack(fill="x")
        self.heading = ttk.Label(head, style="Heading.TLabel")
        self.heading.pack(anchor="w")
        self.counts = ttk.Label(head, style="Dim.TLabel")
        self.counts.pack(anchor="w")
        box = card(main, padding=0)
        box.pack(fill="both", expand=True, pady=(12, 0))
        self.table = table(
            box,
            [
                ("concept", "Recognised as", 140, "w"),
                ("evidence", "Evidence", 90, "w"),
                ("found", "Labels and names found", 130, "w"),
                ("measure", "On the plan", 120, "w"),
            ],
            height=14,
            tree_heading=("Layer", 130),
        )
        self.table.tag_configure("plan", background=PAPER_2, font=("Segoe UI Semibold", 10))
        self.table.tag_configure("confirm", background=AMBER_SOFT)
        self.table.tag_configure("answered", background=GREEN_SOFT)
        self.table.tag_configure("ignored", foreground=DIM)
        self.table.bind("<<TreeviewSelect>>", lambda _e: self._edit_selected())
        self.editor = ttk.Combobox(self.table, values=list(self._concepts), state="readonly")
        self.editor.bind("<<ComboboxSelected>>", lambda _e: self._answer_selected())

        bar = card(main, padding=12)
        bar.pack(fill="x", pady=(12, 0))
        self.btn_save = ttk.Button(
            bar, text=t("Save answers"), style="Chosen.TButton", command=self.save
        )
        self.btn_save.pack(side="right")
        tk.Label(
            bar,
            text=t(
                "Select a layer to change what it is. Your answers are remembered: the next "
                "plan with these layer names will not ask again."
            ),
            bg=PAPER,
            fg=INK,
            font=SMALL,
            wraplength=420,
            justify="left",
        ).pack(side="left", fill="x")

    def subtitle(self) -> str:
        layers = self._all_layers()
        weak = sum(not presenters.is_confident(x, CONFIDENT_SCORE) for x in layers if x.concept)
        return f"{len(layers)} layers · {weak} to confirm" if layers else "No plan analysed yet"

    def _all_layers(self):
        return [x for state in self.app.analysed() for x in state.layers]

    def refresh(self) -> None:
        self.answers = {
            k: v for k, v in self.answers.items() if k in {x.layer for x in self._all_layers()}
        }
        layers = self._all_layers()
        recognised = [x for x in layers if x.concept]
        weak = [x for x in recognised if not presenters.is_confident(x, CONFIDENT_SCORE)]
        self.heading.config(text=t(f"{len(recognised)} layers recognised"))
        self.counts.config(
            text=t(
                f"{len(weak)} need your confirmation · {len(layers) - len(recognised)} are "
                f"annotation, empty or not recognised"
            )
        )
        self._fill_table()
        self._fill_decisions()
        self._draw_preview()
        self._update_save()

    def set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        for button in [self.btn_save, *self._decision_buttons]:
            if button.winfo_exists():
                button.config(state=state)
        if not busy:
            self._update_save()

    def _fill_table(self) -> None:
        self.editor.place_forget()
        tree = self.table
        tree.delete(*tree.get_children())
        self._rows = {}
        for n, state in enumerate(self.app.analysed()):
            parent = tree.insert(
                "", "end", text=state.name, open=True, tags=("plan",), values=("", "", "", "")
            )
            order = sorted(
                state.layers,
                key=lambda x: (
                    x.concept is None,
                    presenters.is_confident(x, CONFIDENT_SCORE),
                    x.layer,
                ),
            )
            for layer in order:
                row = f"{n}:{layer.layer}"
                tree.insert(
                    parent,
                    "end",
                    iid=row,
                    text=layer.layer,
                    values=self._values(layer),
                    tags=self._tags(layer),
                )
                self._rows[row] = (state, layer.layer)
        names = [state.name for state in self.app.analysed()]
        names += [layer for _state, layer in self._rows.values()]
        fit_column(tree, "#0", names, minimum=130, maximum=320)

    def _values(self, layer) -> tuple[str, str, str, str]:
        answer = self.answers.get(layer.layer)
        if answer:
            concept = f"→ {self._label(answer)}"
        elif layer.concept:
            concept = presenters.concept_label(layer.concept)
            if not presenters.is_confident(layer, CONFIDENT_SCORE):
                concept = f"{t('Confirm')}: {t(concept)}"
        else:
            concept = presenters.concept_label(None)
        return (
            t(concept),
            t(presenters.evidence_strength(layer, CONFIDENT_SCORE)),
            presenters.evidence_text(layer),
            t(presenters.found_on_plan(layer)),
        )

    def _label(self, concept: str) -> str:
        """The name a concept has in the list."""
        return next((k for k, v in self._concepts.items() if v == concept), concept)

    def _tags(self, layer) -> tuple[str, ...]:
        if layer.layer in self.answers:
            return ("answered",)
        if layer.concept is None:
            return ("ignored",)
        return () if presenters.is_confident(layer, CONFIDENT_SCORE) else ("confirm",)

    def _edit_selected(self) -> None:
        """Place the concept list over the selected layer's 'Recognised as' cell."""
        self.editor.place_forget()
        selected = self.table.selection()
        if not selected or selected[0] not in self._rows:
            self._draw_preview()
            return
        row = selected[0]
        state, layer = self._rows[row]
        self._draw_preview(state, layer)
        box = self.table.bbox(row, "concept")
        if not box:
            return
        x, y, width, height = box
        found = next(x for x in state.layers if x.layer == layer)
        current = self.answers.get(layer) or found.concept
        self.editor.set(self._label(current) if current else "")
        self.editor.place(x=x, y=y, width=width, height=height)

    def _answer_selected(self) -> None:
        selected = self.table.selection()
        if not selected or selected[0] not in self._rows:
            return
        _state, layer = self._rows[selected[0]]
        self.answer(layer, self._concepts[self.editor.get()])

    def answer(self, layer: str, concept: str) -> None:
        """Record what ``layer`` is (saved with :meth:`save`)."""
        self.answers[layer] = concept
        for row, (state, name) in self._rows.items():
            if name == layer:
                found = next(x for x in state.layers if x.layer == layer)
                self.table.item(row, values=self._values(found), tags=self._tags(found))
        self._update_save()

    def _update_save(self) -> None:
        answers = len(self.answers)
        self.btn_save.config(
            text=t(f"Save {count(answers, 'answer')}" if answers else "Save answers"),
            state="normal" if answers and not self.app.busy else "disabled",
        )

    def save(self) -> None:
        if self.answers:
            self.app.save_layer_answers(dict(self.answers))
            self.answers = {}

    def _fill_decisions(self) -> None:
        for child in self.decisions.winfo_children():
            child.destroy()
        self._decision_buttons = []
        pending = [(s, d) for s in self.app.analysed() for d in s.diagnosis.decisions]
        caption(self.decisions, f"Decisions before measuring · {len(pending)}").pack(anchor="w")
        if not pending:
            tk.Label(
                self.decisions,
                text=t("None: the plan can be measured as drawn."),
                bg=PAPER,
                fg=DIM,
                font=SMALL,
            ).pack(anchor="w", pady=(6, 0))
            return
        for n, (state, decision) in enumerate(pending):
            if n:
                tk.Frame(self.decisions, bg=GRID, height=1).pack(fill="x", pady=10)
            self._decision(state, decision)

    def _decision(self, state: PlanAnalysis, decision: Decision) -> None:
        box = self.decisions
        strong(
            box, presenters.decision_title(decision), wraplength=SIDE_WIDTH - 60, justify="left"
        ).pack(anchor="w", pady=(8, 0))
        tk.Label(
            box,
            text=t(presenters.decision_question(decision)),
            bg=PAPER,
            fg=DIM,
            font=SMALL,
            wraplength=SIDE_WIDTH - 60,
            justify="left",
        ).pack(anchor="w", pady=(2, 6))
        if not presenters.answerable(decision):
            tk.Label(
                box,
                text=t(presenters.review_hint(decision)),
                bg=PAPER,
                fg=DIM,
                font=SMALL,
                wraplength=SIDE_WIDTH - 60,
                justify="left",
            ).pack(anchor="w")
            return
        chosen = state.answers.get((decision.rule, decision.layer))
        row = tk.Frame(box, bg=PAPER)
        row.pack(anchor="w")
        for option in RULES[decision.rule].options:
            button = ttk.Button(
                row,
                text=t(presenters.option_label(option, None if chosen else decision.suggested)),
                style="Chosen.TButton" if option == chosen else "Light.TButton",
                command=lambda o=option: self.app.answer_decision(state.path, decision, o),
            )
            button.pack(side="left", padx=(0, 6))
            if self.app.busy:
                button.config(state="disabled")
            self._decision_buttons.append(button)

    def _draw_preview(self, state: PlanAnalysis | None = None, selected: str | None = None) -> None:
        """The plan as measured, each recognised concept in its colour; the selected layer in
        ink, the rest faded."""
        c = self.preview
        c.delete("all")
        for child in self.legend.winfo_children():
            child.destroy()
        plans = self.app.analysed()
        state = state or (plans[0] if plans else None)
        if state is None:
            c.create_text(12, 12, anchor="nw", text=t("No plan yet"), fill=DIM, font=SMALL)
            return
        self.preview_title.config(text=f"{t('PLAN')} · {state.name}")
        concept = {x.layer: x.concept for x in state.layers}
        colours = {
            name: CONCEPT_COLOURS[i % len(CONCEPT_COLOURS)]
            for i, name in enumerate(sorted({v for v in concept.values() if v}))
        }
        shapes = [
            e
            for e in state.measured.entities[:MAX_PREVIEW_ENTITIES]
            if (isinstance(e, Shape) and len(e.path) > 1) or (isinstance(e, BlockInsert) and e.bbox)
        ]
        boxes = [e.bbox for e in shapes if e.bbox]
        if not boxes:
            c.create_text(
                12, 12, anchor="nw", text=t("Nothing drawn in model space"), fill=DIM, font=SMALL
            )
            return
        x0, y0, x1, y1 = presenters.preview_extent(boxes)
        width = max(c.winfo_width(), 200) - 2 * PREVIEW_MARGIN
        height = PREVIEW_HEIGHT - 2 * PREVIEW_MARGIN
        scale = min(width / max(x1 - x0, 1e-6), height / max(y1 - y0, 1e-6))
        ox = PREVIEW_MARGIN + (width - (x1 - x0) * scale) / 2
        oy = PREVIEW_MARGIN + (height + (y1 - y0) * scale) / 2

        def screen(p) -> tuple[float, float]:
            return ox + (p[0] - x0) * scale, oy - (p[1] - y0) * scale

        for e in shapes:
            what = concept.get(e.layer)
            colour = colours.get(what, GRID)
            if selected:
                colour = INK if e.layer == selected else GRID
            if isinstance(e, BlockInsert):
                a, b = screen(e.bbox[:2]), screen(e.bbox[2:])
                c.create_rectangle(*a, *b, outline=colour)
                continue
            points = [v for p in e.path for v in screen(p)]
            if e.closed:
                points += points[:2]
            c.create_line(*points, fill=colour, width=2 if e.layer == selected else 1)
        for n, (name, colour) in enumerate(colours.items()):
            item = tk.Frame(self.legend, bg=PAPER)
            item.grid(row=n // LEGEND_COLUMNS, column=n % LEGEND_COLUMNS, sticky="w", padx=(0, 10))
            tk.Frame(item, bg=colour, width=10, height=10).pack(side="left")
            label = t(presenters.concept_label(name))
            tk.Label(item, text=label, bg=PAPER, fg=INK, font=SMALL).pack(side="left", padx=(4, 0))
