"""Measurement of a DXF plan driven by a layer mapping.

The measurement delivers DIMENSIONS, not quantities: the contract's measurement criteria are
defined by the user in the project package, because they are not on the plan.

Mapping file (coordinates of the optional zone in metres)::

    {"plan": "S-101", "revision": "1", "zone": [x0, y0, x1, y1],
     "elements": [{"mark": "Roof purlin", "layer": "S-PURLIN", "rule": "outline"}]}

Decisions: the output of ``cubica diagnose`` with an ``answer`` added to each decision. The
answers that change a measurement are applied (``OUTLIER_ENTITY: discard`` removes the outliers
of the layer; ``OUTLINE_DRAWN: axis|outline|length`` sets the rule of the layer); the others are
reported as not applied.
"""

from __future__ import annotations

import collections

from cubica.domain.diagnostics import OUTLIER_FACTOR
from cubica.domain.models import (
    BlockInsert,
    Drawing,
    ElementMeasurement,
    LayerMeasurement,
    MeasurementResult,
)
from cubica.infrastructure.dxf.geometry import LINEAR, bbox_inside, is_elongated_outline

# How geometry becomes a useful length:
#   length  -> the entity is the element axis; added as is
#   outline -> the entity runs along both faces; divided by two
#   axis    -> the longer side of each entity's bounding box. Safest when the element is
#              drawn by its faces, because it does not depend on whether the polyline closes
#   count   -> only the number of entities matters
RULES = ("length", "outline", "axis", "count")

MAX_LISTED_LENGTHS = 20


def _shapes_by_layer(drawing: Drawing, zone) -> dict[str, list]:
    layers: dict[str, list] = collections.defaultdict(list)
    for entity in drawing.entities:
        if isinstance(entity, BlockInsert) or entity.kind not in LINEAR:
            continue
        if zone and not bbox_inside(entity.bbox, zone):
            continue
        if entity.length > 0:
            layers[entity.layer].append(entity)
    return layers


def _without_outliers(shapes: list) -> list:
    lengths = sorted(s.length for s in shapes)
    median = lengths[len(lengths) // 2]
    return [s for s in shapes if s.length <= OUTLIER_FACTOR * median]


def _apply_decisions(
    shapes: dict[str, list], decisions: list[dict]
) -> tuple[dict[str, str], list[str]]:
    """Apply the answered decisions; return the rule overrides per layer and the notes."""
    rule_overrides: dict[str, str] = {}
    notes: list[str] = []
    for d in decisions:
        answer, layer, rule = d.get("answer"), d.get("layer", ""), d.get("rule", "")
        if not answer:
            continue
        if rule == "OUTLIER_ENTITY" and layer in shapes:
            if answer == "discard":
                before = len(shapes[layer])
                shapes[layer] = _without_outliers(shapes[layer])
                notes.append(f"{layer}: {before - len(shapes[layer])} outlier(s) discarded")
        elif rule == "OUTLINE_DRAWN" and answer in RULES:
            rule_overrides[layer] = answer
            notes.append(f"{layer}: measured with the '{answer}' rule (decision)")
        elif rule != "EMPTY_LAYER":
            notes.append(f"{layer}: decision {rule} = '{answer}' is not applied automatically")
    return rule_overrides, notes


def _layer_statistics(shapes: dict[str, list]) -> dict[str, dict]:
    per_layer = collections.defaultdict(
        lambda: {"n": 0, "L": 0.0, "axis": 0.0, "lengths": [], "outlines": 0}
    )
    for layer, layer_shapes in shapes.items():
        for entity in layer_shapes:
            _add(per_layer[layer], entity)
    return per_layer


def _add(stats: dict, entity) -> None:
    b = entity.bbox
    stats["axis"] += max(b[2] - b[0], b[3] - b[1]) if b else entity.length
    stats["n"] += 1
    stats["L"] += entity.length
    stats["lengths"].append(round(entity.length, 3))
    if is_elongated_outline(entity):
        stats["outlines"] += 1


def _layer_measurement(stats: dict) -> LayerMeasurement:
    lengths = sorted(stats["lengths"])
    median = lengths[len(lengths) // 2] if lengths else 0
    outliers = [x for x in lengths if median and x > OUTLIER_FACTOR * median]
    warnings = []
    if outliers:
        warnings.append(
            f"{len(outliers)} entities with an atypical length "
            f"(up to {max(outliers):.1f} m against a median of {median:.1f} m). "
            f"Check whether they are real elements or drawing leftovers."
        )
    if stats["outlines"]:
        warnings.append(
            f"{stats['outlines']} of {stats['n']} entities look like closed outlines. "
            f"If the element is drawn by both faces, use the 'axis' rule."
        )
    return LayerMeasurement(
        entities=stats["n"],
        length=round(stats["L"], 2),
        axis_length=round(stats["axis"], 2),
        half_length=round(stats["L"] / 2, 2),
        median=round(median, 2),
        min=round(lengths[0], 2) if lengths else 0,
        max=round(lengths[-1], 2) if lengths else 0,
        warnings=tuple(warnings),
    )


def measure(
    drawing: Drawing, mapping: dict, decisions: list[dict] | None = None
) -> MeasurementResult:
    """Measure the layers named in ``mapping`` and inventory every layer with geometry.

    ``decisions`` are answered diagnosis decisions (see the module documentation).
    """
    zone = mapping.get("zone")  # optional [x0, y0, x1, y1]
    shapes = _shapes_by_layer(drawing, zone)
    rule_overrides, notes = _apply_decisions(shapes, decisions or [])
    per_layer = _layer_statistics(shapes)

    # full inventory, whether or not it is in the mapping, with a diagnosis per layer
    inventory = {
        layer: _layer_measurement(stats)
        for layer, stats in sorted(per_layer.items(), key=lambda item: -item[1]["L"])
    }

    measurements = []
    for entry in mapping.get("elements", []):
        layer = entry["layer"]
        mark = entry.get("mark", layer)
        stats = per_layer.get(layer)
        if not stats or stats["n"] == 0:
            measurements.append(
                ElementMeasurement(
                    mark=mark,
                    layer=layer,
                    status="EMPTY_LAYER",
                    warning="The layer is in the mapping but has no geometry in the zone. "
                    "Check the plan before continuing.",
                )
            )
            continue
        rule = rule_overrides.get(layer, entry.get("rule", "length"))
        if rule not in RULES:
            raise ValueError(f"Invalid rule '{rule}'. Use one of: {', '.join(RULES)}")
        if rule == "outline":
            total = stats["L"] / 2.0
        elif rule == "axis":
            total = stats["axis"]
        else:
            total = stats["L"]
        measurements.append(
            ElementMeasurement(
                mark=mark,
                layer=layer,
                status="MEASURED",
                assembly=entry.get("assembly"),
                parameter=entry.get("parameter"),
                rule=rule,
                count=stats["n"],
                total_length=round(total, 2),
                unit_length=round(total / stats["n"], 2),
                individual_lengths=tuple(sorted(stats["lengths"])[:MAX_LISTED_LENGTHS]),
            )
        )

    return MeasurementResult(
        plan=mapping.get("plan", ""),
        revision=mapping.get("revision", ""),
        layer_inventory=inventory,
        measurements=measurements,
        warnings=list(drawing.warnings) + notes,
    )
