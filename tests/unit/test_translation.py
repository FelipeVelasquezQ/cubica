"""Catalogues that word CUBICA's English texts in another language."""

from __future__ import annotations

import json
import re

import pytest

from cubica.domain.disciplines import DISCIPLINES
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.takeoff import DIRECT_RULES
from cubica.domain.translation import ENGLISH_CATALOGUE, Catalogue
from cubica.domain.vocabulary import CONCEPT_PATTERNS
from cubica.infrastructure.dxf.demo_plans import write_demo_plans
from cubica.infrastructure.library_repository import load_library
from cubica.infrastructure.locales import (
    DamagedCatalogueError,
    UnknownLanguageError,
    available_languages,
    load_catalogue,
    save_language,
    saved_language,
)
from cubica.services import quick_takeoff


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


def test_spanish_never_merges_two_line_items():
    """The workbook sums lines without a cost code by description and unit: two English
    descriptions worded alike in one unit would add up each other's quantities."""
    spanish = load_catalogue("es")
    lines = {(q.name, q.unit) for assembly in load_library().values() for q in assembly.quantities}
    lines |= {(name, unit) for rules in DIRECT_RULES.values() for name, unit, _formula in rules}
    worded: dict[tuple[str, str], set[str]] = {}
    for name, unit in lines:
        worded.setdefault((spanish(name), unit), set()).add(name)
    assert {key: names for key, names in worded.items() if len(names) > 1} == {}


def test_spanish_keeps_plan_names_as_they_are():
    spanish = load_catalogue("es")
    assert spanish("1.2 Bodega.dxf") == "1.2 Bodega.dxf"
    assert spanish("2024.10.05 Planta.DWG") == "2024.10.05 Planta.DWG"
    assert spanish("0.35 m") == "0,35 m"


def test_spanish_words_every_point_to_review_of_the_demo(tmp_path):
    spanish = load_catalogue("es")
    paths = [str(p) for p in write_demo_plans(tmp_path)]
    plans = quick_takeoff.analyse_files(paths, learned={})
    takeoff = quick_takeoff.compute(plans, load_library(), {})
    worded = [spanish(warning) for warning in takeoff.warnings]
    assert [w for w, s in zip(takeoff.warnings, worded, strict=True) if w == s] == []
    atypical = next(s for s in worded if "atípica" in s)
    assert re.match(r"Warehouse_ground_floor\.dxf: VIGAS DE CIMENTACION: hay una", atypical)


def test_unknown_language_names_the_available_ones():
    assert available_languages() == {"en": "English", "es": "Español"}
    with pytest.raises(UnknownLanguageError, match="es"):
        load_catalogue("fr")


def test_a_damaged_catalogue_is_listed_by_its_code(tmp_path):
    (tmp_path / "es.json").write_text('{"language": "es", "name": "Esp', encoding="utf-8")
    (tmp_path / "pt.json").write_text('{"language": "pt"}', encoding="utf-8")
    assert available_languages(tmp_path) == {"en": "English", "es": "es", "pt": "pt"}


@pytest.mark.parametrize(
    ("match", "problem"),
    [("(", "not a valid expression"), (r"(?P<n>\d+) x", "does not have: rest")],
)
def test_a_damaged_pattern_is_refused_when_loaded(tmp_path, match, problem):
    entry = {"match": match, "text": "{n} {rest}"}
    data = {"language": "xx", "name": "Test", "patterns": [entry]}
    (tmp_path / "xx.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(DamagedCatalogueError, match=problem):
        load_catalogue("xx", tmp_path)


def test_the_chosen_language_is_remembered(tmp_path):
    settings = tmp_path / "settings.json"
    assert saved_language(settings) == "en"
    save_language("es", settings)
    assert saved_language(settings) == "es"
