# Desktop interface

Screens of the desktop application. Every image uses the synthetic plans of the test suite
(`tests/fixtures/synthetic.py` and the reference plan of `tests/regression/test_accuracy.py`),
so every number shown is real output of CUBICA, not a placeholder.

The window is a shell (`interfaces/gui/app.py`): an ink header with the step on screen and the
main action, a rail with the four steps and the open plans, and one view per step
(`interfaces/gui/views/`). What each view shows is computed by `interfaces/gui/presenters.py`,
without Tk, and tested without a screen.

## 1 · Plans

![Plans](img/app-1-plans.png)

- Opening plans analyses them at once on a worker: no separate "analyse" buttons.
- One card per plan: units **declared** (green) or **inferred from the drawing** (amber), layers
  recognised, decisions to answer, reading notes.
- The activity log keeps the inventory report (what the package lets you quantify) and any error,
  with both scroll bars: long report lines are no longer cut at the window's edge.

## 2 · What is on the plan

![Layers](img/app-2-layers.png)

- Every layer with what it was recognised as, the strength of the evidence (*confident · 4*,
  *weak · 1*, *your answer*), the labels and names found, and what the plan gives **in the
  layer's own unit** (area for slabs and footings, length for walls and beams, a count for blocks).
- Weak recognitions are highlighted and confirmed **in place**: selecting a row opens the concept
  list over its cell. Answers are saved to the layer memory and the plans are analysed again.
- **Decisions before measuring**: an atypical line (here a 400 m leftover among 4.8 m beams) is
  answered with **Discard** or **Keep**. Discard removes it from the measured drawing and from the
  3D model, and leaves a note in the points to review; nothing is dropped silently. Decisions the
  application cannot apply yet say so and are checked on the plan.
- The preview draws the plan as measured, each concept in its colour; the selected layer in ink.

## 3 · Values not on the plan

![Values](img/app-3-values.png)

- Replaces the two dialogs (missing values and assumptions). **Compute** opens this view when
  the take-off needs values the user has not confirmed yet.
- Only the values this take-off uses are listed, grouped by discipline, with the usual value, its
  source and how many line items each one feeds; the others are folded away.
- Validation is on the field: the wrong value is marked, the rule is written under it and in a
  banner, and nothing is saved.

## 4 · Quantities

![Quantities](img/app-4-quantities.png)

- Figures at a glance: line items, measured only, assumed, points to review.
- Lines grouped by the chapter of their library assembly, with filters (all, assumed, measured)
  and a search over code, description and layer. The origin of every line reads *Measured* or
  *Assumed · n*.
- The selected line is traced: layers measured with their evidence, the values not on the plan
  (with a link back to step 3) and the formula.
- A pedestal line that may also be counted with its footing is flagged on the line itself.
- Points to review: what changes every quantity first (an inferred scale, an open decision),
  then the take-off notes, then what the user's own answers changed.

## 3D quantity model

| Footings selected | Another founding depth tried |
|---|---|
| ![3D model](img/app-5-model-3d.png) | ![3D model with another value](img/app-6-model-3d-trial.png) |

- Each layer is labelled on the model with what the plan gives; labels that would collide are
  hidden, the selected one always shows. Quarter turns only: in between, plans drawn square show
  their walls edge-on.
- A list of the drawn layers in their material colour; clicking one selects it like clicking the
  model.
- **From the plan** and **Assumed** for the selection, each assumed value marked *default*,
  *changed* or *trying*, and its line items with the change against the take-off.
- **What if**: other wall heights and founding depths (the usual value ringed, the one tried in
  amber). Every number is computed again by the same assemblies that fill the workbook; the
  figures at the top show what moved most. **Use these values** makes them the take-off's values
  and computes again; until then the take-off does not change.
- **Seen in the model** lists what only shows once pieces are stacked (pedestals that do not reach
  the floor); **Not drawn** lists the quantified layers without a volume. A plan with nothing to
  draw says why instead of showing an empty canvas.
- Limits: the view is isometric and drawn back to front by levels (pits, below ground, slabs, the
  rest), so unusual overlaps can be drawn in the wrong order; at most 6000 solids are drawn;
  openings in slabs are not cut; walls drawn by both faces appear twice.

## Design reference

The screens follow the proposal made before they were built:

| Quantities | Layers | Values |
|---|---|---|
| ![Proposed quantities](img/proposed-quantities.png) | ![Proposed layers](img/proposed-layers.png) | ![Proposed values](img/proposed-values.png) |

Differences, on purpose:

- Tk tables colour whole rows, not cells: the origin is written (*Measured*, *Assumed · n*)
  instead of drawn as a coloured chip, and only rows that need attention are tinted.
- Only the decisions the application can apply have answer buttons (an atypical line today).
- Not changed here, because they are data or quantity rules, not interface: cost codes in the
  library still mix formats (`02.03.01`, `3.4`), and counts in `ea` can be fractional where a
  formula divides (blocks per square metre).

The interface keeps Tkinter and adds no dependency.
