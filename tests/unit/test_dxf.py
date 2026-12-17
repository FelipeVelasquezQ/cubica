"""DXF reading, repair and geometry."""

from __future__ import annotations

import math
import random

import ezdxf
import pytest

from cubica.domain.models import Shape
from cubica.infrastructure.dxf import geometry
from cubica.infrastructure.dxf.extraction import clean_text, read_drawing
from cubica.infrastructure.dxf.reader import UnreadableDrawingError, open_document, repair_dxf


def _doc_with(*add):
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for f in add:
        f(msp)
    return doc


def _only_shape(doc):
    return geometry.shape(next(iter(doc.modelspace())))


def test_line_length_and_bbox():
    s = _only_shape(_doc_with(lambda m: m.add_line((0, 0), (3, 4))))
    assert (s.length, s.area, s.bbox, s.anchor) == (5.0, 0.0, (0, 0, 3, 4), (0, 0))


def test_closed_polyline_counts_the_closing_segment():
    s = _only_shape(
        _doc_with(lambda m: m.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True))
    )
    assert s.closed and s.length == 6.0 and s.area == 2.0 and s.vertices == 4


def test_arc_and_circle():
    arc = _only_shape(_doc_with(lambda m: m.add_arc((0, 0), 2.0, 0, 90)))
    circle = _only_shape(_doc_with(lambda m: m.add_circle((1, 1), 1.0)))
    assert arc.length == pytest.approx(3.14159, abs=1e-4) and not arc.closed
    assert circle.length == pytest.approx(6.28318, abs=1e-4) and circle.closed
    assert circle.anchor == (1, 1)


def test_full_circle_arc_has_its_whole_length():
    arc = _only_shape(_doc_with(lambda m: m.add_arc((0, 0), 5.0, 0, 360)))
    assert arc.length == pytest.approx(2 * math.pi * 5)  # 31.42 m, not 0


def test_arc_has_a_bounding_box():
    arc = _only_shape(_doc_with(lambda m: m.add_arc((0, 0), 2.0, 0, 90)))
    assert arc.bbox == pytest.approx((0, 0, 2, 2))


def test_polyline_closed_by_its_last_vertex_is_closed():
    # drawn back to the first vertex but not flagged closed: a 20 x 10 m slab all the same
    s = _only_shape(
        _doc_with(lambda m: m.add_lwpolyline([(0, 0), (20, 0), (20, 10), (0, 10), (0, 0)]))
    )
    assert (s.closed, s.vertices, s.length, s.area) == (True, 4, 60.0, 200.0)
    assert s.path == ((0, 0), (20, 0), (20, 10), (0, 10))


def test_elongated_outline():
    beam = _only_shape(
        _doc_with(lambda m: m.add_lwpolyline([(0, 0), (6, 0), (6, 0.3), (0, 0.3)], close=True))
    )
    slab = _only_shape(
        _doc_with(lambda m: m.add_lwpolyline([(0, 0), (6, 0), (6, 4), (0, 4)], close=True))
    )
    assert geometry.is_elongated_outline(beam)
    assert not geometry.is_elongated_outline(slab)


def test_non_measurable_entities_are_ignored():
    doc = _doc_with(lambda m: m.add_text("x"))
    assert geometry.shape(next(iter(doc.modelspace()))) is None


@pytest.mark.parametrize(
    ("raw", "text"),
    [
        (r"{\fArial|b1;BEAM}\PV-1", "BEAM V-1"),
        (r"ZAPATA\P{\fArial|b1;Z-1}", "ZAPATA Z-1"),  # a paragraph break keeps the words apart
        (r"LOSA\PE=0.10\H0.2;m", "LOSA E=0.10m"),  # a height code ends at its semicolon
    ],
)
def test_clean_text_removes_mtext_codes(raw, text):
    assert clean_text(raw) == text


