# domain

Pure business knowledge, with no file, drawing, spreadsheet or UI access.

| Module | Contents |
|---|---|
| `engine.py` | Parametric assemblies: parameters, measurement criteria, chained quantities, catalogs. |
| `formulas.py` | Safe evaluator for library formulas (AST whitelist, no `eval`). |
| `models.py` | Value objects exchanged between layers. |
| `vocabulary.py` | Regex patterns that recognise construction concepts in layer names and labels. |
| `disciplines.py` | Discipline catalog: patterns, units, deductions, requirements, view classes. |
| `tables.py` | Default assumptions with their source, and steel profile weights. |
| `takeoff.py` | Quick take-off rules: from classified layers to quantity line items. |
| `diagnostics.py` | Catalog of situations that need a human decision. |
