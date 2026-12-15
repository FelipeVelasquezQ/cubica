# services

Use cases. Each one reads through infrastructure, applies domain rules and returns data;
none of them prints or formats text for display.

| Module | Use case |
|---|---|
| `classification.py` | Work out what each drawing layer represents, with evidence and confidence. |
| `diagnosis.py` | Detect situations that need a decision before measuring. |
| `inventory.py` | What a plan package lets you quantify, deduce, or not determine. |
| `measurement.py` | Measure the layers listed in a mapping file, applying answered diagnosis decisions. |
| `linking.py` | Turn a measurement into a project package for the engine. |
| `quick_takeoff.py` | Quick take-off of whole plans, shared by the GUI and `cubica takeoff`: analyse the files, build and consolidate the line items with the points to review, write the workbook. |
| `plan_analysis.py` | Analyse one plan for the quick take-off: diagnose it as drawn, apply the user's answers (a discarded leftover leaves the measured drawing, with a note) and classify what remains. |
| `model3d.py` | Build the quantity model of a classified plan: footprints from the plan (outlines, blocks, lines), levels from the assumptions. |
| `quantities.py` | Compute a project package, or wrap quick take-off line items, and consolidate with the one rule of `takeoff.consolidation_key`; refuses elements with pending values. |
