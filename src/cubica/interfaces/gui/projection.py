"""Isometric projection of the quantity model, and the colours of its faces. No Tk here.

The view has no perspective, like a drawing, and turns in quarter turns. Solids are drawn back to
front by levels (pits, below ground, slabs, the rest), so a canvas can paint them in order.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from cubica.domain.model3d import Solid
from cubica.domain.models import Point
from cubica.infrastructure.dxf.geometry import path_length
from cubica.interfaces.gui.theme import AMBER, INK

MATERIAL_COLOURS = {
    "concrete": "#A9B6C8",
    "block": "#C98A64",
    "steel": "#6F95D0",
    "earth": "#6A5640",
}
PLAN_COLOUR = "#E6ECF5"  # a footprint drawn on the plan
LINE_COLOUR = "#E3C38E"  # a line drawn on the plan, widened by an assumed width
LEGEND = {
    "material": [(c, name) for name, c in MATERIAL_COLOURS.items()],
    "origin": [
        (PLAN_COLOUR, "outline drawn on the plan"),
        (LINE_COLOUR, "line on the plan, width assumed"),
        (AMBER, "assumed: heights, widths, pedestals"),
    ],
}
GROUND_TOLERANCE_M = 0.001
COS30 = math.cos(math.radians(30))


@dataclass(frozen=True)
class Face:
    solid: int  # index in the model's solids
    points: tuple[Point, ...]  # view coordinates in metres; y grows down the screen
    kind: str  # top | side | floor (an excavation's bottom) | wall (an excavation's far wall)
    light: float  # 1 = full light


def view_point(u: float, v: float, z: float) -> Point:
    """Isometric view of a plan point: the viewer looks from -u, -v, down at 30 degrees."""
    return (u - v) * COS30, -(u + v) * 0.5 - z


def turned(azimuth: float) -> Callable[[Point], Point]:
    """The plan rotation of the view, as a function of a plan point."""
    cos, sin = math.cos(math.radians(azimuth)), math.sin(math.radians(azimuth))
    return lambda p: (p[0] * cos - p[1] * sin, p[0] * sin + p[1] * cos)


def _level(s: Solid) -> int:
    # back to front alone fails for a large slab, whose centre can lie behind a wall that stands
    # in front of it: draw by levels first (pits, below ground, slabs, the rest)
    if s.hollow:
        return 0
    if s.z1 <= GROUND_TOLERANCE_M:
        return 1
    return 2 if s.concept == "slab" else 3


def project(solids: tuple[Solid, ...], azimuth: float = 0.0) -> list[Face]:
    """Visible faces of ``solids`` in drawing order (back to front) for a view turned by
    ``azimuth`` degrees. Excavations come first: they are openings that solids stand in."""
    plan = turned(azimuth)
    rings = [[plan(p) for p in s.footprint] for s in solids]

    def depth(i: int) -> float:  # the farther from the viewer, the larger
        return sum(u + v for u, v in rings[i]) / len(rings[i])

    order = sorted(range(len(solids)), key=lambda i: (_level(solids[i]), -depth(i), solids[i].z0))
    faces: list[Face] = []
    for i in order:
        s, ring = solids[i], rings[i]
        for j, a in enumerate(ring):
            b = ring[(j + 1) % len(ring)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = path_length([a, b], closed=False)
            if not length:
                continue
            # on a counter-clockwise ring the outward normal is (dy, -dx): the side faces the
            # viewer when dx - dy > 0; an excavation shows the inside of its far walls instead
            quad = (
                view_point(*a, s.z0),
                view_point(*b, s.z0),
                view_point(*b, s.z1),
                view_point(*a, s.z1),
            )
            lit = max(0.0, -dy / length)  # light comes from the -v side
            if s.hollow and dx - dy < 0:
                faces.append(Face(i, quad, "wall", 0.7 + 0.25 * max(0.0, dy / length)))
            elif not s.hollow and dx - dy > 0:
                faces.append(Face(i, quad, "side", 0.58 + 0.27 * lit))
        if s.hollow:
            faces.append(Face(i, tuple(view_point(*p, s.z0) for p in ring), "floor", 0.55))
        else:
            faces.append(Face(i, tuple(view_point(*p, s.z1) for p in ring), "top", 1.0))
    return faces


def label_points(solids: tuple[Solid, ...], azimuth: float) -> dict[str, Point]:
    """Where to write each layer's name in the view: above the top of its tallest solid,
    at the centre of that solid's footprint."""
    plan = turned(azimuth)
    best: dict[str, Solid] = {}
    for s in solids:
        if s.hollow:
            continue
        if s.layer not in best or s.z1 > best[s.layer].z1:
            best[s.layer] = s
    points: dict[str, Point] = {}
    for layer, s in best.items():
        ring = [plan(p) for p in s.footprint]
        u = sum(p[0] for p in ring) / len(ring)
        v = sum(p[1] for p in ring) / len(ring)
        points[layer] = view_point(u, v, s.z1)
    return points


def ground_lines(solids: tuple[Solid, ...], azimuth: float) -> list[tuple[Point, Point]]:
    """A grid at ground level under the model, every 1, 2, 5, 10... metres, in view coordinates."""
    xs = [p[0] for s in solids for p in s.footprint]
    ys = [p[1] for s in solids for p in s.footprint]
    if not xs:
        return []
    x0, y0, x1, y1 = min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2
    span = max(x1 - x0, y1 - y0)
    pitch = next((p for p in (1, 2, 5, 10, 20, 50, 100, 200, 500) if span / p <= 30), 1000)
    plan = turned(azimuth)
    lines = [((x, y0), (x, y1)) for x in _steps(x0, x1, pitch)]
    lines += [((x0, y), (x1, y)) for y in _steps(y0, y1, pitch)]
    return [(view_point(*plan(a), 0.0), view_point(*plan(b), 0.0)) for a, b in lines]


def _steps(start: float, end: float, pitch: float) -> list[float]:
    first = math.ceil(start / pitch) * pitch
    return [first + i * pitch for i in range(int((end - first) // pitch) + 1)]


# --------------------------------------------------------------------------
# Colours
# --------------------------------------------------------------------------


def _rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def mix(a: str, b: str, t: float) -> str:
    """``a`` moved a fraction ``t`` towards ``b``."""
    return "#" + "".join(
        f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b), strict=True)
    )


def shade(colour: str, light: float) -> str:
    return "#" + "".join(f"{min(255, round(x * light)):02x}" for x in _rgb(colour))


def solid_colour(solid: Solid) -> str:
    """The colour that stands for a solid in lists and legends: its material."""
    return MATERIAL_COLOURS.get(solid.material, PLAN_COLOUR)


def face_colour(solid: Solid, face: Face, mode: str) -> str:
    """Material mode colours by what is built; origin mode by where each dimension comes from:
    a top face shows the footprint's source, a side face its height (always assumed)."""
    if mode == "material":
        base = solid_colour(solid)
    elif solid.hollow:
        base = mix(AMBER, INK, 0.45)
    elif face.kind == "top":
        base = {"plan": PLAN_COLOUR, "line": LINE_COLOUR}.get(solid.source, AMBER)
    else:
        base = AMBER
    return shade(base, face.light)
