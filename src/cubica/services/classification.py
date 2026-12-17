"""Evidence-based layer classification.

Recognises what a plan contains without depending on how its layers are named. The layer name is
only one of several signals, and the weakest: every office names layers differently. The other
signals are universal because they depend on how things are drawn, not on how they are named:

    1. GEOMETRIC BEHAVIOUR   linear, point-like, area, repetitive
    2. NEARBY LABELS         designers always label what they draw
    3. BLOCK NAMES           devices are inserted as blocks
    4. LAYER NAME            only confirms, never decides
    5. LEARNED DECISIONS     what the user confirmed in previous projects

A label votes only for the layers whose entities are the nearest to it (see :func:`label_owners`):
the footing label inside a footing does not also name the grade beam that touches the footing.
"""

from __future__ import annotations

import collections
import statistics

from cubica.domain.models import BBox, BlockInsert, Drawing, Evidence, LayerClassification
from cubica.domain.vocabulary import (
    ANNOTATION_LAYER,
    CONCEPT_DISCIPLINE,
    IGNORE_CONCEPT,
    matching_concepts,
)
from cubica.infrastructure.dxf.geometry import BoxIndex, box_distance, nested_outlines

# Weight of each signal in the vote.
WEIGHT_LEARNED = 6
WEIGHT_LABEL_STRONG = 3
WEIGHT_LABEL = 2
WEIGHT_BLOCK = 2
WEIGHT_LAYER_NAME = 1
# A label belongs to an entity when it lies on it or next to it. "Next to" is measured from the
# entity's extent (the label of a slab sits inside the slab, not by its first vertex) and grows
# with the usual size of the layer's entities (one "typical" label for a row of purlins), within
# these limits in metres: a text 4 m away (4 cm on paper at 1:100) labels something else.
LABEL_MARGIN_MIN_M = 1.0
LABEL_MARGIN_MAX_M = 4.0
# Layers whose nearest entity is this much farther from a label than the closest one do not share
# it (a label is written about 0.1-0.2 m from what it names).
LABEL_OWNER_TOLERANCE_M = 0.25
# A label this close to an element names that element, even when a large outline (a slab, a room)
# contains it: the footing labels of a foundation plan sit inside the slab outline.
LABEL_ON_ELEMENT_M = 0.5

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
    """Per-layer counts, lengths, closed shapes, extents and block names.

    A closed outline drawn inside another outline of the same layer (a pedestal inside its
    footing, an opening inside a slab, an outline drawn twice) is not another piece: it is left
    out of ``pieces`` and ``area`` and counted in ``nested``. ``count`` is what a count rule
    counts: blocks and the closed outlines that are not nested (loose lines, such as leaders,
    are not elements).
    """
    layers: dict[str, dict] = collections.defaultdict(
        lambda: {
            "n": 0,
            "lengths": [],
            "area": 0.0,
            "pieces": 0,
            "inserts": 0,
            "closed": 0,
            "boxes": [],  # extent of each entity, to find the labels on or next to it
            "blocks": set(),
            "outlines": [],  # closed shapes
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
                x, y = entity.position
                w, h = entity.size or (0.0, 0.0)  # the insertion point may be any corner
                stats["boxes"].append((x - w, y - h, x + w, y + h))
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
                stats["outlines"].append(entity)
        if entity.bbox:
            stats["boxes"].append(entity.bbox)
        elif entity.anchor:
            stats["boxes"].append((*entity.anchor, *entity.anchor))
    for stats in layers.values():
        outlines = stats["outlines"]
        for i in nested_outlines(outlines):
            stats["nested"] += 1
            stats["pieces"] -= 1
            stats["area"] -= outlines[i].area
        stats["count"] = stats["inserts"] + stats["closed"] - stats["nested"]
    return layers


def names_agree(text: str, layer: str, kind: str) -> bool:
    """Whether a label and a layer name point to the same concept."""
    return bool(set(matching_concepts(text, kind)) & set(matching_concepts(layer, kind)))


def label_owners(
    texts: list[tuple[str, float, float]],
    boxes: dict[str, list[BBox]],
    margins: dict[str, float],
    kinds: dict[str, str],
) -> list[set[str]]:
    """Layers each text labels: the ones whose nearest entity is the closest to the text.

    A label names the element it sits on or next to, not every element within reach: a footing
    label inside the footing does not also name the pedestal 0.6 m away or the wall drawn across
    the footing. Layers whose nearest entity lies within ``LABEL_OWNER_TOLERANCE_M`` of the
    closest one share the label. A large outline that contains the text (a slab, a room) also
    keeps it, unless the text sits on or next to a smaller element (``LABEL_ON_ELEMENT_M``) and
    the outline's layer name does not say what the label says.
    """
    index = BoxIndex(
        [(name, box) for name, items in boxes.items() for box in items], LABEL_MARGIN_MAX_M
    )
    owners = []
    for text, tx, ty in texts:
        closest: dict[str, float] = {}
        holders: set[str] = set()
        for name, box, distance in index.near((tx, ty), LABEL_MARGIN_MAX_M):
            if distance > margins[name]:
                continue
            if distance == 0 and min(box[2] - box[0], box[3] - box[1]) > LABEL_MARGIN_MAX_M:
                holders.add(name)
            else:
                closest[name] = min(distance, closest.get(name, distance))
        best = min(closest.values(), default=0.0)
        if closest and best <= LABEL_ON_ELEMENT_M:
            holders = {name for name in holders if names_agree(text, name, kinds[name])}
        owners.append(
            holders | {n for n, d in closest.items() if d <= best + LABEL_OWNER_TOLERANCE_M}
        )
    return owners


def prefer_named_owners(
    texts: list[tuple[str, float, float]], owners: list[set[str]], kinds: dict[str, str]
) -> list[set[str]]:
    """A label shared by several layers goes to the ones whose name says the same thing.

    A wall drawn on top of its grade beam puts both layers next to the wall label; the label then
    names the wall layer only. Layers keep a shared label when no name agrees with it.
    """
    result = []
    for (text, _x, _y), layers in zip(texts, owners, strict=True):
        if len(layers) > 1:
            agree = {name for name in layers if names_agree(text, name, kinds[name])}
            layers = agree or layers
        result.append(layers)
    return result


def classify(drawing: Drawing, learned: dict[str, str] | None = None) -> list[LayerClassification]:
    """Classify every relevant layer of ``drawing``.

    ``learned`` maps layer names to concepts confirmed by the user in earlier projects.
    """
    learned = {k.strip().upper(): v for k, v in (learned or {}).items()}
    candidates: dict[str, tuple[dict, str]] = {}
    for name, stats in sorted(
        layer_statistics(drawing).items(), key=lambda item: -sum(item[1]["lengths"])
    ):
        # a layer with a single element (one slab, one panelboard) is still quantified
        kind = behaviour(stats)
        if kind in ("empty", "detail") and stats["inserts"] == 0:
            continue
        if ANNOTATION_LAYER.search(name) or learned.get(name.strip().upper()) == IGNORE_CONCEPT:
            continue
        candidates[name] = (stats, kind)

    # A label is next to an entity within a margin that grows with the usual size of the layer's
    # entities (one "typical" label for a row of purlins).
    margins = {
        name: min(
            LABEL_MARGIN_MAX_M,
            max(LABEL_MARGIN_MIN_M, statistics.median(stats["lengths"] or [0.0]) * 0.6),
        )
        for name, (stats, _kind) in candidates.items()
    }
    texts = [(t.text, t.position[0], t.position[1]) for t in drawing.texts if t.position]
    kinds = {n: kind for n, (_stats, kind) in candidates.items()}
    owners = label_owners(
        texts, {n: stats["boxes"] for n, (stats, _kind) in candidates.items()}, margins, kinds
    )
    owners = prefer_named_owners(texts, owners, kinds)

    result: list[LayerClassification] = []
    for name, (stats, kind) in candidates.items():
        evidence: list[Evidence] = []
        votes: collections.Counter = collections.Counter()

        # Signal: labels on or next to each entity
        # Proximity is checked per entity. Using the extent of the whole layer would make every
        # text "near", and all layers would get the same votes.
        own = [text for text, layers in zip(texts, owners, strict=True) if name in layers]
        if stats["boxes"] and own:
            sample = stats["boxes"][:: max(1, len(stats["boxes"]) // 40)][:40]
            m = margins[name]
            near: collections.Counter = collections.Counter()
            for box in sample:
                for text, tx, ty in own:
                    if box_distance((tx, ty), box) <= m:
                        near[text] += 1
            hits_by_concept: dict[str, list[str]] = collections.defaultdict(list)
            for text in near:
                for concept in matching_concepts(text, kind):
                    hits_by_concept[concept].append(text)
            for concept, hits in hits_by_concept.items():
                # the vote grows with how many entities share the label
                shared = sum(near[h] for h in hits) >= len(sample) * 0.3
                votes[concept] += WEIGHT_LABEL_STRONG if shared else WEIGHT_LABEL
                evidence.append(Evidence("label", concept, hits[0][:34]))

        # Signal: block names
        for block in stats["blocks"]:
            for concept in matching_concepts(block, kind):
                votes[concept] += WEIGHT_BLOCK
                evidence.append(Evidence("block", concept, block[:26]))

        # Signal: layer name (the weakest)
        for concept in matching_concepts(name, kind):
            votes[concept] += WEIGHT_LAYER_NAME
            evidence.append(Evidence("layer", concept, name[:26]))

        # Signal: memory of earlier projects
        remembered = learned.get(name.strip().upper())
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
                length=round(sum(stats["lengths"]), 3),  # mm: quantities are computed from it
                area=round(stats["area"], 2),
                pieces=stats["pieces"],
                typical=round(lengths[len(lengths) // 2], 2) if lengths else 0,
                concept=concept,
                discipline=CONCEPT_DISCIPLINE.get(concept),
                confidence=confidence,
                evidence=tuple(evidence[:4]),
                nested=stats["nested"],
                count=stats["count"],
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
