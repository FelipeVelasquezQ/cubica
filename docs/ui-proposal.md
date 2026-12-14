# Interface proposal

Screenshots of the desktop application and a proposed redesign. All images use the synthetic
reference plan from `tests/regression/test_accuracy.py`, so every number shown is real output of
CUBICA, not a placeholder.

## Today

| Before this change (`main`) | After this change |
|---|---|
| ![Quantities, before](img/current-quantities.png) | ![Quantities, after](img/fixed-quantities.png) |
| ![Assumptions, before](img/current-assumptions.png) | ![Assumptions, after](img/fixed-assumptions.png) |

Fixed in this change:

- Every side-panel button stays visible down to the minimum window size (1000 × 700).
- The assumptions dialog uses two columns and fits a 768 px high laptop screen; Save stays on screen.
- An invalid value (empty, text, zero or negative where it makes no sense) is refused with a message
  and the dialog stays open; nothing is saved.
- Plan warnings (scale inferred, unmeasured splines and hatches, nested blocks) and open diagnosis
  decisions reach the "points to review" list.
- Export is disabled while the take-off is stale (plans, assumptions or layer memory changed).

## Proposed

Three screens, one per step of the work. The interactive version is a design canvas that can be
opened and commented in the browser.

### Step 1 · Quantities workspace

![Quantities workspace](img/proposed-quantities.png)

- A step rail (plans → layers → values → quantities → export) shows where the user is.
- A real table, grouped by chapter, with an **origin chip** on every line: measured, assumed or
  manual. The business rule "never invent a quantity silently" becomes visible at a glance.
- A **trace panel** for the selected line: layer, entities measured, formula with numbers, and the
  assumptions used with their source.
- **Points to review ranked by impact** in money or quantity, not in order of discovery.
- Scale status per plan (header confirmed by extents, or inferred).

### Step 2 · What is on the plan

![What is on the plan](img/proposed-layers.png)

- Evidence strength per layer (labels, block names, layer name) instead of a bare score.
- Weak recognitions are highlighted and confirmed in place; answers are remembered.
- Diagnosis decisions (an outlier line, a block that could be two things, a profile layer with no
  geometry) are answered in the application, with the suggested answer first.

### Step 3 · Values not on the plan

![Values not on the plan](img/proposed-values.png)

- Only the values this take-off uses are shown first, grouped by discipline, with how many line
  items each one feeds; the rest are folded away.
- Each value shows its usual value and source, so a change is a conscious decision.
- Validation is inline, on the field that is wrong.

## Implementation notes

The proposal keeps Tkinter: `ttk.Treeview` covers the grouped table and chips can be drawn as tags
with background colours. No new dependency is needed. The data already exists in the services
(`LineItem.origin`, `LineItem.assumptions`, `DiagnosisResult.decisions`, `Drawing.warnings`);
the work is in `interfaces/gui/` only.
