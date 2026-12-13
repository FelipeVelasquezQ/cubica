"""Opening DXF files: the only place where ezdxf documents are created.

Reading strategy, from cheapest to most tolerant:

1. ``ezdxf.readfile`` for well-formed files;
2. otherwise, join the broken code/value lines some converters write (in a temporary copy, never
   next to the user's plan) and open it with ``ezdxf.recover``, which fixes structural errors.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import ezdxf
from ezdxf import recover
from ezdxf.document import Drawing as EzdxfDocument


def repair_dxf(source: str | Path, target: str | Path) -> int:
    """Join multi-line values that break the code/value pair structure of a DXF.

    Some converters write texts with unescaped line breaks, which misaligns the code/value
    sequence and makes the whole file unreadable. Returns the number of joined lines.
    """
    with Path(source).open(encoding="latin-1", newline="") as fh:
        lines = fh.read().split("\n")
    out: list[str] = []
    expecting_code, joined = True, 0
    for line in lines:
        if expecting_code:
            try:
                int(line.strip())
            except ValueError:
                if out:
                    out[-1] += "\\P" + line
                    joined += 1
                else:
                    out.append(line)
                continue
            out.append(line)
            expecting_code = False
        else:
            out.append(line)
            expecting_code = True
    with Path(target).open("w", encoding="latin-1", newline="") as fh:
        fh.write("\n".join(out))
    return joined


def open_document(path: str | Path) -> tuple[EzdxfDocument, list[str]]:
    """Open a DXF file and return ``(document, warnings)``.

    Raises :class:`FileNotFoundError` if the file does not exist and :class:`ezdxf.DXFError`
    if it cannot be read even after repair.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"DXF file not found: {path}")
    try:
        return ezdxf.readfile(path), []
    except ezdxf.DXFError:
        return _repair_and_recover(path)


def _repair_and_recover(path: Path) -> tuple[EzdxfDocument, list[str]]:
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="cubica-") as tmp:
        repaired = Path(tmp) / path.name
        joined = repair_dxf(path, repaired)
        doc, auditor = recover.readfile(repaired)
    if joined:
        warnings.append(f"{joined} broken DXF lines were joined before reading")
    if auditor.has_errors:
        warnings.append(f"{len(auditor.errors)} structural errors were fixed while reading")
    return doc, warnings
