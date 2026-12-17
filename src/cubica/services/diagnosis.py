"""Automatic diagnosis of a plan: situations that need a human decision.

Detects the situations listed in :data:`cubica.domain.diagnostics.RULES` in a drawing and
returns them as a short list of questions with a suggested answer.
"""

from __future__ import annotations

import collections
import math
from dataclasses import replace
from itertools import pairwise

from cubica.domain.diagnostics import OUTLIER_FACTOR
from cubica.domain.models import BlockInsert, Decision, DiagnosisResult, Drawing, Shape
from cubica.domain.vocabulary import (
    MAX_VIEW_TITLE_LENGTH,
    PROFILE_NAME,
    STRUCTURAL_BLOCK,
    STRUCTURAL_LAYER,
    VIEW_TITLE,
)
from cubica.domain.wording import count
from cubica.infrastructure.dxf.geometry import LINEAR, bbox_centre, is_elongated_outline

# Gap (metres) between entity centres that separates two views of the same layer.
VIEW_GAP = 20


def _zones(values: list[float]) -> int:
    """Number of groups of ``values`` separated by more than :data:`VIEW_GAP`."""
    ordered = sorted(values)
    return 1 + sum(b - a > VIEW_GAP for a, b in pairwise(ordered))


def outlier_limit(lengths: list[float]) -> tuple[float, float]:
    """Median of ``lengths`` and the length above which an entity is atypical:
    :data:`OUTLIER_FACTOR` times the median (none when the median is zero)."""
    ordered = sorted(lengths)
    median = ordered[len(ordered) // 2] if ordered else 0.0
    return median, OUTLIER_FACTOR * median if median else math.inf


def analyze(drawing: Drawing) -> DiagnosisResult:
    """Detect the situations of ``drawing`` that need a decision before measuring."""
    layers = collections.defaultdict(
        lambda: {"n": 0, "lengths": [], "outlines": 0, "x": [], "y": []}
    )
    titles = [
        t.text
        for t in drawing.texts
        if VIEW_TITLE.match(t.text) and len(t.text) < MAX_VIEW_TITLE_LENGTH
    ]
    blocks: collections.Counter = collections.Counter()
    block_layers: dict[str, set[str]] = collections.defaultdict(set)

    for entity in drawing.entities:
        if isinstance(entity, BlockInsert):
            blocks[entity.block] += 1
            block_layers[entity.block].add(entity.layer)
            continue
        if entity.kind not in LINEAR or entity.length <= 0:
            continue
        stats = layers[entity.layer]
        stats["n"] += 1
        stats["lengths"].append(entity.length)
        if is_elongated_outline(entity):
            stats["outlines"] += 1
        if entity.bbox:
            x, y = bbox_centre(entity.bbox)
            stats["x"].append(x)
            stats["y"].append(y)

    decisions: list[Decision] = []

    for name, stats in sorted(layers.items(), key=lambda item: -sum(item[1]["lengths"])):
        lengths = sorted(stats["lengths"])
        if not lengths:
            continue
        # only structural layers are diagnosed: annotation, axes and details add noise
        if not PROFILE_NAME.match(name) and not STRUCTURAL_LAYER.match(name):
            continue
        median, limit = outlier_limit(lengths)
        total = sum(lengths)

        # For outline-drawn layers the outlier threshold is measured on the longer side, not
        # on the perimeter; otherwise every outline layer would trigger both alerts at once.
        outline_drawn = stats["outlines"] > stats["n"] * 0.5
        outliers = [] if outline_drawn else [x for x in lengths if x > limit]
        if outliers and stats["n"] > 2:
            decisions.append(
                Decision(
                    rule="OUTLIER_ENTITY",
                    layer=name,
                    detail=f"{count(len(outliers), 'entity', 'entities')} up to "
                    f"{max(outliers):,.1f} m against a median of {median:,.1f} m",
                    impact_m=round(sum(outliers), 1),
                    suggested="discard",
                )
            )

        if outline_drawn and PROFILE_NAME.match(name):
            decisions.append(
                Decision(
                    rule="OUTLINE_DRAWN",
                    layer=name,
                    detail=f"{stats['outlines']} of {stats['n']} entities are closed, "
                    f"elongated outlines",
                    impact_m=round(total, 1),
                    suggested="axis",
                )
            )

        # a layer spread over distant zones = several views, side by side or stacked
        if stats["x"] and PROFILE_NAME.match(name):
            groups = max(_zones(stats["x"]), _zones(stats["y"]))
            if groups > 1:
                decisions.append(
                    Decision(
                        rule="MULTI_VIEW_SUM",
                        layer=name,
                        detail=f"the layer appears in {groups} separate zones of model "
                        f"space; adding them counts the same element several times",
                        impact_m=round(total, 1),
                        suggested=None,
                    )
                )

    for name in drawing.layer_names:
        if PROFILE_NAME.match(name) and name not in layers:
            decisions.append(
                Decision(
                    rule="EMPTY_LAYER",
                    layer=name,
                    detail="the layer exists and is named after a profile, but has no geometry",
                    impact_m=0,
                    suggested="ignore",
                )
            )

    sizes = drawing.block_sizes  # one pass over the drawing, not one per block name
    for name, inserts in blocks.most_common():
        size = sizes.get(name)
        if not size or inserts < 3:
            continue
        names = {name, *block_layers[name]}
        if not any(STRUCTURAL_BLOCK.search(n) for n in names):
            continue  # furniture, fixtures and symbols are not footings
        a, b = size
        if 0.2 <= a <= 3.0 and 0.2 <= b <= 3.0:
            decisions.append(
                Decision(
                    rule="AMBIGUOUS_BLOCK",
                    layer=name,
                    detail=f"{inserts} inserts of {a:.2f} x {b:.2f} m",
                    impact_m=0,
                    suggested="footing" if max(a, b) >= 0.8 else "pedestal",
                )
            )

    return DiagnosisResult(
        layers={
            name: {"entities": s["n"], "length": round(sum(s["lengths"]), 2)}
            for name, s in layers.items()
        },
        views=titles,
        decisions=decisions,
    )


def without_outliers(shapes: list[Shape]) -> list[Shape]:
    """The shapes of one layer without those longer than :data:`OUTLIER_FACTOR` times the
    median length (the ``discard`` answer to an ``OUTLIER_ENTITY`` decision)."""
    _median, limit = outlier_limit([s.length for s in shapes])
    return [s for s in shapes if s.length <= limit]


def discard_outliers(drawing: Drawing, layers: set[str]) -> tuple[Drawing, list[str]]:
    """A copy of ``drawing`` without the outlier lines of ``layers``, and one note per layer
    saying how many were discarded (the user's answer to the decision, never silent)."""
    if not layers:
        return drawing, []
    lines: dict[str, list[Shape]] = collections.defaultdict(list)
    for entity in drawing.entities:
        # zero-length lines would pull the median to zero and discard every real line
        linear = isinstance(entity, Shape) and entity.kind in LINEAR and entity.length > 0
        if linear and entity.layer in layers:
            lines[entity.layer].append(entity)
    dropped: set[int] = set()
    notes: list[str] = []
    for layer, shapes in lines.items():
        kept = {id(s) for s in without_outliers(shapes)}
        gone = [id(s) for s in shapes if id(s) not in kept]
        if gone:
            dropped.update(gone)
            notes.append(
                f"{layer}: {count(len(gone), 'line')} discarded as drawing leftovers (your answer)"
            )
    return replace(drawing, entities=[e for e in drawing.entities if id(e) not in dropped]), notes
