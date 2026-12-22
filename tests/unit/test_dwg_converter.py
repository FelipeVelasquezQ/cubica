"""DWG conversion through ODA File Converter (the converter itself is replaced by a fake)."""

from __future__ import annotations

from pathlib import Path

import pytest

from cubica.infrastructure import dwg_converter


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "A.dwg").write_bytes(b"dwg A")
    (tmp_path / "B.dwg").write_bytes(b"dwg B")
    cache = tmp_path / dwg_converter.CACHE_FOLDER
    cache.mkdir()
    (cache / "A.dxf").write_text("converted earlier", encoding="utf-8")
    (tmp_path / "oda.exe").write_bytes(b"")
    return tmp_path


def _fake_oda(monkeypatch, produce: bool) -> None:
    def run(command, **_kwargs):
        source, target = Path(command[1]), Path(command[2])
        if produce:
            for dwg in source.glob("*.dwg"):
                (target / f"{dwg.stem}.dxf").write_text("converted", encoding="utf-8")

    monkeypatch.setattr(dwg_converter.subprocess, "run", run)


def test_converted_file_is_returned(folder, monkeypatch):
    _fake_oda(monkeypatch, produce=True)
    result = dwg_converter.convert(folder / "B.dwg", oda=str(folder / "oda.exe"))
    assert Path(result) == folder / dwg_converter.CACHE_FOLDER / "B.dxf"


def test_failed_conversion_never_returns_another_plan(folder, monkeypatch):
    _fake_oda(monkeypatch, produce=False)  # B.dwg is damaged: ODA writes nothing
    with pytest.raises(dwg_converter.ConversionError):  # never returns another file's output
        dwg_converter.convert(folder / "B.dwg", oda=str(folder / "oda.exe"))


def test_failed_reconversion_never_returns_the_stale_dxf(folder, monkeypatch):
    _fake_oda(monkeypatch, produce=False)  # A.dwg changed since its earlier conversion
    with pytest.raises(dwg_converter.ConversionError):
        dwg_converter.convert(folder / "A.dwg", oda=str(folder / "oda.exe"))
    assert not (folder / dwg_converter.CACHE_FOLDER / "A.dxf").exists()


def test_unsupported_files_are_reported_not_dropped(tmp_path):
    (tmp_path / "plan.dxf").write_text("0\nEOF\n", encoding="utf-8")
    (tmp_path / "plan.pdf").write_bytes(b"%PDF")
    messages: list[str] = []
    kept = dwg_converter.prepare(
        [str(tmp_path / "plan.dxf"), str(tmp_path / "plan.pdf")], messages.append
    )
    assert kept == [str(tmp_path / "plan.dxf")]
    assert any("plan.pdf" in m and "skipped" in m for m in messages)
