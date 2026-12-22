"""The window in Spanish: every text it shows is worded by the catalogue."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from cubica.infrastructure.locales import load_catalogue

SCRIPT = Path(__file__).with_name("spanish_window.py")


def _english(text: str, worded: set[str]) -> bool:
    """True when ``text`` still reads as English: a part of it is neither Spanish already, a
    name from the plan, a number nor a code."""
    for part in re.split(r" · |\n|: ", text.strip()):
        part = part.strip()
        if (
            part in worded
            or part[:1].lower() + part[1:] in worded
            or not re.search(r"[a-z]{3}", part)  # layer names, units, numbers
            or re.fullmatch(r".+\.(dxf|dwg)|\w+_\w+|CUBICA v[\d.]+", part)  # plans, codes
        ):
            continue
        return True
    return False


def test_the_spanish_window_leaves_nothing_in_english(tmp_path):
    run = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path)], capture_output=True, text=True, timeout=120
    )
    if run.returncode == 3:
        pytest.skip("Tk is not available")
    assert run.returncode == 0, run.stderr
    spanish = load_catalogue("es")
    worded = set(spanish.phrases.values())
    # the inventory report is a technical listing and stays in English (data/locales/README.md)
    shown = [text for text in json.loads(run.stdout) if text.count("\n") < 3]
    assert [text for text in shown if _english(text, worded)] == []
