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
import math
import re

import ezdxf
from ezdxf import recover

from cubica.domain.vocabulary import (
    ANNOTATION_LAYER,
    CONCEPT_DISCIPLINE,
    CONCEPT_PATTERNS,
    IGNORE_CONCEPT,
)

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

_MTEXT_CODES = re.compile(r"\{?\\[A-Za-z][^;]*;")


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


def _length(e) -> float:
    kind = e.dxftype()
    if kind == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return math.dist((a.x, a.y), (b.x, b.y))
    if kind == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
        return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
    if kind == "ARC":
        return abs(math.radians(e.dxf.end_angle - e.dxf.start_angle)) * e.dxf.radius
    if kind == "CIRCLE":
        return 2 * math.pi * e.dxf.radius
    return 0.0


def _position(e):
    kind = e.dxftype()
    try:
        if kind == "LINE":
            return (e.dxf.start.x, e.dxf.start.y)
        if kind == "LWPOLYLINE":
            p = list(e.get_points())
            return (p[0][0], p[0][1]) if p else None
        if kind in ("INSERT", "MTEXT", "TEXT"):
            return (e.dxf.insert.x, e.dxf.insert.y)
        if kind in ("CIRCLE", "ARC"):
            return (e.dxf.center.x, e.dxf.center.y)
    except AttributeError:
        return None
    return None


def read_drawing(path):
    """Collect per-layer statistics and the texts of a DXF model space."""
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFError):
        doc, _ = recover.readfile(path)
    msp = doc.modelspace()

    layers = collections.defaultdict(
        lambda: {"n": 0, "lengths": [], "inserts": 0, "closed": 0, "positions": [], "blocks": set()}
    )
    texts = []  # (text, x, y)
    for e in msp:
        kind = e.dxftype()
        if kind in ("MTEXT", "TEXT"):
            try:
                s = (e.text if kind == "MTEXT" else e.dxf.text) or ""
            except AttributeError:
                s = ""
            s = _MTEXT_CODES.sub("", s).replace("\\P", " ").strip()
            p = _position(e)
            if s and p:
                texts.append((s, p[0], p[1]))
            continue
        stats = layers[e.dxf.layer]
        p = _position(e)
        if kind == "INSERT":
            stats["n"] += 1
            stats["inserts"] += 1
            stats["lengths"].append(0.0)
            stats["blocks"].add(e.dxf.name)
            if p:
                stats["positions"].append(p)
            continue
        length = _length(e)
        if length <= 0:
            continue
        stats["n"] += 1
        stats["lengths"].append(length)
        if (kind == "LWPOLYLINE" and e.closed) or kind == "CIRCLE":
            stats["closed"] += 1
        if p:
            stats["positions"].append(p)
    return doc, layers, texts


def classify(path, learned: dict | None = None) -> tuple[list[dict], list]:
    """Classify every relevant layer of the drawing at ``path``.

    ``learned`` maps layer names to concepts confirmed by the user in earlier projects.
    Returns ``(layers, texts)``.
    """
    _doc, layers, texts = read_drawing(path)
    learned = learned or {}
    result = []

    for name, stats in sorted(layers.items(), key=lambda item: -sum(item[1]["lengths"])):
        if stats["n"] < 2:
            continue
        kind = behaviour(stats)
        if kind in ("empty", "detail") and stats["inserts"] == 0:
            continue
        if ANNOTATION_LAYER.search(name):
            continue

        evidence = []
        votes: collections.Counter = collections.Counter()

        # --- signal: labels next to each entity -------------------------
        # Proximity is measured per entity with a short radius. Using the bounding box of the
        # whole layer would make every text "near", and all layers would get the same votes.
        if stats["positions"] and texts:
            sample = stats["positions"][:: max(1, len(stats["positions"]) // 40)][:40]
            radius = max(1.0, (stats["lengths"][0] if stats["lengths"] else 1.0) * 0.6)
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
                    evidence.append(("label", concept, hits[0][:34]))

        # --- signal: block names ----------------------------------------
        for block in stats["blocks"]:
            for concept, pattern in CONCEPT_PATTERNS.items():
                if re.search(pattern, block, re.IGNORECASE):
                    votes[concept] += WEIGHT_BLOCK
                    evidence.append(("block", concept, block[:26]))

        # --- signal: layer name (the weakest) ---------------------------
        for concept, pattern in CONCEPT_PATTERNS.items():
            if re.search(pattern, name, re.IGNORECASE):
                votes[concept] += WEIGHT_LAYER_NAME
                evidence.append(("layer", concept, name[:26]))

        # --- signal: memory of earlier projects -------------------------
        key = name.strip().upper()
        remembered = next((v for k, v in learned.items() if k.strip().upper() == key), None)
        if remembered == IGNORE_CONCEPT:
            continue
        if remembered:
            votes[remembered] += WEIGHT_LEARNED  # the user's decision outweighs everything
            evidence.append(("learned", remembered, "previous decision"))

        concept = votes.most_common(1)[0][0] if votes else None
        confidence = votes[concept] if concept else 0
        lengths = sorted(stats["lengths"])
        result.append(
            {
                "layer": name,
                "behaviour": kind,
                "unit": UNIT_BY_BEHAVIOUR[kind],
                "entities": stats["n"],
                "length": round(sum(stats["lengths"]), 1),
                "typical": round(lengths[len(lengths) // 2], 2) if lengths else 0,
                "concept": concept,
                "discipline": CONCEPT_DISCIPLINE.get(concept),
                "confidence": confidence,
                "evidence": evidence[:4],
            }
        )
    return result, texts


def discipline_summary(layers: list[dict]) -> dict[str, int]:
    """Total confidence per discipline, highest first."""
    scores: collections.Counter = collections.Counter()
    for layer in layers:
        if layer["discipline"]:
            scores[layer["discipline"]] += layer["confidence"]
    return dict(scores.most_common())
