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


def _computed(app, synthetic_plan):
    app._add_plans([str(synthetic_plan)])
    app.assumptions = {key: a.value for key, a in ASSUMPTIONS.items()}
    app.compute()
    _wait_until_idle(app)
    assert str(app.btn_export["state"]) == "normal"


def _last_dialog(app) -> tk.Toplevel:
    dialogs = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel) and w.winfo_exists()]
    assert dialogs, "the dialog did not open"
    return dialogs[-1]


def _press(dialog: tk.Toplevel, text: str) -> None:
    frames = [w for w in dialog.winfo_children() if w.winfo_class() == "TFrame"]
    (button,) = [b for f in frames for b in f.winfo_children() if b.cget("text") == text]
    button.invoke()


def _entries(dialog: tk.Toplevel) -> list:
    return [w for w in dialog.winfo_children() if w.winfo_class() == "TEntry"]


def test_changing_an_assumption_requires_computing_again(app, synthetic_plan):
    _computed(app, synthetic_plan)
    app.assumptions_dialog()
    dialog = _last_dialog(app)
    _entries(dialog)[0].delete(0, "end")
    _entries(dialog)[0].insert(0, "0.5")
    _press(dialog, "Save")
    # the old take-off was still exported, under the new assumptions sheet
    assert str(app.btn_export["state"]) == "disabled"
    assert not app._items and not app._quantities


def test_adding_a_plan_requires_computing_again(app, synthetic_plan, tmp_path):
    _computed(app, synthetic_plan)
    other = tmp_path / "second.dxf"
    other.write_bytes(synthetic_plan.read_bytes())
    app._add_plans([str(other)])
    assert str(app.btn_export["state"]) == "disabled"  # the export left the new plan out


@pytest.mark.parametrize("typed", ["abc", "0", "-2"])
def test_an_invalid_value_is_refused_not_replaced(app, typed, monkeypatch):
    import cubica.interfaces.gui.app as module

    errors = []
    monkeypatch.setattr(module.messagebox, "showerror", lambda *args, **_kw: errors.append(args))
    app.assumptions_dialog()
    dialog = _last_dialog(app)
    first = next(iter(ASSUMPTIONS))
    _entries(dialog)[0].delete(0, "end")
    _entries(dialog)[0].insert(0, typed)
    _press(dialog, "Save")
    assert errors and first.replace("_", " ") in errors[0][1]  # was silently the old value
    assert dialog.winfo_exists()  # the user can correct it
    assert first not in app.assumptions
    dialog.destroy()


def test_a_fraction_may_be_zero(app):
    from cubica.interfaces.gui.app import _parse_value

    assert _parse_value("0", "-") == 0.0  # no waste is a valid contract choice
    assert _parse_value("0,15", "-") == pytest.approx(0.15)
    assert _parse_value("0", "m") is None


def test_plans_cannot_change_while_a_worker_runs(app):
    app._set_busy(True, "working")
    try:
        assert str(app.btn_open["state"]) == "disabled"
        assert str(app.btn_remove["state"]) == "disabled"
        assert str(app.btn_export["state"]) == "disabled"
    finally:
        app._set_busy(False)
    assert str(app.btn_open["state"]) == "normal"


def test_a_damaged_layer_memory_is_shown_not_fatal(app, monkeypatch, tmp_path):
    import cubica.interfaces.gui.app as module

    memory = tmp_path / "learned_layers.json"
    memory.write_text("{", encoding="utf-8")
    original = module.load_learned_layers
    monkeypatch.setattr(
        module, "load_learned_layers", lambda warnings=None: original(memory, warnings)
    )
    assert app._learned() == {}
    start = time.monotonic()
    while "damaged" not in _log(app):  # the warning reaches the log through the UI queue
        assert time.monotonic() - start < TIMEOUT_S, "the warning was never shown"
        app.update()
        time.sleep(0.02)


def test_plan_reading_warnings_reach_the_user(app, tmp_path):
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4  # declares millimetres, drawn in metres
    for i in range(5):
        doc.modelspace().add_line((0, i * 4), (20, i * 4), dxfattribs={"layer": "MUROS"})
    plan = tmp_path / "wrong_header.dxf"
    doc.saveas(plan)
    app._add_plans([str(plan)])
    app.assumptions = {key: a.value for key, a in ASSUMPTIONS.items()}
    app.compute()
    _wait_until_idle(app)
    # the inferred scale was only shown by the CLI 'measure' command
    assert any("wrong_header.dxf: The drawing declares" in w for w in app._warnings)
    assert "The drawing declares" in _log(app)


