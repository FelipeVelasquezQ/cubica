---
name: cubica-library
description: Safe workflow for changing CUBICA quantification knowledge - assemblies in data/library.json, assumptions and weights in domain/tables.py, layer vocabulary and discipline patterns. Use whenever one of those files is edited.
---

# cubica-library

Quantification knowledge drives money decisions. Every change must be validated, tested and traced.

## Assemblies (`data/library.json`)
Schema of one assembly:
```json
{
  "id": "STR-FTG-ISO",
  "name": "Isolated rectangular footing with pedestal",
  "chapter": "02 - Foundations",
  "parameters": [{"code": "Lx", "name": "Length X", "unit": "m", "required": true, "min": 0.4}],
  "criteria":   [{"code": "MC_FORMWORK_FTG", "question": "...", "options": ["yes", "no"], "default": "no", "affects": ["FORMWORK"]}],
  "quantities": [{"code": "CONC_FTG", "name": "Footing concrete", "unit": "m3",
                  "formula": "N * Lx * Ly * h", "cost_code": "02.03.01"}],
  "catalogs":   [{"parameter": "devices", "unit": "ea", "items": {"key": ["Name", "cost code"]}}]
}
```
Formulas may use parameters, criteria, earlier quantities and the functions exposed by
`domain/formulas.py` (`floor`, `ceil`, `sqrt`, `min`, `max`, `abs`, `round`, `sum`,
`rebar_weight(bar_number, length, count)`).

## Steps
1. Edit the data.
2. Validate: `.venv\Scripts\python -m cubica validate` → zero problems.
3. Add or update a test with numbers **computed by hand** (show the arithmetic in a comment).
4. Run the regression suite. If golden numbers change, regenerate them with
   `pytest --update-golden` only after confirming every difference is intended.
5. Commit message: what changed, why, and old → new values for affected quantities.

## Assumptions, weights and vocabulary
- Every default assumption needs a unit and a short provenance text ("usual ... for ...").
- Profile weights are kg/m and must cite the profile designation exactly as it appears in drawings.
- Vocabulary patterns are case-insensitive regexes; add a test with the label or layer name that
  motivated the pattern, and a negative test for a plausible false positive.
- Never add names of clients, companies or real projects to provenance texts.
