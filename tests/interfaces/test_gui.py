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
def app(window, monkeypatch):
    import cubica.interfaces.gui.app as module

    saved = []  # never write the real layer memory from a test
    monkeypatch.setattr(module, "save_learned_layers", lambda d: saved.append(d) or len(d))
    window.saved_layers = saved
    yield window
    _wait_until_idle(window)
    window.clear()
    gc.collect()  # release the Tk objects of this test here, not later on a worker thread


def _wait_until_idle(app) -> None:
    start = time.monotonic()
    app.update()
    while app.busy:
        assert time.monotonic() - start < TIMEOUT_S, "the worker never finished"
        app.update()
        time.sleep(0.02)
    app.update()


def _log(app) -> str:
    return app.text.get("1.0", "end")


def _opened(app, *plans) -> None:
    app._add_plans([str(p) for p in plans])
    _wait_until_idle(app)


def _computed(app, synthetic_plan) -> None:
    _opened(app, synthetic_plan)
    app.assumptions = {key: a.value for key, a in ASSUMPTIONS.items()}
    app.compute()
    _wait_until_idle(app)
    assert app._quantities and str(app.btn_export["state"]) == "normal"


def _lines(view) -> list[str]:
    return [row for row in view.table.get_children() if row.startswith("line:")]


# Plans and analysis


def test_startup_reports_the_library(window):
    assert "Library loaded: 26 assemblies" in _log(window)


def test_opening_a_plan_analyses_it(app, synthetic_plan):
    _opened(app, synthetic_plan)
    state = app.states[str(synthetic_plan)]
    assert {x.layer for x in state.layers} >= {"ZAPATAS", "MUROS", "VIGAS"}
    assert "DISCIPLINE DETECTED" in _log(app)  # the full report stays in the log
    package = [
        w.cget("text")
        for w in _descendants(app.views["plans"].package)
        if w.winfo_class() == "Label"
    ]
    assert any(t.startswith("Measurable on the plans ·") for t in package)
    app.show_view("layers")
    rows = app.views["layers"]._rows
    assert {layer for _state, layer in rows.values()} == {x.layer for x in state.layers}
    assert app.steps["layers"].state == "attention"  # weak layers and an open decision


def test_each_plan_is_read_once_until_it_changes(app, synthetic_plan, monkeypatch, tmp_path):
    import os

    import cubica.interfaces.gui.app as module

    reads = []
    monkeypatch.setattr(module, "read_drawing", lambda path: reads.append(path) or path)
    plan = tmp_path / "copy.dxf"
    plan.write_bytes(synthetic_plan.read_bytes())
    for _ in range(3):  # analysis, answers, 3D model... each read the whole DXF again
        app._read(str(plan))
    assert len(reads) == 1
    stat = plan.stat()
    os.utime(plan, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))  # plan saved again
    app._read(str(plan))
    assert len(reads) == 2


def test_a_failing_worker_reenables_the_interface(app):
    def fail():
        raise SystemExit(1)  # even BaseException must not leave the UI blocked

    app._run_in_background(fail, lambda _result: None, "testing")
    _wait_until_idle(app)
    assert "SystemExit" in _log(app)
    assert str(app.btn_compute["state"]) == "normal"
    assert app.current == "plans"  # the error is shown where the log is


def test_a_failing_callback_does_not_stop_later_results(app):
    def broken(_result):
        raise ValueError("broken view update")

    app._run_in_background(lambda: 1, broken, "testing")
    _wait_until_idle(app)
    app._run_in_background(lambda: 2, lambda _result: None, "testing again")
    _wait_until_idle(app)  # the second result still reaches the UI thread
    assert "broken view update" in _log(app)
    assert str(app.btn_compute["state"]) == "normal"


def test_plans_cannot_change_while_a_worker_runs(app):
    app._set_busy(True, "working")
    try:
        for button in (app.btn_open, app.btn_remove, app.btn_compute, app.btn_export):
            assert str(button["state"]) == "disabled"
        assert str(app.views["values"].btn_save["state"]) == "disabled"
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


# Layers and decisions


