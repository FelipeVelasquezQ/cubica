"""Grade or suspended beams: the words on the plan decide the earthworks."""

from __future__ import annotations

import pytest

from cubica.domain.models import LayerClassification
from cubica.domain.takeoff import build_line_items


def _item(items, description):
    return next(i for i in items if i.description == description)


def _beam(name, evidence_text=None):
    from cubica.domain.models import Evidence

    evidence = (Evidence("label", "beam", evidence_text),) if evidence_text else ()
    return LayerClassification(
        name, "linear_regular", "m", 4, 20.0, 0.0, 4, 1.0, "beam", None, 3, evidence
    )


@pytest.mark.parametrize(
    ("text", "level"),
    [
        ("VIGAS DE CIMENTACION", "foundation"),
        ("VIGA DE AMARRE VC-1", "foundation"),
        ("GRADE BEAMS", "foundation"),
        ("VIGAS AEREAS", "suspended"),
        ("VIGAS ENTREPISO N+3.20", "suspended"),
        ("S-BEAM-LEVEL 2", "suspended"),
        ("VIGAS", None),  # nothing says the level
        ("VIGAS CUBIERTAS VC", None),  # negative: "VC" without a number is not a mark
    ],
)
def test_beam_level_vocabulary(text, level):
    from cubica.domain.vocabulary import beam_level

    assert beam_level([text]) == level


def test_suspended_beams_have_no_earthworks(library):
    items, _ = build_line_items([_beam("VIGAS AEREAS")], library)
    descriptions = {i.description for i in items}
    assert not any(
        "xcavation" in d or "ackfill" in d for d in descriptions
    )  # no earthworks under a suspended beam
    concrete = _item(items, "Suspended beam concrete")
    assert concrete.quantity == pytest.approx(20 * 0.30 * 0.45)  # L x b x h = 2.70 m3
    assert {"beam_width", "beam_depth"} <= set(concrete.assumptions)


def test_suspended_choice_is_visible(library):
    # a level mark on a grade beam label ("NIVEL +0.40") would drop excavation, blinding and
    # backfill: the choice must reach the user, with the text that made it
    _, warnings = build_line_items([_beam("VIGAS", "VIGA 30X40 NIVEL +0.40")], library)
    assert any(
        w.startswith("VIGAS: quantified as suspended beams") and "NIVEL +0.40" in w
        for w in warnings
    )


def test_foundation_label_makes_a_grade_beam(library):
    items, warnings = build_line_items([_beam("VIGAS", "VIGA DE CIMENTACION VC-1")], library)
    assert _item(items, "Grade beam concrete").quantity == pytest.approx(20 * 0.35 * 0.35)
    assert not any("grade beams" in w for w in warnings)


def test_beam_level_unknown_is_a_grade_beam_with_a_warning(library):
    items, warnings = build_line_items([_beam("VIGAS")], library)
    assert _item(items, "Grade beam concrete")  # default level, stated in a warning
    assert any(w.startswith("VIGAS: quantified as grade beams") for w in warnings)


def test_suspended_beams_ask_for_their_own_section():
    from cubica.domain.takeoff import required_assumptions

    assert required_assumptions([_beam("VIGAS AEREAS")]) == ["beam_width", "beam_depth"]
    assert "grade_beam_section" in required_assumptions([_beam("VIGAS DE CIMENTACION")])
