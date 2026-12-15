"""The layer memory: shipped empty, kept on rebuild, safe on a failed write."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_shipped_layer_memory_is_empty():
    # decisions of one project (L1 = rebar, P = ignore...) must not apply to every user's plans
    memory = json.loads((ROOT / "data" / "learned_layers.json").read_text(encoding="utf-8"))
    assert memory == {}


def test_rebuild_keeps_the_users_layer_memory():
    script = (ROOT / "packaging" / "build.bat").read_text(encoding="utf-8")
    assert "if not exist dist\\learned_layers.json" in script


def test_learned_layer_memory_survives_a_failed_write(tmp_path, monkeypatch):
    import json

    from cubica.infrastructure import json_files

    memory = tmp_path / "learned_layers.json"
    json_files.save_learned_layers({"MUROS": "wall"}, memory)

    def broken_dump(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(json, "dump", broken_dump)
    with pytest.raises(OSError):
        json_files.save_learned_layers({"VIGAS": "beam"}, memory)
    monkeypatch.undo()
    assert json_files.load_learned_layers(memory) == {"MUROS": "wall"}  # the previous file is kept


def test_a_damaged_layer_memory_is_reported_not_fatal(tmp_path):
    from cubica.infrastructure.json_files import load_learned_layers

    memory = tmp_path / "learned_layers.json"
    memory.write_text('{"MUROS": "wall",', encoding="utf-8")
    warnings: list[str] = []
    assert load_learned_layers(memory, warnings) == {}  # reported in warnings, not raised
    assert any("learned_layers.json" in w for w in warnings)
