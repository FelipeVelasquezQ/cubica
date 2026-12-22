# interfaces

Smoke tests of the user interfaces: every CLI command on the synthetic plan and the example
project, and the desktop application driven without showing its window (`test_gui.py`): plans
analysed when opened, layers confirmed in place and remembered (without touching the real layer
memory), a discarded drawing leftover leaving the take-off, compute asking for the values first,
invalid values refused on their field, a changed value computing again, the quantities grouped,
filtered, traced and the double-counted pedestal flagged, recovery after a failing worker, buttons
locked while a worker runs, a damaged layer memory reported, the warnings of reading each plan
shown, steps and actions visible at the minimum window size, and the 3D model window (built from
the take-off, a click selects a layer and lists its line items, another value tried and applied,
closed when the take-off goes stale, a plan with nothing to draw). `test_presenters.py` checks
what the views show without a screen; `test_projection.py` checks the 3D projection: visible
faces, turning, pits, the drawing order of slabs and walls, labels and the ground grid. `test_gui_language.py` opens the window in Spanish in its own process
(`spanish_window.py`) and fails on any text the catalogue left in English.
