# Accuracy and limits

What CUBICA measures exactly, what it assumes, and where it can be wrong. Read this before using
a take-off to price a contract.

## What is verified

`tests/regression/test_accuracy.py` builds a reference plan whose quantities are computed by hand
and reads it through the whole chain (DXF, units, classification, library assemblies). The same
plan is then saved in millimetres, saved with a wrong unit header, and pasted as one block: every
quantity must stay the same within 0.01.

| Element on the reference plan | Hand calculation | Quantity |
|---|---|---|
| 4 footings 1.50 x 1.50 m, depth 0.35 m | 4 x 1.50 x 1.50 x 0.35 | 3.15 m3 concrete |
| Blinding 5 cm beyond each footing face | 4 x 1.60 x 1.60 | 10.24 m2 |
| Excavation, neat profile, 1.00 m deep | 4 x 1.50 x 1.50 x 1.00 | 9.00 m3 |
| Grade beams 3 x 4.50 m, 0.35 x 0.35 m | 13.50 x 0.35 x 0.35 | 1.65 m3 concrete |
| Blinding under beams, 0.45 m wide | 13.50 x 0.45 | 6.08 m2 |
| Slab on grade 20 x 10 m | 20 x 10 | 200.00 m2 |
| Walls, 60 m drawn, 2.80 m high | 60 x 2.80 | 168.00 m2 |
| Curved wall, half circle of radius 5 m | pi x 5 x 2.80 | 43.98 m2 |

The golden files in `tests/regression/golden/` freeze the full output of a larger synthetic plan
and of the example project, so any change in a quantity is seen and explained in a commit.

## What CUBICA guarantees

- Every line item says whether it was **measured** on the plan or **measured + assumed**, and
  names each assumption it used: the defaults asked in the application (`wall_height`, ...)
  and the library parameters left at their default (`n_long=4`, ...).
- Nothing is dropped silently. Unrecognised layers, layers recognised without a rule, formulas
  that fail, geometry CUBICA does not measure and an inferred drawing scale all produce a
  warning, shown in the application and written to the *Review* sheet of the workbook.
- Lengths are in metres internally, kept to the millimetre, whatever the drawing units.
- One consolidation rule for the screen and the workbook: one line per cost code and unit.

## Known limits

Each limit says what happens and how you will notice it.

### Reading the drawing

| Limit | What happens | How you notice / what to do |
|---|---|---|
| Only model space is read | Geometry drawn in paper space layouts, and external references that are not bound, are not quantified. | No warning (title blocks live in paper space). Bind references and draw the plan in model space. |
| Splines, ellipses, hatches, solids, 3D entities | Not measured. | One warning lists them by layer and type. Explode them or redraw them as polylines. |
| Arcs inside a block scaled differently in X and Y | They become ellipses and are not measured. | Explode the block. |
| Unmeasured geometry inside a large (pasted) block | Not counted in the warning above. | Explode the pasted plan if it contains hatches or splines. |
| Drawing scale | The header is checked against the drawing size; the first plausible unit wins. | A warning says when the scale was inferred. Check a known dimension. |

### Recognising what each layer is

| Limit | What happens | How you notice / what to do |
|---|---|---|
| One concept per layer | A layer holding walls and slabs (layer `0`, for example) is quantified as one thing. | Check the classification report; move the geometry to separate layers. |
| A label names the element nearest to it | Each text votes only for the layers whose entities are the closest to it (within 0.25 m of the closest one, and 1 to 4 m at most). A label written far from its element, or pointing to it with a leader line, names whatever lies nearest. | The layer gets the wrong concept or none. Check the classification report, or use *Confirm layers*; the answer is remembered. |
| The mark `V-1` | It means a beam on lines and a window on blocks or outlines. A window drawn as plain lines is read as a beam unless its labels or layer say `VENTANA`. | Check the classification report, or confirm the layer. |
| A single outline with no label of its own | A label of a neighbouring element can outweigh the layer name. | Check layers with low confidence in the classification report, or confirm them. |
| Beam level | Beams are grade beams (with excavation, blinding and backfill) unless their name or labels say they are suspended (`AEREA`, `ENTREPISO`, `NIVEL`, `N+3.20`, `VA-1`). | A warning always says which level was used, and for suspended beams the text that decided it. Rename the layer if the choice is wrong. |

### Measuring

| Limit | What happens | How you notice / what to do |
|---|---|---|
| Pending decisions | The diagnosis finds them (a 400 m line among 5 m beams, a repeated block of unknown meaning), but the application cannot answer them yet: the take-off measures the plan as drawn. | Each decision that changes a quantity is a point to review, shown first. Fix the plan, or answer the decision in the package for the CLI. |
| Heights, thicknesses and depths | Not read from the plan: they come from assumptions. | Every line item that uses one lists it; the application asks for them before computing. |
| Counts | A count is the blocks on the layer (each item of an array or MINSERT grid) plus the closed outlines not drawn inside another one. Loose lines (leaders, symbols drawn as lines) are not counted. | A layer drawn only with loose lines gets a warning instead of a count. |
| Steel profile weights | Read from the layer name only when it names a profile of the table as a whole word (`IPE 200`, `PHR C 203x67`). Purlins on a layer without one use the assumed `purlin_weight`; other steel layers are not computed. | The purlin line lists `purlin_weight`; the other layers get a warning. Name the profile on the layer or change the value. |
| Walls | Measured gross, openings not deducted; walls drawn by both faces count twice. | Two warnings per wall layer. Deduct openings and halve double-face walls by hand. |
| Footings of different sizes on one layer | Treated as equal square footings of the mean area: concrete and excavation are exact by area; blinding, formwork and steel are approximate. | Put each footing type on its own layer for exact steel. |
| Pedestals on a layer of their own | The footing assembly already includes one pedestal per footing; a pedestal layer adds its pedestals again. | A warning on the pedestal layer. Remove one of the two if they are the same pedestals. |
| Rounding | Each line item is rounded to 0.01 and consolidated lines add rounded items. | The difference is at most 0.005 per line item. |

### Scope

CUBICA quantifies what a design says to build. It does not check structural, hydraulic or
electrical design, and it does not price: cost codes link each quantity to the contract's price
list.
