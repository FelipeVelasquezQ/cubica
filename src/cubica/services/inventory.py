"""Completeness inventory of a plan package.

Answers three questions about a set of plans:

    1. What is there            - elements detected and measurable
    2. What can be deduced      - elements that exist by structural relationship
    3. What cannot be known     - with the reason and a reference range

Designed for bidding on third-party plans, where there is often no design report, no bar
schedule and no budget to compare against.
"""

from __future__ import annotations

import collections
import math
import re

import ezdxf
from ezdxf import recover

from cubica.domain.disciplines import (
    DISCIPLINES,
    PLAN_DEDUCTIONS,
    PLAN_REQUIREMENTS,
    VIEW_CLASSES,
    detect_discipline,
)

PROFILE = re.compile(r"^(IPE|HEA|HEB|PHR|TR-|PTE|TUB|HSS|W\d)", re.IGNORECASE)
VIEW_TITLE = re.compile(
    r"^(PLANTA|CORTE|ELEVACI|ALZADO|DETALLE|DESPIECE|SECCI|LISTA)", re.IGNORECASE
)
_MTEXT_CODES = re.compile(r"\{?\\[A-Za-z][^;]*;")

DEFAULT_DISCIPLINE = "structure"


def _length(e) -> float:
    kind = e.dxftype()
    if kind == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return math.dist((a.x, a.y), (b.x, b.y))
    if kind == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
        return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
    return 0.0


def _bbox(e):
    kind = e.dxftype()
    if kind == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)
    if kind == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
        xs = [q[0] for q in p]
        ys = [q[1] for q in p]
        return min(xs), min(ys), max(xs), max(ys)
    return None


def _block_size(doc, name: str) -> tuple[float, float] | None:
    xs, ys = [], []
    try:
        for entity in doc.blocks[name]:
            b = _bbox(entity)
            if b:
                xs += [b[0], b[2]]
                ys += [b[1], b[3]]
    except (KeyError, ValueError):
        return None
    if not xs:
        return None
    return round(max(xs) - min(xs), 3), round(max(ys) - min(ys), 3)


def read_plan(path) -> dict:
    """Collect view titles, layer lengths, block counts/sizes and profile labels."""
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFError):
        doc, _ = recover.readfile(path)
    msp = doc.modelspace()

    views: list[str] = []
    layers = collections.defaultdict(lambda: {"n": 0, "L": 0.0})
    blocks: collections.Counter = collections.Counter()
    block_sizes: dict[str, tuple[float, float]] = {}
    labels: collections.Counter = collections.Counter()
    for e in msp:
        kind = e.dxftype()
        if kind in ("MTEXT", "TEXT"):
            try:
                s = (e.text if kind == "MTEXT" else e.dxf.text) or ""
            except AttributeError:
                s = ""
            s = _MTEXT_CODES.sub("", s).replace("\\P", " ").strip()
            if not s:
                continue
            if VIEW_TITLE.match(s) and len(s) < 80:
                views.append(s)
            if PROFILE.match(s) and len(s) < 40:
                labels[s] += 1
            continue
        if kind == "INSERT":
            blocks[e.dxf.name] += 1
            if e.dxf.name not in block_sizes:
                size = _block_size(doc, e.dxf.name)
                if size:
                    block_sizes[e.dxf.name] = size
            continue
        if kind in ("LINE", "LWPOLYLINE", "ARC"):
            length = _length(e)
            if length > 0:
                layers[e.dxf.layer]["n"] += 1
                layers[e.dxf.layer]["L"] += length
    return {
        "views": views,
        "layers": dict(layers),
        "blocks": dict(blocks),
        "block_sizes": block_sizes,
        "labels": dict(labels),
    }


