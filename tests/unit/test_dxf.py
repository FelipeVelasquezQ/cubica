"""DXF reading, repair and geometry."""

from __future__ import annotations

import math

import ezdxf
import pytest

from cubica.infrastructure.dxf import geometry
from cubica.infrastructure.dxf.extraction import clean_text, read_drawing
from cubica.infrastructure.dxf.reader import open_document, repair_dxf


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


def test_clean_text_removes_mtext_codes():
    assert clean_text(r"{\fArial|b1;BEAM}\PV-1") == "BEAM} V-1"


def test_read_drawing_collects_everything(synthetic_plan):
    drawing = read_drawing(synthetic_plan)
    assert drawing.block_sizes == {"PED45": (0.45, 0.45)}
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
