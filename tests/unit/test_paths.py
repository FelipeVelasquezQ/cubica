"""Data files are found in the repository, next to the executable, or where the user says."""

from __future__ import annotations

import sys

from cubica.infrastructure import paths


def test_source_checkout_uses_the_data_folder(monkeypatch):
    monkeypatch.delenv("CUBICA_DATA_DIR", raising=False)
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert paths.library_path().parent.name == "data"
    assert paths.library_path().is_file()


def test_executable_uses_its_own_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("CUBICA_DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Cubica.exe"))
    assert paths.library_path() == tmp_path.resolve() / "library.json"
    assert paths.learned_layers_path() == tmp_path.resolve() / "learned_layers.json"


def test_environment_variable_wins(monkeypatch, tmp_path):
    monkeypatch.setenv("CUBICA_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert paths.data_dir() == tmp_path