def classify_views(views: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = collections.defaultdict(list)
    for view in views:
        for key, pattern in VIEW_CLASSES:
            if re.search(pattern, view, re.IGNORECASE):
                result[key].append(view)
                break
    return dict(result)


def _discipline_inventory(discipline_key, layers, labels, view_classes):
    """Inventory driven by the catalog of the detected discipline."""
    discipline = DISCIPLINES[discipline_key]
    detected = {}
    universe = list(layers) + list(labels) + [v for group in view_classes.values() for v in group]
    for element, pattern in discipline["patterns"].items():
        hits = [x for x in universe if re.search(pattern, x, re.IGNORECASE)]
        if not hits:
            continue
        length = sum(layers[h]["L"] for h in hits if h in layers)
        count = sum(layers[h]["n"] for h in hits if h in layers)
        detected[element] = {
            "unit": discipline["units"].get(element, "ea"),
            "references": hits[:6],
            "entities": count,
            "length": round(length, 1),
        }
    deduced = [
        {
            "element": d.then_exists,
            "because": d.reason,
            "computed_from": d.computed_from,
            "based_on": d.if_present,
        }
        for d in discipline["deductions"]
        if d.if_present in detected and d.then_exists not in detected
    ]
    missing = [
        {"data": key, "requires": r.needs, "because": r.because}
        for key, r in discipline["requirements"].items()
    ]
    return detected, deduced, missing, discipline


def build_inventory(plans: list[dict]) -> dict:
    """Merge the data of several plans and answer: what is there, what follows, what is unknown."""
    views: list[str] = []
    layers = collections.defaultdict(lambda: {"n": 0, "L": 0.0})
    blocks: collections.Counter = collections.Counter()
    block_sizes: dict = {}
    labels: collections.Counter = collections.Counter()
    for plan in plans:
        views += plan["views"]
        for name, stats in plan["layers"].items():
            layers[name]["n"] += stats["n"]
            layers[name]["L"] += stats["L"]
        for name, count in plan["blocks"].items():
            blocks[name] += count
        block_sizes.update(plan["block_sizes"])
        for label, count in plan["labels"].items():
            labels[label] += count
    view_classes = classify_views(views)

    # --- 0. discipline -------------------------------------------------
    scores = detect_discipline(list(layers), list(labels), views)
    discipline_key = (
        max(scores, key=scores.get) if scores and max(scores.values()) > 0 else DEFAULT_DISCIPLINE
    )

    # --- 1. detected ---------------------------------------------------
    detected: dict = {}
    footings, pedestals = [], []
    for name, count in blocks.items():
        size = block_sizes.get(name)
        if not size or count < 3:
            continue
        a, b = size
        # A pedestal follows the column it receives (0.25 to 0.55 m a side); a footing spreads
        # the load to the soil and is always larger. Checked on a real project: pedestals
        # 0.35 and 0.45; footings 0.80 to 2.00.
        if min(a, b) < 0.15:
            continue  # symbols, arrows, grid marks
        if max(a, b) <= 0.60:
            pedestals.append((count, a, b))
        elif min(a, b) >= 0.70 and max(a, b) <= 4.0:
            footings.append((count, a, b))
    if footings:
        detected["footing"] = {
            "count": sum(f[0] for f in footings),
            "types": [f"{f[0]} of {f[1]:.2f}x{f[2]:.2f}" for f in footings],
        }
    if pedestals:
        detected["pedestal"] = {
            "count": sum(p[0] for p in pedestals),
            "types": [f"{p[0]} of {p[1]:.2f}x{p[2]:.2f}" for p in pedestals],
        }
    for name, stats in layers.items():
        if not PROFILE.match(name):
            continue
        if re.match(r"^PHR", name, re.IGNORECASE):
            purlin = detected.setdefault("purlin", {"gross_length": 0})
            purlin["gross_length"] += round(stats["L"], 1)
        else:
            detected.setdefault("steel_profiles", {})[name] = {
                "entities": stats["n"],
                "length": round(stats["L"], 1),
            }
    if any(re.search(r"VIGA", name, re.IGNORECASE) for name in layers):
        detected["grade_beam"] = {"note": "beam layer present"}
    if any(re.search(r"COLABORANTE|DECK", label, re.IGNORECASE) for label in labels):
        detected["steel_deck"] = {"note": "labelled on the plan"}
    if any(re.search(r"CERCHA", view, re.IGNORECASE) for view in views):
        detected["truss"] = {"note": "referred to in view titles"}
    if "roof" in view_classes:
        detected["roof_beam"] = {"note": "roof plan present"}

    # --- 2. deduced ----------------------------------------------------
    deduced = [
        {
            "element": d.then_exists,
            "because": d.reason,
            "computed_from": d.computed_from,
            "based_on": d.if_present,
        }
        for d in PLAN_DEDUCTIONS
        if d.if_present in detected and d.then_exists not in detected
    ]

    # --- 3. not determinable -------------------------------------------
    missing = []

    def require(key: str, condition: bool) -> None:
        if condition:
            r = PLAN_REQUIREMENTS[key]
            missing.append({"data": key, "requires": r.needs, "because": r.because})

    require("column_height", "elevation" not in view_classes and "pedestal" in detected)
    require(
        "footing_depth",
        "elevation" not in view_classes
        and "bar_schedule" not in view_classes
        and "footing" in detected,
    )
    require("excavation_depth", "elevation" not in view_classes and "footing" in detected)
    require("reinforcing_steel", "bar_schedule" not in view_classes)
    require("truss_breakdown", "truss" in detected and "detail" not in view_classes)
    require("floor_area", "steel_deck" in detected and "floor_framing" not in view_classes)
    if "purlin" in detected and not any(re.search(r"\(?\d[.,]\d\s*mm", label) for label in labels):
        require("purlin_thickness", True)

    # --- the detected discipline complements the structural analysis -----
    d_detected, d_deduced, d_missing, discipline = _discipline_inventory(
        discipline_key, layers, labels, view_classes
    )
    if discipline_key != DEFAULT_DISCIPLINE:
        detected, deduced, missing = d_detected, d_deduced, d_missing

    return {
        "discipline": discipline["name"],
        "discipline_key": discipline_key,
        "scores": scores,
        "views": view_classes,
        "detected": detected,
        "deduced": deduced,
        "undeterminable": missing,
        "labels": dict(labels.most_common(20)),
    }