def test_read_drawing_collects_everything(synthetic_plan):
    drawing = read_drawing(synthetic_plan)
    assert drawing.block_sizes == {"PED45": (0.45, 0.45), "LAMPARA_LED": (0.3, 0.3)}
    assert {"ZAPATAS", "IPE300"} <= set(drawing.layer_names)
    assert any(t.text == "PLANTA DE CIMENTACION ESC 1:75" for t in drawing.texts)
    assert drawing.warnings == []


def test_broken_dxf_is_repaired_in_a_temporary_copy(synthetic_plan, tmp_path):
    # a text value with a raw line break shifts every code/value pair after it
    text = synthetic_plan.read_text(encoding="latin-1")
    broken = tmp_path / "broken.dxf"
    broken.write_text(text.replace("ZAPATA Z-1", "ZAPATA\nZ-1", 1), encoding="latin-1", newline="")
    doc, warnings = open_document(broken)
    assert doc.modelspace()
    assert any("joined" in w for w in warnings)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["broken.dxf"]  # nothing left behind


def test_repair_joins_continuation_lines(tmp_path):
    source, target = tmp_path / "in.dxf", tmp_path / "out.dxf"
    source.write_text("0\nTEXT\n1\nfirst\nsecond\n0\nEOF", encoding="latin-1", newline="")
    assert repair_dxf(source, target) == 1
    assert target.read_text(encoding="latin-1") == "0\nTEXT\n1\nfirst\\Psecond\n0\nEOF"


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        open_document(tmp_path / "missing.dxf")


# Drawn paths and block boxes, used by the quantity model
def test_truncated_dxf_is_recovered_instead_of_crashing(tmp_path):
    plan = tmp_path / "plan.dxf"
    plan.write_bytes(b"0\nSECTION\n2\n")  # cut off: ezdxf.readfile raises StopIteration
    doc, _warnings = open_document(plan)
    assert len(doc.modelspace()) == 0


def test_unreadable_dxf_raises_a_dxf_error_naming_the_file(tmp_path):
    plan = tmp_path / "plan.dxf"
    plan.write_bytes(b"AutoCAD Binary DXF\r\n\x1a\x00" + b"\xff" * 50)
    with pytest.raises(UnreadableDrawingError, match=r"plan\.dxf could not be read"):
        open_document(plan)


def test_bulge_path_follows_the_arc():
    # (30,10) -> (40,10) with bulge 1: half circle of radius 5 about (35,10), turning
    # counter-clockwise, so it passes below the chord through (35,5)
    s = _only_shape(_doc_with(lambda m: m.add_lwpolyline([(30, 10, 1), (40, 10, 0)], format="xyb")))
    assert s.path[0] == (30, 10) and s.path[-1] == pytest.approx((40, 10))
    assert min(y for _x, y in s.path) == pytest.approx(5.0)
    assert all(math.dist(p, (35, 10)) == pytest.approx(5.0) for p in s.path)
    assert len(s.path) == 180 // geometry.ARC_STEP_DEG + 1  # 12 chords of 15 degrees


def test_straight_and_closed_paths_keep_their_vertices():
    line = _only_shape(_doc_with(lambda m: m.add_line((0, 0), (3, 4))))
    ring = _only_shape(
        _doc_with(lambda m: m.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True))
    )
    assert line.path == ((0, 0), (3, 4))
    assert ring.path == ((0, 0), (2, 0), (2, 1), (0, 1))  # closed: first point not repeated


def test_arc_path_and_scaling():
    arc = _only_shape(_doc_with(lambda m: m.add_arc((0, 0), 2.0, 0, 90)))
    assert arc.path[0] == pytest.approx((2, 0)) and arc.path[-1] == pytest.approx((0, 2))
    assert geometry.scaled(arc, 0.001).path[-1] == pytest.approx((0, 0.002))


