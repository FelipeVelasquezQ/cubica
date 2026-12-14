"""CUBICA desktop application: open plans, analyse them and export the quantities.

Run with ``python -m cubica gui`` or the packaged ``Cubica.exe``.
"""

from __future__ import annotations

import datetime
import math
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
from tkinter import filedialog, messagebox, scrolledtext, ttk

from cubica import APP_NAME, APP_TAGLINE, __version__
from cubica.domain.models import ConsolidatedLine, Drawing, LayerClassification, LineItem
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.takeoff import build_line_items, consolidate, required_assumptions
from cubica.domain.vocabulary import CONCEPT_PATTERNS, IGNORE_CONCEPT
from cubica.infrastructure import dwg_converter
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.infrastructure.excel.workbooks import write_project_workbook
from cubica.infrastructure.json_files import load_learned_layers, save_learned_layers
from cubica.infrastructure.library_repository import load_library
from cubica.infrastructure.paths import library_path
from cubica.interfaces import text_reports
from cubica.interfaces.gui.model_view import ModelWindow, PlanModel
from cubica.interfaces.gui.theme import (
    AMBER,
    BODY,
    DATA,
    DIM,
    DIM_DARK,
    DISPLAY,
    GREEN,
    GRID,
    GRID_DARK,
    INK,
    INK_2,
    LINE,
    PAPER,
    PAPER_2,
    RED,
    SMALL,
    TITLE,
    draw_logo,
)
from cubica.services import classification, diagnosis, inventory
from cubica.services.model3d import build_model
from cubica.services.quantities import takeoff_from_line_items

