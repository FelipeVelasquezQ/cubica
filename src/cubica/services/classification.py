"""Evidence-based layer classification.

Recognises what a plan contains without depending on how its layers are named. The layer name is
only one of several signals, and the weakest: every office names layers differently. The other
signals are universal because they depend on how things are drawn, not on how they are named:

    1. GEOMETRIC BEHAVIOUR   linear, point-like, area, repetitive
    2. NEARBY LABELS         designers always label what they draw
    3. BLOCK NAMES           devices are inserted as blocks
    4. LAYER NAME            only confirms, never decides
    5. LEARNED DECISIONS     what the user confirmed in previous projects
"""

from __future__ import annotations

import collections
import re
import statistics

from cubica.domain.models import BlockInsert, Drawing, Evidence, LayerClassification
from cubica.domain.vocabulary import (
    ANNOTATION_LAYER,
    CONCEPT_DISCIPLINE,
    CONCEPT_PATTERNS,
    IGNORE_CONCEPT,
)
from cubica.infrastructure.dxf.geometry import nested_outlines

# Weight of each signal in the vote.
WEIGHT_LEARNED = 6
WEIGHT_LABEL_STRONG = 3
WEIGHT_LABEL = 2
WEIGHT_BLOCK = 2
WEIGHT_LAYER_NAME = 1

# Minimum score for a classification to be considered confident.
CONFIDENT_SCORE = 3

UNIT_BY_BEHAVIOUR = {
    "point": "ea",
    "area": "m2",
    "linear_regular": "m",
    "linear_variable": "m",
    "detail": "-",
    "empty": "-",
}


