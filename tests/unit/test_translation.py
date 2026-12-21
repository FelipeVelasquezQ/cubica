"""Catalogues that word CUBICA's English texts in another language."""

from __future__ import annotations

import re

import pytest

from cubica.domain.disciplines import DISCIPLINES
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.translation import ENGLISH_CATALOGUE, Catalogue
from cubica.domain.vocabulary import CONCEPT_PATTERNS
from cubica.infrastructure.library_repository import load_library
from cubica.infrastructure.locales import (
    UnknownLanguageError,
    available_languages,
    load_catalogue,
    save_language,
    saved_language,
)


def test_phrases_patterns_and_numbers():
    catalogue = Catalogue(
        "xx",
        "Test",
        thousands=".",
        decimal=",",
        phrases={"Door": "Puerta"},
        patterns=(
            (
                re.compile(r"(?P<raw_layer>.+): (?P<n>[\d,.]+) (?P<item>\w+)"),
                "{raw_layer} {n} {item}",
            ),
        ),
    )
    assert catalogue("Door") == "Puerta"
    assert catalogue("Door: 1,234.5 Door") == "Door 1.234,5 Puerta"  # raw_ groups stay as drawn
    assert catalogue("plan.dxf: Door") == "plan.dxf: Puerta"  # the plan prefix is kept
    assert catalogue("Door · Door\nDoor") == "Puerta · Puerta\nPuerta"  # part by part
    assert catalogue("Door: 1 door") == "Door 1 puerta"  # a name lowered inside a sentence
    assert catalogue("not in the catalogue") == "not in the catalogue"
    assert ENGLISH_CATALOGUE("Door") == "Door"


def test_spanish_covers_every_library_text_assumption_and_concept():
    spanish = load_catalogue("es")
    library = load_library()
    texts = {q.name for assembly in library.values() for q in assembly.quantities}
    texts |= {
        text
        for assembly in library.values()
        for criterion in assembly.criteria
        for text in (criterion.question, *criterion.options)
        if text not in {"m2", "m3"}
    }
    texts |= {parameter.name for assembly in library.values() for parameter in assembly.parameters}
    texts |= set(ASSUMPTIONS) | {a.source for a in ASSUMPTIONS.values()}
    texts |= set(CONCEPT_PATTERNS)
    for discipline in DISCIPLINES.values():
        texts |= set(discipline["patterns"]) | set(discipline["requirements"])
        texts |= {d.then_exists for d in discipline["deductions"]}
    assert {text for text in texts if not spanish.covers(text)} == set()


def test_spanish_keeps_plan_names_as_they_are():
    spanish = load_catalogue("es")
    assert spanish("1.2 Bodega.dxf") == "1.2 Bodega.dxf"
    assert spanish("2024.10.05 Planta.DWG") == "2024.10.05 Planta.DWG"
    assert spanish("0.35 m") == "0,35 m"


def test_unknown_language_names_the_available_ones():
    assert available_languages() == {"en": "English", "es": "Español"}
    with pytest.raises(UnknownLanguageError, match="es"):
        load_catalogue("fr")


def test_a_damaged_catalogue_is_listed_by_its_code(tmp_path):
    (tmp_path / "es.json").write_text('{"language": "es", "name": "Esp', encoding="utf-8")
    (tmp_path / "pt.json").write_text('{"language": "pt"}', encoding="utf-8")
    assert available_languages(tmp_path) == {"en": "English", "es": "es", "pt": "pt"}


def test_the_chosen_language_is_remembered(tmp_path):
    settings = tmp_path / "settings.json"
    assert saved_language(settings) == "en"
    save_language("es", settings)
    assert saved_language(settings) == "es"
