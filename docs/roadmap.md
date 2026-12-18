# Roadmap

Next steps, in rough order of value. The limits they address, and how each one shows up in a
take-off today, are listed in [accuracy.md](accuracy.md).

## Diagnosis rules without a detector

The diagnosis catalog (`src/cubica/domain/diagnostics.py`) describes these situations, but no
service detects them yet:

| Rule | Situation | What a detector needs |
|---|---|---|
| `UNTITLED_VIEW` | A cluster of geometry with no view title (plan, section, detail). | Spatial clustering of entities and matching of nearby titles. |
| `MISSING_HEIGHT` | Walls or columns without any height on the plan. | Reading level marks and section labels. |
| `CONFLICTING_PROFILE` | The same element labelled with two different steel profiles. | Associating profile labels with the geometry they annotate. |

## Measurement

- Walls are measured gross: openings are not deducted, because a plan does not list them as data.
  Matching door and window blocks to the walls they cut would allow the deduction.
- Walls drawn by both faces are summed face by face (a warning says so); detecting parallel face
  pairs would give the axis length.
- A block larger than 6 m is measured by its contents; smaller blocks are counted. Arcs inside a
  block scaled differently in X and Y become ellipses and are not measured yet.
- Unit inference picks the first plausible scale (metres, millimetres, centimetres). Very small or
  very large buildings may need the scale confirmed by the user.
- Each label is given to the layer whose entities are nearest to it; following leader lines
  would link a label written away from its element.
- Read paper space viewports and bound external references.
- Measure splines and ellipses (today they are listed in a warning).
- Concrete columns are taken as square, with the plan area of each outline; rectangular sections
  would need the two sides of each outline. Columns drawn as loose lines or blocks without a
  steel profile are not quantified (a warning says so).
- Suspended slabs are quantified as solid slabs (STR-SLAB-SUS) without reinforcing steel, which
  needs the slab design; joist slabs (STR-SLAB-JST) need the slab's two sides, not read yet.

## Product

- Apply every diagnosis decision from the GUI. Atypical lines can be discarded or kept; the other
  decisions are listed for review but not applied.
- Export the review list (warnings) with links back to the layer that produced each one.