def test_a_layer_is_confirmed_in_place_and_remembered(app, synthetic_plan):
    _opened(app, synthetic_plan)
    app.show_view("layers")
    view = app.views["layers"]
    app.deiconify()  # a hidden table has no cells to place the list over
    try:
        app.update()
        view.table.selection_set("0:VIGAS")
        app.update()
        assert view.editor.winfo_manager() == "place"  # the list sits over the selected cell
        assert view.editor.get() == "Beam"
    finally:
        app.withdraw()
    view.answer("VIGAS", "beam")
    assert "answered" in view.table.item("0:VIGAS", "tags")
    assert "1 answer" in view.btn_save.cget("text")
    view.save()
    _wait_until_idle(app)
    assert app.saved_layers == [{"VIGAS": "beam"}]


def test_discarding_a_drawing_leftover_changes_the_take_off(app, synthetic_plan):
    _computed(app, synthetic_plan)
    # the synthetic VIGAS layer holds one 400 m line against a median of 4.8 m
    (warning,) = [w for w in app._warnings if "VIGAS" in w and "400.0 m" in w]
    assert "included in the quantities" in warning
    assert app._warnings.index(warning) < 3  # among the first points, not after six
    path = str(synthetic_plan)
    decision = next(d for d in app.states[path].diagnosis.decisions if d.layer == "VIGAS")
    app.answer_decision(path, decision, "discard")
    _wait_until_idle(app)
    assert not app._quantities  # the take-off included the leftover line
    vigas = next(x for x in app.states[path].layers if x.layer == "VIGAS")
    assert vigas.length == pytest.approx(40.7, abs=0.1)  # 440.7 m with the leftover
    app.compute()
    _wait_until_idle(app)
    assert not any("included in the quantities" in w and "VIGAS" in w for w in app._warnings)
    assert any("discarded as drawing leftovers (your answer)" in w for w in app._warnings)


# Values not on the plan


def test_compute_asks_for_the_values_first(app, synthetic_plan):
    _opened(app, synthetic_plan)
    app.compute()
    _wait_until_idle(app)
    view = app.views["values"]
    assert app.current == "values" and not app._quantities
    assert view.banner.winfo_ismapped() and "confirm" in view.banner.cget("text")
    used = app.used_values()
    assert used and set(used) <= set(view.fields)
    view.save()
    _wait_until_idle(app)
    assert app.current == "quantities"
    # the GUI applies the learned-layer memory, exactly like the services do
    layers = classify(read_drawing(synthetic_plan), load_learned_layers())
    items, _warnings = build_line_items(layers, app.library, app.assumptions)
    assert app._quantities == consolidate(items)


@pytest.mark.parametrize("typed", ["abc", "0", "-2", ""])
def test_an_invalid_value_is_refused_not_replaced(app, synthetic_plan, typed):
    _opened(app, synthetic_plan)
    app.show_view("values")
    view = app.views["values"]
    entry, error = view.fields["wall_height"]
    entry.delete(0, "end")
    entry.insert(0, typed)
    view.save()
    app.update()
    assert "Wall height must be a number greater than zero" in view.banner.cget("text")
    assert (
        error.cget("text") == "Greater than zero" and str(entry.cget("style")) == "Invalid.TEntry"
    )
    assert "wall_height" not in app.assumptions and not app._quantities  # nothing saved


def test_changing_a_value_computes_again(app, synthetic_plan):
    _computed(app, synthetic_plan)
    before = {q.description: q.quantity for q in app._quantities}
    app.show_view("values")
    entry, _error = app.views["values"].fields["wall_height"]
    entry.delete(0, "end")
    entry.insert(0, "3,5")  # a comma is a decimal mark
    app.views["values"].save()
    _wait_until_idle(app)
    assert app.assumptions["wall_height"] == pytest.approx(3.5)
    after = {q.description: q.quantity for q in app._quantities}
    assert after["Block wall"] == pytest.approx(before["Block wall"] * 3.5 / 2.8, rel=1e-3)


