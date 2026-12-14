"""What the views show, computed without Tk: labels, groupings, counts and orderings.

Every function here only rearranges results of the services for display; none of them decides a
quantity. Keeping them apart from the widgets lets them be tested without a screen.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from cubica.domain.diagnostics import RULES
from cubica.domain.disciplines import DISCIPLINES
from cubica.domain.engine import Assembly
from cubica.domain.models import (
    ConsolidatedLine,
    Decision,
    Drawing,
    LayerClassification,
    LineItem,
    PlanAnalysis,
)
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.takeoff import consolidate, consolidation_key, double_counted_pedestals
from cubica.interfaces.text_reports import layer_measure

OTHER_CHAPTER = "Other line items"
OTHER_DISCIPLINE = "Other"
# decisions the application can apply; the others are checked on the plan
ANSWERABLE_RULES = {"OUTLIER_ENTITY"}


# --------------------------------------------------------------------------
# Values that are not on the plan
# --------------------------------------------------------------------------


def assumption_label(key: str) -> str:
    """The one way an assumption is named on screen: ``wall_height`` -> ``Wall height``."""
    return key.replace("_", " ").capitalize()


def number_text(value: float, unit: str) -> str:
    """A value as it is typed: counts without decimals, the rest with two."""
    if unit == "ea" and float(value).is_integer():
        return str(int(value))
    return f"{value:.2f}"


def format_value(value: float, unit: str) -> str:
    """A value with its unit; fractions (unit ``-``) have none."""
    text = number_text(value, unit)
    return text if unit == "-" else f"{text} {unit}"


def usual_value(key: str) -> str:
    default = ASSUMPTIONS[key]
    return f"{format_value(default.value, default.unit)} · {default.source}"


def assumption_entry(key: str, values: dict[str, float]) -> tuple[str, str]:
    """An assumption a line item used, as (name, value): one of :data:`ASSUMPTIONS`, or a
    library parameter left at its default (recorded as ``name=value``)."""
    if key in ASSUMPTIONS:
        default = ASSUMPTIONS[key]
        return assumption_label(key), format_value(values.get(key, default.value), default.unit)
    name, _equals, value = key.partition("=")
    return f"{assumption_label(name.strip('_'))} (library)", value


def usage(items: list[LineItem]) -> Counter[str]:
    """How many line items use each assumption."""
    return Counter(key for item in items for key in item.assumptions)


def values_by_discipline(
    keys: list[str], items: list[LineItem], layers: list[LayerClassification]
) -> list[tuple[str, list[str]]]:
    """``keys`` grouped by the discipline of the layers whose line items use them, in the order
    of :data:`ASSUMPTIONS` (a value used by two disciplines is listed under the first)."""
    discipline = {layer.layer: layer.discipline for layer in layers}
    groups: dict[str, list[str]] = {}
    for key in keys:
        users = [discipline.get(i.layer) for i in items if key in i.assumptions]
        name = discipline_name(next((d for d in users if d), None))
        groups.setdefault(name, []).append(key)
    return list(groups.items())


def discipline_name(key: str | None) -> str:
    return DISCIPLINES[key]["name"] if key in DISCIPLINES else OTHER_DISCIPLINE


# --------------------------------------------------------------------------
# Plans and layers
# --------------------------------------------------------------------------


def units_text(drawing: Drawing) -> str:
    how = "inferred from the drawing" if drawing.units.inferred else "declared"
    return f"{drawing.units.name} · {how}"


def plan_summary(state: PlanAnalysis) -> str:
    quantified = [x for x in state.layers if x.concept]
    return f"{len(state.layers)} layers · {len(quantified)} recognised"


def is_confident(layer: LayerClassification, confident_score: int) -> bool:
    return layer.concept is not None and layer.confidence >= confident_score


def evidence_strength(layer: LayerClassification, confident_score: int) -> str:
    if any(e.signal == "learned" for e in layer.evidence):
        return "your answer"
    if layer.concept is None:
        return "none"
    word = "confident" if layer.confidence >= confident_score else "weak"
    return f"{word} · {layer.confidence}"


def evidence_text(layer: LayerClassification) -> str:
    """The labels, block names and layer names that point to the layer's concept."""
    found = [f"{e.signal}: {e.text}" for e in layer.evidence if e.concept == layer.concept]
    return "; ".join(dict.fromkeys(found)) or "—"


def measure_text(layer: LayerClassification) -> str:
    """What the plan gives for a layer, in the layer's unit."""
    return f"{layer_measure(layer)} {layer.unit}"


def found_on_plan(layer: LayerClassification) -> str:
    return f"{layer.entities} entities · {measure_text(layer)}"


def concept_label(concept: str | None) -> str:
    return concept.replace("_", " ").capitalize() if concept else "Not recognised"


def answerable(decision: Decision) -> bool:
    return decision.rule in ANSWERABLE_RULES and bool(RULES[decision.rule].options)


def decision_title(decision: Decision) -> str:
    return f"{decision.layer} · {RULES[decision.rule].title.lower()}"


