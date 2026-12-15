"""Concept patterns: one vocabulary for classification and for the discipline inventory."""

from __future__ import annotations

import re

import pytest

from cubica.domain.disciplines import DISCIPLINES
from cubica.domain.vocabulary import CONCEPT_PATTERNS, matching_concepts


def _concepts(name: str) -> set[str]:
    return {c for c, pattern in CONCEPT_PATTERNS.items() if re.search(pattern, name, re.I)}


@pytest.mark.parametrize(
    ("name", "concept"),
    [
        ("ZAPATAS", "footing"),  # plural layer name
        ("MUROS", "wall"),
        ("PUERTAS", "door"),
        ("LOSAS", "slab"),
        ("PEDESTALES", "pedestal"),
        ("A-MUR-EXT", "wall"),  # names the inventory knew and the classifier did not
        ("A-DOOR", "door"),
        ("E-ILUMINACION", "light_fixture"),
        ("TABLEROS", "panelboard"),
    ],
)
def test_layer_names_found_in_real_plans(name, concept):
    assert concept in _concepts(name)


@pytest.mark.parametrize(
    ("name", "concept"),
    [
        ("ZAPATERIA", "footing"),  # a word that only starts like the concept
        ("MUROSA", "wall"),
        ("PANEL SOLAR", "panelboard"),  # the inventory's broad "PANEL" matched this
        ("LIGHTWEIGHT CONCRETE", "light_fixture"),
    ],
)
def test_plausible_false_positives(name, concept):
    assert concept not in _concepts(name)


def test_disciplines_reuse_the_concept_patterns():
    # an element the classifier knows is recognised the same way by the inventory
    for discipline in DISCIPLINES.values():
        for element, pattern in discipline["patterns"].items():
            if element in CONCEPT_PATTERNS:
                assert pattern == CONCEPT_PATTERNS[element], element


@pytest.mark.parametrize(
    ("text", "behaviour", "concept", "other"),
    [
        ("V-1", "linear_variable", "beam", "window"),  # a mark on lines: a beam
        ("V-1 0.30x0.45", "linear_regular", "beam", "window"),
        ("V-1", "point", "window", "beam"),  # the same mark on blocks: a window
        ("V12", "area", "window", "beam"),
    ],
)
def test_the_shared_mark_follows_the_geometry(text, behaviour, concept, other):
    found = matching_concepts(text, behaviour)
    assert concept in found
    assert other not in found


def test_a_word_is_not_overruled_by_the_geometry():
    # "VENTANA" and "VIGA" name the concept themselves: only the bare mark depends on geometry
    assert "window" in matching_concepts("VENTANA V-1", "linear_variable")
    assert "beam" in matching_concepts("VIGA V-1", "point")
    assert matching_concepts("MURO", "point") == ["wall"]