UI_POLL_MS = 50
WORKER_THREAD_NAME = "cubica-worker"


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
        self.geometry("1180x780")
        self.minsize(1000, 700)  # the side panel needs 700 px: see test_gui
        self.configure(bg=PAPER)

        self.plans: list[str] = []
        self.assumptions: dict[str, float] = {}
        self._quantities: list[ConsolidatedLine] = []
        self._items: list[LineItem] = []
        self._library: dict = {}
        self._classification: list[list[LayerClassification]] = []
        self._warnings: list[str] = []
        self._plan_warnings: list[str] = []  # from reading the plans: scale, blocks, geometry
        self._drawings: dict[tuple[str, int], Drawing] = {}  # (path, modified) -> drawing
        self._model_window: tk.Toplevel | None = None
        self.output_dir = str(Path.cwd())
        # worker threads never touch Tk: they post callbacks here and the UI thread runs them
        self._ui_calls: queue.Queue[tuple[Callable, tuple]] = queue.Queue()
        self._build()
        self.after(UI_POLL_MS, self._drain_ui_calls)
        self._log(f"{APP_NAME} v{__version__}\n", "title")
        self._log("Open one or more DWG or DXF plans to start.\n\n")
        self._check_environment()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        style = ttk.Style(self)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background=PAPER)
        style.configure("Panel.TFrame", background=INK)
        style.configure("TLabel", background=PAPER, foreground=INK, font=BODY)
        style.configure("Brand.TLabel", background=INK, foreground="white", font=DISPLAY)
        style.configure(
            "Section.TLabel", background=INK, foreground=AMBER, font=("Segoe UI Semibold", 9)
        )
        style.configure("Footer.TLabel", background=INK, foreground=DIM_DARK, font=SMALL)
        style.configure("Note.TLabel", background=INK, foreground=DIM_DARK, font=("Segoe UI", 9))

        # dark panel buttons: light outline on ink
        style.configure(
            "TButton",
            font=BODY,
            padding=(14, 7),
            background=INK_2,
            foreground="#E8EEF8",
            borderwidth=0,
            relief="flat",
        )
        style.map(
            "TButton",
            background=[("active", LINE), ("disabled", INK)],
            foreground=[("disabled", GRID_DARK)],
        )
        # main action: amber, the only solid colour of the interface
        style.configure(
            "Action.TButton",
            font=("Segoe UI Semibold", 11),
            padding=(14, 9),
            background=AMBER,
            foreground=INK,
            borderwidth=0,
            relief="flat",
        )
        style.map(
            "Action.TButton",
            background=[("active", "#F0AC3E"), ("disabled", INK_2)],
            foreground=[("disabled", DIM_DARK)],
        )
        style.configure(
            "Light.TButton",
            font=BODY,
            padding=(12, 8),
            background=PAPER,
            foreground=INK,
            borderwidth=1,
            relief="solid",
        )
        style.map("Light.TButton", background=[("active", PAPER_2)])
        style.configure(
            "TProgressbar", background=AMBER, troughcolor=INK_2, borderwidth=0, thickness=3
        )

        # the footer is packed first so the side panel never covers it
        footer = ttk.Frame(self, style="Panel.TFrame", height=34)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        self.status = ttk.Label(footer, text="Ready", style="Footer.TLabel")
        self.status.pack(side="left", padx=26)
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=170)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        side = ttk.Frame(body, style="Panel.TFrame", width=318)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        canvas = tk.Canvas(side, width=318, height=100, bg=INK, highlightthickness=0)
        canvas.pack(fill="x")
        draw_logo(canvas, 52, 16, side=21, background=INK, grid=GRID_DARK, ink="#0C1729", line=LINE)
        canvas.create_text(
            110, 40, text=APP_NAME, anchor="w", fill="white", font=("Segoe UI Semibold", 22)
        )
        canvas.create_text(
            111,
            64,
            text="construction quantities",
            anchor="w",
            fill=DIM_DARK,
            font=("Segoe UI", 10),
        )
        canvas.create_line(24, 90, 294, 90, fill=GRID_DARK)

        def section(text: str) -> None:
            ttk.Label(side, text=text, style="Section.TLabel").pack(
                anchor="w", padx=24, pady=(12, 5)
            )

        section("PLANS")
        self.btn_open = ttk.Button(
            side, text="Open plans…", style="Action.TButton", command=self.open_plans
        )
        self.btn_open.pack(fill="x", padx=24)
        ttk.Label(side, text="DWG and DXF formats", style="Note.TLabel").pack(
            anchor="w", padx=24, pady=(6, 0)
        )
        self.btn_remove = ttk.Button(side, text="Remove all", command=self.clear)
        self.btn_remove.pack(fill="x", padx=24, pady=(7, 0))
        self.plan_list = tk.Listbox(
            side,
            height=3,
            font=SMALL,
            bg=PAPER,
            fg=INK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=GRID,
            selectbackground="#E7EDF7",
            selectforeground=INK,
            activestyle="none",
        )
        self.plan_list.pack(fill="x", padx=24, pady=(12, 0))

        section("ANALYSIS")
        self.btn_inventory = ttk.Button(
            side, text="What can be quantified?", command=lambda: self.run_analysis("inventory")
        )
        self.btn_inventory.pack(fill="x", padx=24)
        self.btn_classify = ttk.Button(
            side, text="What is on the plan?", command=lambda: self.run_analysis("classify")
        )
        self.btn_classify.pack(fill="x", padx=24, pady=(7, 0))
        self.btn_diagnose = ttk.Button(
            side, text="Pending decisions", command=lambda: self.run_analysis("diagnose")
        )
        self.btn_diagnose.pack(fill="x", padx=24, pady=(7, 0))
        self.btn_confirm = ttk.Button(side, text="Confirm layers…", command=self.confirm_layers)
        self.btn_confirm.pack(fill="x", padx=24, pady=(7, 0))

        section("QUANTITIES")
        self.btn_compute = ttk.Button(
            side, text="Compute quantities", style="Action.TButton", command=self.compute
        )
        self.btn_compute.pack(fill="x", padx=24)
        row = ttk.Frame(side, style="Panel.TFrame")
        row.pack(fill="x", padx=24, pady=(9, 0))
        self.btn_export = ttk.Button(row, text="Export", state="disabled", command=self.export)
        self.btn_export.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.btn_model = ttk.Button(row, text="3D model", state="disabled", command=self.show_model)
        self.btn_model.pack(side="left", fill="x", expand=True, padx=(4, 0))
        ttk.Button(side, text="Review assumptions", command=self.assumptions_dialog).pack(
            fill="x", padx=24, pady=(7, 0)
        )

        ttk.Label(side, text=f"v{__version__}", style="Note.TLabel").pack(
            side="bottom", pady=(0, 14)
        )

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        header = ttk.Frame(right)
        header.pack(fill="x", padx=26, pady=(22, 10))
        ttk.Label(header, text="Result", font=TITLE).pack(side="left")
        ttk.Button(header, text="Save…", style="Light.TButton", command=self.save_text).pack(
            side="right"
        )
        ttk.Button(header, text="Clear", style="Light.TButton", command=self._clear_log).pack(
            side="right", padx=(0, 8)
        )
        ttk.Button(
            header,
            text="Open output folder",
            style="Light.TButton",
            command=self.open_output_folder,
        ).pack(side="right", padx=(0, 8))

        self.text = scrolledtext.ScrolledText(
            right,
            wrap="none",
            font=DATA,
            bg=PAPER,
            fg=INK,
            relief="flat",
            highlightthickness=1,
            highlightbackground=GRID,
            padx=20,
            pady=16,
            insertbackground=INK,
            spacing1=1,
        )
        self.text.pack(fill="both", expand=True, padx=26, pady=(0, 16))
        self.text.tag_config("title", foreground=INK, font=("Segoe UI Semibold", 16))
        self.text.tag_config("ok", foreground=GREEN, font=("Consolas", 11, "bold"))
        self.text.tag_config("bad", foreground=RED, font=("Consolas", 11, "bold"))
        self.text.tag_config("warn", foreground=AMBER, font=("Consolas", 11, "bold"))
        self.text.tag_config("faint", foreground=DIM)

    # ------------------------------------------------------------------
    def _log(self, text: str, tag: str | None = None) -> None:
        self.text.insert("end", text, tag or ())
        self.text.see("end")
        self.update_idletasks()

    def _clear_log(self) -> None:
        self.text.delete("1.0", "end")

    def _set_status(self, text: str) -> None:
        self.status.config(text=text)
        self.update_idletasks()

    def _set_busy(self, busy: bool, status: str = "Ready") -> None:
        state = "disabled" if busy else "normal"
        # the plan list must not change under a worker: its results are matched to it by order
        buttons = (
            self.btn_open,
            self.btn_remove,
            self.btn_inventory,
            self.btn_classify,
            self.btn_diagnose,
            self.btn_confirm,
            self.btn_compute,
        )
        for button in buttons:
            button.config(state=state)
        for button in (self.btn_export, self.btn_model):
            button.config(state="normal" if self._quantities and not busy else "disabled")
        if busy:
            self.progress.pack(side="right", padx=26)
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.pack_forget()
        self._set_status(status)

    def _run_in_background(self, work, on_done, status: str) -> None:
        """Run ``work`` on a worker thread; ``on_done(result)`` runs back on the UI thread.

        Any failure is shown in the result panel and always re-enables the interface.
        """
        self._set_busy(True, status)

        def worker() -> None:
            try:
                result = work()
            except BaseException:  # the UI must be re-enabled whatever happens
                self.post_to_ui(self._show_error, traceback.format_exc())
                return
            self.post_to_ui(on_done, result)

        threading.Thread(target=worker, name=WORKER_THREAD_NAME, daemon=True).start()

    def post_to_ui(self, callback: Callable, *args) -> None:
        """Thread-safe: schedule ``callback(*args)`` on the UI thread."""
        self._ui_calls.put((callback, args))

    def _drain_ui_calls(self) -> None:
        while True:
            try:
                callback, args = self._ui_calls.get_nowait()
            except queue.Empty:
                break
            callback(*args)
        self.after(UI_POLL_MS, self._drain_ui_calls)

    def _show_error(self, details: str) -> None:
        self._set_busy(False, "Finished with an error")
        self._log("\n  ERROR\n", "bad")
        self._log(details + "\n", "faint")

    def _check_environment(self) -> None:
        if not library_path().exists():
            self._log(f"  MISSING: {library_path()}\n\n", "bad")
            return
        try:
            count = len(load_library())
            self._log(f"  Library loaded: {count} assemblies.\n", "ok")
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
        would mix old quantities with the new plans or assumptions."""
        had_takeoff = bool(self._quantities)
        self._items = []
        self._quantities = []
        self._warnings = []
        self.btn_export.config(state="disabled")
        self.btn_model.config(state="disabled")
        if self._model_window is not None and self._model_window.winfo_exists():
            self._model_window.destroy()  # it shows the take-off that is no longer valid
        if had_takeoff:
            self._log(f"\n  {reason}: compute the quantities again before exporting.\n", "warn")
            self._set_status(f"{reason} - compute again")

    # ------------------------------------------------------------------
    def open_plans(self) -> None:
        chosen = filedialog.askopenfilenames(
            title="Select the plans",
            filetypes=[
                ("AutoCAD drawings", "*.dwg *.dxf"),
                ("DWG drawings", "*.dwg"),
                ("DXF drawings", "*.dxf"),
                ("All files", "*.*"),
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
            self._add_plans(list(chosen))

    def _add_plans(self, paths: list[str]) -> None:
        self._set_busy(False)
        self._classification = []
        added = [path for path in paths if path not in self.plans]
        for path in added:
            self.plans.append(path)
            self.plan_list.insert("end", "  " + Path(path).name)
        if added:
            self._invalidate_takeoff("Plans added")
        if not self.plans:
            return
        self._log(f"{len(self.plans)} plan(s) ready.\n", "ok")
        for path in self.plans:
            self._log(f"    {Path(path).name}\n", "faint")
        self._log("\n")

    def clear(self) -> None:
        self.plans.clear()
        self._drawings.clear()
        self.plan_list.delete(0, "end")
        self.assumptions.clear()
        self._classification = []
        self._plan_warnings = []
        self._invalidate_takeoff("Plans removed")
        self._set_status("Ready")

    def open_output_folder(self) -> None:
        try:
            open_in_shell(self.output_dir)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"The folder could not be opened:\n{exc}")

    def save_text(self) -> None:
        target = filedialog.asksaveasfilename(
            defaultextension=".txt",
            initialdir=self.output_dir,
            filetypes=[("Text", "*.txt")],
            title="Save the result",
        )
        if not target:
            return
        Path(target).write_text(self.text.get("1.0", "end"), encoding="utf-8")
        self._set_status(f"Saved to {Path(target).name}")

    # ------------------------------------------------------------------
    def _require_plans(self) -> bool:
        if not self.plans:
            messagebox.showinfo(APP_NAME, "Open one or more plans first.")
            return False
        return True

    def run_analysis(self, action: str) -> None:
        if not self._require_plans():
            return
        plans = list(self.plans)

        def work() -> str:
            if action == "inventory":
                return text_reports.inventory_report(
                    inventory.build_inventory(
                        [inventory.summarize_plan(self._read(p)) for p in plans]
                    )
                )
            blocks = []
            if action == "classify":
                learned = self._learned()
                for path in plans:
                    layers = classification.classify(self._read(path), learned)
                    blocks.append(
                        f"  {Path(path).name}\n"
                        + text_reports.classification_report(
                            layers,
                            classification.discipline_summary(layers),
                            classification.CONFIDENT_SCORE,
                        )
                    )
            else:
                for path in plans:
                    blocks.append(
                        f"  {Path(path).name}\n"
                        + text_reports.diagnosis_report(
                            diagnosis.analyze(self._read(path)), show_questions=False
                        )
                    )
            return "\n\n".join(blocks)

        def done(report: str) -> None:
            self._set_busy(False)
            self._log("\n" + report + "\n\n")

        self._run_in_background(work, done, "Processing…")

    # ------------------------------------------------------------------
    def compute(self) -> None:
        """Measure the plans and build the quantity table, without intermediate files."""
        if not self._require_plans():
            return
        plans = list(self.plans)

        def work() -> tuple[list[list[LayerClassification]], list[str], list[str]]:
            self._library = load_library()
            learned = self._learned()
            classified = [classification.classify(self._read(p), learned) for p in plans]
            missing: list[str] = []
            for layers in classified:
                for key in required_assumptions(layers):
                    if key not in missing and key not in self.assumptions:
                        missing.append(key)
            # what changes every quantity comes first: an inferred scale, then open decisions
            notes = [
                f"{Path(p).name}: {w}"
                for p in plans
                for w in self._read(p).warnings
                + text_reports.open_decision_warnings(diagnosis.analyze(self._read(p)))
            ]
            return classified, missing, notes

        def done(result) -> None:
            self._classification, missing, self._plan_warnings = result
            self._set_busy(False)
            if missing:
                self._ask_missing_values(missing)
            else:
                self._finish_compute()

        self._run_in_background(work, done, "Reading the plans…")

    def _ask_missing_values(self, missing: list[str]) -> None:
        """Dialog with the values this plan needs and does not contain."""
        dialog = tk.Toplevel(self)
        dialog.title("Values that are not on the plan")
        dialog.configure(bg=PAPER)
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        ttk.Label(dialog, text="These values are not on the plan", font=TITLE).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=24, pady=(22, 4)
        )
        ttk.Label(
            dialog,
            text="Confirm each value or change it. The suggestion is the usual value in practice.",
            foreground=DIM,
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=24, pady=(0, 16))
        fields = {}
        for i, key in enumerate(missing, 2):
            default = ASSUMPTIONS[key]
            ttk.Label(dialog, text=key.replace("_", " ").capitalize()).grid(
                row=i, column=0, sticky="w", padx=(24, 12), pady=5
            )
            entry = ttk.Entry(dialog, width=10, font=BODY)
            entry.insert(0, str(default.value))
            entry.grid(row=i, column=1, pady=5)
            ttk.Label(
                dialog, text=f"{default.unit}    {default.source}", foreground=DIM, font=SMALL
            ).grid(row=i, column=2, sticky="w", padx=(12, 24))
            fields[key] = entry
        fields[missing[0]].focus_set()

        def accept(_event=None) -> None:
            values = _read_fields(dialog, fields)
            if values is None:
                return
            self.assumptions.update(values)
            dialog.destroy()
            self._finish_compute()

        buttons = ttk.Frame(dialog)
        buttons.grid(
            row=len(missing) + 2, column=0, columnspan=3, sticky="e", padx=24, pady=(20, 22)
        )
        ttk.Button(buttons, text="Cancel", style="Light.TButton", command=dialog.destroy).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(buttons, text="Compute", style="Action.TButton", command=accept).pack(
            side="left"
        )
        dialog.bind("<Return>", accept)
        dialog.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - dialog.winfo_width()) // 2
        dialog.geometry(f"+{x}+{self.winfo_rooty() + 140}")

    def _finish_compute(self) -> None:
        items: list[LineItem] = []
        warnings: list[str] = list(self._plan_warnings)
        for path, layers in zip(self.plans, self._classification, strict=True):
            name = Path(path).name
            plan_items, plan_warnings = build_line_items(layers, self._library, self.assumptions)
            items += [replace(item, plan=name) for item in plan_items]
            warnings += [f"{name}: {w}" for w in plan_warnings]
        self._items = items
        self._show_quantities(consolidate(items), warnings)

    def _show_quantities(self, consolidated: list[ConsolidatedLine], warnings: list[str]) -> None:
        self._quantities = consolidated
        self._warnings = warnings
        if not consolidated:
            self._log("\n" + text_reports.quick_takeoff_report([], []) + "\n\n", "bad")
            self._set_status("No quantities")
            return
        self._log("\n  CONSTRUCTION QUANTITIES\n", "title")
        self._log(f"  {'CODE':10s}{'DESCRIPTION':38s}{'UNIT':6s}{'QUANTITY':>14s}   ORIGIN\n")
        self._log("  " + "-" * 96 + "\n")
        assumed = 0
        for item in consolidated:
            origin = (
                "measured on the plan"
                if not item.assumptions
                else "uses " + ", ".join(item.assumptions)
            )
            assumed += bool(item.assumptions)
            self._log(
                f"  {item.cost_code or '-':10s}{item.description[:37]:38s}{item.unit:6s}"
                f"{item.quantity:14,.2f}   "
            )
            self._log(origin + "\n", "warn" if item.assumptions else "faint")
        self._log("\n")
        if assumed:
            self._log(
                f"  {assumed} line item(s) use a value that is not on the plan and that "
                f"you confirmed.\n",
                "warn",
            )
            self._log("  Change it in 'Review assumptions' and compute again.\n\n", "faint")
        if warnings:
            self._log(f"  {len(warnings)} point(s) to review:\n", "warn")
            for warning in warnings[:6]:
                self._log(f"    {warning}\n", "faint")
            if len(warnings) > 6:
                self._log(f"    … {len(warnings) - 6} more in the 'Review' sheet of the export\n")
            self._log("\n")
        self._set_status(f"{len(consolidated)} line items computed")
        self.btn_export.config(state="normal")
        self.btn_model.config(state="normal")

    def confirm_layers(self) -> None:
        """Ask what the uncertain layers are and remember the answers for future plans."""
        if not self._require_plans():
            return
        plans = list(self.plans)

        def work() -> list[LayerClassification]:
            learned = self._learned()
            layers = [
                layer
                for path in plans
                for layer in classification.classify(self._read(path), learned)
            ]
            return [x for x in layers if x.confidence < classification.CONFIDENT_SCORE]

        def done(uncertain: list[LayerClassification]) -> None:
            self._set_busy(False)
            if not uncertain:
                messagebox.showinfo(APP_NAME, "Every layer was recognised with enough evidence.")
                return
            self._layer_dialog(uncertain)

        self._run_in_background(work, done, "Reading the plans…")

    def _layer_dialog(self, uncertain: list[LayerClassification]) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Confirm layers")
        dialog.configure(bg=PAPER)
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        ttk.Label(dialog, text="What do these layers represent?", font=TITLE).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=24, pady=(22, 4)
        )
        ttk.Label(
            dialog,
            text="Your answer is remembered: the next plan with these layers will not ask again.",
            foreground=DIM,
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=24, pady=(0, 16))
        options = ["", *sorted(CONCEPT_PATTERNS), IGNORE_CONCEPT]
        choices: dict[str, ttk.Combobox] = {}
        seen: set[str] = set()
        for layer in uncertain:
            if layer.layer in seen:
                continue
            seen.add(layer.layer)
            row = len(choices) + 2
            ttk.Label(dialog, text=layer.layer[:34]).grid(
                row=row, column=0, sticky="w", padx=(24, 12), pady=4
            )
            box = ttk.Combobox(dialog, values=options, state="readonly", width=20, font=BODY)
            box.set(layer.concept or "")
            box.grid(row=row, column=1, pady=4)
            hint = f"{layer.behaviour}, {layer.entities} entities"
            ttk.Label(dialog, text=hint, foreground=DIM, font=SMALL).grid(
                row=row, column=2, sticky="w", padx=(12, 24)
            )
            choices[layer.layer] = box

        def save() -> None:
            decisions = {name: box.get() for name, box in choices.items() if box.get()}
            dialog.destroy()
            if not decisions:
                return
            try:
                total = save_learned_layers(decisions)
            except (OSError, ValueError) as exc:  # ValueError: a damaged memory file
                messagebox.showerror(APP_NAME, f"The layer memory could not be saved:\n{exc}")
                return
            self._classification = []
            self._invalidate_takeoff("Layer memory updated")
            self._log(f"\n  {len(decisions)} layer decision(s) saved ({total} in memory).\n", "ok")
            self._set_status("Layer memory updated - compute again")

        buttons = ttk.Frame(dialog)
        buttons.grid(
            row=len(choices) + 2, column=0, columnspan=3, sticky="e", padx=24, pady=(20, 22)
        )
        ttk.Button(buttons, text="Cancel", style="Light.TButton", command=dialog.destroy).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(buttons, text="Save", style="Action.TButton", command=save).pack(side="left")

    def assumptions_dialog(self) -> None:
        """Let the user change the values that do not come from the plan."""
        dialog = tk.Toplevel(self)
        dialog.title("Assumptions")
        dialog.configure(bg=PAPER)
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.grab_set()
        ttk.Label(dialog, text="Values that are not on the plan", font=TITLE).grid(
            row=0, column=0, columnspan=6, sticky="w", padx=22, pady=(20, 4)
        )
        ttk.Label(dialog, text="Change them if the project defines others.", foreground=DIM).grid(
            row=1, column=0, columnspan=6, sticky="w", padx=22, pady=(0, 14)
        )
        # two columns: in one, the list was taller than a laptop screen and hid Save
        rows = (len(ASSUMPTIONS) + 1) // 2
        fields = {}
        for i, (key, default) in enumerate(ASSUMPTIONS.items()):
            row, col = 2 + i % rows, 3 * (i // rows)
            ttk.Label(dialog, text=key.replace("_", " ")).grid(
                row=row, column=col, sticky="w", padx=(22, 10), pady=3
            )
            entry = ttk.Entry(dialog, width=7, font=BODY)
            entry.insert(0, str(self.assumptions.get(key, default.value)))
            entry.grid(row=row, column=col + 1, pady=3)
            hint = ttk.Label(
                dialog,
                text=f"{default.unit}   {default.source}",
                foreground=DIM,
                font=SMALL,
                wraplength=230,
            )
            hint.grid(row=row, column=col + 2, sticky="w", padx=(10, 12))
            fields[key] = entry

        def save() -> None:
            values = _read_fields(dialog, fields)
            if values is None:
                return
            current = {key: self.assumptions.get(key, a.value) for key, a in ASSUMPTIONS.items()}
            self.assumptions.update(values)
            dialog.destroy()
            if values != current:
                self._invalidate_takeoff("Assumptions changed")

        buttons = ttk.Frame(dialog)
        buttons.grid(row=rows + 2, column=0, columnspan=6, sticky="e", padx=22, pady=(16, 20))
        ttk.Button(buttons, text="Cancel", style="Light.TButton", command=dialog.destroy).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(buttons, text="Save", style="Action.TButton", command=save).pack(side="left")

    def show_model(self) -> None:
        """Draw the computed take-off of each plan in 3D (built on a worker: plans can be large)."""
        if not self._quantities:
            messagebox.showinfo(APP_NAME, "Compute the quantities first.")
            return
        plans = list(zip(self.plans, self._classification, strict=True))
        values = {key: self.assumptions.get(key, a.value) for key, a in ASSUMPTIONS.items()}
        items = list(self._items)

        def work() -> list[PlanModel]:
            models = []
            for path, layers in plans:
                name = Path(path).name
                models.append(
                    PlanModel(
                        name,
                        build_model(self._read(path), layers, values),
                        tuple(layers),
                        tuple(i for i in items if i.plan == name),
                    )
                )
            return models

        def done(models: list[PlanModel]) -> None:
            self._set_busy(False, "3D model ready")
            if self._model_window is not None and self._model_window.winfo_exists():
                self._model_window.destroy()
            self._model_window = ModelWindow(self, models, values, set(self.assumptions))

        self._run_in_background(work, done, "Building the 3D model…")

    def export(self) -> None:
        if not self._quantities:
            messagebox.showinfo(APP_NAME, "Compute the quantities first.")
            return
        target = filedialog.asksaveasfilename(
            title="Save the quantity table",
            defaultextension=".xlsx",
            initialdir=self.output_dir,
            initialfile="Quantities.xlsx",
            filetypes=[("Excel workbook", "*.xlsx")],
        )
        if not target:
            return
        try:
            count = self.write_workbook(target)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"The workbook could not be written:\n\n{exc}")
            return
        self._log(f"\n  Table exported: {count} consolidated items\n", "ok")
        self._log(f"    {target}\n\n", "faint")
        self._set_status("Table exported")
        if messagebox.askyesno(APP_NAME, "Table exported.\n\nOpen it now?"):
            try:
                open_in_shell(target)
            except OSError as exc:
                messagebox.showerror(APP_NAME, f"The workbook could not be opened:\n{exc}")

    def write_workbook(self, target: str | Path) -> int:
        """Write the computed take-off to ``target``; return the consolidated item count."""
        project = {
            "name": "Quantities taken from the plans",
            "plans": ", ".join(Path(p).name for p in self.plans),
            "date": datetime.date.today().isoformat(),
        }
        takeoff = takeoff_from_line_items(self._items, self._library, project)
        values = {key: self.assumptions.get(key, a.value) for key, a in ASSUMPTIONS.items()}
        _detail, count = write_project_workbook(takeoff, target, values, self._warnings)
        return count


def _parse_value(text: str, unit: str) -> float | None:
    """The number typed for an assumption, or None when it is not valid.

    Lengths, counts and weights must be greater than zero; a fraction (unit ``-``, such as
    waste) may be zero.
    """
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(value) or value < 0 or (value == 0 and unit != "-"):
        return None
    return value


def _read_fields(dialog: tk.Toplevel, fields: dict[str, ttk.Entry]) -> dict[str, float] | None:
    """Every typed assumption, or None after showing which one is not valid (the dialog stays
    open so it can be corrected: an invalid value is never replaced silently)."""
    values: dict[str, float] = {}
    for key, entry in fields.items():
        unit = ASSUMPTIONS[key].unit
        value = _parse_value(entry.get(), unit)
        if value is None:
            rule = "zero or more" if unit == "-" else "greater than zero"
            messagebox.showerror(
                APP_NAME,
                f"'{key.replace('_', ' ')}' must be a number {rule}; got '{entry.get()}'.",
                parent=dialog,
            )
            entry.focus_set()
            return None
        values[key] = value
    return values


def main() -> None:
    CubicaApp().mainloop()


if __name__ == "__main__":
    main()
