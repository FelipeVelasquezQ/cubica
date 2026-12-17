"""Geometry of DXF entities: the single implementation of lengths, areas, bounding boxes and
outlines.

:func:`shape` works in drawing units; :func:`scaled` converts a shape to metres. Entities without
measurable geometry return ``0.0`` or ``None``. Polyline bulges (arc segments) are measured as
arcs; bounding boxes still use the vertices only.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import replace

from cubica.domain.models import BBox, Point, Shape

MEASURABLE = ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE")

# Entities that represent linear work (lengths are added up); circles are usually symbols.
LINEAR = ("LINE", "LWPOLYLINE", "POLYLINE", "ARC")

# An outline drawn with 4-5 vertices whose bounding box is this many times longer than wide is a
# linear element drawn by its faces (a beam or purlin), not an area.
OUTLINE_MIN_VERTICES = 4
OUTLINE_MAX_VERTICES = 5
OUTLINE_MIN_ASPECT = 4

# A polyline whose last vertex is this close to its first one (drawing units) is closed.
CLOSE_TOLERANCE = 1e-6


def vertices(entity) -> list[Point]:
    """2D vertices of a polyline (empty for any other entity)."""
    kind = entity.dxftype()
    if kind == "LWPOLYLINE":
        return [(x, y) for x, y, *_ in entity.get_points()]
    if kind == "POLYLINE":
        return [(v.dxf.location.x, v.dxf.location.y) for v in entity.vertices]
    return []


def bulges(entity) -> list[float]:
    """Bulge of each polyline segment (0 = straight), aligned with :func:`vertices`."""
    kind = entity.dxftype()
    if kind == "LWPOLYLINE":
        return [b for *_xy, b in entity.get_points("xyb")]
    if kind == "POLYLINE":
        return [v.dxf.get("bulge", 0.0) for v in entity.vertices]
    return []


def arc_segment(chord: float, bulge: float) -> tuple[float, float]:
    """Length of a segment with ``bulge`` and the area between its arc and its chord."""
    if not bulge or not chord:
        return chord, 0.0
    angle = 4 * math.atan(abs(bulge))  # bulge = tan(angle / 4)
    radius = chord / (2 * math.sin(angle / 2))
    return radius * angle, radius**2 / 2 * (angle - math.sin(angle))


def path_length(points: list[Point], closed: bool, bulge: list[float] | None = None) -> float:
    """Length of a vertex path; a closed path adds the segment back to the first vertex."""
    bulge = bulge or [0.0] * len(points)
    n = len(points)
    # a closed 2-vertex polyline only encloses something when its segments are arcs
    segments = n if closed and (n > 2 or (n == 2 and bulge[-1])) else n - 1
    return sum(
        arc_segment(math.dist(points[i], points[(i + 1) % n]), bulge[i])[0] for i in range(segments)
    )


def polygon_area(points: list[Point], bulge: list[float] | None = None) -> float:
    """Enclosed area of a vertex ring (shoelace formula plus arc segments); closes implicitly."""
    n = len(points)
    if n < 2:
        return 0.0
    bulge = bulge or [0.0] * n
    signed = 0.0
    for i in range(n):
        (x0, y0), (x1, y1) = points[i], points[(i + 1) % n]
        signed += (x0 * y1 - x1 * y0) / 2
        # a positive bulge curves to the right of the segment: outwards on a counter-clockwise
        # ring (the sign of the shoelace sum), so its arc area has the sign of the bulge
        signed += math.copysign(
            arc_segment(math.dist(points[i], points[(i + 1) % n]), bulge[i])[1], bulge[i]
        )
    return abs(signed)


ARC_STEP_DEG = 15  # a sampled arc turns at most this much per chord


def arc_points(centre: Point, radius: float, start: float, sweep: float) -> list[Point]:
    """Points along an arc from angle ``start`` turning ``sweep`` radians (counter-clockwise
    when positive), both ends included."""
    steps = max(2, math.ceil(abs(math.degrees(sweep)) / ARC_STEP_DEG))
    return [
        (
            centre[0] + radius * math.cos(start + sweep * i / steps),
            centre[1] + radius * math.sin(start + sweep * i / steps),
        )
        for i in range(steps + 1)
    ]


def bulge_points(a: Point, b: Point, bulge: float) -> list[Point]:
    """Points from ``a`` to ``b`` (``b`` excluded) along a polyline segment with ``bulge``."""
    chord = math.dist(a, b)
    if not bulge or not chord:
        return [a]
    angle = 4 * math.atan(bulge)  # signed: positive turns counter-clockwise
    radius = chord / (2 * math.sin(abs(angle) / 2))
    # the centre lies on the chord's perpendicular, to the left of a -> b for a positive bulge
    offset = radius * math.cos(abs(angle) / 2) * math.copysign(1, bulge)
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    nx, ny = -(b[1] - a[1]) / chord, (b[0] - a[0]) / chord
    centre = (mx + nx * offset, my + ny * offset)
    start = math.atan2(a[1] - centre[1], a[0] - centre[0])
    return arc_points(centre, radius, start, angle)[:-1]


def flat_path(points: list[Point], closed: bool, bulge: list[float] | None = None) -> list[Point]:
    """A polyline's vertex path with its arc segments sampled as chords."""
    if not points:
        return []
    bulge = bulge or [0.0] * len(points)
    n = len(points)
    segments = n if closed else n - 1
    path: list[Point] = []
    for i in range(segments):
        path += bulge_points(points[i], points[(i + 1) % n], bulge[i])
    if not closed:
        path.append(points[-1])
    return path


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
        return Shape(layer, kind, length, 0.0, False, 2, bbox_of(points), points[0], tuple(points))
    if kind in ("ARC", "CIRCLE"):
        radius = entity.dxf.radius
        centre = (entity.dxf.center.x, entity.dxf.center.y)
        if kind == "ARC":
            # equal start and end angles (0 -> 360) draw the whole circle
            sweep = (entity.dxf.end_angle - entity.dxf.start_angle) % 360 or 360
            length = math.radians(sweep) * radius
            path = arc_points(
                centre, radius, math.radians(entity.dxf.start_angle), math.radians(sweep)
            )
            return Shape(layer, kind, length, 0.0, False, 0, bbox_of(path), centre, tuple(path))
        x, y = centre
        circle_box = (x - radius, y - radius, x + radius, y + radius)
        area = math.pi * radius**2
        ring = arc_points(centre, radius, 0.0, 2 * math.pi)[:-1]
        return Shape(
            layer, kind, 2 * math.pi * radius, area, True, 0, circle_box, centre, tuple(ring)
        )
    points = vertices(entity)
    bulge = bulges(entity)
    closed = bool(entity.closed if kind == "LWPOLYLINE" else entity.is_closed)
    if not closed and len(points) > 3 and math.dist(points[0], points[-1]) <= CLOSE_TOLERANCE:
        # drawn back to its first vertex without the closed flag: closed all the same
        closed, points, bulge = True, points[:-1], bulge[:-1]
    return Shape(
        layer,
        kind,
        path_length(points, closed, bulge),
        polygon_area(points, bulge) if closed else 0.0,
        closed,
        len(points),
        bbox_of(points),
        points[0] if points else None,
        tuple(flat_path(points, closed, bulge)),
    )