def test_block_insert_box_lies_where_the_block_is_drawn(tmp_path):
    # a 1.0 x 0.5 m block whose content starts at (0.2, 0.1) from its base point, inserted
    # at (10, 20) turned 90 degrees: x' = 10 - y, y' = 20 + x
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6
    block = doc.blocks.new("PLATE")
    block.add_lwpolyline([(0.2, 0.1), (1.2, 0.1), (1.2, 0.6), (0.2, 0.6)], close=True)
    doc.modelspace().add_blockref("PLATE", (10, 20), dxfattribs={"rotation": 90})
    path = tmp_path / "plate.dxf"
    doc.saveas(path)
    insert = read_drawing(path).entities[0]
    assert insert.bbox == pytest.approx((9.4, 20.2, 9.9, 21.2))
    assert insert.size == pytest.approx((0.5, 1.0))


def test_box_distance_is_zero_inside_and_euclidean_outside():
    box = (0.0, 0.0, 2.0, 1.0)
    assert geometry.box_distance((1.0, 0.5), box) == 0
    assert geometry.box_distance((3.0, 0.5), box) == pytest.approx(1.0)
    assert geometry.box_distance((5.0, 5.0), box) == pytest.approx(5.0)  # 3-4-5 from the corner


def test_box_index_finds_the_same_boxes_as_checking_them_all():
    boxes = [(f"L{n % 3}", (n * 1.7, n * 0.9, n * 1.7 + 0.5, n * 0.9 + 0.2)) for n in range(60)]
    boxes.append(("site", (-1000.0, -1000.0, 1000.0, 1000.0)))  # wide: checked for every point
    boxes.append(("line", (10.0, 0.0, 10.0, 80.0)))  # spans several cells: reported once
    index = geometry.BoxIndex(boxes, cell=4.0)
    for point in [(0.0, 0.0), (10.2, 5.0), (50.0, 30.0), (-7.0, 3.0)]:
        expected = sorted(
            (key, box) for key, box in boxes if geometry.box_distance(point, box) <= 4.0
        )
        assert sorted((key, box) for key, box, _d in index.near(point, 4.0)) == expected


def _ring(*points):
    return Shape(
        "A",
        "LWPOLYLINE",
        0.0,
        0.0,
        True,
        len(points),
        geometry.bbox_of(list(points)),
        points[0],
        tuple(points),
    )


def test_outline_in_the_notch_of_an_l_shape_is_not_nested():
    l_shape = _ring((0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10))
    in_notch = _ring((5, 5), (10, 5), (10, 10), (5, 10))  # inside the box, outside the L
    in_arm = _ring((0, 0), (10, 0), (10, 4), (0, 4))  # a room filling one arm of the L
    opening = _ring((1, 6), (2, 6), (2, 7), (1, 7))
    shapes = [l_shape, in_notch, in_arm, opening, l_shape]  # the L drawn twice
    assert geometry.nested_outlines(shapes) == {2, 3, 4}
    filling_notch = _ring((4, 4), (10, 4), (10, 10), (4, 10))  # shares two walls with the L
    assert geometry.nested_outlines([l_shape, filling_notch]) == set()


def test_nested_outlines_match_checking_every_pair():
    # many outlines of every size: the indexed search must find what the pairwise check finds
    rng = random.Random(7)
    shapes = []
    for _ in range(400):
        x, y = rng.uniform(0, 100), rng.uniform(0, 100)
        w, h = rng.choice([0.5, 2.0, 8.0, 40.0]) * rng.uniform(0.05, 1), rng.uniform(0.1, 6)
        shapes.append(_ring((x, y), (x + w, y), (x + w, y + h), (x, y + h)))
    shapes += shapes[:20]  # duplicates: the first one listed is the element
    boxes = [s.bbox for s in shapes]
    order = sorted(
        range(len(boxes)), key=lambda i: -(boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1])
    )
    outer, expected = [], set()
    for i in order:
        if any(geometry.bbox_inside(boxes[i], box) for box in outer):
            expected.add(i)
        else:
            outer.append(boxes[i])
    assert len(expected) > 20
    assert geometry.nested_outlines(shapes) == expected
