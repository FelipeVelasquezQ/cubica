"""One pass over a DXF model space, producing the :class:`~cubica.domain.models.Drawing` that
every service works on."""

from __future__ import annotations

import re
from pathlib import Path

from cubica.domain.models import BlockInsert, Drawing, Point, TextNote
from cubica.infrastructure.dxf import geometry
from cubica.infrastructure.dxf.reader import open_document

_MTEXT_CODES = re.compile(r"\{?\\[A-Za-z][^;]*;")
_BLOCK_GEOMETRY = ("LINE", "LWPOLYLINE")
_SIZE_DECIMALS = 3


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
    return round(max(xs) - min(xs), _SIZE_DECIMALS), round(max(ys) - min(ys), _SIZE_DECIMALS)


def read_drawing(path: str | Path) -> Drawing:
    """Open ``path`` and collect shapes, block inserts, texts and layer names."""
    doc, warnings = open_document(path)
    entities: list = []
    texts: list[TextNote] = []
    block_sizes: dict[str, tuple[float, float]] = {}
    seen_blocks: set[str] = set()

    for entity in doc.modelspace():
        kind = entity.dxftype()
        if kind in ("TEXT", "MTEXT"):
            text = _text(entity)
            if text:
                texts.append(TextNote(text, _insert_point(entity)))
            continue
        if kind == "INSERT":
            name = entity.dxf.name
            entities.append(BlockInsert(entity.dxf.layer, name, _insert_point(entity)))
            if name not in seen_blocks:
                seen_blocks.add(name)
                size = _block_size(doc, name)
                if size:
                    block_sizes[name] = size
            continue
        s = geometry.shape(entity)
        if s is not None:
            entities.append(s)

    return Drawing(
        path=str(path),
        entities=entities,
        texts=texts,
        block_sizes=block_sizes,
        layer_names=[layer.dxf.name for layer in doc.layers],
        warnings=warnings,
    )
