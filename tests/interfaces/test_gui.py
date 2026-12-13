"""The desktop application, driven without showing its window."""

from __future__ import annotations

import gc
import threading
import time
import tkinter as tk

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
    expected = consolidate(build_line_items(layers, app.assumptions)[0])
    assert app._quantities == expected
    assert str(app.btn_export["state"]) == "normal"


def test_a_failing_worker_reenables_the_interface(app):
    def fail():
        raise SystemExit(1)  # even BaseException must not leave the UI blocked

    app._run_in_background(fail, lambda _result: None, "testing")
    _wait_until_idle(app)
    assert "SystemExit" in _log(app)
