"""Labels as classification evidence: search radius, block attributes and large outlines."""

from __future__ import annotations


def test_labels_are_searched_at_the_usual_size_of_the_layer(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # a stray 0.3 m tick first, then six 3 x 3 m footings with their label
        msp.add_line((500, 500), (500.3, 500), dxfattribs={"layer": "L-X"})
        for i in range(6):
            x = i * 20
            square = [(x, 0), (x + 3, 0), (x + 3, 3), (x, 3)]
            msp.add_lwpolyline(square, close=True, dxfattribs={"layer": "L-X"})
            msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (x + 2.5, 2.5), "height": 0.2})

    (layer,) = [x for x in classify(read_drawing(make_plan(draw)), {}) if x.layer == "L-X"]
    # the search radius follows the usual piece size, not the first entity (a 0.3 m tick)
    assert any(e.signal == "label" and e.concept == "footing" for e in layer.evidence)


def test_a_large_outline_does_not_take_the_labels_of_distant_pieces(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # a 20 x 10 m slab 10 m away from four labelled footings
        for i in range(4):
            x = i * 6
            square = [(x, 0), (x + 1.5, 0), (x + 1.5, 1.5), (x, 1.5)]
            msp.add_lwpolyline(square, close=True, dxfattribs={"layer": "ZAPATAS"})
            msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (x + 0.2, 0.4), "height": 0.2})
        slab = [(0, 10), (20, 10), (20, 20), (0, 20)]
        msp.add_lwpolyline(slab, close=True, dxfattribs={"layer": "LOSA"})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    # a 60 m slab perimeter must not widen the search to the footing labels 36 m away
    assert layers["LOSA"].concept == "slab"
    assert layers["ZAPATAS"].concept == "footing"


def test_block_attributes_are_labels(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # footing blocks on a generic layer, marked by an attribute
        block = doc.blocks.new("B1")
        block.add_lwpolyline([(0, 0), (1.5, 0), (1.5, 1.5), (0, 1.5)], close=True)
        block.add_attdef("MARK", (0.2, 0.2))
        for i in range(3):
            insert = msp.add_blockref("B1", (i * 5, 0), dxfattribs={"layer": "CAPA-7"})
            insert.add_auto_attribs({"MARK": "ZAPATA Z-1"})
        msp.add_line((0, 0), (30, 0), dxfattribs={"layer": "EJES"})

    (layer,) = [x for x in classify(read_drawing(make_plan(draw)), {}) if x.layer == "CAPA-7"]
    assert layer.concept == "footing"  # read from the block attribute
