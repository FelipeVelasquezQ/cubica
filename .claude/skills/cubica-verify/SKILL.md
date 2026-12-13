---
name: cubica-verify
description: Full smoke and regression check for CUBICA (lint, tests, library validation, golden quantities, GUI import, optional sample plans). Use before declaring any code change done, before every commit, and at the end of each phase.
---

# cubica-verify

Run from the repository root, in this order. Stop at the first failure, report it and fix it
before continuing. Never "fix" a failure by loosening a test or regenerating golden files unless
the numeric change is intended and explained.

## 1. Static checks
```bat
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
```

## 2. Tests (unit, services, regression, architecture)
```bat
.venv\Scripts\python -m pytest -q
```
A failure in `tests/regression` means quantities changed. Inspect the diff:
- unintended → fix the code;
- intended (bug fix, new rule) → `pytest --update-golden`, then describe old vs. new numbers in the
  commit message.

## 3. Library validation
```bat
.venv\Scripts\python -m cubica validate
```
Must report zero problems and the expected number of assemblies.

## 4. End-to-end CLI smoke (writes only to a temp folder)
```bat
.venv\Scripts\python -m cubica quantities examples\example_project.json %TEMP%\cubica_smoke.xlsx
```

## 5. GUI smoke (no window)
```bat
.venv\Scripts\python -c "import cubica.interfaces.gui.app as a; print(a.CubicaApp.__name__)"
```

## 6. Sample plans (when available)
If `CUBICA_SAMPLES_DIR` points to the DWG folder and ODA File Converter is installed:
```bat
.venv\Scripts\python -m pytest -q -m samples
```

## Report
Summarise: lint ✓/✗, tests passed/failed/skipped, library count, golden status, samples run or
skipped (and why). Report failures with their output; never claim green without running.
