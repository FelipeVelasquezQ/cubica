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
    """Write ``data`` (plain JSON values or a dataclass) as indented UTF-8 JSON."""
    if is_dataclass(data) and not isinstance(data, type):
        data = asdict(data)
    with Path(path).open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def load_learned_layers(path: str | Path | None = None) -> dict[str, str]:
    """Layer name -> concept decisions confirmed in earlier projects (empty if none)."""
    path = Path(path) if path else learned_layers_path()
    if not path.exists():
        return {}
    return read_json(path)
