"""The quantity model: the take-off drawn as solids, levels from the take-off's assumptions.

Defaults used below (domain/tables.py): excavation_depth E = 1.00, footing_depth F = 0.35,
pedestal_height Hp = 0.85, pedestal_section 0.45, grade_beam_section B = 0.35,
beam_width 0.30, beam_depth 0.45, column_height 3.60, wall 0.15 x 2.80, slab 0.10.
"""

from __future__ import annotations

import math

import pytest

from cubica.domain.model3d import model_checks, parts
from cubica.domain.tables import ASSUMPTIONS
from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.infrastructure.dxf.geometry import counter_clockwise, polygon_area, strip_rings
from cubica.services import model3d
from cubica.services.classification import classify
from cubica.services.model3d import build_model

DEFAULTS = {key: a.value for key, a in ASSUMPTIONS.items()}


def _model(path, assumptions=None):
    drawing = read_drawing(path)
    return build_model(drawing, classify(drawing, {}), assumptions)


def _footings(doc, msp):
    for i in range(2):  # footings 1.50 x 1.50, each with its pedestal drawn inside
        x = i * 6
        msp.add_lwpolyline(
            [(x, 0), (x + 1.5, 0), (x + 1.5, 1.5), (x, 1.5)],
            close=True,
            dxfattribs={"layer": "ZAPATAS"},
        )
        msp.add_lwpolyline(
            [(x + 0.5, 0.5), (x + 1, 0.5), (x + 1, 1), (x + 0.5, 1)],
            close=True,
            dxfattribs={"layer": "ZAPATAS"},
        )
        msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (x + 0.2, 0.4), "height": 0.15})


def _by_name(model, name):
    return [s for s in model.solids if s.name == name]


def test_footing_stands_on_the_founding_depth_with_its_pedestal(make_plan):
    model = _model(make_plan(_footings))
    pits, footings, pedestals = (_by_name(model, n) for n in ("excavation", "footing", "pedestal"))
    # the pedestal outline drawn inside each footing is not another footing
    assert (len(pits), len(footings), len(pedestals)) == (2, 2, 2)
    # neat excavation: E = 1.00 deep, open (hollow), on the footing outline
    assert all(s.hollow and (s.z0, s.z1) == (-1.0, 0.0) for s in pits)
    # footing: -E .. -E + F = -1.00 .. -0.65
    assert all((s.z0, s.z1) == (-1.0, pytest.approx(-0.65)) for s in footings)
    assert polygon_area(list(footings[0].footprint)) == pytest.approx(2.25)
    # pedestal: 0.45 square on the footing centre (0.75, 0.75), -0.65 .. -0.65 + 0.85 = +0.20
    first = min(pedestals, key=lambda s: s.footprint[0][0])
    assert first.footprint[0] == pytest.approx((0.525, 0.525))
    assert first.footprint[2] == pytest.approx((0.975, 0.975))
    assert (first.z0, first.z1) == (pytest.approx(-0.65), pytest.approx(0.2))
    assert first.assumed == ("pedestal_section", "pedestal_height")
    assert (footings[0].source, first.source) == ("plan", "assumed")
    assert model.checks == ()  # +0.20 lies within the slab (0.10) plus 0.15


def test_pedestal_that_does_not_reach_the_floor_is_reported(make_plan):
    # Hp = 1.20 puts the pedestal top at -1.00 + 0.35 + 1.20 = +0.55, above the 0.10 slab + 0.15
    model = _model(make_plan(_footings), {"pedestal_height": 1.2})
    assert max(s.z1 for s in _by_name(model, "pedestal")) == pytest.approx(0.55)
    assert len(model.checks) == 1
    assert "Pedestals end 0.55 m above ground" in model.checks[0]
    assert "A pedestal of 0.65 m would reach ground level" in model.checks[0]


def _beam(layer, label):
    def draw(doc, msp):
        msp.add_line((0, 0), (4.5, 0), dxfattribs={"layer": layer})
        msp.add_text(label, dxfattribs={"insert": (0.5, 0.25), "height": 0.15})

    return draw


def test_grade_beam_lies_in_its_trench(make_plan):
    model = _model(make_plan(_beam("VIGAS DE CIMENTACION", "VIGA DE CIMENTACION VC-1")))
    trench, beam = _by_name(model, "trench"), _by_name(model, "beam")
    # 4.50 m is cut into 2 pieces of 2.25 m (at most 3 m each)
    assert len(trench) == len(beam) == 2
    # trench B + 0.20 = 0.55 wide, -1.00 .. 0; beam 0.35 on 0.05 blinding: -0.95 .. -0.60
    assert polygon_area(list(trench[0].footprint)) == pytest.approx(2.25 * 0.55)
    assert all(s.hollow and (s.z0, s.z1) == (-1.0, 0.0) for s in trench)
    assert polygon_area(list(beam[0].footprint)) == pytest.approx(2.25 * 0.35)
    assert (beam[0].z0, beam[0].z1) == (pytest.approx(-0.95), pytest.approx(-0.6))


def test_suspended_beam_hangs_under_the_column_top(make_plan):
    model = _model(make_plan(_beam("VIGAS AEREAS", "VIGA AEREA VA-1")))
    assert not _by_name(model, "trench")
    beam = _by_name(model, "beam")
    # 0.30 wide, column_height - beam_depth .. column_height = 3.15 .. 3.60
    assert polygon_area(list(beam[0].footprint)) == pytest.approx(2.25 * 0.30)
    assert (beam[0].z0, beam[0].z1) == (pytest.approx(3.15), pytest.approx(3.6))