def test_adding_a_plan_requires_computing_again(app, synthetic_plan, tmp_path):
    _computed(app, synthetic_plan)
    other = tmp_path / "second.dxf"
    other.write_bytes(synthetic_plan.read_bytes())
    _opened(app, other)
    assert str(app.btn_export["state"]) == "disabled"  # the export left the new plan out


def test_plan_reading_warnings_reach_the_user(app, tmp_path):
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4  # declares millimetres, drawn in metres
    for i in range(5):
        doc.modelspace().add_line((0, i * 4), (20, i * 4), dxfattribs={"layer": "MUROS"})
    plan = tmp_path / "wrong_header.dxf"
    doc.saveas(plan)
    _opened(app, plan)
    app.assumptions = {key: a.value for key, a in ASSUMPTIONS.items()}
    app.compute()
    _wait_until_idle(app)
    # the inferred scale reaches the review points and the plan card
    assert any("wrong_header.dxf: The drawing declares" in w for w in app._warnings)
    assert "inferred" in app.views["plans"].cards.winfo_children()[0].winfo_children()[1]["text"]


# Quantities


def test_quantities_are_grouped_filtered_and_traced(app, synthetic_plan, tmp_path):
    _computed(app, synthetic_plan)
    view = app.views["quantities"]
    view.query.set("")
    view.filter("all")
    assert len(_lines(view)) == len(app._quantities)
    assert view.table.yview()[0] == 0  # the first chapter heading is in view
    chapters = [r for r in view.table.get_children() if not r.startswith("line:")]
    assert chapters and "Foundations" in view.table.item(chapters[0], "values")[1]

    view.filter("measured")
    shown = [view.lines[int(r.split(":")[1])] for r in _lines(view)]
    assert shown and all(not line.assumptions for line in shown)
    view.filter("all")
    view.query.set("ZAPATAS")
    assert all("ZAPATAS" in view.table.item(r, "values")[5] for r in _lines(view))
    view.query.set("")

    # the footing assembly already includes the pedestals: the pedestal line says so
    (flagged,) = [r for r in _lines(view) if "flag" in view.table.item(r, "tags")]
    assert "may be counted twice" in view.table.item(flagged, "values")[1]

    view.table.selection_set(flagged)
    app.update()
    texts = [w.cget("text") for w in _descendants(view.trace_box) if w.winfo_class() == "Label"]
    assert any("Layer PEDESTALES" in t for t in texts) and "Pedestal height" in texts

    out = tmp_path / "gui.xlsx"
    assert app.write_workbook(out) == len(app._quantities) - _merged_by_cost_code(app)
    sheets = openpyxl.load_workbook(out).sheetnames
    assert sheets[:4] == ["Project", "Quantities", "Measurement criteria", "Detail per element"]
    assert "Assumptions" in sheets


def test_long_names_are_read_whole_or_shortened_in_the_middle(app, synthetic_plan):
    from tkinter import font as tkfont

    from cubica.interfaces.gui.theme import LABEL, SMALL
    from cubica.interfaces.gui.widgets import elide

    _opened(app, synthetic_plan)
    tree = app.views["layers"].table
    measure = tkfont.Font(root=app, font=SMALL).measure
    longest = max(
        (tree.item(r, "text") for p in tree.get_children() for r in tree.get_children(p)),
        key=measure,
    )
    assert tree.column("#0", "width") >= measure(longest)

    name = "Warehouse_ground_floor_revision_12.dxf"
    short = elide(name, 150, root=app)
    assert short.endswith(".dxf") and "…" in short
    assert tkfont.Font(root=app, font=LABEL).measure(short) <= 150
    assert elide("plan.dxf", 150, root=app) == "plan.dxf"


def _descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _descendants(child)


def _merged_by_cost_code(app) -> int:
    """Lines with the same cost code and unit are one item in the workbook."""
    codes = [(q.cost_code, q.unit) for q in app._quantities if q.cost_code]
    return len(codes) - len(set(codes))


