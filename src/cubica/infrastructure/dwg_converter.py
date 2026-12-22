"""Automatic DWG -> DXF conversion through ODA File Converter.

DWG is a closed format and no open library reads it reliably. ODA File Converter (free) does,
and it accepts command-line arguments, so the application can call it transparently.

Download: https://www.opendesign.com/guestfiles/oda_file_converter
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

# Usual install locations, searched in order.
SEARCH_PATTERNS = [
    r"C:\Program Files\ODA\*\ODAFileConverter.exe",
    r"C:\Program Files\ODA\*\*\ODAFileConverter.exe",
    r"C:\Program Files (x86)\ODA\*\ODAFileConverter.exe",
    r"C:\Program Files (x86)\ODA\*\*\ODAFileConverter.exe",
    r"C:\ODA\*\ODAFileConverter.exe",
    "/usr/bin/ODAFileConverter",
    "/opt/ODAFileConverter/ODAFileConverter",
]

DOWNLOAD_URL = "https://www.opendesign.com/guestfiles/oda_file_converter"
CONVERSION_TIMEOUT_S = 600
CACHE_FOLDER = "_dxf"


class ConversionError(RuntimeError):
    """DWG conversion failed; the message is meant for the end user."""


def find_oda(manual_path: str | None = None) -> str | None:
    """Return the converter path, or ``None`` when it is not installed."""
    if manual_path and Path(manual_path).exists():
        return manual_path
    env = os.environ.get("ODA_CONVERTER")
    if env and Path(env).exists():
        return env
    for pattern in SEARCH_PATTERNS:
        hits = sorted(glob.glob(pattern))  # noqa: PTH207 - absolute patterns with wildcards
        if hits:
            return hits[-1]  # most recent version
    return shutil.which("ODAFileConverter")


def convert(
    dwg: str | Path,
    target_dir: str | Path | None = None,
    oda: str | None = None,
    version: str = "ACAD2010",
) -> str:
    """Convert one DWG to DXF and return the DXF path."""
    dwg = Path(dwg).resolve()
    if not dwg.exists():
        raise ConversionError(f"File not found:\n{dwg}")

    exe = find_oda(oda)
    if not exe:
        raise ConversionError(
            "ODA File Converter, needed to read DWG files, was not found.\n\n"
            f"Download it for free from:\n{DOWNLOAD_URL}\n\n"
            "Once installed, the application detects it automatically. "
            "Alternatively, convert the plan to DXF manually."
        )

    target = Path(target_dir) if target_dir else dwg.parent / CACHE_FOLDER
    target.mkdir(parents=True, exist_ok=True)
    output = target / (dwg.stem + ".dxf")
    # A failed run leaves no file behind, so an earlier conversion must not survive it.
    output.unlink(missing_ok=True)

    # ODA converts whole folders, not single files: isolate the DWG in a temporary folder.
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy2(dwg, tmp)
        command = [exe, tmp, str(target), version, "DXF", "0", "1"]
        try:
            subprocess.run(
                command,
                timeout=CONVERSION_TIMEOUT_S,
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as exc:
            raise ConversionError("The conversion exceeded the time limit (10 minutes).") from exc
        except OSError as exc:
            raise ConversionError(f"The conversion failed:\n{exc}") from exc

    if output.exists():
        return str(output)
    # Never fall back to another DXF of the shared cache folder: it may be a different plan.
    raise ConversionError(
        "ODA File Converter did not produce a DXF file.\n"
        "Check that the DWG is not damaged or protected."
    )


def prepare(paths: list[str], notify: Callable[[str], None] | None = None) -> list[str]:
    """Take a mix of DWG and DXF paths and return DXF paths only.

    DXF files pass through. DWG files are converted, reusing an earlier conversion when it is
    newer than the original.
    """
    output = []
    for raw in paths:
        path = Path(raw)
        suffix = path.suffix.lower()
        if suffix == ".dxf":
            output.append(raw)
            continue
        if suffix != ".dwg":
            if notify:
                notify(f"    {path.name} - skipped: CUBICA reads DWG and DXF plans only")
            continue
        target = path.parent / CACHE_FOLDER
        previous = target / (path.stem + ".dxf")
        if previous.exists() and previous.stat().st_mtime >= path.stat().st_mtime:
            if notify:
                notify(f"    {path.name} - existing conversion")
            output.append(str(previous))
            continue
        if notify:
            notify(f"    {path.name} - converting to DXF...")
        output.append(convert(path, target))
    return output
