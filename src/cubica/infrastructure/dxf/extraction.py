"""One pass over a DXF model space, producing the :class:`~cubica.domain.models.Drawing` that
every service works on."""

from __future__ import annotations

import re
from pathlib import Path

from cubica.domain.models import BlockInsert, Drawing, Point, TextNote
from cubica.domain.units import resolve_units
from cubica.infrastructure.dxf import geometry
from cubica.infrastructure.dxf.reader import open_document

_MTEXT_CODES = re.compile(r"\{?\\[A-Za-z][^;]*;")
_BLOCK_GEOMETRY = ("LINE", "LWPOLYLINE")
_SIZE_DECIMALS = 3
_EXTENT_TRIM = 2  # percent of points ignored at each end when measuring the content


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


def _block_size(doc, name: str) -> tuple[float, float] | None:
    """Width and height of the line/polyline content of a block definition."""
    block = doc.blocks.get(name)
    if block is None:
        return None
    xs: list[float] = []
    ys: list[float] = []
    for entity in block:
        if entity.dxftype() not in _BLOCK_GEOMETRY:
            continue
        s = geometry.shape(entity)
        if s and s.bbox:
            xs += [s.bbox[0], s.bbox[2]]
            ys += [s.bbox[1], s.bbox[3]]
    if not xs:
        return None
    return max(xs) - min(xs), max(ys) - min(ys)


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


def read_drawing(path: str | Path) -> Drawing:
    """Open ``path`` and collect shapes, block inserts, texts and layer names, in metres."""
    doc, warnings = open_document(path)
    raw: list = []  # (shape) or (layer, block, position, definition size, sx, sy, rotation)
    texts: list[TextNote] = []
    definitions: dict[str, tuple[float, float] | None] = {}
    points: list[Point] = []

    for entity in doc.modelspace():
        kind = entity.dxftype()
        if kind in ("TEXT", "MTEXT"):
            text = _text(entity)
            if text:
                texts.append(TextNote(text, _insert_point(entity)))
            continue
        if kind == "INSERT":
            name = entity.dxf.name
            if name not in definitions:
                definitions[name] = _block_size(doc, name)
            position = _insert_point(entity)
            if position:
                points.append(position)
            raw.append(
                (
                    entity.dxf.layer,
                    name,
                    position,
                    definitions[name],
                    entity.dxf.get("xscale", 1.0),
                    entity.dxf.get("yscale", 1.0),
                    entity.dxf.get("rotation", 0.0),
                )
            )
            continue
        s = geometry.shape(entity)
        if s is not None:
            raw.append(s)
            if s.bbox:
                points += [(s.bbox[0], s.bbox[1]), (s.bbox[2], s.bbox[3])]
            elif s.anchor:
                points.append(s.anchor)

    units = resolve_units(doc.header.get("$INSUNITS", 0), content_extent(points))
    if units.warning:
        warnings.append(units.warning)
    k = units.scale

    entities: list = []
    for item in raw:
        if not isinstance(item, tuple):
            entities.append(geometry.scaled(item, k))
            continue
        layer, name, position, definition, sx, sy, rotation = item
        size = None
        if definition:
            w, h = geometry.insert_size(definition, sx, sy, rotation)
            size = (round(w * k, _SIZE_DECIMALS), round(h * k, _SIZE_DECIMALS))
        entities.append(
            BlockInsert(layer, name, (position[0] * k, position[1] * k) if position else None, size)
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
