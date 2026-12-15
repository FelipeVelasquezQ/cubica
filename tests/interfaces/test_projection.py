"""The 3D view's projection: which faces show, in which order. No window needed."""

from __future__ import annotations

import pytest

from cubica.domain.model3d import Solid
from cubica.interfaces.gui.projection import (
    face_colour,
    ground_lines,
    label_points,
    mix,
    project,
    view_point,
)


def _box(x0, y0, x1, y1, z0, z1, concept="footing", hollow=False, source="plan"):
    ring = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))  # counter-clockwise
    return Solid("L", concept, concept, "concrete", ring, z0, z1, (), hollow, source)


def test_a_box_shows_its_top_and_the_two_sides_facing_the_viewer():
    faces = project((_box(0, 0, 1, 1, 0, 1),))
    assert [f.kind for f in faces] == ["side", "side", "top"]
    # the viewer looks from -x, -y: the sides at y = 0 (edge 0) and x = 0 (edge 3) show
    sides = faces[:2]
    assert {f.points[0] for f in sides} == {view_point(0, 0, 0), view_point(0, 1, 0)}
    assert faces[2].points[0] == view_point(0, 0, 1)


def test_turning_the_view_shows_other_sides():
    turned = project((_box(0, 0, 1, 1, 0, 1),), azimuth=180)
    # turned half a turn, the sides at x = 1 and y = 1 face the viewer: they start at the
    # turned corners (1, 0) -> (-1, 0) and (1, 1) -> (-1, -1)
    assert [f.kind for f in turned] == ["side", "side", "top"]
    starts = sorted(f.points[0] for f in turned[:2])
    expected = sorted([view_point(-1, 0, 0), view_point(-1, -1, 0)])
    assert starts == [pytest.approx(p) for p in expected]


def test_a_pit_shows_its_floor_and_far_walls():
    faces = project((_box(0, 0, 1, 1, -1, 0, hollow=True),))
    assert [f.kind for f in faces] == ["wall", "wall", "floor"]
    assert faces[-1].points[0] == view_point(0, 0, -1)


def test_walls_in_front_of_a_slab_are_drawn_after_it():
    # the far end of the front wall lies behind the slab's centre: drawing back to front alone
    # would paint the slab over it
    slab = _box(0, 0, 20, 10, 0, 0.1, concept="slab")
    front_wall_end = _box(17, -0.1, 20, 0.1, 0, 2.8, concept="wall")
    pit = _box(30, 30, 31, 31, -1, 0, hollow=True)
    footing = _box(30, 30, 31, 31, -1, -0.65)
    faces = project((front_wall_end, slab, pit, footing))
    order = list(dict.fromkeys(f.solid for f in faces))
    assert order == [2, 3, 1, 0]  # pit, below ground, slab, the rest


def test_origin_colours_tell_drawn_from_assumed():
    outline, strip = _box(0, 0, 1, 1, 0, 1), _box(0, 0, 1, 1, 0, 1, source="line")
    top, side = project((outline,))[-1], project((outline,))[0]
    assert face_colour(outline, top, "origin") == "#e6ecf5"  # footprint drawn on the plan
    assert face_colour(outline, side, "origin") != face_colour(outline, top, "origin")
    assert face_colour(strip, top, "origin") not in (
        face_colour(outline, top, "origin"),
        face_colour(outline, side, "origin"),
    )


@pytest.mark.parametrize(("t", "expected"), [(0, "#000000"), (1, "#ffffff"), (0.5, "#808080")])
def test_mix(t, expected):
    assert mix("#000000", "#FFFFFF", t) == expected


def test_a_layer_is_labelled_above_its_tallest_solid():
    footing = _box(0, 0, 2, 2, -1, -0.65)
    pedestal = _box(0.8, 0.8, 1.2, 1.2, -0.65, 0.2)
    pit = _box(0, 0, 2, 2, -1, 0, hollow=True)  # an opening is never labelled
    (point,) = label_points((pit, footing, pedestal), 0).values()
    assert point == pytest.approx(view_point(1.0, 1.0, 0.2))


def test_the_ground_grid_covers_the_model_with_round_steps():
    lines = ground_lines((_box(0, 0, 10, 4, 0, 1),), 0)
    # 2 m around the model, one line per metre: x from -2 to 12, y from -2 to 6
    assert len(lines) == 15 + 9
    assert ground_lines((), 0) == []