def decision_question(decision: Decision) -> str:
    rule = RULES[decision.rule]
    impact = f" It adds {decision.impact_m:,.1f} m to the take-off." if decision.impact_m else ""
    return f"{decision.detail}. {rule.question}{impact}"


def option_label(option: str, suggested: str | None) -> str:
    text = option.replace("_", " ").capitalize()
    return f"{text} · suggested" if option == suggested else text


# --------------------------------------------------------------------------
# Quantities
# --------------------------------------------------------------------------


def origin_label(line: ConsolidatedLine) -> str:
    """``Measured`` when every number comes from the plan, else how many values were assumed."""
    return f"Assumed · {len(line.assumptions)}" if line.assumptions else "Measured"


def contributing_items(line: ConsolidatedLine, items: list[LineItem]) -> list[LineItem]:
    """The line items that were added up into ``line``."""
    key = consolidation_key(line.cost_code, line.description, line.unit)
    return [i for i in items if consolidation_key(i.cost_code, i.description, i.unit) == key]


def by_chapter(
    lines: list[ConsolidatedLine], items: list[LineItem], library: dict[str, Assembly]
) -> list[tuple[str, list[ConsolidatedLine]]]:
    """Lines grouped by the library chapter of their assembly, chapters in their numbering
    order; lines without an assembly go last."""
    groups: dict[str, list[ConsolidatedLine]] = {}
    for line in lines:
        assembly = next((i.assembly for i in contributing_items(line, items) if i.assembly), None)
        chapter = library[assembly].chapter if assembly in library else OTHER_CHAPTER
        groups.setdefault(chapter, []).append(line)
    return sorted(groups.items(), key=lambda g: (g[0] == OTHER_CHAPTER, g[0]))


def flagged_lines(lines: list[ConsolidatedLine], items: list[LineItem]) -> set[int]:
    """Indexes of the lines whose pedestal concrete may also be counted with the footings."""
    suspects = {
        (plan, layer)
        for plan in {i.plan for i in items}
        for layer in double_counted_pedestals([i for i in items if i.plan == plan])
    }
    return {
        n
        for n, line in enumerate(lines)
        if any(
            (i.plan, i.layer) in suspects and i.concept == "pedestal"
            for i in contributing_items(line, items)
        )
    }


@dataclass(frozen=True)
class Figures:
    lines: int
    measured: int
    assumed: int
    review: int


def figures(lines: list[ConsolidatedLine], warnings: list[str]) -> Figures:
    assumed = sum(bool(line.assumptions) for line in lines)
    return Figures(len(lines), len(lines) - assumed, assumed, len(warnings))


def matches(line: ConsolidatedLine, query: str, origin: str) -> bool:
    """The filter of the quantities table: ``origin`` is all, assumed or measured; ``query``
    is searched in the code, description and layers."""
    if origin == "assumed" and not line.assumptions:
        return False
    if origin == "measured" and line.assumptions:
        return False
    text = " ".join([line.cost_code or "", line.description, *line.layers]).lower()
    return query.strip().lower() in text


def review_point(warning: str) -> tuple[str, str]:
    """A point to review split into what it is about (plan, layer) and what to check."""
    parts = warning.split(": ")
    subject = []
    while len(parts) > 1 and " " not in parts[0] and len(parts[0]) <= 40:
        subject.append(parts.pop(0))
    return " · ".join(subject), ": ".join(parts)


def parse_value(text: str, unit: str) -> float | None:
    """The number typed for an assumption, or None when it is not valid.

    Lengths, counts and weights must be greater than zero; a fraction (unit ``-``, such as
    waste) may be zero. A comma is read as the decimal mark.
    """
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(value) or value < 0 or (value == 0 and unit != "-"):
        return None
    return value


def value_rule(unit: str) -> str:
    """What :func:`parse_value` accepts, in words."""
    return "zero or more" if unit == "-" else "greater than zero"


# --------------------------------------------------------------------------
# 3D model
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Change:
    description: str
    unit: str
    quantity: float
    delta: float  # against the take-off's values


def changes(base: list[LineItem], trial: list[LineItem]) -> list[Change]:
    """Each consolidated line of ``trial`` with how much it moved against ``base``; the lines
    that moved most come first, then the largest."""

    def key(line: ConsolidatedLine) -> tuple:
        return consolidation_key(line.cost_code, line.description, line.unit)

    before = {key(x): x.quantity for x in consolidate(base)}
    lines = [
        Change(x.description, x.unit, x.quantity, round(x.quantity - before.get(key(x), 0.0), 2))
        for x in consolidate(trial)
    ]
    return sorted(lines, key=lambda c: (-abs(c.delta), -c.quantity))


def delta_text(delta: float) -> str:
    return f"{delta:+,.2f} vs the take-off" if delta else "as in the take-off"


def trial_steps(current: float, step: float = 0.2, count: int = 2) -> list[float]:
    """Values to try around ``current``: ``count`` steps below and above, all above zero."""
    values = {round(current + n * step, 2) for n in range(-count, count + 1)}
    return sorted(v for v in values if v > 0)
