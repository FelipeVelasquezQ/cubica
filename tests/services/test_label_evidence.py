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


def test_a_label_belongs_to_the_element_it_sits_on(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # footings with a pedestal on each; the footing label inside the footing
        for i in range(4):
            x = i * 6
            footing = [(x - 1, -1), (x + 1, -1), (x + 1, 1), (x - 1, 1)]
            pedestal = [(x - 0.2, -0.2), (x + 0.2, -0.2), (x + 0.2, 0.2), (x - 0.2, 0.2)]
            msp.add_lwpolyline(footing, close=True, dxfattribs={"layer": "E-ZAPATAS"})
            msp.add_lwpolyline(pedestal, close=True, dxfattribs={"layer": "E-PEDESTALES"})
            msp.add_text("ZAPATA Z-2", dxfattribs={"insert": (x + 0.3, -0.8), "height": 0.15})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    # the label is inside the footing, 0.6 m from the pedestal: it names the footing only
    assert layers["E-ZAPATAS"].concept == "footing"
    assert layers["E-PEDESTALES"].concept == "pedestal"
    assert not any(e.signal == "label" for e in layers["E-PEDESTALES"].evidence)


def test_a_wall_through_labelled_footings_is_still_a_wall(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # a wall line crossing four footings, each labelled inside
        msp.add_line((0, -2), (0, 20), dxfattribs={"layer": "MUROS EN MAMPOSTERIA"})
        for i in range(4):
            y = i * 6
            footing = [(-1, y - 1), (1, y - 1), (1, y + 1), (-1, y + 1)]
            msp.add_lwpolyline(footing, close=True, dxfattribs={"layer": "E-ZAPATAS"})
            msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (0.4, y + 0.5), "height": 0.15})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    assert layers["MUROS EN MAMPOSTERIA"].concept == "wall"
    assert layers["E-ZAPATAS"].concept == "footing"


def test_grade_beams_do_not_take_the_label_of_the_footing_they_touch(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # labelled footings on an unnamed layer, unlabelled beams between them
        for i in range(4):
            x = i * 6
            footing = [(x - 0.75, -0.75), (x + 0.75, -0.75), (x + 0.75, 0.75), (x - 0.75, 0.75)]
            msp.add_lwpolyline(footing, close=True, dxfattribs={"layer": "CAPA-1"})
            msp.add_text("ZAPATA Z-1", dxfattribs={"insert": (x - 0.3, 0.1), "height": 0.15})
            if i < 3:
                beam = {"layer": "VIGAS DE CIMENTACION"}
                msp.add_line((x + 0.75, 0), (x + 5.25, 0), dxfattribs=beam)

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    assert layers["CAPA-1"].concept == "footing"
    assert layers["VIGAS DE CIMENTACION"].concept == "beam"  # was "footing": label 0.45 m away


def test_a_label_inside_a_slab_still_names_the_beam_it_sits_on(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # a large slab outline holds the beam labels; it does not take them
        slab = [(-2, -2), (30, -2), (30, 12), (-2, 12)]
        msp.add_lwpolyline(slab, close=True, dxfattribs={"layer": "CAPA-LOSA"})
        for i in range(4):
            msp.add_line((0, i * 3), (24, i * 3), dxfattribs={"layer": "CAPA-2"})
            msp.add_text("VIGA VA-2", dxfattribs={"insert": (6, i * 3 + 0.15), "height": 0.2})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    assert layers["CAPA-2"].concept == "beam"


def test_a_shared_mark_follows_the_geometry(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # "V-1" is a window block on one layer and a beam mark on another
        doc.blocks.new("V-1").add_lwpolyline([(0, 0), (1.5, 0), (1.5, 0.15), (0, 0.15)], close=True)
        for i in range(5):
            msp.add_blockref("V-1", (i * 4, 0), dxfattribs={"layer": "A-ABERTURAS"})
            msp.add_line((i * 6, 20), (i * 6 + 6, 20), dxfattribs={"layer": "E-NIVEL 2"})
            msp.add_text("V-1 0.30x0.45", dxfattribs={"insert": (i * 6 + 3, 20.2), "height": 0.2})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    assert layers["A-ABERTURAS"].concept == "window"
    assert layers["E-NIVEL 2"].concept == "beam"


def test_a_footing_label_inside_the_slab_outline_names_the_footing(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # foundation plan: the slab outline contains every footing and its label
        slab = [(0, 0), (10, 0), (10, 8), (0, 8)]
        msp.add_lwpolyline(slab, close=True, dxfattribs={"layer": "LOSA DE ENTREPISO"})
        for x, y in [(0, 0), (10, 0), (10, 8), (0, 8), (5, 0), (5, 8)]:
            d = 0.6
            footing = [(x - d, y - d), (x + d, y - d), (x + d, y + d), (x - d, y + d)]
            msp.add_lwpolyline(footing, close=True, dxfattribs={"layer": "ZAPATAS"})
        msp.add_text("ZAPATA Z-1 1.20x1.20", dxfattribs={"insert": (0.8, 0.8), "height": 0.2})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    # was "footing": the slab held the label 0.28 m from a footing
    assert layers["LOSA DE ENTREPISO"].concept == "slab"
    assert layers["ZAPATAS"].concept == "footing"


def test_a_slab_label_in_open_space_still_names_the_slab(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # the slab label sits 2 m from the nearest beam
        slab = [(0, 0), (12, 0), (12, 10), (0, 10)]
        msp.add_lwpolyline(slab, close=True, dxfattribs={"layer": "CAPA-3"})
        msp.add_line((0, 5), (12, 5), dxfattribs={"layer": "CAPA-4"})
        msp.add_text("LOSA MACIZA e=0.12", dxfattribs={"insert": (4, 7), "height": 0.2})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    assert layers["CAPA-3"].concept == "slab"
    assert any(e.signal == "label" for e in layers["CAPA-3"].evidence)


def test_a_wall_label_on_a_wall_drawn_over_its_grade_beam_names_the_wall(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # walls sit on their grade beams: both lines share the same axis
        for a, b in [((0, 0), (10, 0)), ((10, 0), (10, 8)), ((10, 8), (0, 8)), ((0, 8), (0, 0))]:
            msp.add_line(a, b, dxfattribs={"layer": "MUROS"})
            msp.add_line(a, b, dxfattribs={"layer": "VIGAS DE CIMENTACION"})
        msp.add_text("MURO EN BLOQUE e=0.15", dxfattribs={"insert": (0.2, 4), "height": 0.2})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    assert layers["MUROS"].concept == "wall"
    assert layers["VIGAS DE CIMENTACION"].concept == "beam"  # was "wall": it shared the label


def test_a_slab_keeps_its_own_label_next_to_a_beam(make_plan):
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.services.classification import classify

    def draw(doc, msp):  # a 12 x 8 m slab crossed by a beam; the slab label 0.4 m from the beam
        slab = [(0, 0), (12, 0), (12, 8), (0, 8)]
        msp.add_lwpolyline(slab, close=True, dxfattribs={"layer": "LOSA"})
        msp.add_line((6, 0), (6, 8), dxfattribs={"layer": "VIGAS"})
        msp.add_text("LOSA e=0.10", dxfattribs={"insert": (6.4, 4), "height": 0.2})

    layers = {x.layer: x for x in classify(read_drawing(make_plan(draw)), {})}
    assert any(e.signal == "label" and e.concept == "slab" for e in layers["LOSA"].evidence)
