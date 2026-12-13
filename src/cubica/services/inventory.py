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
import re

from cubica.domain.disciplines import (
    DISCIPLINES,
    PLAN_DEDUCTIONS,
    PLAN_REQUIREMENTS,
    VIEW_CLASSES,
    detect_discipline,
)
from cubica.domain.models import (
    BlockInsert,
    DeducedElement,
    Drawing,
    InventoryResult,
    MissingData,
)
from cubica.domain.vocabulary import (
    MAX_PROFILE_LABEL_LENGTH,
    MAX_VIEW_TITLE_LENGTH,
    PROFILE_NAME,
    PURLIN_PROFILE,
    VIEW_TITLE,
)
from cubica.infrastructure.dxf.geometry import LINEAR

DEFAULT_DISCIPLINE = "structure"
# A discipline other than the main one is reported when at least this many of its element
# patterns appear: one stray match (a "PANTALLA" label) is not an electrical or security plan.
MIN_DISCIPLINE_SCORE = 2


def summarize_plan(drawing: Drawing) -> dict:
    """View titles, layer lengths, block counts/sizes and profile labels of one plan."""
    views = [
        t.text
        for t in drawing.texts
        if VIEW_TITLE.match(t.text) and len(t.text) < MAX_VIEW_TITLE_LENGTH
    ]
    labels = collections.Counter(
        t.text
        for t in drawing.texts
        if PROFILE_NAME.match(t.text) and len(t.text) < MAX_PROFILE_LABEL_LENGTH
    )
    layers = collections.defaultdict(lambda: {"n": 0, "L": 0.0})
    blocks: collections.Counter = collections.Counter()
    for entity in drawing.entities:
        if isinstance(entity, BlockInsert):
            blocks[entity.block] += 1
            continue
        if entity.kind in LINEAR and entity.length > 0:
            layers[entity.layer]["n"] += 1
            layers[entity.layer]["L"] += entity.length
    return {
        "views": views,
        "layers": dict(layers),
        "blocks": dict(blocks),
        "block_sizes": {name: size for name, size in drawing.block_sizes.items() if name in blocks},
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
        DeducedElement(d.then_exists, d.reason, d.computed_from, d.if_present)
        for d in discipline["deductions"]
        if d.if_present in detected and d.then_exists not in detected
    ]
    missing = [
        MissingData(key, r.needs, r.because) for key, r in discipline["requirements"].items()
    ]
    return detected, deduced, missing


def build_inventory(plans: list[dict]) -> InventoryResult:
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
        if not PROFILE_NAME.match(name):
            continue
        if PURLIN_PROFILE.match(name):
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
        DeducedElement(d.then_exists, d.reason, d.computed_from, d.if_present)
        for d in PLAN_DEDUCTIONS
        if d.if_present in detected and d.then_exists not in detected
    ]

    # --- 3. not determinable -------------------------------------------
    missing = []

    def require(key: str, condition: bool) -> None:
        if condition:
            r = PLAN_REQUIREMENTS[key]
            missing.append(MissingData(key, r.needs, r.because))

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

    # --- every discipline of the package, the main one first -------------
    # The structural analysis above stands for the structure; the catalog covers the others.
    included = [k for k, v in scores.items() if v >= MIN_DISCIPLINE_SCORE or k == discipline_key]
    if DEFAULT_DISCIPLINE not in included:
        detected, deduced, missing = {}, [], []
    for key in included:
        if key == DEFAULT_DISCIPLINE:
            continue
        d_detected, d_deduced, d_missing = _discipline_inventory(key, layers, labels, view_classes)
        for element, value in d_detected.items():
            detected.setdefault(element, value)
        deduced += [d for d in d_deduced if d.element not in {x.element for x in deduced}]
        missing += [m for m in d_missing if m.data not in {x.data for x in missing}]

    return InventoryResult(
        discipline=" + ".join(DISCIPLINES[key]["name"] for key in included),
        discipline_key=discipline_key,
        scores=scores,
        views=view_classes,
        detected=detected,
        deduced=deduced,
        undeterminable=missing,
        labels=dict(labels.most_common(20)),
    )