@pytest.mark.parametrize("size", [(1280, 800), (1100, 700)])  # default and minimum size
def test_steps_and_actions_stay_visible(window, synthetic_plan, size):
    window.deiconify()
    window.geometry(f"{size[0]}x{size[1]}")
    window.update()
    try:
        right, bottom = window.winfo_rootx() + size[0], window.winfo_rooty() + size[1]
        for widget in [*window.steps.values(), window.btn_open, window.btn_compute]:
            assert widget.winfo_ismapped()
            assert widget.winfo_rootx() + widget.winfo_width() <= right
            assert widget.winfo_rooty() + widget.winfo_height() <= bottom
            assert widget.winfo_width() >= widget.winfo_reqwidth()  # no cut text
    finally:
        window.withdraw()


# 3D model


def test_the_3d_model_shows_the_take_off_and_its_line_items(app, synthetic_plan):
    from cubica.interfaces.gui.model_view import ModelWindow

    assert str(app.btn_model["state"]) == "disabled"  # nothing computed yet
    _computed(app, synthetic_plan)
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
        assert view.layer_list.exists("ZAPATAS")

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
        assert view.layer_list.selection() == ("ZAPATAS",)
        assert view.assumption_state("excavation_depth") == "default"

        # the selected layer's label always shows, on its plate, and no shown labels overlap
        def shown(tag):
            return [
                i
                for i in view.canvas.find_withtag(tag)
                if view.canvas.itemcget(i, "state") != "hidden"
            ]

        assert shown("label:ZAPATAS") and shown("plate:ZAPATAS")
        boxes = [view.canvas.bbox(i) for i in shown("label")]
        for n, a in enumerate(boxes):
            assert not any(
                a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3] for b in boxes[n + 1 :]
            )
        view.rotate(90)  # turned: drawn again, labels placed again over their solids
        assert shown("label:ZAPATAS")
        faces = view.canvas.find_withtag("face")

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

        # another founding depth: computed again, shown as a change, the take-off untouched
        excavation = next(q for q in app._quantities if "excavation" in q.description.lower())
        view.try_value("excavation_depth", 1.4)
        _wait_until_idle(app)
        assert view.assumption_state("excavation_depth") == "trying"
        assert view.btn_use.winfo_ismapped()
        assert any(t.note.cget("text").startswith("+") for t in view.tiles)
        assert app._quantities and excavation in app._quantities

        view.use_values()  # the tried value becomes the take-off's
        _wait_until_idle(app)
        assert app.assumptions["excavation_depth"] == 1.4
        assert excavation not in app._quantities
        assert not view.winfo_exists()  # it showed the take-off before the change
    except BaseException:
        if view.winfo_exists():
            view.destroy()
        raise


def test_the_model_window_closes_when_the_take_off_is_stale(app, synthetic_plan):
    _computed(app, synthetic_plan)
    app.show_model()
    _wait_until_idle(app)
    view = app._model_window
    app._invalidate_takeoff("test")
    assert str(app.btn_model["state"]) == "disabled"
    assert not view.winfo_exists()


def test_the_model_window_waits_while_the_app_works(app, synthetic_plan):
    _computed(app, synthetic_plan)
    app.show_model()
    _wait_until_idle(app)
    view = app._model_window
    started = []
    view._run = lambda *args: started.append(args)
    try:
        app._set_busy(True, "test")  # another worker is running
        assert str(view.btn_use["state"]) == "disabled"
        view.try_value("excavation_depth", 1.4)  # ignored: one worker at a time
        assert not started
        app._set_busy(False)
        assert str(view.btn_use["state"]) == "normal"
    finally:
        view.destroy()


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


def test_a_plan_with_nothing_to_draw_says_why(window):
    from cubica.domain.model3d import QuantityModel
    from cubica.interfaces.gui.model_view import ModelWindow, PlanModel

    note = "LUMINARIAS: light_fixture is quantified but has no volume to draw"
    empty = PlanModel("Lighting.dxf", QuantityModel((), (note,), ()), (), ())
    view = ModelWindow(window, [empty], {}, set())
    try:
        view.update()
        texts = [view.canvas.itemcget(i, "text") for i in view.canvas.find_all()]
        assert "Nothing to draw for this plan" in texts
        labels = [w.cget("text") for w in _descendants(view.seen) if w.winfo_class() == "Label"]
        assert note in labels and "NOT DRAWN" in labels
    finally:
        view.destroy()
