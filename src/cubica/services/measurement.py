"""Measurement of a DXF plan driven by a layer mapping.

The measurement delivers DIMENSIONS, not quantities: the contract's measurement criteria are
defined by the user in the project package, because they are not on the plan.

Mapping file::

    {"plan": "S-101", "revision": "1", "zone": [x0, y0, x1, y1],
     "elements": [{"mark": "Roof purlin", "layer": "S-PURLIN", "rule": "outline"}]}
"""

from __future__ import annotations

import collections
import math
from pathlib import Path

import ezdxf
from ezdxf import recover

# How geometry becomes a useful length:
#   length  -> the entity is the element axis; added as is
#   outline -> the entity runs along both faces; divided by two
#   axis    -> the longer side of each entity's bounding box. Safest when the element is
#              drawn by its faces, because it does not depend on whether the polyline closes
#   count   -> only the number of entities matters
RULES = ("length", "outline", "axis", "count")


def repair_dxf(source: str | Path, target: str | Path) -> int:
    """Join multi-line values that break the code/value pair structure of a DXF.

    Some converters write texts with unescaped line breaks, which misaligns the code/value
    sequence and makes the whole file unreadable. Returns the number of joined lines.
    """
    with Path(source).open(encoding="latin-1", newline="") as fh:
        lines = fh.read().split("\n")
    out: list[str] = []
    expecting_code, joined = True, 0
    for line in lines:
        if expecting_code:
            try:
                int(line.strip())
                out.append(line)
                expecting_code = False
            except ValueError:
                if out:
                    out[-1] += "\\P" + line
                    joined += 1
                else:
                    out.append(line)
        else:
            out.append(line)
            expecting_code = True
    with Path(target).open("w", encoding="latin-1", newline="") as fh:
        fh.write("\n".join(out))
    return joined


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
    if kind == "POLYLINE":
        p = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
        return sum(math.dist(p[i], p[i + 1]) for i in range(len(p) - 1))
    if kind == "ARC":
        return abs(math.radians(e.dxf.end_angle - e.dxf.start_angle)) * e.dxf.radius
    return 0.0


def _is_outline(e) -> bool:
    """Closed polylines with few vertices: the element is drawn by its outline, not its axis,
    so its length is the perimeter."""
    if e.dxftype() != "LWPOLYLINE":
        return False
    p = [(x, y) for x, y, *_ in e.get_points()]
    if not (4 <= len(p) <= 5):
        return False
    xs = [q[0] for q in p]
    ys = [q[1] for q in p]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    smaller, larger = min(width, height), max(width, height)
    return smaller > 0 and larger / smaller > 4  # very elongated = linear element


def _bbox(e):
    kind = e.dxftype()
    if kind == "LINE":
        a, b = e.dxf.start, e.dxf.end
        return min(a.x, b.x), min(a.y, b.y), max(a.x, b.x), max(a.y, b.y)
    if kind == "LWPOLYLINE":
        p = [(x, y) for x, y, *_ in e.get_points()]
    elif kind == "POLYLINE":
        p = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
    else:
        return None
    xs = [q[0] for q in p]
    ys = [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


def _in_zone(e, zone) -> bool:
    if not zone:
        return True
    b = _bbox(e)
    if b is None:
        return False
    x0, y0, x1, y1 = zone
    return x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1


def measure(dxf_path: str | Path, mapping: dict) -> dict:
    """Measure the layers named in ``mapping`` and inventory every layer with geometry."""
    warnings: list[str] = []
    try:
        doc = ezdxf.readfile(dxf_path)
    except (OSError, ezdxf.DXFError):
        repaired = str(dxf_path) + ".repaired"
        joined = repair_dxf(dxf_path, repaired)
        doc, _auditor = recover.readfile(repaired)
        warnings.append(f"{joined} DXF lines were repaired before reading")

    msp = doc.modelspace()
    zone = mapping.get("zone")  # optional [x0, y0, x1, y1]
    per_layer = collections.defaultdict(
        lambda: {"n": 0, "L": 0.0, "axis": 0.0, "lengths": [], "outlines": 0}
    )

    for e in msp:
        if e.dxftype() not in ("LINE", "LWPOLYLINE", "POLYLINE", "ARC"):
            continue
        if not _in_zone(e, zone):
            continue
        layer = e.dxf.layer
        length = _length(e)
        if length <= 0:
            continue
        b = _bbox(e)
        stats = per_layer[layer]
        stats["axis"] += max(b[2] - b[0], b[3] - b[1]) if b else length
        stats["n"] += 1
        stats["L"] += length
        stats["lengths"].append(round(length, 3))
        if _is_outline(e):
            stats["outlines"] += 1

    # full inventory, whether or not it is in the mapping, with a diagnosis per layer
    inventory = {}
    for layer, stats in sorted(per_layer.items(), key=lambda item: -item[1]["L"]):
        lengths = sorted(stats["lengths"])
        median = lengths[len(lengths) // 2] if lengths else 0
        outliers = [x for x in lengths if median and x > 10 * median]
        info = {
            "entities": stats["n"],
            "length": round(stats["L"], 2),
            "axis_length": round(stats["axis"], 2),
            "half_length": round(stats["L"] / 2, 2),
            "median": round(median, 2),
            "min": round(lengths[0], 2) if lengths else 0,
            "max": round(lengths[-1], 2) if lengths else 0,
        }
        layer_warnings = []
        if outliers:
            layer_warnings.append(
                f"{len(outliers)} entities with an atypical length "
                f"(up to {max(outliers):.1f} m against a median of {median:.1f} m). "
                f"Check whether they are real elements or drawing leftovers."
            )
        if stats["outlines"]:
            layer_warnings.append(
                f"{stats['outlines']} of {stats['n']} entities look like closed outlines. "
                f"If the element is drawn by both faces, use the 'axis' rule."
            )
        if layer_warnings:
            info["warnings"] = layer_warnings
        inventory[layer] = info

    measurements = []
    for entry in mapping.get("elements", []):
        layer = entry["layer"]
        stats = per_layer.get(layer)
        if not stats or stats["n"] == 0:
            measurements.append(
                {
                    "mark": entry.get("mark", layer),
                    "layer": layer,
                    "status": "EMPTY_LAYER",
                    "warning": "The layer is in the mapping but has no geometry in the zone. "
                    "Check the plan before continuing.",
                }
            )
            continue
        rule = entry.get("rule", "length")
        if rule not in RULES:
            raise ValueError(f"Invalid rule '{rule}'. Use one of: {', '.join(RULES)}")
        if rule == "outline":
            total = stats["L"] / 2.0
        elif rule == "axis":
            total = stats["axis"]
        else:
            total = stats["L"]
        measurements.append(
            {
                "mark": entry.get("mark", layer),
                "layer": layer,
                "assembly": entry.get("assembly"),
                "parameter": entry.get("parameter"),
                "rule": rule,
                "count": stats["n"],
                "total_length": round(total, 2),
                "unit_length": round(total / stats["n"], 2) if stats["n"] else 0,
                "individual_lengths": sorted(stats["lengths"])[:20],
                "status": "MEASURED",
            }
        )

    return {
        "plan": mapping.get("plan", ""),
        "revision": mapping.get("revision", ""),
        "layer_inventory": inventory,
        "measurements": measurements,
        "warnings": warnings,
    }
