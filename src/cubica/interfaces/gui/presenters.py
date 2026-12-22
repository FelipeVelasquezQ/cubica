"""What the views show, computed without Tk: labels, groupings, counts and orderings.

Every function here only rearranges results of the services for display; none of them decides a
quantity. Keeping them apart from the widgets lets them be tested without a screen.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from cubica.domain.diagnostics import RULES
from cubica.domain.disciplines import DISCIPLINES
from cubica.domain.engine import Assembly
from cubica.domain.models import (
    ConsolidatedLine,
    Decision,
    Drawing,
    InventoryResult,
    LayerClassification,
    LineItem,
    PlanAnalysis,
)
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.takeoff import consolidate, consolidation_key, double_counted_pedestals
from cubica.interfaces.language import t
from cubica.interfaces.text_reports import layer_measure

OTHER_CHAPTER = "Other line items"
OTHER_DISCIPLINE = "Other"
# decisions the application can apply; the others are checked on the plan
ANSWERABLE_RULES = {"OUTLIER_ENTITY"}


# Values that are not on the plan


def name_of(key: str) -> str:
    """The one way a key is named on screen: ``wall_height`` -> ``Wall height``, or the name the
    current language gives it."""
    worded = t(key)
    if worded == key:
        worded = key.replace("_", " ")
    return worded[:1].upper() + worded[1:]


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


# Symbols the direct rules read from the plan (domain.takeoff)
PLAN_SYMBOLS = {
    "count": ("Pieces on the plan", "ea"),
    "length": ("Length on the plan", "m"),
    "area": ("Area on the plan", "m2"),
    "weight": ("Linear weight of the profile", "kg/m"),
}


def symbol_names(
    library: dict[str, Assembly], assembly_ids: Iterable[str | None]
) -> dict[str, tuple[str, str]]:
    """Symbol -> (name, unit) in the assemblies ``assembly_ids``: their parameters, the
    intermediate quantities their formulas chain on and the contract criteria they read."""
    names: dict[str, tuple[str, str]] = {}
    for aid in assembly_ids:
        assembly = library.get(aid) if aid else None
        if assembly is None:
            continue
        for parameter in assembly.parameters:
            names.setdefault(parameter.code, (parameter.name, parameter.unit))
        for quantity in assembly.quantities:
            names.setdefault(quantity.code, (quantity.name, quantity.unit))
        for criterion in assembly.criteria:
            names.setdefault(criterion.code, (criterion.question, ""))
    return names


def assumption_entry(
    key: str, values: dict[str, float], names: dict[str, tuple[str, str]] | None = None
) -> tuple[str, str]:
    """An assumption a line item used, as (name, value): one of :data:`ASSUMPTIONS`, or a
    library parameter left at its default (recorded as ``name=value``), named as the library
    names it when ``names`` (from :func:`symbol_names`) has it."""
    if key in ASSUMPTIONS:
        default = ASSUMPTIONS[key]
        return name_of(key), format_value(values.get(key, default.value), default.unit)
    code, _equals, value = key.partition("=")
    name, unit = (names or {}).get(code, (name_of(code.strip("_")), ""))
    if unit and re.fullmatch(r"-?\d+(\.\d+)?", value):  # not a list, such as openings
        value = format_value(float(value), unit)
    return f"{name} · library", value


def formula_legend(
    formulas: Iterable[str], names: dict[str, tuple[str, str]]
) -> list[tuple[str, str]]:
    """(symbol, name) for every symbol of ``formulas`` that has a name, in order of
    appearance: library symbols, the values of :data:`ASSUMPTIONS` and what the plan gives."""
    legend: dict[str, str] = {}
    for formula in formulas:
        for symbol in re.findall(r"[A-Za-z_]\w*", formula):
            if symbol in legend:
                continue
            if symbol in names:
                legend[symbol] = names[symbol][0]
            elif symbol in ASSUMPTIONS:
                legend[symbol] = name_of(symbol)
            elif symbol in PLAN_SYMBOLS:
                legend[symbol] = PLAN_SYMBOLS[symbol][0]
    return list(legend.items())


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


# Plans and layers


@dataclass(frozen=True)
class PackageColumn:
    """One column of the package summary on the Plans view."""

    title: str
    tone: str  # "ok", "warn" or "bad"
    entries: list[str]


def package_columns(inventory: InventoryResult) -> list[PackageColumn]:
    """What the open plans let you quantify: measured on them, deduced from what is drawn, and
    what this package cannot determine."""
    return [
        PackageColumn(
            "Measurable on the plans", "ok", [concept_label(k) for k in inventory.detected]
        ),
        PackageColumn(
            "Deduced from what is drawn",
            "warn",
            [concept_label(d.element) for d in inventory.deduced],
        ),
        PackageColumn(
            "Not determinable with these plans",
            "bad",
            [concept_label(m.data) for m in inventory.undeterminable],
        ),
    ]


def preview_extent(
    boxes: list[tuple[float, float, float, float]],
) -> tuple[float, float, float, float]:
    """The part of the plan the preview frames: every box whose centre is not far outside the
    rest (beyond three interquartile ranges), so one leftover line far away does not shrink the
    building to a dot. The leftover is still drawn, cut by the edge of the preview."""

    def fences(values: list[float]) -> tuple[float, float]:
        values = sorted(values)
        q1, q3 = values[len(values) // 4], values[(3 * len(values)) // 4]
        spread = max(q3 - q1, 1e-6)
        return q1 - 3 * spread, q3 + 3 * spread

    (xlo, xhi) = fences([(b[0] + b[2]) / 2 for b in boxes])
    (ylo, yhi) = fences([(b[1] + b[3]) / 2 for b in boxes])
    kept = [
        b for b in boxes if xlo <= (b[0] + b[2]) / 2 <= xhi and ylo <= (b[1] + b[3]) / 2 <= yhi
    ] or boxes
    return (
        min(b[0] for b in kept),
        min(b[1] for b in kept),
        max(b[2] for b in kept),
        max(b[3] for b in kept),
    )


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
    found = [f"{t(e.signal)}: {e.text}" for e in layer.evidence if e.concept == layer.concept]
    return "; ".join(dict.fromkeys(found)) or "—"


def measure_text(layer: LayerClassification) -> str:
    """What the plan gives for a layer, in the layer's unit."""
    return f"{layer_measure(layer)} {layer.unit}"


