"""One plan analysed for the quick take-off, with the user's answers to its decisions."""

from __future__ import annotations

import pytest

from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.services.plan_analysis import analyse_plan

OUTLIER = ("OUTLIER_ENTITY", "VIGAS")


def _vigas(analysis):
    return next(x for x in analysis.layers if x.layer == "VIGAS")


def test_without_answers_the_plan_is_measured_as_drawn(synthetic_plan):
    drawing = read_drawing(synthetic_plan)
    analysis = analyse_plan(str(synthetic_plan), drawing, {})
    assert analysis.measured is drawing and not analysis.notes
    assert OUTLIER in {(d.rule, d.layer) for d in analysis.open_decisions}
    assert _vigas(analysis).length == pytest.approx(440.7, abs=0.1)  # the 400 m leftover in
    assert analysis.name == synthetic_plan.name


def test_a_discarded_leftover_leaves_the_measured_drawing_with_a_note(synthetic_plan):
    drawing = read_drawing(synthetic_plan)
    analysis = analyse_plan(str(synthetic_plan), drawing, {}, {OUTLIER: "discard"})
    assert _vigas(analysis).length == pytest.approx(40.7, abs=0.1)
    assert len(analysis.measured.entities) == len(drawing.entities) - 1
    assert analysis.notes == ["VIGAS: 1 line(s) discarded as drawing leftovers (your answer)"]
    assert OUTLIER not in {(d.rule, d.layer) for d in analysis.open_decisions}
    # the diagnosis still sees the plan as drawn, so the answer can be changed back
    assert OUTLIER in {(d.rule, d.layer) for d in analysis.diagnosis.decisions}


def test_a_kept_leftover_is_measured_and_said(synthetic_plan):
    drawing = read_drawing(synthetic_plan)
    analysis = analyse_plan(str(synthetic_plan), drawing, {}, {OUTLIER: "keep"})
    assert _vigas(analysis).length == pytest.approx(440.7, abs=0.1)
    assert analysis.notes == [
        "VIGAS: the atypical line(s) are kept and measured as drawn (your answer)"
    ]


def test_answers_to_decisions_the_plan_does_not_raise_are_dropped(synthetic_plan):
    drawing = read_drawing(synthetic_plan)
    stale = {("OUTLIER_ENTITY", "MUROS"): "discard"}  # answered on an earlier version
    analysis = analyse_plan(str(synthetic_plan), drawing, {}, stale)
    assert analysis.answers == {} and not analysis.notes
