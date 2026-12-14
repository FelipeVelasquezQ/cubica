# CUBICA

**Construction quantity take-off from AutoCAD plans, with every number traceable.**

CUBICA reads DWG/DXF plans, works out what each drawing layer represents, measures it and turns
it into a priced-ready quantity table in Excel. Every line item says whether it was **measured on
the plan** or **assumed**, which assumption it used and where that value comes from, so a
take-off can be defended in a bid review instead of trusted blindly.

<!--
Screenshots: run dist\Cubica.exe on a sample plan, save the images in docs/img/ and uncomment.
![Main window](docs/img/main-window.png)
![Quantity workbook](docs/img/workbook.png)
-->

## What it does

- **Recognises layers by evidence**, not by a fixed naming standard: layer names, text labels,
  block names and drawing behaviour (lines, closed outlines, repeated blocks) vote for a concept
  such as *footing*, *grade beam*, *wall* or *light fixture*, with a confidence score. Layers the
  user confirms are remembered for the next plan.
- **Measures in real units.** The `$INSUNITS` header is checked against the size of the drawing
  (headers are often wrong: 9 of the 10 sample plans declare millimetres but are drawn in
  metres) and every coordinate is converted to metres, kept to the millimetre. Polyline arcs are
  measured as arcs, and a large block (a floor plan pasted as one block, even inside another
  block) is measured by its contents.
- **Computes with parametric assemblies.** Each concept maps to an assembly of
  `data/library.json` (e.g. an isolated footing yields excavation, blinding, concrete, rebar,
  backfill and haul-off) whose formulas are evaluated by a safe expression interpreter.
- **Applies contract measurement criteria** (overbreak, opening deductions, waste, rebar
  grouping…) that change how quantities are paid, never what the drawing shows.
- **Never drops a quantity silently.** Anything that cannot be measured or computed (including
  splines, hatches and other geometry CUBICA does not measure) becomes a warning, on screen and
  in the *Review* sheet. In the workbook, each consolidated quantity adds its detail
  lines (`SUMPRODUCT`), so a correction made in the detail reaches the total, and every detail line
  names the assumptions it used.
- **Pre-bid analysis:** what a plan package lets you quantify, what can only be deduced, and which
  decisions a person must take before measuring, for every discipline in the package.

## Quick start (Windows, Python 3.12)

```bat
py -V:3.12 -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python -m cubica gui
```

DWG files are converted automatically when the free
[ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) is installed
(`ODA_CONVERTER` overrides the search). DXF files need nothing else.

### Desktop application

1. **Open plans…** and pick one or more DWG/DXF files.
2. **What can be quantified?**, **What is on the plan?** and **Pending decisions** explain
   what the plans contain before computing.
3. **Confirm layers…** tells CUBICA what an uncertain layer is; the answer is remembered.
4. **Compute quantities** asks for the values that are not on the plan (wall height, footing
   depth…), suggesting the usual one, and shows the take-off with its cost codes.
5. **Export** writes the Excel workbook: Project, Quantities, Measurement criteria, Detail per
   element, Assumptions and Review.
6. **3D model** draws the take-off of each plan: footings in their pits with pedestals, grade
   beams in their trenches, walls, slabs and steel. Click an element to see what was measured on
   the plan, which values were assumed and the line items it feeds; colour it by material or by
   origin (drawn on the plan or assumed). It is a check of the take-off, not a building model.

### Command line

| Command | Question it answers |
|---|---|
| `cubica inventory plan.dxf [more.dxf …]` | Is the information enough to bid? |
| `cubica classify plan.dxf` | What does each layer represent? |
| `cubica diagnose plan.dxf -o decisions.json` | Which decisions must be made before measuring? |
| `cubica measure plan.dxf mapping.json [-d decisions.json]` | How much of each mapped layer is drawn? |
| `cubica link measurement.json link.json` | Build a project package from a measurement. |
| `cubica quantities package.json Quantities.xlsx` | Compute and export the quantity workbook. |
| `cubica validate` | Is the assembly library consistent? |

Run them as `.venv\Scripts\python -m cubica …`. Answer a decision by adding `"answer"` to it in
`decisions.json` (for example `"discard"` for an outlier entity) and pass the file to `measure`.
Start from `examples/templates/`, or try the complete example:

```bat
.venv\Scripts\python -m cubica quantities examples\example_project.json Quantities.xlsx
```

## Executable

```bat
packaging\build.bat
```

builds `dist\Cubica.exe` (single file, no console) and copies `library.json`,
`learned_layers.json` and `templates\` next to it. The data files stay editable without
rebuilding.

## Engineering notes

- **Layered architecture** — `domain` (pure rules) ← `services` (use cases) ← `infrastructure`
  (DXF, Excel, JSON) and `interfaces` (CLI, GUI). The dependency rules are enforced by tests that
  parse the source code. See [docs/architecture.md](docs/architecture.md).
- **No `eval`** — library formulas are parsed into an AST and run by a whitelist interpreter.
- **Golden-file regression tests** freeze the numbers; a change in quantities has to be
  regenerated on purpose and explained. An **accuracy benchmark** checks a reference plan against
  hand calculations, also saved in millimetres, with a wrong header and pasted as a block.
- **Responsive GUI** — long work runs on worker threads that hand results back through a queue;
  the UI thread is the only one that touches Tk.

## Development

```bat
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\python -m pytest -q
```

Tests marked `samples` run on real DWG plans that are never committed: set `CUBICA_SAMPLES_DIR`
to a folder of DWG files (requires ODA File Converter).

## Project layout

| Path | Contents |
|---|---|
| `src/cubica/` | Application package (domain, services, infrastructure, interfaces). |
| `data/` | Editable assembly library and layer memory. |
| `examples/` | Example project and file templates. |
| `tests/` | Unit, service, regression, interface and architecture tests. |
| `packaging/` | Executable build. |
| `docs/` | Architecture, measurement criteria, accuracy and limits, roadmap. |

Measurement criteria, the concept-to-assembly map and default assumptions are listed in
[docs/measurement-criteria.md](docs/measurement-criteria.md). What is verified, what is assumed
and the known limits are in [docs/accuracy.md](docs/accuracy.md); next steps in
[docs/roadmap.md](docs/roadmap.md).
