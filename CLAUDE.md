# CLAUDE.md — CUBICA

Guidance for Claude Code sessions working in this repository. Read it before changing anything.

## 1. What CUBICA is

CUBICA is a Windows desktop application (Tkinter GUI + CLI) that turns AutoCAD plans (DWG/DXF)
into **construction quantity take-offs** exported to Excel. It recognises what each drawing layer
represents (evidence-based classification), measures it, applies parametric assemblies and
contract measurement criteria, and reports every quantity together with **where it came from**:
measured on the plan, or assumed (with the source of the assumption).

Two entry points share the same services:

- **GUI** (`python -m cubica gui`, packaged as `Cubica.exe`): open plans → analyse → compute → export.
- **CLI** (`python -m cubica <command>`): `takeoff`, `demo`, `inventory`, `classify`, `diagnose`,
  `measure`, `link`, `quantities`, `validate`.

## 2. Business invariants (non-negotiable)

1. **Never invent a quantity silently.** Every line item carries its `origin`
   (`measured` | `assumed` | `manual`) and the list of assumptions it used.
2. **Never drop or zero a line item without a visible warning.** Empty layers, failing formulas,
   unknown profile weights and unrecognised layers all produce warnings that reach the user.
3. **Internal length unit is the metre.** Every DXF is opened through
   `infrastructure/dxf/extraction.read_drawing`, which resolves the drawing scale
   (`domain/units.py`: header `$INSUNITS` checked against the drawing extents, because headers
   are often wrong), converts every coordinate to metres and warns when it had to infer the scale.
4. **Measurement criteria come from the contract, never from the drawing.**
5. **Editable data lives outside the code** (`data/`), and next to the executable when packaged.
   Always resolve data paths through `infrastructure/paths.py`.
6. CUBICA **quantifies** what a design says to build; it does **not** check structural, hydraulic
   or electrical design.

## 3. Architecture rules

Layout: `src/cubica/{domain,services,infrastructure,interfaces}` (src layout, see `docs/architecture.md`).

| Layer | May import | Must not |
|---|---|---|
| `domain/` | standard library, other `domain` modules | `ezdxf`, `openpyxl`, `tkinter`, file I/O, `print`, `sys.exit` |
| `services/` | `domain`, `infrastructure` | `tkinter`, `print`, `sys.exit`, formatting for display |
| `infrastructure/` | `domain`, third-party I/O libraries | business rules, `tkinter` |
| `interfaces/` | everything above | business rules or formulas |

- `eval`/`exec` are forbidden. Formulas are evaluated only by `domain/formulas.py` (AST whitelist).
- Geometry (lengths, areas, bounding boxes, outline detection) exists **once**, in
  `infrastructure/dxf/geometry.py`. Do not re-implement it in a service.
- Nothing runs at import time: no file loading, no `sys.exit`, no global state built from disk.
- Services return dataclasses from `domain/models.py`; text rendering lives in
  `interfaces/text_reports.py`. Never capture `stdout` to build UI output.
- Long work in the GUI runs on a worker thread; every worker path must re-enable the UI, even on
  `BaseException`.
- Before creating or moving a module, use the `cubica-architecture` skill.

## 4. Conventions

- **English only**: identifiers, comments, docstrings, UI text, messages, data keys and docs.
  Exceptions: regex patterns that match drawing content keep the languages found in real plans
  (Spanish, English, …); the translations in `data/locales/<code>.json`, which the user chooses
  for the window and the workbook. Code still writes every UI text in English and words it
  through `interfaces/language.t()`.
- Python 3.12, type hints on every public function, `dataclass(frozen=True)` for value objects.
- `snake_case` functions/modules, `PascalCase` classes, `UPPER_CASE` constants.
- Catch specific exceptions. `except Exception: pass` is forbidden; if a failure is tolerated,
  record a warning.
- Files: `with open(..., encoding="utf-8")`; write JSON with `ensure_ascii=False, indent=2`.
- Units in data and output: `m`, `m2`, `m3`, `kg`, `ea` (each), `pt` (point), `ls` (lump sum).
- Every folder has a short `README.md`; update it when its contents change.

## 5. Commands (Windows, from the repo root)

```bat
py -V:3.12 -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]

.venv\Scripts\ruff check .                 :: lint
.venv\Scripts\ruff format --check .        :: formatting
.venv\Scripts\python -m pytest -q          :: unit + regression tests
.venv\Scripts\python -m cubica validate    :: assembly library check
.venv\Scripts\python -m cubica gui         :: run the desktop app
packaging\build.bat                        :: build dist\Cubica.exe
```

Sample plans (never committed): set `CUBICA_SAMPLES_DIR` to a folder of DWG files and run
`pytest -m samples`. DWG conversion needs ODA File Converter (env var `ODA_CONVERTER` overrides
the search).

## 6. Restrictions

- Never commit drawings (`*.dwg`, `*.dxf`), client data, run outputs or `dist/`/`build/`.
- Never add names of people, companies, clients or real projects to code, data or docs. The one
  exception is the author's name as copyright holder (`LICENSE`, `pyproject.toml`, the README's
  License section).
- Do not change assumption defaults, profile weights, library formulas or classification weights
  without updating the golden files (`pytest --update-golden`) **and** explaining the numeric
  change in the commit message.
- Do not add a dependency without justification in the commit message.
- Install packages only inside `.venv`. Do not push or create remotes unless explicitly asked.

## 7. Definition of done

1. The `cubica-verify` skill passes (lint, tests, library validation, golden files, GUI smoke).
2. New behaviour has tests; bug fixes have a test that failed before the fix.
3. Folder READMEs and `README.md` reflect any visible change.

## 8. Code map

| Path | Responsibility |
|---|---|
| `src/cubica/domain/engine.py` | Parametric assemblies: parameters, criteria, chained quantities, catalogs |
| `src/cubica/domain/formulas.py` | Safe formula evaluator (AST whitelist) |
| `src/cubica/domain/tables.py` | Profile/rebar weights and default assumptions |
| `src/cubica/domain/vocabulary.py` | Concept patterns used to recognise layers, blocks and labels |
| `src/cubica/domain/disciplines.py` | Discipline catalog: patterns, units, deductions, requirements, reference ranges |
| `src/cubica/domain/takeoff.py` | Classified layers → library assemblies → line items (quick take-off) |
| `src/cubica/domain/model3d.py` | Quantity model: solids per concept, levels from assumptions, stacking checks |
| `src/cubica/domain/units.py` | Drawing unit resolution (header checked against extents) |
| `src/cubica/domain/models.py` | Dataclasses exchanged between layers |
| `src/cubica/domain/translation.py` | Language catalogue: exact phrases and patterns that word English texts |
| `src/cubica/services/` | Use cases: classification, diagnosis, plan analysis with answered decisions, inventory, measurement, linking, quick take-off (shared by the GUI and `cubica takeoff`), 3D model |
| `src/cubica/infrastructure/dxf/` | DXF opening/repair/units, geometry, entity extraction |
| `src/cubica/infrastructure/` | DWG conversion, Excel workbooks, library/memory JSON, language catalogues and setting (`locales.py`), paths |
| `src/cubica/interfaces/` | CLI, text reports, current language (`language.py`), Tkinter GUI: shell, one view per step, presenters (display logic without Tk), 3D quantity model window |
| `data/` | `library.json` (assemblies), `learned_layers.json` (layer memory) and `locales/` (translations) |
| `tests/` | unit, service, regression (golden) and architecture tests |
| `packaging/` | PyInstaller spec, build script, icons |
