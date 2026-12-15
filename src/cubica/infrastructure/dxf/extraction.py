"""One pass over a DXF model space, producing the :class:`~cubica.domain.models.Drawing` that
every service works on."""

from __future__ import annotations

import collections
import re
from pathlib import Path

from cubica.domain.models import BBox, BlockInsert, Drawing, Point, Shape, TextNote
from cubica.domain.units import resolve_units
from cubica.infrastructure.dxf import geometry
from cubica.infrastructure.dxf.reader import open_document

_MTEXT_CODES = re.compile(r"\{?\\[A-Za-z][^;]*;")
_BLOCK_GEOMETRY = ("LINE", "LWPOLYLINE")
# Drawn geometry that CUBICA does not measure: reported, never dropped silently.
UNMEASURED_GEOMETRY = (
    "SPLINE",
    "ELLIPSE",
    "HATCH",
    "SOLID",
    "TRACE",
    "3DFACE",
    "MLINE",
    "REGION",
    "MESH",
    "3DSOLID",
    "BODY",
    "SURFACE",
)
_SIZE_DECIMALS = 3
_EXTENT_TRIM = 2  # percent of points ignored at each end when measuring the content
# shortcut: a block larger than this (metres) is a pasted plan, not a symbol, and is measured by
# its contents; footings (up to 4 m), doors and fixtures stay countable. Make it a setting if
# real plans need another limit.
EXPAND_MIN_SIDE_M = 6.0
_MAX_BLOCK_DEPTH = 8  # nested blocks deeper than this are left as inserts (guards bad files)


def clean_text(raw: str) -> str:
    """Remove MTEXT formatting codes and paragraph breaks."""
    return _MTEXT_CODES.sub("", raw).replace("\\P", " ").strip()


def _text(entity) -> str:
    try:
        raw = entity.text if entity.dxftype() == "MTEXT" else entity.dxf.text
    except AttributeError:
        return ""
    return clean_text(raw or "")


def _insert_point(entity) -> Point | None:
    try:
        point = entity.dxf.insert
    except AttributeError:
        return None
    return (point.x, point.y)


def _block_box(doc, name: str) -> BBox | None:
    """Bounding box, in block coordinates, of the line/polyline content of a block definition,
    nested blocks included (a plan wrapped in another block must still be recognised as a plan)."""
    block = doc.blocks.get(name)
    if block is None:
        return None
    xs: list[float] = []
    ys: list[float] = []

    def collect(entities, depth: int) -> None:
        for entity in entities:
            kind = entity.dxftype()
            if kind == "INSERT" and depth < _MAX_BLOCK_DEPTH:
                collect(entity.virtual_entities(), depth + 1)
            elif kind in _BLOCK_GEOMETRY and (s := geometry.shape(entity)) and s.bbox:
                xs.extend((s.bbox[0], s.bbox[2]))
                ys.extend((s.bbox[1], s.bbox[3]))

    collect(block, 0)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _box_size(box: BBox) -> tuple[float, float]:
    return box[2] - box[0], box[3] - box[1]


