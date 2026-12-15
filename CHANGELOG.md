# Changelog

Notable changes to CUBICA. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `cubica takeoff`: quick take-off of whole DWG or DXF plans from the command line, with the
  same result as the desktop application.
- `cubica demo`: writes two demonstration plans and takes them off, to try CUBICA without
  drawings of your own.
- Continuous integration on Windows and Linux with Python 3.12 and 3.13.

### Changed

- The quick take-off runs in `services/quick_takeoff.py`, shared by the GUI and the CLI.
- Python 3.13 is supported.

## [0.2.0] - 2026-12-15

### Added

- Desktop application organised in four steps (Plans, Layers, Values, Quantities), with plan
  cards, evidence for each layer and the origin of every line item.
- 3D quantity model: footings in their pits, pedestals, grade beams in trenches, walls, slabs
  and steel, linked to the line items, with what-if values for wall height and founding depth.
- Accuracy benchmark against hand calculations (also in millimetres, with a wrong header and
  pasted as a block) and `docs/accuracy.md` with the known limits.
- Inventory of every discipline, workbook links between totals and detail lines, and a review
  list of open diagnosis decisions.

### Fixed

- Mixed units in blinding, layers dropped without a warning, nested outlines counted twice,
  pedestals counted twice, polyline arcs measured as chords, plans pasted as blocks.
- DWG conversion falls back to the next converter and reports why.

## [0.1.0] - 2026-12-13

### Added

- Layered package (`domain`, `services`, `infrastructure`, `interfaces`) with architecture
  tests, a safe formula evaluator and typed models.
- Evidence-based layer classification, measurement, parametric assemblies and Excel export.
- CLI (`inventory`, `classify`, `diagnose`, `measure`, `link`, `quantities`, `validate`),
  Tkinter GUI and a Windows executable build.
