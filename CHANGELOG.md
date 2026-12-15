# Changelog

Notable changes to CUBICA. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2026-12-15

### Added

- `cubica takeoff`: quick take-off of whole DWG or DXF plans from the command line, with the
  same result as the desktop application.
- `cubica demo`: writes two demonstration plans and takes them off, to try CUBICA without
  drawings of your own.
- Continuous integration on Windows and Linux with Python 3.12 and 3.13.
- Releases carry the Windows executable, built by the continuous integration.
- MIT license, author and project links in the package metadata, and the license next to the
  executable.
- README section on how the project was built: an AI coding agent under the author's direction,
  with every pull request reviewed by the author before merging.

### Changed

- The quick take-off runs in `services/quick_takeoff.py`, shared by the GUI and the CLI.
- Python 3.13 is supported.
- The Plans view summarises what the package lets you quantify (measurable, deduced, not
  determinable); the full report stays in the activity log.
- Library parameters and formula symbols are shown with the names the library gives them, and
  the command-line report says how many values each line assumed instead of listing codes.
- Decisions without answer buttons say what to do about them.
- A label votes only for the layers whose entities are nearest to it, instead of every layer
  within 1 to 4 m. Grade beams touching labelled footings are no longer recognised as footings,
  and a wall drawn across a footing keeps its own concept.
- Counts of blocks and void formers are rounded up to whole units in the library formulas
  (`ceil`), and `cubica validate` asks every `ea` count to be whole.
- Concrete-structure cost codes follow the `NN.NN.NN` numbering of their chapter, so they sort
  and group with it: slab on grade `03.07.01`/`03.07.02`, subbase `02.08.01`, mesh `03.05.06`,
  shear wall `03.04.01`, suspended beam `03.08.01`, all reinforcement as one item `03.05.00`.
  `cubica validate` reports a chapter numbered two ways.
- The mark `V-1` counts as a beam on layers drawn with lines and as a window on layers of blocks
  or outlines.

### Fixed

- Counts read as plain English ("1 plan", "3 plans") instead of "plan(s)".
- The quantity table opens at its first chapter heading.
- Layer names are no longer cut in the layer tree and the quantity table; long plan names are
  shortened in the middle instead of broken inside a word.
- One leftover line far from the building no longer shrinks the plan preview to a dot.
- The third step is named "Assumed values", so it fits the side rail.
- Disabled buttons, the titles of the points to review and the 3D labels on light faces are
  readable; the selected layer's 3D label always shows and labels never overlap.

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