def scaled(s: Shape, k: float) -> Shape:
    """The same shape with coordinates multiplied by ``k`` (drawing units -> metres)."""
    if k == 1.0:
        return s
    return replace(
        s,
        length=s.length * k,
        area=s.area * k * k,
        bbox=tuple(v * k for v in s.bbox) if s.bbox else None,
        anchor=(s.anchor[0] * k, s.anchor[1] * k) if s.anchor else None,
        path=tuple((x * k, y * k) for x, y in s.path),
    )


def insert_size(
    definition: tuple[float, float], x_scale: float, y_scale: float, rotation: float
) -> tuple[float, float]:
    """Footprint of a block insert from its definition size, scale factors and rotation."""
    width, height = definition[0] * abs(x_scale), definition[1] * abs(y_scale)
    quarter_turns = round(rotation / 90) % 2
    if quarter_turns and abs(rotation - round(rotation / 90) * 90) < 1:
        width, height = height, width
    return width, height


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


def nested_outlines(outlines: list[Shape]) -> set[int]:
    """Indexes of the closed outlines drawn inside another outline of the list.

    A pedestal drawn inside its footing, an opening inside a slab or an outline drawn twice is
    not another element. Of two identical outlines, the first one listed is the element. An
    outline is inside another when its box is, and a point just inside it lies within the other
    outline's path (a room in the notch of an L-shaped room is inside its box only).
    """
    boxes = [s.bbox for s in outlines]
    sides = sorted(max(b[2] - b[0], b[3] - b[1]) for b in boxes)
    # only the boxes around an outline's centre can contain it
    index = BoxIndex(list(enumerate(boxes)), sides[len(sides) // 2] or 1.0) if boxes else None
    done: set[int] = set()
    nested: set[int] = set()
    # largest first: an outline can only lie inside a larger (or equal) one
    order = sorted(
        range(len(boxes)), key=lambda i: -(boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1])
    )
    for i in order:
        inside = (
            j
            for j, box, _distance in index.near(bbox_centre(boxes[i]), 0.0)
            if j in done and j not in nested and bbox_inside(boxes[i], box)
        )
        if any(_within(outlines[i].path, outlines[j].path) for j in inside):
            nested.add(i)
        done.add(i)
    return nested


def _within(inner: tuple[Point, ...], outer: tuple[Point, ...]) -> bool:
    """Whether a point just inside the ``inner`` ring lies inside the ``outer`` ring. Without
    an enclosed path to test (a degenerate outline), the bounding boxes decide."""
    n = len(inner)
    twice_area = sum(
        inner[i][0] * inner[(i + 1) % n][1] - inner[(i + 1) % n][0] * inner[i][1] for i in range(n)
    )
    if len(outer) < 3 or not twice_area:
        return True
    a, b = max(((inner[i], inner[(i + 1) % n]) for i in range(n)), key=lambda e: math.dist(*e))
    edge = math.dist(a, b)
    perimeter = sum(math.dist(inner[i], inner[(i + 1) % n]) for i in range(n))
    # a small step to the inner side of the longest edge (the left side when counter-clockwise)
    step = 0.01 * twice_area / perimeter / edge
    x = (a[0] + b[0]) / 2 - (b[1] - a[1]) * step
    y = (a[1] + b[1]) / 2 + (b[0] - a[0]) * step
    crossings = 0
    for (x0, y0), (x1, y1) in itertools.pairwise((*outer, outer[0])):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            crossings += 1
    return crossings % 2 == 1


def box_distance(point: Point, box: BBox) -> float:
    """Distance from ``point`` to ``box``: 0 on or inside it."""
    px, py = point
    x0, y0, x1, y1 = box
    return math.hypot(max(x0 - px, 0.0, px - x1), max(y0 - py, 0.0, py - y1))


class BoxIndex:
    """Boxes on a uniform grid, to find the boxes near a point without checking them all.

    A box is registered in every grid cell it covers; one that covers more than
    ``WIDE_CELLS`` cells (a site outline, a long diagonal line) is checked for every point.
    """

    WIDE_CELLS = 400

    def __init__(self, boxes: list[tuple[object, BBox]], cell: float) -> None:
        self.cell = cell
        self.boxes = boxes
        self.cells: dict[tuple[int, int], list[int]] = {}
        self.wide: list[int] = []
        for n, (_key, box) in enumerate(boxes):
            i0, j0 = self._cell(box[0], box[1])
            i1, j1 = self._cell(box[2], box[3])
            if (i1 - i0 + 1) * (j1 - j0 + 1) > self.WIDE_CELLS:
                self.wide.append(n)
                continue
            for cell_key in itertools.product(range(i0, i1 + 1), range(j0, j1 + 1)):
                self.cells.setdefault(cell_key, []).append(n)

    def _cell(self, x: float, y: float) -> tuple[int, int]:
        return math.floor(x / self.cell), math.floor(y / self.cell)

    def near(self, point: Point, reach: float) -> list[tuple[object, BBox, float]]:
        """``(key, box, distance)`` of every box within ``reach`` of ``point``."""
        i, j = self._cell(*point)
        steps = math.ceil(reach / self.cell)
        cells = itertools.product(range(i - steps, i + steps + 1), range(j - steps, j + steps + 1))
        # a box spans several cells: each one is checked once
        candidates = set(self.wide).union(*(self.cells.get(cell_key, ()) for cell_key in cells))
        found = []
        for n in sorted(candidates):
            key, box = self.boxes[n]
            distance = box_distance(point, box)
            if distance <= reach:
                found.append((key, box, distance))
        return found


# Footprints of the quantity model (a picture of the take-off, never a measurement)

# Long strips are cut into pieces of this length so that the drawing order stays right where a
# long wall passes a small element (the model is drawn back to front, piece by piece).
STRIP_PIECE_M = 3.0


def counter_clockwise(ring: list[Point]) -> tuple[Point, ...]:
    """The ring in counter-clockwise order (the order the 3D view expects)."""
    n = len(ring)
    signed = sum(
        ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1] for i in range(n)
    )
    return tuple(ring if signed >= 0 else ring[::-1])


