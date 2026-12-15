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

Every flow starts with `infrastructure.dxf.extraction.read_drawing`: the plan (DWG converted to
DXF) becomes a `Drawing` in metres, with its unit resolution recorded as a warning when the
header had to be overridden.

**Quick take-off (GUI and `cubica takeoff`):** `services.quick_takeoff` runs the whole flow
for both interfaces. `services.plan_analysis` (the plan diagnosed as drawn, the user's answers
applied: a discarded drawing leftover leaves the measured drawing, with a note) →
`services.classification` (what each layer is, with its length, area and piece count) →
`domain.takeoff` (each concept mapped to a library assembly, computed by the engine; anything
that cannot be computed becomes a warning) → `services.quantities` (consolidation by cost code)
→ `infrastructure.excel` (project workbook plus Assumptions and Review sheets). Layers the user confirms in the GUI are saved to `data/learned_layers.json`.
The GUI's views only show results: what they display is computed by
`interfaces/gui/presenters.py`, which rearranges service results and decides no quantity.

**Project take-off (CLI):** `services.diagnosis` (decisions to answer) → `services.measurement`
(per mapping, applying the answered decisions) → `services.linking` (project package) →
`services.quantities` with the assemblies of `data/library.json` → `infrastructure.excel`.

Both flows end in the same engine and the same workbook writer.

**Pre-bid analysis:** `services.inventory` (what can be quantified, deduced or not determined) and
`services.diagnosis` (decisions to make before measuring).

## Editable data

`data/library.json` and `data/learned_layers.json` are resolved by `infrastructure/paths.py`:
from the repository during development, or from the folder of `Cubica.exe` when packaged
(`CUBICA_DATA_DIR` overrides both).