def _walls(doc, msp):
    room = [(0, 10), (20, 10), (20, 20), (0, 20)]
    for a, b in zip(room, room[1:] + room[:1], strict=True):
        msp.add_line(a, b, dxfattribs={"layer": "MUROS"})
    msp.add_text("MURO EN MAMPOSTERIA", dxfattribs={"insert": (5, 20.3), "height": 0.15})
    # half circle of radius 5 m as one polyline arc (bulge 1)
    msp.add_lwpolyline(
        [(30, 10, 0, 0, 1), (40, 10, 0, 0, 0)], format="xyseb", dxfattribs={"layer": "MUROS CURVOS"}
    )


def test_walls_follow_the_drawn_lines_and_arcs(make_plan):
    model = _model(make_plan(_walls), {"wall_height": 3.0})
    room = [s for s in model.solids if s.layer == "MUROS"]
    curved = [s for s in model.solids if s.layer == "MUROS CURVOS"]
    # 20 m -> 7 pieces, 10 m -> 4 pieces: 2 x (7 + 4) = 22; the arc: 180 / 15 = 12 chords
    assert (len(room), len(curved)) == (22, 12)
    assert all((s.z0, s.z1) == (0.0, 3.0) and s.material == "block" for s in room + curved)
    assert {s.source for s in room} == {"line"}  # length drawn, thickness assumed
    # the wall area of the room is its length times the 0.15 thickness: 60 x 0.15 = 9.0
    assert sum(polygon_area(list(s.footprint)) for s in room) == pytest.approx(9.0)
    # every chord of the curved wall has both ends on the 5 m circle around (35, 10)
    for s in curved:  # a piece's first and last corners lie either side of where its chord starts
        (ax, ay), (bx, by) = s.footprint[0], s.footprint[3]
        assert math.dist(((ax + bx) / 2, (ay + by) / 2), (35, 10)) == pytest.approx(5.0)


def test_slab_and_layers_without_volume(make_plan):
    def draw(doc, msp):
        msp.add_lwpolyline(
            [(0, 0), (20, 0), (20, 10), (0, 10)], close=True, dxfattribs={"layer": "LOSA"}
        )
        msp.add_text("LOSA MACIZA E=0.10", dxfattribs={"insert": (9, 5), "height": 0.15})

    model = _model(make_plan(draw))
    (slab,) = model.solids
    assert (slab.z0, slab.z1, slab.assumed) == (0.0, 0.1, ("slab_thickness",))
    assert polygon_area(list(slab.footprint)) == pytest.approx(200.0)
    assert parts("floor", DEFAULTS) == parts("lighting", DEFAULTS) == []


def test_block_footings_use_where_the_block_is_drawn(make_plan):
    def draw(doc, msp):
        block = doc.blocks.new("Z1")
        block.add_lwpolyline([(0, 0), (1.2, 0), (1.2, 1.2), (0, 1.2)], close=True)
        for x in (0, 6):
            msp.add_blockref("Z1", (x, 0), dxfattribs={"layer": "ZAPATAS"})
            msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (x + 0.2, 0.4), "height": 0.15})

    model = _model(make_plan(draw))
    footings = sorted(_by_name(model, "footing"), key=lambda s: s.footprint[0][0])
    assert [s.footprint[0] for s in footings] == [pytest.approx((0, 0)), pytest.approx((6, 0))]
    assert polygon_area(list(footings[1].footprint)) == pytest.approx(1.44)


def test_solid_cap_leaves_a_note(make_plan, monkeypatch):
    monkeypatch.setattr(model3d, "MAX_SOLIDS", 5)
    model = _model(make_plan(_walls))
    assert len(model.solids) == 5
    assert "29 solids left out: the model draws at most 5" in model.notes


def test_strip_rings_are_counter_clockwise_and_cut():
    rings = strip_rings(((0, 0), (7, 0)), 0.2)
    assert len(rings) == 3  # 7 m in pieces of at most 3 m
    assert rings[0] == counter_clockwise(list(rings[0]))
    assert rings[0][0] == pytest.approx((0, -0.1))
    assert rings[-1][2] == pytest.approx((7, 0.1))


def test_checks_need_footings():
    assert model_checks({**DEFAULTS, "pedestal_height": 3.0}, {"wall"}) == []
    # Hp = 0.20 puts the top at -1.00 + 0.35 + 0.20 = -0.45, below ground by more than 0.15
    (check,) = model_checks({**DEFAULTS, "pedestal_height": 0.2}, {"footing"})
    assert check.startswith("Pedestals end 0.45 m below ground")


def test_suspended_slabs_sit_on_the_columns_and_unprofiled_columns_are_concrete():
    values = {key: a.value for key, a in ASSUMPTIONS.items()}
    (slab,) = parts("slab", values, suspended=True)
    top = values["column_height"]
    assert (slab.z0, slab.z1) == pytest.approx((top - values["slab_thickness"], top))
    (on_grade,) = parts("slab", values)
    assert on_grade.z0 == 0.0
    assert parts("column", values, concrete=True)[0].material == "concrete"
    assert parts("column", values)[0].material == "steel"
