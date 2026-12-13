"""Automatic diagnosis of a plan: situations that need a human decision.

Walks a DXF, detects the situations listed in :data:`cubica.domain.diagnostics.RULES` and
returns them as a short list of questions with a suggested answer.
"""

from __future__ import annotations

import collections
import math
import re

import ezdxf
from ezdxf import recover

PROFILE = re.compile(r"^(IPE|HEA|HEB|PHR|TR-|PTE|TUB|W\d|C\d+X|HSS)", re.IGNORECASE)
VIEW_TITLE = re.compile(r"^(PLANTA|CORTE|ELEVACI|ALZADO|DETALLE|DESPIECE|SECCI)", re.IGNORECASE)
STRUCTURAL_LAYER = re.compile(r"^(VIGA|COLUMNA|ZAPAT|CERCHA|CORREA)", re.IGNORECASE)
_MTEXT_CODES = re.compile(r"\{?\\[A-Za-z][^;]*;")

# Gap (drawing units) between entity centres that separates two views of the same layer.
VIEW_GAP = 20


def _length(e) -> float:
    kind = e.dxftype()
    if kind == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return math.dist((a.x, a.y), (b.x, b.y))
    if kind == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
        length = sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
        if e.closed and len(p) > 2:
            length += math.dist(p[-1], p[0])
        return length
    if kind == "ARC":
        return abs(math.radians(e.dxf.end_angle - e.dxf.start_angle)) * e.dxf.radius
    return 0.0


def _bbox(e):
    kind = e.dxftype()
    if kind == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)
    if kind == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
    else:
        return None
    if not p:
        return None
    xs = [q[0] for q in p]
    ys = [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def _is_outline(e) -> bool:
    if e.dxftype() != "LWPOLYLINE":
        return False
    p = [(x, y) for x, y, *_ in e.get_points()]
    if not (4 <= len(p) <= 5):
        return False
    b = _bbox(e)
    width, height = b[2] - b[0], b[3] - b[1]
    smaller, larger = min(width, height), max(width, height)
    return smaller > 0 and larger / smaller > 4


def analyze(path) -> dict:
    """Return ``{"layers": ..., "views": [...], "decisions": [...]}`` for the plan."""
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFError):
        doc, _auditor = recover.readfile(path)
    msp = doc.modelspace()

    layers = collections.defaultdict(
        lambda: {"n": 0, "lengths": [], "outlines": 0, "x": [], "y": []}
    )
    titles = []
    blocks: collections.Counter = collections.Counter()
    block_size = {}

    for e in msp:
        kind = e.dxftype()
        if kind in ("MTEXT", "TEXT"):
            try:
                s = (e.text if kind == "MTEXT" else e.dxf.text) or ""
            except AttributeError:
                s = ""
            s = _MTEXT_CODES.sub("", s).replace("\\P", " ").strip()
            if s and VIEW_TITLE.match(s) and len(s) < 80:
                titles.append(s)
            continue
        if kind == "INSERT":
            blocks[e.dxf.name] += 1
            if e.dxf.name not in block_size:
                xs, ys = [], []
                for be in doc.blocks.get(e.dxf.name, []):
                    b = _bbox(be)
                    if b:
                        xs += [b[0], b[2]]
                        ys += [b[1], b[3]]
                if xs:
                    block_size[e.dxf.name] = (
                        round(max(xs) - min(xs), 3),
                        round(max(ys) - min(ys), 3),
                    )
            continue
        if kind not in ("LINE", "LWPOLYLINE", "ARC"):
            continue
        length = _length(e)
        if length <= 0:
            continue
        stats = layers[e.dxf.layer]
        stats["n"] += 1
        stats["lengths"].append(length)
        if _is_outline(e):
            stats["outlines"] += 1
        b = _bbox(e)
        if b:
            stats["x"].append((b[0] + b[2]) / 2)
            stats["y"].append((b[1] + b[3]) / 2)

    decisions = []

    for name, stats in sorted(layers.items(), key=lambda item: -sum(item[1]["lengths"])):
        lengths = sorted(stats["lengths"])
        if not lengths:
            continue
        # only structural layers are diagnosed: annotation, axes and details add noise
        if not PROFILE.match(name) and not STRUCTURAL_LAYER.match(name):
            continue
        median = lengths[len(lengths) // 2]
        total = sum(lengths)

        # For outline-drawn layers the outlier threshold is measured on the longer side, not
        # on the perimeter; otherwise every outline layer would trigger both alerts at once.
        outline_drawn = stats["outlines"] > stats["n"] * 0.5
        outliers = [] if outline_drawn else [x for x in lengths if median and x > 8 * median]
        if outliers and stats["n"] > 2:
            decisions.append(
                {
                    "rule": "OUTLIER_ENTITY",
                    "layer": name,
                    "detail": f"{len(outliers)} entities up to {max(outliers):,.1f} m "
                    f"against a median of {median:,.1f} m",
                    "impact_m": round(sum(outliers), 1),
                    "suggested": "discard",
                }
            )

        if outline_drawn and PROFILE.match(name):
            decisions.append(
                {
                    "rule": "OUTLINE_DRAWN",
                    "layer": name,
                    "detail": f"{stats['outlines']} of {stats['n']} entities are closed, "
                    f"elongated outlines",
                    "impact_m": round(total, 1),
                    "suggested": "axis",
                }
            )

        # a layer spread over distant zones = several views
        if stats["x"] and PROFILE.match(name):
            xs = sorted(stats["x"])
            groups, current = [], [xs[0]]
            for value in xs[1:]:
                if value - current[-1] > VIEW_GAP:
                    groups.append(current)
                    current = []
                current.append(value)
            groups.append(current)
            if len(groups) > 1:
                decisions.append(
                    {
                        "rule": "MULTI_VIEW_SUM",
                        "layer": name,
                        "detail": f"the layer appears in {len(groups)} separate zones of model "
                        f"space; adding them counts the same element several times",
                        "impact_m": round(total, 1),
                        "suggested": None,
                    }
                )

    for layer in doc.layers:
        name = layer.dxf.name
        if PROFILE.match(name) and name not in layers:
            decisions.append(
                {
                    "rule": "EMPTY_LAYER",
                    "layer": name,
                    "detail": "the layer exists and is named after a profile, but has no geometry",
                    "impact_m": 0,
                    "suggested": "ignore",
                }
            )

    for name, count in blocks.most_common():
        size = block_size.get(name)
        if not size or count < 3:
            continue
        a, b = size
        if 0.2 <= a <= 3.0 and 0.2 <= b <= 3.0:
            decisions.append(
                {
                    "rule": "AMBIGUOUS_BLOCK",
                    "layer": name,
                    "detail": f"{count} inserts of {a:.2f} x {b:.2f} m",
                    "impact_m": 0,
                    "suggested": "footing" if max(a, b) >= 0.8 else "pedestal",
                }
            )

    return {
        "layers": {
            name: {"entities": s["n"], "length": round(sum(s["lengths"]), 2)}
            for name, s in layers.items()
        },
        "views": titles,
        "decisions": decisions,
    }
