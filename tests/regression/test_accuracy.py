"""Accuracy benchmark: a reference plan whose quantities are computed by hand.

The plan is small enough to check with a calculator, and it is read through the whole chain
(DXF -> units -> classification -> library assemblies). The same plan is then saved in
millimetres, with a wrong header, and pasted as one block: the quantities must not move.
Hand calculations are written next to each expected value.
"""

from __future__ import annotations

import math

import ezdxf
import pytest

from cubica.domain.takeoff import build_line_items
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.services.classification import classify

INSUNITS_METRES = 6
INSUNITS_MILLIMETRES = 4


def _draw(target, k: float) -> None:
    """The reference plan, in metres times ``k``, on ``target`` (model space or a block)."""

    def pt(x, y):
        return (x * k, y * k)

    def label(text, x, y):
        target.add_text(text, dxfattribs={"insert": pt(x, y), "height": 0.15 * k})

    for i in range(4):  # 4 isolated footings 1.50 x 1.50 m, 6 m between axes
        x = i * 6
        corners = [pt(x, 0), pt(x + 1.5, 0), pt(x + 1.5, 1.5), pt(x, 1.5)]
        target.add_lwpolyline(corners, close=True, dxfattribs={"layer": "ZAPATAS"})
        label("ZAPATA Z-1", x + 0.2, 0.4)
    for i in range(3):  # grade beams between footing faces: 3 x 4.50 m
        start = i * 6 + 1.5
        line = (pt(start, 0.75), pt(start + 4.5, 0.75))
        target.add_line(*line, dxfattribs={"layer": "VIGAS DE CIMENTACION"})
        label("VIGA DE CIMENTACION VC-1", start + 0.5, 1.0)
    room = [(0, 10), (20, 10), (20, 20), (0, 20)]  # a 20 x 10 m room
    for a, b in zip(room, room[1:] + room[:1], strict=True):
        target.add_line(pt(*a), pt(*b), dxfattribs={"layer": "MUROS"})
    label("MURO EN MAMPOSTERIA", 5, 20.3)
    target.add_lwpolyline([pt(*p) for p in room], close=True, dxfattribs={"layer": "LOSA"})
    label("LOSA MACIZA E=0.10", 9, 15)
    # a curved wall: half circle of radius 5 m as one polyline arc (bulge 1)
    curve = [(*pt(30, 10), 0, 0, 1), (*pt(40, 10), 0, 0, 0)]
    target.add_lwpolyline(curve, format="xyseb", dxfattribs={"layer": "MUROS CURVOS"})


def _plan(tmp_path, name: str, k: float = 1.0, insunits: int = INSUNITS_METRES, block=False):
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = insunits
    if block:  # the whole plan pasted as one block, as when a drawing is inserted in a sheet
        _draw(doc.blocks.new("REFERENCE-PLAN"), k)
        doc.modelspace().add_blockref("REFERENCE-PLAN", (0, 0), dxfattribs={"layer": "PLANO"})
    else:
        _draw(doc.modelspace(), k)
    path = tmp_path / f"{name}.dxf"
    doc.saveas(path)
    return path


def _quantities(path, library) -> dict[tuple[str, str], float]:
    items, _warnings = build_line_items(classify(read_drawing(path), {}), library)
    return {(item.layer, item.description): item.quantity for item in items}


# (layer, line item) -> value computed by hand with the default assumptions
EXPECTED = {
    # footings: N = 4, 1.50 x 1.50 m, depth 0.35 m, founding depth 1.00 m
    ("ZAPATAS", "Footing concrete"): 4 * 1.5 * 1.5 * 0.35,  # 3.15 m3
    ("ZAPATAS", "Lean concrete blinding t=5cm"): 4 * 1.6 * 1.6,  # 10.24 m2, 5 cm beyond each face
    ("ZAPATAS", "Manual excavation in common material"): 4 * 1.5 * 1.5 * 1.0,  # 9.00 m3, neat
    # grade beams: L = 3 x 4.50 = 13.50 m, section 0.35 x 0.35 m
    ("VIGAS DE CIMENTACION", "Grade beam concrete"): 13.5 * 0.35 * 0.35,  # 1.65 m3
    ("VIGAS DE CIMENTACION", "Lean concrete blinding under beam"): 13.5 * 0.45,  # 6.08 m2
    # slab on grade: 20 x 10 m
    ("LOSA", "Slab on grade"): 20 * 10,  # 200 m2
    # walls: 60 m drawn x 2.80 m height, gross
    ("MUROS", "Block wall"): 60 * 2.8,  # 168 m2
    # curved wall: half circle, pi x 5 m x 2.80 m
    ("MUROS CURVOS", "Block wall"): math.pi * 5 * 2.8,  # 43.98 m2
}


@pytest.mark.parametrize(("key", "expected"), EXPECTED.items(), ids=lambda v: str(v))
def test_reference_plan_matches_the_hand_calculation(tmp_path, library, key, expected):
    got = _quantities(_plan(tmp_path, "reference"), library)
    assert got[key] == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize(
    ("variant", "options"),
    [
        ("drawn in millimetres", {"k": 1000.0, "insunits": INSUNITS_MILLIMETRES}),
        ("metres saved with a millimetre header", {"insunits": INSUNITS_MILLIMETRES}),
        ("pasted as one block", {"block": True}),
    ],
)
def test_quantities_do_not_depend_on_how_the_plan_was_saved(tmp_path, library, variant, options):
    reference = _quantities(_plan(tmp_path, "reference"), library)
    other = _quantities(_plan(tmp_path, variant.replace(" ", "_"), **options), library)
    assert other.keys() == reference.keys()
    for key, value in reference.items():
        assert other[key] == pytest.approx(value, abs=0.01), key
