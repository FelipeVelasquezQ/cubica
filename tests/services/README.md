# services

Behaviour of each use case on small drawings built for the test: real areas of closed outlines
and block footprints, drawing units, take-off through the library assemblies, warnings instead
of silently dropped items, diagnosis decisions applied by the measurement, the layer memory, single-element layers, outlines nested inside other outlines (pedestals,
openings, duplicates), project consolidation by cost code and unit, polyline arcs, plans pasted as blocks, views
stacked in any direction, the inventory of every discipline, and the workbook links between
totals and detail lines (`test_audit2.py`). `test_audit3.py` checks that every value not on
the plan is a named assumption (direct rules and library defaults), plans wrapped in nested
blocks, one grouped warning for unclassified layers, the label search radius, the single
consolidation rule, pending elements and the safety of the layer memory file. `test_plan_analysis.py` checks one
plan analysed with the user's answers (discard, keep, stale answers). `test_model3d.py`
checks the quantity model against hand-computed levels and footprints (footings, pedestals,
grade and suspended beams, walls and arcs, slabs, blocks, the solid cap and the stacking check).
