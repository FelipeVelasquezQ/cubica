"""DXF reading, repair and geometry."""

from __future__ import annotations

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
    assert (s.length, s.open_length, s.bbox, s.anchor) == (5.0, 5.0, (0, 0, 3, 4), (0, 0))


def test_closed_polyline_counts_the_closing_segment():
    s = _only_shape(
        _doc_with(lambda m: m.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True))
    )
    assert s.closed and s.length == 6.0 and s.open_length == 5.0 and s.vertices == 4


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
