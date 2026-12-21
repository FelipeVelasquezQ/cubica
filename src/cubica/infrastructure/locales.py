"""Language catalogues (``data/locales/<code>.json``) and the user's language preference."""

from __future__ import annotations

import json
from pathlib import Path

from cubica.domain.translation import ENGLISH, ENGLISH_CATALOGUE, Catalogue, catalogue_from_data
from cubica.infrastructure.json_files import read_json, write_json
from cubica.infrastructure.paths import locales_dir, settings_path


class UnknownLanguageError(ValueError):
    """No catalogue for the requested language."""


def available_languages(folder: Path | None = None) -> dict[str, str]:
    """Language code -> its own name, English first."""
    folder = folder or locales_dir()
    found = {ENGLISH: ENGLISH_CATALOGUE.name}
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            found[path.stem] = read_json(path)["name"]
        except (OSError, ValueError, KeyError):  # damaged: listed by code, loading it reports why
            found[path.stem] = path.stem
    return found


def load_catalogue(language: str, folder: Path | None = None) -> Catalogue:
    if language == ENGLISH:
        return ENGLISH_CATALOGUE
    path = (folder or locales_dir()) / f"{language}.json"
    if not path.is_file():
        raise UnknownLanguageError(
            f"No catalogue for language '{language}'. Available: "
            + ", ".join(available_languages(folder))
        )
    return catalogue_from_data(read_json(path))


def saved_language(path: Path | None = None) -> str:
    """The language chosen in the desktop application, English when none was saved."""
    path = path or settings_path()
    try:
        return read_json(path).get("language", ENGLISH)
    except (OSError, json.JSONDecodeError, AttributeError):
        return ENGLISH


def save_language(language: str, path: Path | None = None) -> None:
    path = path or settings_path()
    try:
        settings = read_json(path)
    except (OSError, json.JSONDecodeError):
        settings = {}
    write_json(path, {**settings, "language": language})
