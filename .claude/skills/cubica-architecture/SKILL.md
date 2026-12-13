---
name: cubica-architecture
description: Layer and file-placement guard for CUBICA. Use before creating, moving or renaming a module, and whenever adding an import between packages (domain, services, infrastructure, interfaces).
---

# cubica-architecture

## 1. Decide where the code belongs

| The code… | Goes in |
|---|---|
| is a business rule, formula, table, pattern or value object, with no I/O | `src/cubica/domain/` |
| orchestrates a use case (read plan → apply rules → return result) | `src/cubica/services/` |
| talks to the outside world: DXF/DWG, Excel, JSON files, paths, ODA | `src/cubica/infrastructure/` |
| presents or collects data: CLI arguments, text, Tkinter widgets | `src/cubica/interfaces/` |
| is editable data (assemblies, learned layers) | `data/` |
| is a user-facing example or template | `examples/` |

## 2. Search before writing

Before adding a helper, search for an existing one (`Grep` for the concept in English):
- geometry → `infrastructure/dxf/geometry.py`
- opening a DXF, units → `infrastructure/dxf/reader.py`
- data paths → `infrastructure/paths.py`
- weights, assumptions, ranges → `domain/tables.py`
- concept patterns → `domain/vocabulary.py`, `domain/disciplines.py`

Duplicating one of these is a defect.

## 3. Check the dependency direction

`interfaces → services → domain`, and `services → infrastructure → domain`.
- `domain` imports nothing outside the standard library and `domain`.
- No module imports `cubica.interfaces` except other interface modules.
- No `eval`/`exec`, no `print`, no `sys.exit` outside `interfaces/`.

## 4. Verify
```bat
.venv\Scripts\python -m pytest -q tests/architecture
```

## 5. Housekeeping
- New folder → add a short `README.md` describing its contents.
- New module → add it to the code map in `CLAUDE.md` if it is a main responsibility.
- Moved module → update imports, `packaging/cubica.spec` hidden imports if needed, and the docs.
