"""Geometry of DXF entities: the single implementation of lengths, bounding boxes and outlines.

Values are in drawing units. Entities without measurable geometry return ``0.0`` or ``None``.
"""

from __future__ import annotations

import math

from cubica.domain.models import BBox, Point, Shape

MEASURABLE = ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE")

# An outline drawn with 4-5 vertices whose bounding box is this many times longer than wide is a
# linear element drawn by its faces (a beam or purlin), not an area.
OUTLINE_MIN_VERTICES = 4
OUTLINE_MAX_VERTICES = 5
OUTLINE_MIN_ASPECT = 4


def vertices(entity) -> list[Point]:
    """2D vertices of a polyline (empty for any other entity)."""
    kind = entity.dxftype()
    if kind == "LWPOLYLINE":
        return [(x, y) for x, y, *_ in entity.get_points()]
    if kind == "POLYLINE":
        return [(v.dxf.location.x, v.dxf.location.y) for v in entity.vertices]
    return []


def path_length(points: list[Point], closed: bool) -> float:
    """Length of a vertex path; a closed path adds the segment back to the first vertex."""
    length = sum(math.dist(points[i], points[i + 1]) for i in range(len(points) - 1))
    if closed and len(points) > 2:
        length += math.dist(points[-1], points[0])
    return length


def bbox_of(points: list[Point]) -> BBox | None:
    if not points:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def shape(entity) -> Shape | None:
    """Describe a measurable entity, or return ``None`` for anything else."""
    kind = entity.dxftype()
    if kind not in MEASURABLE:
        return None
    layer = entity.dxf.layer
    if kind == "LINE":
        a, b = entity.dxf.start, entity.dxf.end
        length = math.dist((a.x, a.y), (b.x, b.y))
        points = [(a.x, a.y), (b.x, b.y)]
        return Shape(layer, kind, length, length, False, 2, bbox_of(points), points[0])
    if kind in ("ARC", "CIRCLE"):
        radius = entity.dxf.radius
        if kind == "ARC":
            length = abs(math.radians(entity.dxf.end_angle - entity.dxf.start_angle)) * radius
        else:
            length = 2 * math.pi * radius
        centre = (entity.dxf.center.x, entity.dxf.center.y)
        return Shape(layer, kind, length, length, kind == "CIRCLE", 0, None, centre)
    points = vertices(entity)
    closed = bool(entity.closed if kind == "LWPOLYLINE" else entity.is_closed)
    return Shape(
        layer,
        kind,
        path_length(points, closed),
        path_length(points, False),
        closed,
        len(points),
        bbox_of(points),
        points[0] if points else None,
    )


def is_elongated_outline(s: Shape) -> bool:
    """A lightweight polyline with 4-5 vertices drawn around a long, narrow element."""
    if s.kind != "LWPOLYLINE" or not (OUTLINE_MIN_VERTICES <= s.vertices <= OUTLINE_MAX_VERTICES):
        return False
    width, height = s.bbox[2] - s.bbox[0], s.bbox[3] - s.bbox[1]
    smaller, larger = min(width, height), max(width, height)
    return smaller > 0 and larger / smaller > OUTLINE_MIN_ASPECT


def bbox_centre(box: BBox) -> Point:
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def bbox_inside(box: BBox | None, zone: BBox) -> bool:
    if box is None:
        return False
    x0, y0, x1, y1 = zone
    return x0 <= box[0] and box[2] <= x1 and y0 <= box[1] and box[3] <= y1