def behaviour(stats: dict) -> str:
    """Classify a layer by how its geometry behaves, without looking at its name."""
    n = stats["n"]
    if n == 0:
        return "empty"
    lengths = sorted(stats["lengths"])
    median = lengths[len(lengths) // 2]
    spread = (lengths[-1] - lengths[0]) / median if median else 0
    if stats["inserts"] > n * 0.6:
        return "point"  # devices, fixtures, symbols
    if stats["closed"] > n * 0.6:
        return "area"  # areas, rooms, slabs
    if median > 1.0 and spread < 3:
        return "linear_regular"  # purlins, joists, pipe runs
    if median > 1.0:
        return "linear_variable"  # beams, conduit, ducts
    return "detail"  # small geometry: details, hatch, symbols


def layer_statistics(drawing: Drawing) -> dict[str, dict]:
    """Per-layer counts, lengths, closed shapes, positions and block names.

    A closed outline drawn inside another outline of the same layer (a pedestal inside its
    footing, an opening inside a slab, an outline drawn twice) is not another piece: it is left
    out of ``pieces`` and ``area`` and counted in ``nested``.
    """
    layers: dict[str, dict] = collections.defaultdict(
        lambda: {
            "n": 0,
            "lengths": [],
            "area": 0.0,
            "pieces": 0,
            "inserts": 0,
            "closed": 0,
            "positions": [],
            "blocks": set(),
            "outlines": [],  # (bbox, area) of closed shapes
            "nested": 0,
        }
    )
    for entity in drawing.entities:
        stats = layers[entity.layer]
        if isinstance(entity, BlockInsert):
            stats["n"] += 1
            stats["inserts"] += 1
            stats["lengths"].append(0.0)
            stats["blocks"].add(entity.block)
            stats["area"] += entity.footprint
            stats["pieces"] += entity.size is not None
            if entity.position:
                stats["positions"].append(entity.position)
            continue
        if entity.length <= 0:
            continue
        stats["n"] += 1
        stats["lengths"].append(entity.length)
        stats["area"] += entity.area
        if entity.closed:
            stats["closed"] += 1
            stats["pieces"] += 1
            if entity.bbox:
                stats["outlines"].append((entity.bbox, entity.area))
        if entity.anchor:
            stats["positions"].append(entity.anchor)
    for stats in layers.values():
        outlines = stats["outlines"]
        for i in nested_outlines([box for box, _area in outlines]):
            stats["nested"] += 1
            stats["pieces"] -= 1
            stats["area"] -= outlines[i][1]
    return layers


def classify(drawing: Drawing, learned: dict[str, str] | None = None) -> list[LayerClassification]:
    """Classify every relevant layer of ``drawing``.

    ``learned`` maps layer names to concepts confirmed by the user in earlier projects.
    """
    layers = layer_statistics(drawing)
    texts = [(t.text, t.position[0], t.position[1]) for t in drawing.texts if t.position]
    learned = learned or {}
    result: list[LayerClassification] = []

    for name, stats in sorted(layers.items(), key=lambda item: -sum(item[1]["lengths"])):
        # a layer with a single element (one slab, one panelboard) is still quantified
        kind = behaviour(stats)
        if kind in ("empty", "detail") and stats["inserts"] == 0:
            continue
        if ANNOTATION_LAYER.search(name):
            continue

        evidence: list[Evidence] = []
        votes: collections.Counter = collections.Counter()

        # --- signal: labels next to each entity -------------------------
        # Proximity is measured per entity with a short radius. Using the bounding box of the
        # whole layer would make every text "near", and all layers would get the same votes.
        if stats["positions"] and texts:
            sample = stats["positions"][:: max(1, len(stats["positions"]) // 40)][:40]
            # the usual (median) size of the layer: the first entity may be a stray tick
            radius = max(1.0, statistics.median(stats["lengths"] or [1.0]) * 0.6)
            near: collections.Counter = collections.Counter()
            for px, py in sample:
                for text, tx, ty in texts:
                    if abs(tx - px) <= radius and abs(ty - py) <= radius:
                        near[text] += 1
            for concept, pattern in CONCEPT_PATTERNS.items():
                hits = [t for t in near if re.search(pattern, t, re.IGNORECASE)]
                if hits:
                    # the vote grows with how many entities share the label
                    shared = sum(near[h] for h in hits) >= len(sample) * 0.3
                    votes[concept] += WEIGHT_LABEL_STRONG if shared else WEIGHT_LABEL
                    evidence.append(Evidence("label", concept, hits[0][:34]))

        # --- signal: block names ----------------------------------------
        for block in stats["blocks"]:
            for concept, pattern in CONCEPT_PATTERNS.items():
                if re.search(pattern, block, re.IGNORECASE):
                    votes[concept] += WEIGHT_BLOCK
                    evidence.append(Evidence("block", concept, block[:26]))

        # --- signal: layer name (the weakest) ---------------------------
        for concept, pattern in CONCEPT_PATTERNS.items():
            if re.search(pattern, name, re.IGNORECASE):
                votes[concept] += WEIGHT_LAYER_NAME
                evidence.append(Evidence("layer", concept, name[:26]))

        # --- signal: memory of earlier projects -------------------------
        key = name.strip().upper()
        remembered = next((v for k, v in learned.items() if k.strip().upper() == key), None)
        if remembered == IGNORE_CONCEPT:
            continue
        if remembered:
            votes[remembered] += WEIGHT_LEARNED  # the user's decision outweighs everything
            evidence.append(Evidence("learned", remembered, "previous decision"))

        concept = votes.most_common(1)[0][0] if votes else None
        confidence = votes[concept] if concept else 0
        lengths = sorted(stats["lengths"])
        result.append(
            LayerClassification(
                layer=name,
                behaviour=kind,
                unit=UNIT_BY_BEHAVIOUR[kind],
                entities=stats["n"],
                length=round(sum(stats["lengths"]), 1),
                area=round(stats["area"], 2),
                pieces=stats["pieces"],
                typical=round(lengths[len(lengths) // 2], 2) if lengths else 0,
                concept=concept,
                discipline=CONCEPT_DISCIPLINE.get(concept),
                confidence=confidence,
                evidence=tuple(evidence[:4]),
                nested=stats["nested"],
            )
        )
    return result


def discipline_summary(layers: list[LayerClassification]) -> dict[str, int]:
    """Total confidence per discipline, highest first."""
    scores: collections.Counter = collections.Counter()
    for layer in layers:
        if layer.discipline:
            scores[layer.discipline] += layer.confidence
    return dict(scores.most_common())