def found_on_plan(layer: LayerClassification) -> str:
    return f"{layer.entities} entities · {measure_text(layer)}"


def concept_label(concept: str | None) -> str:
    return name_of(concept) if concept else t("Not recognised")


def answerable(decision: Decision) -> bool:
    return decision.rule in ANSWERABLE_RULES and bool(RULES[decision.rule].options)


# What to do about a decision without answer buttons: the take-off measures the plan as drawn
REVIEW_HINTS = {
    "OUTLINE_DRAWN": "Measured as drawn. Check the measuring rule on the plan; if the layer is "
    "not what the table says, correct it there.",
    "EMPTY_LAYER": "Nothing is measured on this layer. If the element is drawn on another "
    "layer, check that layer in the table.",
    "AMBIGUOUS_BLOCK": "Counted as drawn. Check on the plan what the block is, and correct the "
    "layer in the table if needed.",
    "MULTI_VIEW_SUM": "Every view is added up. If two views show the same element, keep it on "
    "one view only.",
}
DEFAULT_REVIEW_HINT = "Measured as drawn. Check it on the plan."


def review_hint(decision: Decision) -> str:
    """What the user can do about ``decision`` when it has no answer buttons."""
    return REVIEW_HINTS.get(decision.rule, DEFAULT_REVIEW_HINT)


def decision_title(decision: Decision) -> str:
    return f"{decision.layer} · {RULES[decision.rule].title.lower()}"


def decision_question(decision: Decision) -> str:
    rule = RULES[decision.rule]
    impact = f" It adds {decision.impact_m:,.1f} m to the take-off." if decision.impact_m else ""
    return f"{decision.detail}. {rule.question}{impact}"


def option_label(option: str, suggested: str | None) -> str:
    text = option.replace("_", " ").capitalize()
    return f"{text} · suggested" if option == suggested else text


# Quantities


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


# 3D model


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
