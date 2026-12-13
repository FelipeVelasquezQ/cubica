"""Catalog of drawing situations that need a human decision before quantifying.

Every rule comes from a real mistake made while quantifying earlier projects. The diagnosis does
not decide: it detects, suggests and records, so any figure can be traced back to the decision
that produced it.
"""

from __future__ import annotations

from typing import NamedTuple


class Rule(NamedTuple):
    title: str
    question: str
    options: list[str]
    suggested: str | None
    origin: str


RULES: dict[str, Rule] = {
    "OUTLIER_ENTITY": Rule(
        "Entity with an atypical length",
        "Is it a real element or a drawing leftover?",
        ["discard", "keep"],
        "discard",
        "A profile layer held one 795 m entity against a 5.5 m median.",
    ),
    "OUTLINE_DRAWN": Rule(
        "Elements drawn by their outline",
        "Which measuring rule applies?",
        ["axis", "outline", "length"],
        "axis",
        "Trusses drawn as closed rectangles: 32.33 m against 63.47 m real.",
    ),
    "EMPTY_LAYER": Rule(
        "Layer named after a profile but without geometry",
        "Is the layer empty or is the element on another layer?",
        ["ignore", "look_in_other_layer"],
        "ignore",
        "Layers 'IPE 300' and 'HEA 240' were empty; the geometry was on 'Layer1'.",
    ),
    "UNTITLED_VIEW": Rule(
        "Group of geometry without a view title",
        "Which view is it?",
        ["foundation", "floor_framing", "roof", "detail", "discard"],
        None,
        "A block with 42 purlins and 626 m had no view title.",
    ),
    "AMBIGUOUS_BLOCK": Rule(
        "Small repeated block",
        "Which element is it?",
        ["footing", "pedestal", "column", "symbol"],
        "pedestal",
        "0.45 x 0.45 blocks read as footings were pedestals.",
    ),
    "MISSING_HEIGHT": Rule(
        "Vertical element not measurable on plan",
        "What is the height?",
        [],
        None,
        "248 columns appear on plan only as squares.",
    ),
    "CONFLICTING_PROFILE": Rule(
        "The same profile appears with two specifications",
        "Which specification governs?",
        [],
        None,
        "A purlin labelled 2.5 mm was detailed as 2.0 mm on every sheet.",
    ),
    "MULTI_VIEW_SUM": Rule(
        "A layer appears in several views",
        "Which views are quantified?",
        [],
        None,
        "A purlin layer added 987 m across roof, floor framing and bar schedules.",
    ),
}

# An entity this many times longer than the median of its layer is an outlier.
OUTLIER_FACTOR = 8