def _insert_box(insert, box: BBox, k: float) -> BBox | None:
    """Where a block definition's box lands on the plan, in metres: the insert's transform
    (insert point, base point, scale and rotation) applied to the box corners."""
    try:
        matrix = insert.matrix44()
    except (AttributeError, ValueError):  # a degenerate transform (zero scale)
        return None
    corners = [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
    placed = [matrix.transform((x, y, 0)) for x, y in corners]
    return geometry.bbox_of([(p.x * k, p.y * k) for p in placed])


def content_extent(points: list[Point]) -> float:
    """Largest side of the content, ignoring the farthest 2% of points on each side.

    Stray entities far from the plan (a forgotten line, a title block in paper scale) must not
    decide the units of the whole drawing.
    """
    if len(points) < 2:
        return 0.0
    xs = sorted(p[0] for p in points)
    ys = sorted(p[1] for p in points)
    cut = len(xs) * _EXTENT_TRIM // 100
    low, high = cut, len(xs) - 1 - cut
    return max(xs[high] - xs[low], ys[high] - ys[low])


def _place_insert(doc, insert, k: float, definitions: dict, out: dict, depth: int = 0) -> None:
    """Add a block insert in metres: as one countable insert, or by its contents when it is
    large enough to be a pasted plan (see :data:`EXPAND_MIN_SIDE_M`)."""
    name = insert.dxf.name
    if name not in definitions:
        definitions[name] = _block_box(doc, name)
    size = box = None
    if definitions[name]:
        box = _insert_box(insert, definitions[name], k)
        w, h = geometry.insert_size(
            _box_size(definitions[name]),
            insert.dxf.get("xscale", 1.0),
            insert.dxf.get("yscale", 1.0),
            insert.dxf.get("rotation", 0.0),
        )
        size = (round(w * k, _SIZE_DECIMALS), round(h * k, _SIZE_DECIMALS))
        if max(size) >= EXPAND_MIN_SIDE_M and depth < _MAX_BLOCK_DEPTH:
            out["expanded"].add(name)
            for entity in insert.virtual_entities():
                if entity.dxf.layer == "0":  # layer 0 inside a block takes the insert's layer
                    entity.dxf.layer = insert.dxf.layer
                kind = entity.dxftype()
                if kind == "INSERT":
                    _place_insert(doc, entity, k, definitions, out, depth + 1)
                elif kind in ("TEXT", "MTEXT"):
                    text = _text(entity)
                    if text:
                        out["texts"].append(TextNote(text, _insert_point(entity)))
                elif s := geometry.shape(entity):
                    out["entities"].append(geometry.scaled(s, k))
            return
    position = _insert_point(insert)
    out["entities"].append(
        BlockInsert(
            insert.dxf.layer,
            name,
            (position[0] * k, position[1] * k) if position else None,
            size,
            box,
        )
    )


def read_drawing(path: str | Path) -> Drawing:
    """Open ``path`` and collect shapes, block inserts, texts and layer names, in metres."""
    doc, warnings = open_document(path)
    raw: list = []  # shapes in drawing units and block inserts, in model-space order
    texts: list[TextNote] = []
    definitions: dict[str, BBox | None] = {}
    points: list[Point] = []
    unmeasured: collections.Counter = collections.Counter()  # (layer, DXF type) -> count

    for entity in doc.modelspace():
        kind = entity.dxftype()
        if kind in ("TEXT", "MTEXT"):
            text = _text(entity)
            if text:
                texts.append(TextNote(text, _insert_point(entity)))
            continue
        if kind == "INSERT":
            position = _insert_point(entity)
            for attrib in entity.attribs:  # marks typed in block attributes are labels too
                text = clean_text(attrib.dxf.get("text", "") or "")
                if text:
                    texts.append(TextNote(text, _insert_point(attrib) or position))
            if position:
                points.append(position)
                # the block's footprint counts in the extent: a plan pasted as one block must
                # still reveal the real scale of the drawing
                name = entity.dxf.name
                if name not in definitions:
                    definitions[name] = _block_box(doc, name)
                if definitions[name]:
                    w, h = geometry.insert_size(
                        _box_size(definitions[name]),
                        entity.dxf.get("xscale", 1.0),
                        entity.dxf.get("yscale", 1.0),
                        entity.dxf.get("rotation", 0.0),
                    )
                    points.append((position[0] + w, position[1] + h))
            raw.append(entity)
            continue
        s = geometry.shape(entity)
        if s is None and kind in UNMEASURED_GEOMETRY:
            unmeasured[(entity.dxf.layer, kind)] += 1
        if s is not None:
            raw.append(s)
            if s.bbox:
                points += [(s.bbox[0], s.bbox[1]), (s.bbox[2], s.bbox[3])]
            elif s.anchor:
                points.append(s.anchor)

    if unmeasured:
        listed = "; ".join(
            f"{layer}: {n} {kind}" for (layer, kind), n in sorted(unmeasured.items())
        )
        warnings.append(
            f"{sum(unmeasured.values())} drawn entities are not measured (CUBICA measures lines, "
            f"polylines, arcs, circles and blocks): {listed}. If they are part of the take-off, "
            f"explode them or redraw them as polylines."
        )
    units = resolve_units(doc.header.get("$INSUNITS", 0), content_extent(points))
    if units.warning:
        warnings.append(units.warning)
    k = units.scale

    out: dict = {"entities": [], "texts": texts, "expanded": set()}
    for item in raw:
        if isinstance(item, Shape):
            out["entities"].append(geometry.scaled(item, k))
        else:
            _place_insert(doc, item, k, definitions, out)
    entities = out["entities"]
    if out["expanded"]:
        names = ", ".join(sorted(out["expanded"])[:5])
        warnings.append(
            f"{len(out['expanded'])} large block(s) measured by its contents, as part of the "
            f"plan: {names}. Check that they are not repeated details."
        )

    return Drawing(
        path=str(path),
        units=units,
        entities=entities,
        texts=[
            TextNote(t.text, (t.position[0] * k, t.position[1] * k) if t.position else None)
            for t in texts
        ],
        layer_names=[layer.dxf.name for layer in doc.layers],
        warnings=warnings,
    )
