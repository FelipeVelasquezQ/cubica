# CUBICA

Construction quantity take-off from AutoCAD plans (DWG/DXF), with full traceability: every
quantity says whether it was **measured on the plan** or **assumed**, and where the assumption
comes from.

## Quick start (Windows, Python 3.12)

```bat
py -V:3.12 -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]

.venv\Scripts\python -m cubica gui                 :: desktop application
.venv\Scripts\python -m cubica --help              :: command-line interface
```

DWG files are converted automatically when the free
[ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) is installed.

## Command-line workflow

| Command | Question it answers |
|---|---|
| `cubica inventory plan.dxf` | Is the information enough to bid? |
| `cubica classify plan.dxf` | What does each layer represent? |
| `cubica diagnose plan.dxf` | Which decisions must be made before measuring? |
| `cubica measure plan.dxf mapping.json` | How much of each mapped layer is drawn? |
| `cubica link measurement.json link.json` | Build a project package from a measurement. |
| `cubica quantities package.json out.xlsx` | Compute and export the quantity workbook. |
| `cubica validate` | Is the assembly library consistent? |

Try it with the included example: `cubica quantities examples\example_project.json Quantities.xlsx`.

## Project layout

| Path | Contents |
|---|---|
| `src/cubica/` | Application package (domain, services, infrastructure, interfaces). |
| `data/` | Editable assembly library and layer memory. |
| `examples/` | Example project and file templates. |
| `tests/` | Architecture, regression and service tests. |
| `packaging/` | Executable build (`packaging\build.bat`). |
| `docs/` | Architecture notes. |

See [docs/architecture.md](docs/architecture.md) for the layer rules.
