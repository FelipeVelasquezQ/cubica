"""CUBICA desktop application: open plans, check what is on them, confirm the values they do not
give, and export the quantities.

Run with ``python -m cubica gui`` or the packaged ``Cubica.exe``. The window is a shell: an ink
header with the main actions, a rail with the steps and the plans, and one view per step
(:mod:`cubica.interfaces.gui.views`). Long work runs on a worker thread.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import traceback
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from cubica import APP_NAME, APP_TAGLINE, __version__
from cubica.domain.engine import Assembly
from cubica.domain.models import (
    ConsolidatedLine,
    Decision,
    Drawing,
    InventoryResult,
    LineItem,
    PlanAnalysis,
    QuickTakeoff,
)
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.takeoff import build_line_items, required_assumptions
from cubica.domain.translation import ENGLISH
from cubica.domain.wording import count
from cubica.infrastructure import dwg_converter
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.infrastructure.json_files import load_learned_layers, save_learned_layers
from cubica.infrastructure.library_repository import load_library
from cubica.infrastructure.locales import (
    UnknownLanguageError,
    available_languages,
    load_catalogue,
    save_language,
    saved_language,
)
from cubica.infrastructure.paths import library_path
from cubica.interfaces import text_reports
from cubica.interfaces.gui import presenters
from cubica.interfaces.gui.dpi import enable_dpi_awareness
from cubica.interfaces.gui.model_view import ModelWindow, PlanModel
from cubica.interfaces.gui.styles import apply_styles, size_window, ui_scale
from cubica.interfaces.gui.theme import (
    AMBER_DARK,
    CANVAS,
    DIM,
    GREEN_DARK,
    GRID,
    GRID_DARK,
    INK,
    MARK_ON_INK,
    PAPER,
    SMALL,
    draw_logo,
)
from cubica.interfaces.gui.views.layers import LayersView
from cubica.interfaces.gui.views.plans import PlansView
from cubica.interfaces.gui.views.quantities import QuantitiesView
from cubica.interfaces.gui.views.values import ValuesView
from cubica.interfaces.gui.widgets import StepButton, caption, elide, strong
from cubica.interfaces.language import catalogue as current_catalogue
from cubica.interfaces.language import t
from cubica.interfaces.language import use as use_language
from cubica.services import inventory, quick_takeoff
from cubica.services.classification import CONFIDENT_SCORE
from cubica.services.model3d import build_model
from cubica.services.plan_analysis import analyse_plan

UI_POLL_MS = 50
WORKER_THREAD_NAME = "cubica-worker"
RAIL_WIDTH = 236
STEPS = (
    ("plans", "Plans"),
    ("layers", "Layers"),
    ("values", "Assumed values"),
    ("quantities", "Quantities"),
)


def open_in_shell(path: str) -> None:
    """Open a file or folder with the operating system's default application."""
    if sys.platform.startswith("win"):
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["open", path], check=False)
    else:
        subprocess.run(["xdg-open", path], check=False)


class CubicaApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} - {APP_TAGLINE}")
        size_window(self, 1280, 800, 1100, 700)
        self.configure(bg=CANVAS)

        self.plans: list[str] = []
        self.states: dict[str, PlanAnalysis] = {}  # path -> analysis (classification, decisions)
        self.inventory: InventoryResult | None = None  # what the open plans let you quantify
        self.assumptions: dict[str, float] = {}  # values the user confirmed or changed
        self.library: dict[str, Assembly] = {}
        self.busy = False
        self._items: list[LineItem] = []
        self._quantities: list[ConsolidatedLine] = []
        self._warnings: list[str] = []
        self._drawings: dict[tuple[str, int], Drawing] = {}  # (path, modified) -> drawing
        self._model_window: ModelWindow | None = None
        self.output_dir = str(Path.cwd())
        self.current = "plans"
        # worker threads never touch Tk: they post callbacks here and the UI thread runs them
        self._ui_calls: queue.Queue[tuple[Callable, tuple]] = queue.Queue()
        apply_styles(self)
        self._build()
        self.after(UI_POLL_MS, self._drain_ui_calls)
        self._log(f"{APP_NAME} v{__version__}\n", "title")
        self._check_environment()
        self.show_view("plans")

    # Layout
    def _build(self) -> None:
        self._build_header()
        footer = ttk.Frame(self, style="Footer.TFrame", height=int(30 * ui_scale(self)))
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        tk.Frame(footer, bg=GRID, height=1).pack(fill="x", side="top")
        self.status = ttk.Label(footer, text=t("Ready"), style="Footer.TLabel")
        self.status.pack(side="left", padx=20)
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=170)

        body = tk.Frame(self, bg=CANVAS)
        body.pack(fill="both", expand=True)
        self._build_rail(body)
        tk.Frame(body, bg=GRID, width=1).pack(side="left", fill="y")
        stack = tk.Frame(body, bg=CANVAS)
        stack.pack(side="left", fill="both", expand=True)
        stack.rowconfigure(0, weight=1)
        stack.columnconfigure(0, weight=1)
        self.views = {
            "plans": PlansView(stack, self),
            "layers": LayersView(stack, self),
            "values": ValuesView(stack, self),
            "quantities": QuantitiesView(stack, self),
        }
        for view in self.views.values():
            view.grid(row=0, column=0, sticky="nsew")
        self.text = self.views["plans"].text

    def _build_header(self) -> None:
        header = ttk.Frame(self, style="Header.TFrame", height=int(64 * ui_scale(self)))
        header.pack(fill="x", side="top")
        header.pack_propagate(False)
        k = ui_scale(self)
        logo = tk.Canvas(
            header, width=int(160 * k), height=int(64 * k), bg=INK, highlightthickness=0
        )
        logo.pack(side="left", padx=(18, 0))
        draw_logo(logo, 24 * k, 32 * k, side=14 * k, colours=MARK_ON_INK)
        logo.create_text(
            60 * k, 32 * k, text=APP_NAME, anchor="w", fill="white", font=("Segoe UI Semibold", 15)
        )
        tk.Frame(header, bg=GRID_DARK, width=1, height=30).pack(side="left", padx=(0, 16))
        titles = tk.Frame(header, bg=INK)
        titles.pack(side="left")
        self.header_title = ttk.Label(titles, style="HeaderTitle.TLabel")
        self.header_title.pack(anchor="w")
        self.header_note = ttk.Label(titles, style="HeaderNote.TLabel")
        self.header_note.pack(anchor="w")
        self.btn_compute = ttk.Button(
            header, text=t("Compute quantities"), style="Action.TButton", command=self.compute
        )
        self.btn_export = ttk.Button(
            header,
            text=t("Export to Excel"),
            style="Action.TButton",
            command=self.export,
            state="disabled",
        )
        self.btn_model = ttk.Button(
            header,
            text=t("3D model"),
            style="Ghost.TButton",
            command=self.show_model,
            state="disabled",
        )
        self.btn_open = ttk.Button(
            header, text=t("Add plans"), style="Ghost.TButton", command=self.open_plans
        )
        self._build_language_menu(header)

    def _build_language_menu(self, header: ttk.Frame) -> None:
        languages = available_languages()
        current = current_catalogue().language
        button = ttk.Menubutton(header, text=languages.get(current, current), style="Ghost.TButton")
        menu = tk.Menu(button, tearoff=False)
        for code, name in languages.items():
            menu.add_command(label=name, command=lambda c=code, n=name: self.choose_language(c, n))
        button["menu"] = menu
        button.pack(side="right", padx=(0, 20))

    def choose_language(self, code: str, name: str) -> None:
        """Remember the language; the window shows it from the next start."""
        try:
            save_language(code)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"{t('The language could not be saved')}:\n{exc}")
            return
        messagebox.showinfo(
            APP_NAME, t("Restart CUBICA to see the window in this language.") + f"\n\n{name}"
        )

    def _build_rail(self, body: tk.Frame) -> None:
        rail = tk.Frame(body, bg=PAPER, width=int(RAIL_WIDTH * ui_scale(self)))
        rail.pack(side="left", fill="y")
        rail.pack_propagate(False)
        steps = tk.Frame(rail, bg=PAPER)
        steps.pack(fill="x", padx=12, pady=(16, 0))
        self.steps: dict[str, StepButton] = {}
        for n, (key, text) in enumerate(STEPS, 1):
            step = StepButton(steps, n, text, lambda k=key: self.show_view(k))
            step.pack(fill="x", pady=1)
            self.steps[key] = step
        tk.Frame(rail, bg=GRID, height=1).pack(fill="x", padx=12, pady=14)
        caption(rail, "Plans").pack(anchor="w", padx=16)
        self.plan_cards = tk.Frame(rail, bg=PAPER)
        self.plan_cards.pack(fill="x", padx=12, pady=(6, 0))
        self.btn_remove = ttk.Button(
            rail, text=t("Remove all"), style="Light.TButton", command=self.clear
        )
        self.btn_remove.pack(fill="x", padx=12, pady=(8, 0))
        tk.Label(rail, text=f"v{__version__}", bg=PAPER, fg=DIM, font=SMALL).pack(
            side="bottom", pady=(0, 12)
        )

    # Navigation and refresh
    def show_view(self, key: str) -> None:
        self.current = key
        self.views[key].refresh()
        self.views[key].tkraise()
        self._refresh_chrome()

    def refresh(self) -> None:
        """Show the current state in the rail, the header and the view on screen."""
        self.views[self.current].refresh()
        self._refresh_chrome()

    def _header_actions(self) -> None:
        """Compute until there is a take-off on screen; then the 3D model and the export."""
        for button in (self.btn_compute, self.btn_export, self.btn_model, self.btn_open):
            button.pack_forget()
        if self.current == "quantities" and self._quantities:
            shown = (self.btn_export, self.btn_model, self.btn_open)
        else:
            shown = (self.btn_compute, self.btn_open)
        for n, button in enumerate(shown):
            button.pack(side="right", padx=(8, 20 if n == 0 else 0))

    def _refresh_chrome(self) -> None:
        self._header_actions()
        view = self.views[self.current]
        number = next(n for n, (key, _t) in enumerate(STEPS, 1) if key == self.current)
        self.header_title.config(text=f"{t('Step')} {number} · {t(view.title)}")
        self.header_note.config(text=t(view.subtitle()))
        analysed = self.analysed()
        weak = sum(
            1
            for s in analysed
            for x in s.layers
            if x.concept and not presenters.is_confident(x, CONFIDENT_SCORE)
        )
        decisions = sum(len(s.open_decisions) for s in analysed)
        missing = len([k for k in self.used_values() if k not in self.assumptions])
        states = {
            "plans": (
                "done" if self.plans else "todo",
                f"{len(self.plans)} open" if self.plans else "",
            ),
            "layers": (
                "attention" if weak or decisions else ("done" if analysed else "todo"),
                f"{weak + decisions} to check" if weak or decisions else "",
            ),
            "values": (
                "attention" if missing else ("done" if analysed else "todo"),
                f"{missing} to confirm" if missing else "",
            ),
            "quantities": (
                "done" if self._quantities else "todo",
                f"{len(self._quantities)} lines" if self._quantities else "",
            ),
        }
        for key, step in self.steps.items():
            state, note = states[key]
            step.set(state, note, current=key == self.current)
        self._refresh_plan_cards()

    def _refresh_plan_cards(self) -> None:
        for child in self.plan_cards.winfo_children():
            child.destroy()
        if not self.plans:
            tk.Label(self.plan_cards, text=t("No plan yet"), bg=PAPER, fg=DIM, font=SMALL).pack(
                anchor="w", padx=4
            )
        for path in self.plans:
            box = tk.Frame(
                self.plan_cards, bg=PAPER, highlightthickness=1, highlightbackground=GRID
            )
            box.configure(padx=10, pady=8)
            box.pack(fill="x", pady=(0, 6))
            name = elide(Path(path).name, RAIL_WIDTH - 50, root=self)
            strong(box, name).pack(anchor="w")
            state = self.states.get(path)
            if state is None:
                tk.Label(box, text=t("Reading…"), bg=PAPER, fg=DIM, font=SMALL).pack(anchor="w")
                continue
            tk.Label(
                box,
                text=t(presenters.units_text(state.drawing)),
                bg=PAPER,
                fg=AMBER_DARK if state.drawing.units.inferred else GREEN_DARK,
                font=SMALL,
            ).pack(anchor="w")
            tk.Label(
                box, text=t(presenters.plan_summary(state)), bg=PAPER, fg=DIM, font=SMALL
            ).pack(anchor="w")

    def library_note(self) -> str:
        return t(f"library {len(self.library)} assemblies")

    # Log, status and workers
    def _log(self, text: str, tag: str | None = None) -> None:
        self.text.insert("end", t(text), tag or ())
        self.text.see("end")

    def _set_status(self, text: str) -> None:
        self.status.config(text=t(text))

    def _set_busy(self, busy: bool, status: str = "Ready") -> None:
        """While a worker runs, nothing that changes the plans or the take-off can be pressed:
        the worker's results are matched to the plan list by order."""
        self.busy = busy
        state = "disabled" if busy else "normal"
        for button in (self.btn_open, self.btn_remove, self.btn_compute):
            button.config(state=state)
        ready = "normal" if self._quantities and not busy else "disabled"
        for button in (self.btn_export, self.btn_model):
            button.config(state=ready)
        for view in self.views.values():
            view.set_busy(busy)
        if self._model_window is not None and self._model_window.winfo_exists():
            self._model_window.set_busy(busy)
        if busy:
            self.progress.pack(side="right", padx=20)
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.pack_forget()
        self._set_status(status)

    def _run_in_background(self, work, on_done, status: str) -> None:
        """Run ``work`` on a worker thread; ``on_done(result)`` runs back on the UI thread.

        Any failure is shown in the activity log and always re-enables the interface.
        """
        self._set_busy(True, status)

        def worker() -> None:
            try:
                result = work()
            except BaseException:  # the UI must be re-enabled whatever happens
                self.post_to_ui(self._show_error, traceback.format_exc())
                return
            self.post_to_ui(self._finish_work, on_done, result)

        threading.Thread(target=worker, name=WORKER_THREAD_NAME, daemon=True).start()

    def _finish_work(self, on_done: Callable, result) -> None:
        self._set_busy(False)
        on_done(result)

    def post_to_ui(self, callback: Callable, *args) -> None:
        """Thread-safe: schedule ``callback(*args)`` on the UI thread."""
        self._ui_calls.put((callback, args))

    def _drain_ui_calls(self) -> None:
        try:
            while True:
                try:
                    callback, args = self._ui_calls.get_nowait()
                except queue.Empty:
                    break
                try:
                    callback(*args)
                except Exception:  # one broken view update must not block the next results
                    self._show_error(traceback.format_exc())
        finally:
            self.after(UI_POLL_MS, self._drain_ui_calls)

    def _show_error(self, details: str) -> None:
        self._set_busy(False, "Finished with an error: see the activity log in Plans")
        self._log("\n  ERROR\n", "bad")
        self._log(details + "\n", "faint")
        self.show_view("plans")

    def _check_environment(self) -> None:
        if not library_path().exists():
            self._log(f"  MISSING: {library_path()}\n\n", "bad")
            return
        try:
            self.library = load_library()
            self._log(f"  Library loaded: {len(self.library)} assemblies.\n", "ok")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self._log(f"  Problem loading the library: {exc}\n", "bad")
        if dwg_converter.find_oda():
            self._log("  DWG conversion available.\n\n", "ok")
        else:
            self._log("  DWG conversion not available: install ODA File Converter\n", "faint")
            self._log("  to open DWG plans directly.\n\n", "faint")

    def _read(self, path: str) -> Drawing:
        """Read a plan once; read it again only when the file changes."""
        key = (path, Path(path).stat().st_mtime_ns)
        if key not in self._drawings:
            self._drawings = {k: v for k, v in self._drawings.items() if k[0] != path}
            self._drawings[key] = read_drawing(path)
        return self._drawings[key]

    def _learned(self) -> dict[str, str]:
        """The layer memory; a damaged file is reported and the plans are read without it.
        Runs on worker threads: the warning reaches the log through the UI queue."""
        problems: list[str] = []
        learned = load_learned_layers(warnings=problems)
        for problem in problems:
            self.post_to_ui(self._log, f"\n  {problem}\n", "warn")
        return learned

    def _invalidate_takeoff(self, reason: str) -> None:
        """Forget the computed take-off: what it was computed from has changed, and exporting it
        would mix old quantities with the new plans, answers or values."""
        had_takeoff = bool(self._quantities)
        self._items = []
        self._quantities = []
        self._warnings = []
        self.views["quantities"].clear()
        self.btn_export.config(state="disabled")
        self.btn_model.config(state="disabled")
        if self._model_window is not None and self._model_window.winfo_exists():
            self._model_window.destroy()  # it shows the take-off that is no longer valid
        if had_takeoff:
            self._log(f"\n  {reason}: compute the quantities again before exporting.\n", "warn")
            self._set_status(f"{reason} - compute again")

    # State read by the views
    def analysed(self) -> list[PlanAnalysis]:
        """The analysed plans, in the order they were opened."""
        return [self.states[p] for p in self.plans if p in self.states]

    def values(self) -> dict[str, float]:
        """Every assumption: the user's value, else the usual one."""
        return {key: self.assumptions.get(key, a.value) for key, a in ASSUMPTIONS.items()}

    def used_values(self) -> list[str]:
        """The assumptions the take-off of the open plans uses, in the order of ASSUMPTIONS."""
        used = {key for s in self.analysed() for key in required_assumptions(s.layers)}
        return [key for key in ASSUMPTIONS if key in used]

    def value_items(self) -> list[LineItem]:
        """Line items to count how many use each value: the computed ones, else a preview with
        the current values (nothing is exported from it)."""
        if self._items or not self.library:
            return self._items
        values = self.values()
        return [
            i for s in self.analysed() for i in build_line_items(s.layers, self.library, values)[0]
        ]

    # Plans
    def open_plans(self) -> None:
        chosen = filedialog.askopenfilenames(
            title=t("Select the plans"),
            filetypes=[
                (t("AutoCAD drawings"), "*.dwg *.dxf"),
                (t("DWG drawings"), "*.dwg"),
                (t("DXF drawings"), "*.dxf"),
                (t("All files"), "*.*"),
            ],
        )
        if not chosen:
            return
        self.output_dir = str(Path(chosen[0]).parent)
        if any(p.lower().endswith(".dwg") for p in chosen):
            self._log("Converting the DWG plans…\n", "faint")
            notify = lambda m: self.post_to_ui(self._log, m + "\n", "faint")  # noqa: E731
            self._run_in_background(
                lambda: dwg_converter.prepare(list(chosen), notify),
                self._add_plans,
                "Converting DWG to DXF…",
            )
        else:
            notify = lambda m: self._log(m + "\n", "warn")  # noqa: E731
            self._add_plans(dwg_converter.prepare(list(chosen), notify))

    def _add_plans(self, paths: list[str]) -> None:
        added = [path for path in paths if path not in self.plans]
        self.plans += added
        if added:
            self._invalidate_takeoff("Plans added")
            self._log(f"{count(len(added), 'plan')} added:\n", "ok")
            for path in added:
                self._log(f"    {Path(path).name}\n", "faint")
            self.analyse(added)
        self.refresh()

    def clear(self) -> None:
        self.plans.clear()
        self.states.clear()
        self.inventory = None
        self._drawings.clear()
        self.assumptions.clear()
        self.views["layers"].answers.clear()
        self._invalidate_takeoff("Plans removed")
        self._set_status("Ready")
        self.show_view("plans")

    def analyse(self, paths: list[str] | None = None, then: Callable[[], None] | None = None):
        """Read, diagnose and classify ``paths`` (every plan by default) on a worker, keeping the
        answers already given to their decisions."""
        paths = list(paths or self.plans)
        answers = {p: dict(self.states[p].answers) if p in self.states else {} for p in paths}
        plans = list(self.plans)
        new_plans = any(p not in self.states for p in paths)

        def work() -> tuple[dict[str, PlanAnalysis], InventoryResult | None]:
            learned = self._learned()
            states = {p: analyse_plan(p, self._read(p), learned, answers[p]) for p in paths}
            package = None
            if new_plans:  # what the whole package lets you quantify, once per new plan
                summaries = [inventory.summarize_plan(self._read(p)) for p in plans]
                package = inventory.build_inventory(summaries)
            return states, package

        def done(result: tuple[dict[str, PlanAnalysis], InventoryResult | None]) -> None:
            states, package = result
            self.states.update({p: s for p, s in states.items() if p in self.plans})
            if package is not None and plans == self.plans:
                self.inventory = package
                self._log("\n" + text_reports.inventory_report(package) + "\n\n")
            self._set_status(f"{count(len(states), 'plan')} analysed")
            self.refresh()
            if then:
                then()

        self._run_in_background(work, done, "Reading the plans…")

    def answer_decision(self, path: str, decision: Decision, option: str) -> None:
        """Apply the user's answer to one decision of one plan, then analyse the plan again."""
        state = self.states[path]
        answers = {**state.answers, (decision.rule, decision.layer): option}
        self.states[path] = replace(state, answers=answers)
        self._invalidate_takeoff("Decision answered")
        self.analyse([path])

    def save_layer_answers(self, decisions: dict[str, str]) -> None:
        """Remember what the layers are, for these plans and the next ones."""
        try:
            total = save_learned_layers(decisions)
        except (OSError, ValueError) as exc:  # ValueError: a damaged memory file
            messagebox.showerror(APP_NAME, f"{t('The layer memory could not be saved')}:\n{exc}")
            return
        self._invalidate_takeoff("Layer memory updated")
        self._log(f"\n  {count(len(decisions), 'layer answer')} saved ({total} in memory).\n", "ok")
        self.analyse()

    def _require_plans(self) -> bool:
        if not self.plans:
            messagebox.showinfo(APP_NAME, t("Open one or more plans first."))
            return False
        return True

    def open_output_folder(self) -> None:
        try:
            open_in_shell(self.output_dir)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"{t('The folder could not be opened')}:\n{exc}")

    def save_text(self) -> None:
        target = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialdir=self.output_dir,
            filetypes=[(t("Text"), "*.txt")],
            title=t("Save the activity log"),
        )
        if not target:
            return
        Path(target).write_text(self.text.get("1.0", "end"), encoding="utf-8")
        self._set_status(f"Saved to {Path(target).name}")

    # Quantities
    def compute(self) -> None:
        """Build the quantity table; first ask for the values the plans need and do not give."""
        if not self._require_plans():
            return
        if any(p not in self.states for p in self.plans):
            self.analyse([p for p in self.plans if p not in self.states], then=self.compute)
            return
        missing = [key for key in self.used_values() if key not in self.assumptions]
        if missing:
            self.show_view("values")
            self.views["values"].ask(missing)
            self._set_status("Confirm the values that are not on the plan")
            return
        self._finish_compute()

    def save_values(self, values: dict[str, float]) -> None:
        """Keep the values typed in the values view and compute again."""
        if any(self.values()[key] != value for key, value in values.items()):
            self._invalidate_takeoff("Values changed")
        used = set(self.used_values())
        current = self.values()
        self.assumptions.update({k: v for k, v in values.items() if k in used or v != current[k]})
        if self.plans:
            self.compute()
        else:
            self.refresh()

    def _finish_compute(self) -> None:
        try:
            self.library = load_library()  # edits to the library apply without restarting
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror(APP_NAME, f"{t('The library could not be loaded')}:\n{exc}")
            return
        takeoff = quick_takeoff.compute(self.analysed(), self.library, self.assumptions)
        self._items = takeoff.items
        self._show_quantities(takeoff.consolidated, takeoff.warnings)

    def _show_quantities(self, consolidated: list[ConsolidatedLine], warnings: list[str]) -> None:
        self._quantities = consolidated
        self._warnings = warnings
        self.views["quantities"].show(consolidated, self._items, warnings)
        for button in (self.btn_export, self.btn_model):
            button.config(state="normal")
        self._log(f"\n  {count(len(consolidated), 'line item')} computed", "ok")
        self._log(f", {count(len(warnings), 'point')} to review.\n" if warnings else ".\n")
        self._set_status(f"{len(consolidated)} line items computed")
        self.show_view("quantities")

    def show_model(self) -> None:
        """Draw the computed take-off of each plan in 3D (built on a worker: plans can be large)."""
        if not self._quantities:
            messagebox.showinfo(APP_NAME, t("Compute the quantities first."))
            return
        values = self.values()

        def done(models: list[PlanModel]) -> None:
            self._set_status("3D model ready")
            if self._model_window is not None and self._model_window.winfo_exists():
                self._model_window.destroy()
            self._model_window = ModelWindow(
                self,
                models,
                values,
                set(self.assumptions),
                trial=self.trial_models,
                run=self._run_in_background,
                apply=self.apply_trial,
                library=self.library,
            )

        self._run_in_background(lambda: self.trial_models(values), done, "Building the 3D model…")

    def trial_models(self, values: dict[str, float]) -> list[PlanModel]:
        """The 3D model and line items of each plan with ``values`` (runs on a worker; nothing
        is kept: the take-off changes only with :meth:`apply_trial`)."""
        models = []
        for state in self.analysed():
            items, _warnings = build_line_items(state.layers, self.library, values)
            models.append(
                PlanModel(
                    state.name,
                    build_model(state.measured, state.layers, values),
                    tuple(state.layers),
                    tuple(replace(i, plan=state.name) for i in items),
                )
            )
        return models

    def apply_trial(self, values: dict[str, float]) -> None:
        """Use the values tried in the 3D model for the take-off, and compute it again."""
        self.save_values(values)

    def export(self) -> None:
        if not self._quantities:
            messagebox.showinfo(APP_NAME, t("Compute the quantities first."))
            return
        target = filedialog.asksaveasfilename(
            title=t("Save the quantity table"),
            defaultextension=".xlsx",
            initialdir=self.output_dir,
            initialfile=t("Quantities") + ".xlsx",
            filetypes=[(t("Excel workbook"), "*.xlsx")],
        )
        if not target:
            return
        try:
            items = self.write_workbook(target)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"{t('The workbook could not be written')}:\n\n{exc}")
            return
        self._log(f"\n  Table exported: {count(items, 'consolidated item')}\n", "ok")
        self._log(f"    {target}\n\n", "faint")
        self._set_status("Table exported")
        if messagebox.askyesno(APP_NAME, t("Table exported.") + "\n\n" + t("Open it now?")):
            try:
                open_in_shell(target)
            except OSError as exc:
                messagebox.showerror(APP_NAME, f"{t('The workbook could not be opened')}:\n{exc}")

    def write_workbook(self, target: str | Path) -> int:
        """Write the computed take-off to ``target``; return the consolidated item count."""
        takeoff = QuickTakeoff(self._items, self._quantities, self._warnings)
        return quick_takeoff.write_workbook(
            takeoff, self.library, self.plans, self.values(), target, current_catalogue()
        )


def main(language: str | None = None) -> None:
    """Open the window in ``language``, else in the one last chosen in the window."""
    chosen = language or saved_language()
    try:
        catalogue = load_catalogue(chosen)
    except (UnknownLanguageError, OSError, ValueError, KeyError) as exc:
        catalogue = load_catalogue(ENGLISH)
        problem = f"The language '{chosen}' could not be loaded ({exc}); using English."
    else:
        problem = ""
    use_language(catalogue)
    display = enable_dpi_awareness()
    app = CubicaApp()
    for warning in (problem, display):
        if warning:
            app._log(f"  {warning}\n", "warn")
    app.mainloop()


if __name__ == "__main__":
    main()