@pytest.mark.parametrize("height", [780, 700])  # default size and minimum size
def test_every_side_panel_button_is_visible(window, height):
    window.deiconify()
    window.geometry(f"1180x{height}")
    window.update()
    try:
        side = window.winfo_children()[1].winfo_children()[0]
        rows = [side, *(w for w in side.winfo_children() if w.winfo_class() == "TFrame")]
        buttons = [w for row in rows for w in row.winfo_children() if w.winfo_class() == "TButton"]
        assert len(buttons) == 10
        for button in buttons:  # 'Review assumptions' was hidden under the footer
            assert button.winfo_height() >= button.winfo_reqheight(), button["text"]  # squashed
            bottom = button.winfo_rooty() + button.winfo_height() - side.winfo_rooty()
            assert bottom <= side.winfo_height(), button["text"]
            assert button.winfo_width() >= button.winfo_reqwidth(), button["text"]  # cut text
    finally:
        window.withdraw()


def test_assumptions_dialog_fits_a_laptop_screen(app):
    app.assumptions_dialog()
    dialog = _last_dialog(app)
    dialog.update()
    try:
        # 23 values in one column were 800 px tall: Save was off a 768 px screen
        assert dialog.winfo_reqheight() <= 640
        assert len(_entries(dialog)) == len(ASSUMPTIONS)
    finally:
        dialog.destroy()


def test_open_diagnosis_decisions_are_points_to_review(app, synthetic_plan):
    _computed(app, synthetic_plan)
    # the synthetic VIGAS layer holds one 400 m line against a median of 4.8 m: the take-off
    # included it (440.7 m of grade beams instead of 40.7 m) and said nothing
    (warning,) = [w for w in app._warnings if "VIGAS" in w and "400.0 m" in w]
    assert "included in the quantities" in warning
    assert app._warnings.index(warning) < 3  # shown among the first points, not after six


def test_the_3d_model_shows_the_take_off_and_its_line_items(app, synthetic_plan):
    from cubica.interfaces.gui.model_view import ModelWindow

    assert str(app.btn_model["state"]) == "disabled"  # nothing computed yet
    app._add_plans([str(synthetic_plan)])
    app.assumptions = {key: a.value for key, a in ASSUMPTIONS.items()}
    app.compute()
    _wait_until_idle(app)
    assert str(app.btn_model["state"]) == "normal"
    app.show_model()
    _wait_until_idle(app)
    view = app._model_window
    assert isinstance(view, ModelWindow)
    try:
        view.update()
        solids = view.plan.model.solids
        assert {s.layer for s in solids} >= {"ZAPATAS", "MUROS"}
        faces = view.canvas.find_withtag("face")
        assert len(faces) == len(view._faces) > len(solids)

        # clicking a footing selects its layer and lists the layer's line items, and only them
        footing = next(
            f for f in view._faces if solids[f.solid].name == "footing" and f.kind == "top"
        )
        x = sum(p[0] for p in footing.points) / 4 * view._scale + view._offset[0]
        y = sum(p[1] for p in footing.points) / 4 * view._scale + view._offset[1]
        assert view.layer_at(x, y) == "ZAPATAS"
        view.select_layer("ZAPATAS")
        listed = [view.table.item(row, "text") for row in view.table.get_children()]
        expected = [i.description for i in app._items if i.layer == "ZAPATAS"]
        assert listed == expected and listed
        assert "Excavation depth: 1.00 m (default)" in view.assumed.cget("text")

        # the other layers fade; the colour mode recolours without projecting again
        wall = next(
            i for i, n in view._items.items() if solids[view._faces[n].solid].layer == "MUROS"
        )
        faded = view.canvas.itemcget(wall, "fill")
        view.select_layer(None)
        assert view.canvas.itemcget(wall, "fill") != faded
        view.mode.set("origin")
        view.recolour()
        assert view.canvas.find_withtag("face") == faces
    except BaseException:
        view.destroy()
        raise

    # new plans or values make the model stale, like the export: the window closes
    app._invalidate_takeoff("test")
    assert str(app.btn_model["state"]) == "disabled"
    assert not view.winfo_exists()


def test_plans_with_the_same_file_name_can_both_be_shown(window):
    from cubica.domain.model3d import QuantityModel, Solid
    from cubica.interfaces.gui.model_view import ModelWindow, PlanModel

    def plan(x):  # one slab per plan, at different places
        ring = ((x, 0), (x + 1, 0), (x + 1, 1), (x, 1))
        solid = Solid("LOSA", "slab", "slab", "concrete", ring, 0.0, 0.1, ("slab_thickness",))
        return PlanModel("Plan.dxf", QuantityModel((solid,), (), ()), (), ())

    first, second = plan(0), plan(50)
    view = ModelWindow(window, [first, second], {}, set())
    try:
        view.plan_box.current(1)
        view.plan_box.event_generate("<<ComboboxSelected>>")
        view.update()
        assert view.plan is second
    finally:
        view.destroy()
