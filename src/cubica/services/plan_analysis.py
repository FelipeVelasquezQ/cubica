"""Analyse one plan for the quick take-off.

The plan is diagnosed as drawn; the user's answers to its decisions are applied (a discarded
drawing leftover leaves the measured drawing); what remains is classified. Every answer that
changes a quantity leaves a note, so nothing is dropped silently.
"""

from __future__ import annotations

from cubica.domain.models import Drawing, PlanAnalysis
from cubica.services import classification, diagnosis

OUTLIER = "OUTLIER_ENTITY"


def analyse_plan(
    path: str,
    drawing: Drawing,
    learned: dict[str, str] | None = None,
    answers: dict[tuple[str, str], str] | None = None,
) -> PlanAnalysis:
    """Diagnose ``drawing``, apply ``answers`` ((rule, layer) -> option) and classify it with the
    layer memory ``learned``. Answers to decisions the plan no longer raises are dropped."""
    result = diagnosis.analyze(drawing)
    raised = {(d.rule, d.layer) for d in result.decisions}
    answers = {key: option for key, option in (answers or {}).items() if key in raised}
    discard = {
        layer for (rule, layer), option in answers.items() if (rule, option) == (OUTLIER, "discard")
    }
    measured, notes = diagnosis.discard_outliers(drawing, discard)
    notes += [
        f"{layer}: the atypical line(s) are kept and measured as drawn (your answer)"
        for (rule, layer), option in answers.items()
        if (rule, option) == (OUTLIER, "keep")
    ]
    layers = classification.classify(measured, learned)
    return PlanAnalysis(path, drawing, measured, layers, result, answers, notes)
