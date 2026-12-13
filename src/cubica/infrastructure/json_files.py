"""Reading and writing of the JSON files CUBICA uses (projects, mappings, learned layers)."""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from cubica.infrastructure.paths import learned_layers_path


def read_json(path: str | Path) -> Any:
    with Path(path).open(encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str | Path, data: Any) -> None:
    """Write ``data`` (plain JSON values or a dataclass) as indented UTF-8 JSON.

    The file is replaced in one step: a failed write (disk full, crash) leaves the previous
    content intact instead of an empty or half-written file.
    """
    if is_dataclass(data) and not isinstance(data, type):
        data = asdict(data)
    path = Path(path)
    partial = path.with_name(path.name + ".tmp")
    try:
        with partial.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        partial.replace(path)
    finally:
        partial.unlink(missing_ok=True)


def load_learned_layers(
    path: str | Path | None = None, warnings: list[str] | None = None
) -> dict[str, str]:
    """Layer name -> concept decisions confirmed in earlier projects (empty if none).

    A damaged memory file is not fatal: the plans are classified without it, and a warning is
    added to ``warnings`` (the file is left untouched so it can be repaired).
    """
    path = Path(path) if path else learned_layers_path()
    if not path.exists():
        return {}
    try:
        memory = read_json(path)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        problem = str(exc)
    else:
        if isinstance(memory, dict):
            return memory
        problem = "it is not a table of layer -> concept"
    if warnings is not None:
        warnings.append(f"The layer memory {path.name} is damaged and was not used: {problem}")
    return {}


def save_learned_layers(decisions: dict[str, str], path: str | Path | None = None) -> int:
    """Merge confirmed ``layer -> concept`` decisions into the memory file.

    A decision replaces any earlier one for the same layer name (case-insensitive). Returns the
    number of layers in the memory after saving.
    """
    path = Path(path) if path else learned_layers_path()
    # read strictly: a damaged memory raises ValueError instead of being overwritten
    memory = read_json(path) if path.exists() else {}
    if not isinstance(memory, dict):
        raise ValueError(f"The layer memory {path.name} is damaged; repair or delete it.")
    for layer, concept in decisions.items():
        for existing in [k for k in memory if k.strip().upper() == layer.strip().upper()]:
            del memory[existing]
        memory[layer] = concept
    write_json(path, dict(sorted(memory.items(), key=lambda item: item[0].upper())))
    return len(memory)
