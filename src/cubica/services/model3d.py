"""Build the quantity model of a classified plan: its take-off drawn as solids.

Footprints come from the plan: closed outlines (not the ones drawn inside another outline of the
same layer, as the classifier counts them), block inserts and drawn lines. Levels and widths come
from the take-off's assumptions, so the model shows what was measured and what was assumed.
"""

from __future__ import annotations

import collections

from cubica.domain.model3d import AREA_CONCEPTS, QuantityModel, Solid, model_checks, parts
from cubica.domain.models import BlockInsert, Drawing, LayerClassification, Point, Shape
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.takeoff import is_concrete_column, is_suspended_beam, is_suspended_slab
from cubica.domain.wording import count
from cubica.infrastructure.dxf.geometry import (
    bbox_centre,
    bbox_of,
    counter_clockwise,
    is_elongated_outline,
    nested_outlines,
    square_ring,
    strip_rings,
)

# The canvas slows down past a few thousand solids; the rest are left out with a note.
MAX_SOLIDS = 6000


def _box_ring(box: tuple[float, float, float, float]) -> list[Point]:
    x0, y0, x1, y1 = box
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _area_footprints(entities: list[Shape | BlockInsert]) -> list[list[Point]]:
    """Closed outlines that are elements (not drawn inside another one) and block footprints."""
    outlines = [
        e
        for e in entities
        if isinstance(e, Shape) and e.closed and e.bbox and len(e.path) >= 3 and e.area > 0
    ]
    nested = nested_outlines(outlines)
    rings = [list(e.path) for i, e in enumerate(outlines) if i not in nested]
    rings += [_box_ring(e.bbox) for e in entities if isinstance(e, BlockInsert) and e.bbox]
    return rings


def _linear_footprints(
    entities: list[Shape | BlockInsert], width: float
) -> list[tuple[tuple[Point, ...], str]]:
    """Drawn lines widened to ``width``; a long, narrow outline is drawn as it is.
    Each footprint comes with its source (see :class:`Solid`)."""
    out: list[tuple[tuple[Point, ...], str]] = []
    for e in entities:
        if not isinstance(e, Shape) or len(e.path) < 2:
            continue
        if e.closed and is_elongated_outline(e):
            out.append((counter_clockwise(list(e.path)), "plan"))
        else:
            out += [(ring, "line") for ring in strip_rings(e.path, width, e.closed)]
    return out


def build_model(
    drawing: Drawing,
    classification: list[LayerClassification],
    assumptions: dict[str, float] | None = None,
) -> QuantityModel:
    """The solids of every classified layer of ``drawing`` that has a volume or a surface.

    ``assumptions`` override the defaults of :data:`ASSUMPTIONS`, as in the take-off.
    """
    values = {key: a.value for key, a in ASSUMPTIONS.items()}
    values.update(assumptions or {})
    by_layer: dict[str, list[Shape | BlockInsert]] = collections.defaultdict(list)
    for entity in drawing.entities:
        by_layer[entity.layer].append(entity)

    solids: list[Solid] = []
    notes: list[str] = []
    left_out = 0
    for layer in classification:
        concept = layer.concept
        if concept is None:
            continue
        suspended = is_suspended_beam(layer) if concept == "beam" else is_suspended_slab(layer)
        layer_parts = parts(concept, values, suspended, concrete=is_concrete_column(layer))
        if not layer_parts:
            notes.append(f"{layer.layer}: {concept} is quantified but has no volume to draw")
            continue
        entities = by_layer.get(layer.layer, [])
        area = concept in AREA_CONCEPTS
        rings = [counter_clockwise(r) for r in _area_footprints(entities)] if area else []
        new: list[Solid] = []
        for part in layer_parts:
            if part.shape == "strip":
                footprints = _linear_footprints(entities, part.width)
            elif part.shape == "centred":
                footprints = [
                    (square_ring(bbox_centre(bbox_of(list(r))), part.width), "assumed")
                    for r in rings
                ]
            else:
                footprints = [(r, "plan") for r in rings]
            new += [
                Solid(
                    layer.layer,
                    concept,
                    part.name,
                    part.material,
                    fp,
                    part.z0,
                    part.z1,
                    part.assumed,
                    part.hollow,
                    source,
                )
                for fp, source in footprints
            ]
        if not new:
            what = "outlines or blocks" if area else "lines"
            notes.append(f"{layer.layer}: no {what} to draw {concept} from")
        room = MAX_SOLIDS - len(solids)
        left_out += max(0, len(new) - room)
        solids += new[: max(0, room)]
    if left_out:
        notes.append(f"{count(left_out, 'solid')} left out: the model draws at most {MAX_SOLIDS}")
    concepts = {s.concept for s in solids}
    return QuantityModel(tuple(solids), tuple(notes), tuple(model_checks(values, concepts)))
