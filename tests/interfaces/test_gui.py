"""The desktop application, driven without showing its window."""

from __future__ import annotations

import gc
import threading
import time
import tkinter as tk

import openpyxl
import pytest

from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.takeoff import build_line_items, consolidate
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.infrastructure.json_files import load_learned_layers
from cubica.interfaces.gui.app import WORKER_THREAD_NAME
from cubica.services.classification import classify

TIMEOUT_S = 60


@pytest.fixture(scope="module")
def window():
    """One window for the whole module: Tk does not reliably support re-creating it."""
    from cubica.interfaces.gui.app import CubicaApp

    try:
        app = CubicaApp()
    except tk.TclError as exc:  # no display available
        pytest.skip(f"Tk is not available: {exc}")
    app.withdraw()
    yield app
    # Tk objects must be released on the main thread: wait for the workers, then collect.
    for thread in threading.enumerate():
        if thread.name == WORKER_THREAD_NAME:
            thread.join(TIMEOUT_S)
    app.destroy()
    del app
    gc.collect()


@pytest.fixture
def app(window):
    yield window
    window.clear()


def _wait_until_idle(app) -> None:
    start = time.monotonic()
    while str(app.btn_compute["state"]) == "disabled":
        assert time.monotonic() - start < TIMEOUT_S, "the worker never finished"
        app.update()
        time.sleep(0.02)
    app.update()


def _log(app) -> str:
    return app.text.get("1.0", "end")


def test_startup_reports_the_library(window):
    assert "Library loaded: 25 assemblies" in _log(window)


def test_analysis_and_quantities(app, synthetic_plan, tmp_path):
    app._add_plans([str(synthetic_plan)])
    for action in ("inventory", "classify", "diagnose"):
        app.run_analysis(action)
        _wait_until_idle(app)
    app.assumptions = {key: a.value for key, a in ASSUMPTIONS.items()}
    app.compute()
    _wait_until_idle(app)
    log = _log(app)
    assert "ERROR" not in log
    assert "DECISIONS REQUIRED" in log and "CONSTRUCTION QUANTITIES" in log
    # the GUI applies the learned-layer memory, exactly like the services do
    layers = classify(read_drawing(synthetic_plan), load_learned_layers())
    items, _warnings = build_line_items(layers, app._library, app.assumptions)
    assert app._quantities == consolidate(items)
    assert str(app.btn_export["state"]) == "normal"

    out = tmp_path / "gui.xlsx"
    assert app.write_workbook(out) == len(app._quantities) - _merged_by_cost_code(app)
    sheets = openpyxl.load_workbook(out).sheetnames
    assert sheets[:4] == ["Project", "Quantities", "Measurement criteria", "Detail per element"]
    assert "Assumptions" in sheets


def _merged_by_cost_code(app) -> int:
    """Lines with the same cost code and unit are one item in the workbook."""
    codes = [(q.cost_code, q.unit) for q in app._quantities if q.cost_code]
    return len(codes) - len(set(codes))


def test_layer_confirmation_dialog_lists_uncertain_layers(app, synthetic_plan):
    app._add_plans([str(synthetic_plan)])
    layers = classify(read_drawing(synthetic_plan), {})
    uncertain = [layer for layer in layers if layer.confidence < 3]
    app._layer_dialog(uncertain)
    app.update()
    dialogs = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
    assert dialogs, "the dialog did not open"
    combos = [w for w in dialogs[-1].winfo_children() if w.winfo_class() == "TCombobox"]
    assert len(combos) == len({layer.layer for layer in uncertain})
    dialogs[-1].destroy()


def test_a_failing_worker_reenables_the_interface(app):
    def fail():
        raise SystemExit(1)  # even BaseException must not leave the UI blocked

    app._run_in_background(fail, lambda _result: None, "testing")
    _wait_until_idle(app)
    assert "SystemExit" in _log(app)


def test_each_plan_is_read_once_until_it_changes(app, synthetic_plan, monkeypatch, tmp_path):
    import os

    import cubica.interfaces.gui.app as module

    reads = []
    monkeypatch.setattr(module, "read_drawing", lambda path: reads.append(path) or path)
    plan = tmp_path / "copy.dxf"
    plan.write_bytes(synthetic_plan.read_bytes())
    for _ in range(3):  # inventory, classify, compute... each read the whole DXF again
        app._read(str(plan))
    assert len(reads) == 1
    stat = plan.stat()
    os.utime(plan, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))  # plan saved again
    app._read(str(plan))
    assert len(reads) == 2
