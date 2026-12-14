# interfaces

Smoke tests of the user interfaces: every CLI command on the synthetic plan and the example
project, and the desktop application driven without showing its window (analysis, quantities,
recovery after a failing worker, a stale take-off never exported after plans or assumptions
change, invalid values refused, plan buttons locked while a worker runs, and a damaged layer
memory or a workbook open in Excel reported instead of crashing, the warnings of reading each
plan shown, and a side panel and assumptions dialog that fit the minimum window and a laptop
screen, and the 3D model window: built from the take-off, a click selects a layer and lists its
line items, closed when the take-off goes stale). `test_model_view.py` checks the projection
without a window: visible faces, turning, pits and the drawing order of slabs and walls.
