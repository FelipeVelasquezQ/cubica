# domain

Pure business knowledge, with no file, drawing, spreadsheet or UI access.

| Module | Contents |
|---|---|
| `engine.py` | Parametric assemblies: parameters, measurement criteria, chained quantities, catalogs. |
| `formulas.py` | Safe evaluator for library formulas (AST whitelist, no `eval`). |
| `models.py` | Value objects exchanged between layers (drawing content, classification, line items, diagnosis, the analysed plan). |
| `vocabulary.py` | Regex patterns that recognise construction concepts in layer names and labels; the single vocabulary, also used by the discipline catalog; also the beam level (grade or suspended). |
| `disciplines.py` | Discipline catalog: patterns, units, deductions, requirements, view classes. |
| `tables.py` | Default assumptions with their source, and steel profile weights. |
| `takeoff.py` | From classified layers to line items: each concept is mapped to a library assembly (or a direct count/length rule) and computed by the engine, with a warning for anything that cannot be computed (including pedestals that may also be counted with their footings). |
| `diagnostics.py` | Catalog of situations that need a human decision. |
| `model3d.py` | Quantity model rules: the solids each concept produces (footing in its pit with a pedestal, grade beam in its trench, walls, slabs, steel) with levels taken from the take-off assumptions, and the checks that only show once pieces are stacked. |
| `translation.py` | Language catalogue: exact phrases and patterns that word an English text in another language, with its number format. |
| `units.py` | Drawing units: checks the `$INSUNITS` header against the size of the drawing and picks the scale to metres. |
