# Architecture

CUBICA is organised in four layers. Dependencies point inwards: interfaces use services, services
use the domain and infrastructure, and the domain depends on nothing but the standard library.

```
interfaces/  (CLI, GUI, text reports)
     │
services/    (classification, diagnosis, inventory, measurement, linking, quantities)
     │                        │
domain/  ◄──────────── infrastructure/  (DXF, DWG conversion, Excel, JSON, paths)
```

| Layer | May import | Must not |
|---|---|---|
| `domain/` | standard library, other domain modules | `ezdxf`, `openpyxl`, `tkinter`, file I/O, `print` |
| `services/` | domain, infrastructure | `tkinter`, `print`, display formatting |
| `infrastructure/` | domain, I/O libraries | business rules, `tkinter` |
| `interfaces/` | everything | business rules or formulas |

These rules are enforced by `tests/architecture/test_layers.py`.

## Data flow

**Quick take-off (GUI):** plan (DWG → DXF) → `services.classification` (what each layer is) →
`domain.takeoff` (line items, measured or assumed) → `infrastructure.excel` (workbook).

**Project take-off (CLI):** plan → `services.measurement` (per mapping) → `services.linking`
(project package) → `services.quantities` with the assemblies of `data/library.json` →
`infrastructure.excel` (four-sheet workbook).

**Pre-bid analysis:** `services.inventory` (what can be quantified, deduced or not determined) and
`services.diagnosis` (decisions to make before measuring).

## Editable data

`data/library.json` and `data/learned_layers.json` are resolved by `infrastructure/paths.py`:
from the repository during development, or from the folder of `Cubica.exe` when packaged
(`CUBICA_DATA_DIR` overrides both).
