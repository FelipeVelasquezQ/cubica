# services

Each use case run on small drawings built inside the test.

| File | Covers |
|---|---|
| `test_geometry.py` | Closed outlines (and outlines nested in them), polyline arcs, drawing units, block footprints, plans pasted as blocks, arrays and MINSERT grids |
| `test_label_evidence.py` | Labels as classification evidence: search radius, block attributes, large outlines |
| `test_takeoff_rules.py` | Classified layers to line items: library rules, named assumptions, counts, profile weights, warnings |
| `test_beam_level.py` | Grade or suspended beams, decided by the words on the plan |
| `test_loops.py` | Diagnosis answers reach the measurement; confirmed layers reach the memory |
| `test_quantities.py` | Project consolidation by cost code and unit, and the library checks behind it |
| `test_reports.py` | Diagnosis, inventory, consolidation by cost code and unit, workbook links |
| `test_layer_memory.py` | The layer memory: shipped empty, kept on rebuild, safe on a failed write |
| `test_plan_analysis.py` | One plan analysed with the user's answers (discard, keep, stale answers) |
| `test_model3d.py` | The quantity model against hand-computed levels and footprints |
