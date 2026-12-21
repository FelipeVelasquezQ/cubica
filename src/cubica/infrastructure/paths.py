"""Resolution of the folders that hold editable data.

The data files (assembly library, learned layers, language catalogues, settings) must stay
editable without rebuilding the executable, so they are looked up:

1. in the folder named by the ``CUBICA_DATA_DIR`` environment variable, if set;
2. next to the executable when running as a PyInstaller bundle;
3. in ``<repo>/data`` when running from source.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

LIBRARY_FILE = "library.json"
LEARNED_LAYERS_FILE = "learned_layers.json"
LOCALES_DIR = "locales"
SETTINGS_FILE = "settings.json"


def application_dir() -> Path:
    """Folder of the executable (frozen) or of the repository (source checkout)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[3]


def data_dir() -> Path:
    """Folder that contains ``library.json``, ``learned_layers.json`` and ``locales/``."""
    override = os.environ.get("CUBICA_DATA_DIR")
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        return application_dir()
    return application_dir() / "data"


def library_path() -> Path:
    return data_dir() / LIBRARY_FILE


def learned_layers_path() -> Path:
    return data_dir() / LEARNED_LAYERS_FILE


def locales_dir() -> Path:
    return data_dir() / LOCALES_DIR


def settings_path() -> Path:
    return data_dir() / SETTINGS_FILE
