"""High-DPI support on Windows, tested with a stand-in for the Windows API."""

from __future__ import annotations

import ctypes
from types import SimpleNamespace

import pytest

from cubica.interfaces.gui import app as app_module
from cubica.interfaces.gui import dpi


def _windows(monkeypatch, shcore=None, user32=None) -> list[str]:
    calls: list[str] = []

    def record(name, result):
        def call(*args):
            calls.append(name)
            if isinstance(result, Exception):
                raise result
            return result

        return call

    monkeypatch.setattr(dpi.sys, "platform", "win32")
    windll = SimpleNamespace(
        shcore=SimpleNamespace(SetProcessDpiAwareness=record("shcore", shcore)),
        user32=SimpleNamespace(SetProcessDPIAware=record("user32", user32)),
    )
    monkeypatch.setattr(ctypes, "windll", windll, raising=False)
    return calls


def test_shcore_is_enough(monkeypatch):
    calls = _windows(monkeypatch, shcore=0)
    assert dpi.enable_dpi_awareness() == ""
    assert calls == ["shcore"]


def test_awareness_already_set_is_not_a_problem(monkeypatch):
    calls = _windows(monkeypatch, shcore=dpi.E_ACCESSDENIED)
    assert dpi.enable_dpi_awareness() == ""
    assert calls == ["shcore"]


@pytest.mark.parametrize("shcore", [OSError("no shcore.dll"), 0x80070057 - (1 << 32)])
def test_falls_back_to_user32(monkeypatch, shcore):
    calls = _windows(monkeypatch, shcore=shcore, user32=1)
    assert dpi.enable_dpi_awareness() == ""
    assert calls == ["shcore", "user32"]


def test_a_refusal_becomes_a_warning(monkeypatch):
    _windows(monkeypatch, shcore=OSError("no shcore.dll"), user32=0)
    assert "blurry" in dpi.enable_dpi_awareness()


def test_nothing_happens_outside_windows(monkeypatch):
    monkeypatch.setattr(dpi.sys, "platform", "linux")
    assert dpi.enable_dpi_awareness() == ""


def test_awareness_is_declared_before_the_window_exists(monkeypatch):
    order: list[str] = []
    monkeypatch.setattr(app_module, "enable_dpi_awareness", lambda: order.append("dpi") or "")

    class Window:
        def __init__(self):
            order.append("window")

        def _log(self, *args):
            pass

        def mainloop(self):
            pass

    monkeypatch.setattr(app_module, "CubicaApp", Window)
    app_module.main("en")
    assert order == ["dpi", "window"]


@pytest.mark.parametrize(
    ("dpi_value", "scale"), [(96, 1.0), (100, 1.0), (120, 1.25), (144, 1.5), (192, 2.0), (72, 1.0)]
)
def test_pixel_sizes_follow_the_windows_scale_setting(dpi_value, scale):
    from cubica.interfaces.gui.styles import ui_scale

    assert ui_scale(SimpleNamespace(winfo_fpixels=lambda _: dpi_value)) == scale
