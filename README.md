<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/logo-dark.svg">
    <img src="docs/img/logo-light.svg" alt="CUBICA" width="340">
  </picture>
</h1>

[![CI](https://github.com/FelipeVelasquezQ/cubica/actions/workflows/ci.yml/badge.svg)](https://github.com/FelipeVelasquezQ/cubica/actions/workflows/ci.yml)
![Python 3.12 | 3.13](https://img.shields.io/badge/python-3.12%20%7C%203.13-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Construction quantity take-off from AutoCAD plans, with every number traceable.**

CUBICA reads DWG/DXF plans, works out what each drawing layer represents, measures it and turns
it into a quantity table in Excel, ready for pricing. Every line item says whether it was
**measured on the plan** or **assumed**, which assumption it used and where that value comes from, so a
take-off can be defended in a bid review instead of trusted blindly.

![Quantities, grouped by chapter, with the origin of each line](docs/img/app-4-quantities.png)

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

## Quick start

Python 3.12 or later. On Windows:

```bat
py -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
.venv\Scripts\python -m cubica demo
.venv\Scripts\python -m cubica gui
```

On Linux or macOS (Tkinter must be installed, for example `python3-tk` on Debian or Ubuntu):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m cubica demo
.venv/bin/python -m cubica gui
```

`cubica demo` writes two demonstration plans of a small warehouse to `cubica-demo/`, takes them
off and writes `cubica-demo/Quantities.xlsx`. Open the same plans in the desktop application to
follow every step.

DWG files are converted automatically when the free
[ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) is installed
(`ODA_CONVERTER` overrides the search). DXF files need nothing else.

### Desktop application

The window follows the work in four steps, listed on the left with what each one still needs.

1. **Plans** — **Add plans** and pick one or more DWG/DXF files. Each plan is read and analysed
   at once: units (declared or inferred from the drawing), layers recognised, decisions to answer.
2. **Layers** — every layer with what it was recognised as, the evidence (labels, block and layer
   names) and what the plan gives. Select a layer to correct it in place; answers are remembered
   for the next plans. Decisions such as a 310 m drawing leftover among 6 m beams are answered
   with a button (**Discard** takes it out of the measurement, with a note in the review list).
3. **Assumed values** — the values the plan does not give, only those this take-off uses,
   grouped by discipline, with the usual value, its source and how many line items each one
   feeds. A wrong value is marked on its own field and nothing is saved.
4. **Quantities** — line items grouped by chapter, with their origin (*Measured* or *Assumed · n*),
   filters and search; the selected line shows what was measured, which values were assumed and
   the formula. Points to review come most important first; a pedestal that may also be counted
   with its footing is flagged on its line.

**Export to Excel** writes the workbook: Project, Quantities, Measurement criteria, Detail per
element, Assumptions and Review. **3D model** draws the take-off of each plan: footings in their
pits with pedestals, grade beams in their trenches, walls, slabs and steel. Click an element or a
layer to see what was measured and what was assumed; try another wall height or founding depth
and every quantity is computed again, with the change against the take-off, until **Use these
values**. It is a check of the take-off, not a building model. See
[docs/user-guide.md](docs/user-guide.md) for every screen.

### Command line

| Command | Question it answers |
|---|---|
| `cubica takeoff plan.dwg [more …] -o Quantities.xlsx` | Quick take-off of whole plans, with the points to review. |
| `cubica demo [folder]` | The quick take-off of two demonstration plans written to `folder`. |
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

Each [release](https://github.com/FelipeVelasquezQ/cubica/releases) carries
`Cubica-<version>-windows.zip`, built by the continuous integration: unzip it and run
`Cubica.exe`. To build it yourself:

```bat
packaging\build.bat
```

builds `dist\Cubica.exe` (single file, no console) and copies `library.json`,
`learned_layers.json`, `templates\` and the license next to it. The data files stay editable without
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

## How this project was built

CUBICA was developed with an AI coding agent (Claude Code) as a development partner. I defined
the product, the business rules and the scope; the agent audited the code, proposed plans,
implemented the approved changes and ran the checks. No change reached `main` without my review:
I reviewed every pull request before merging it, as change control and quality gate.

The agent works from files that are part of this repository on purpose:

- [`CLAUDE.md`](CLAUDE.md): what CUBICA is, its business invariants (never invent a quantity
  silently, the metre as internal unit, contract criteria over drawing content), the
  architecture rules, conventions and the definition of done.
- [`.claude/skills/`](.claude/skills/): repeatable procedures. `cubica-verify` (lint, tests,
  library validation, golden files, GUI smoke), `cubica-architecture` (where each module goes and
  which imports are allowed), `cubica-library` (how to change assemblies, weights and vocabulary
  safely) and `cubica-package` (building the executable).

Workflow for each change:

1. **Audit**: a read-only review of correctness, architecture, tests and documentation, with
   every finding tied to a file and a concrete case.
2. **Plan**: findings grouped into phases; I approve what gets done.
3. **Implement** on the `dev` branch, one commit per logical change.
4. **Verify** with `cubica-verify` before every commit; any change in quantities updates the
   golden files and is explained in the commit message.
5. **Review**: a pull request from `dev` to `main`. I review every pull request before any merge,
   for change control and quality, and merge it myself; the continuous integration must pass.

Commits co-authored by the agent are kept as they are, so the history shows how the work was done.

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

## License

[MIT](LICENSE) © 2026 Felipe Velasquez Quintana ([@FelipeVelasquezQ](https://github.com/FelipeVelasquezQ)).