def square_ring(centre: Point, side: float) -> tuple[Point, ...]:
    x, y, h = centre[0], centre[1], side / 2
    return (x - h, y - h), (x + h, y - h), (x + h, y + h), (x - h, y + h)


def strip_rings(
    path: tuple[Point, ...], width: float, closed: bool = False
) -> list[tuple[Point, ...]]:
    """A drawn line widened to ``width`` (half on each side), as counter-clockwise rings of at
    most :data:`STRIP_PIECE_M` along the line. Corners overlap."""
    points = list(path) + ([path[0]] if closed and len(path) > 2 else [])
    half = width / 2
    out: list[tuple[Point, ...]] = []
    for a, b in itertools.pairwise(points):
        length = math.dist(a, b)
        if not length:
            continue
        nx, ny = -(b[1] - a[1]) / length * half, (b[0] - a[0]) / length * half
        pieces = max(1, math.ceil(length / STRIP_PIECE_M))
        for i in range(pieces):
            t0, t1 = i / pieces, (i + 1) / pieces
            p = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            q = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            out.append(
                (
                    (p[0] - nx, p[1] - ny),
                    (q[0] - nx, q[1] - ny),
                    (q[0] + nx, q[1] + ny),
                    (p[0] + nx, p[1] + ny),
                )
            )
    return out
