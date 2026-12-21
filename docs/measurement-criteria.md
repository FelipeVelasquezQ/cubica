# Measurement criteria

Measurement criteria are contract decisions: how a quantity is paid, not what the drawing shows.
Each assembly in `data/library.json` declares the criteria that affect it; a project package
answers them under `criteria`, and the default applies when it does not. The answers used are
listed in the *Measurement criteria* sheet of the workbook.

A criterion may also choose the unit of a quantity: `"unit_from": "MC_BLINDING"` makes the
quantity's unit the criterion's answer (`m2` or `m3`). Quantities that share a cost code are
added together, so they must share a unit; `cubica validate` reports any cost code measured in
two units, and the take-off never adds quantities of different units.

| Code | Question | Options | Default | Used by |
|---|---|---|---|---|
| `MC_BACKFILL_SOURCE` | Is backfill done with site material or with imported material? | `site_material`, `imported_material` | `imported_material` | STR-BEAM-GRD, STR-FTG-ISO |
| `MC_BEAM_DEDUCTS_SLAB` | Is the slab thickness deducted from the beam depth? | `yes`, `no` | `yes` | STR-BEAM-SUS |
| `MC_BLINDING` | Is blinding measured by area or by volume? | `m2`, `m3` | `m2` | STR-BEAM-GRD, STR-FTG-ISO |
| `MC_BULKING` | Bulking factor for haul-off of surplus | `1.00`, `1.20`, `1.25`, `1.30` | `1.00` | MEP-PIPE-TRN, STR-BEAM-GRD, STR-FTG-ISO |
| `MC_CEILING_VOIDS` | Are ceiling voids deducted? | `yes`, `no` | `yes` | ARC-CLG-SUS |
| `MC_COLUMN_HEIGHT` | Is column height measured clear between slabs or floor to floor? | `clear`, `floor_to_floor` | `clear` | STR-COL-RECT |
| `MC_DEDUCT_VOIDS` | Are slab voids deducted? | `yes`, `no` | `yes` | STR-SLAB-JST, STR-SLAB-SOG, STR-SLAB-SUS |
| `MC_EXC_OVERBREAK` | Is excavation paid with working overbreak? | `theoretical_profile`, `with_overbreak` | `theoretical_profile` | STR-FTG-ISO |
| `MC_FLOOR_WASTE` | Is tile waste included in the quantity or in the cost item? | `in_quantity`, `in_cost_item` | `in_quantity` | ARC-FLR-TIL |
| `MC_FORMWORK_ITEM` | Is formwork paid as a separate item or included in the concrete cost item? | `separate_item`, `included_in_cost_item` | `included_in_cost_item` | STR-BEAM-GRD, STR-BEAM-SUS, STR-COL-RECT, STR-FTG-ISO, STR-SLAB-JST, STR-SLAB-SUS, STR-WALL-SHR |
| `MC_GRADE_BEAM_LENGTH` | Is the grade beam measured centre to centre or deducting footings? | `centre_to_centre`, `deduct_footings` | `centre_to_centre` | STR-BEAM-GRD |
| `MC_OPENING_DEDUCTION` | From what area are openings deducted? | `no_deduction`, `0.50`, `2.00` | `2.00` | ARC-WALL-MAS, ARC-WALL-PVP |
| `MC_PVP_FINISH` | Is the surface finish included in the wall? | `included`, `separate_item` | `included` | ARC-WALL-PVP |
| `MC_REBAR_GROUPED` | Is reinforcing steel measured per element or as a single global item? | `per_element`, `global` | `global` | STR-BEAM-GRD, STR-BEAM-SUS, STR-COL-RECT, STR-FTG-ISO, STR-SLAB-JST, STR-SLAB-SOG, STR-WALL-SHR |
| `MC_RENDER_MEASUREMENT` | Is render measured by projection or by actual developed area? | `projected`, `developed` | `projected` | ARC-WALL-MAS |
| `MC_ROOF_AREA` | Is the roof measured on projection or as developed area? | `projected`, `developed` | `developed` | ROOF-FIN-SHT |
| `MC_SHORING` | Is trench shoring paid? | `yes`, `no` | `no` | MEP-PIPE-TRN |
| `MC_SKIM_COAT` | Is skim coat applied before painting? | `yes`, `no` | `yes` | ARC-FIN-PNT |
| `MC_STEEL_MINOR_PARTS` | Plates, gussets and minor parts | `0.05`, `0.08`, `0.10` | `0.05` | STR-ROOF-STL |
| `MC_STEEL_WASTE` | Fabrication waste | `0.03`, `0.05`, `0.07` | `0.05` | STR-ROOF-STL |
| `MC_TIE_COLUMNS` | Are tie columns deducted from the masonry area? | `yes`, `no` | `yes` | ARC-WALL-MAS |
| `MC_VOID_FORMER` | Is the void former paid as a separate item? | `yes`, `no` | `no` | STR-SLAB-JST |

## Quick take-off: concepts and assemblies

In the GUI, each recognised concept is computed with one library assembly. Values that are not
on the plan come from the assumptions below; the user confirms or changes them before computing,
and every line item that uses one is marked as assumed.

| Concept | Assembly | Measured on the plan | Assumptions |
|---|---|---|---|
| footing | `STR-FTG-ISO` | area | `footing_depth`, `pedestal_section`, `pedestal_height`, `excavation_depth` |
| beam | `STR-BEAM-GRD` | length | `grade_beam_section`, `excavation_depth` |
| beam, suspended | `STR-BEAM-SUS` | length | `beam_width`, `beam_depth` |
| slab | `STR-SLAB-SOG` | area | `slab_thickness` |
| wall | `ARC-WALL-MAS` | length | `wall_height`, `wall_thickness` |
| floor | `ARC-FLR-TIL` | area | - |
| ceiling | `ARC-CLG-SUS` | area | - |
| purlin | `STR-ROOF-STL` | length | `purlin_weight`, only when the layer names no profile |

A beam layer is a grade beam unless its name or its labels say it is suspended (`AEREA`,
`ENTREPISO`, `NIVEL`, `LEVEL`, `N+3.20`, `VA-1`...). Foundation words (`CIMENTACION`, `AMARRE`,
`GRADE`, `VC-1`...) always mean a grade beam. When neither appears, the layer is computed as grade
beams and a warning says so, because the earthworks it adds would be wrong for suspended beams. A suspended choice is also reported, with the text that decided it.

Pedestals, columns, steel profiles, trusses, rebar and MEP devices are counted or measured
directly (by count, length or profile weight) without an assembly. A count is the number of
blocks (every item of an array or MINSERT grid) plus the closed outlines not drawn inside another
one; loose lines on the layer, such as leaders, are not counted. A profile weight is read from the
layer name only when it holds a designation of the profile table as a whole word (`IPE 200`,
`PHR C 203x67`); otherwise the line item is not computed and a warning says so.

## Default assumptions

Every value a take-off uses that is not on the plan is named: either one of these defaults
(asked in the application when the plan needs it), or a library parameter left at its default,
which the line item lists as `code=value` (for example `n_long=4` bars in a grade beam).

| Key | Value | Unit | Source |
|---|---|---|---|
| `footing_depth` | 0.35 | m | usual depth for 1.20 to 2.00 m footings |
| `excavation_depth` | 1.0 | m | usual founding depth for shallow foundations |
| `blinding_thickness` | 0.05 | m | standard lean-concrete blinding |
| `pedestal_height` | 0.85 | m | usual pedestal height |
| `pedestal_section` | 0.45 | m | follows the column section |
| `grade_beam_section` | 0.35 | m | usual grade beam section |
| `beam_width` | 0.3 | m | usual suspended beam width |
| `beam_depth` | 0.45 | m | usual suspended beam depth (span / 12 for 5.4 m) |
| `column_height` | 3.6 | m | usual floor-to-floor height |
| `slab_thickness` | 0.1 | m | usual 10 cm slab, on grade or on steel deck |
| `wall_height` | 2.8 | m | usual clear height |
| `wall_thickness` | 0.15 | m | usual block masonry partition |
| `purlin_spacing` | 1.1 | m | usual purlin spacing |
| `purlin_weight` | 7.03 | kg/m | PHR C 203x67 channel, the usual purlin when the layer names no profile |
| `waste` | 0.05 | - | fabrication waste |
| `pipe_fittings` | 0.2 | - | fittings over pipe length |
| `conduit_fittings` | 0.15 | - | fittings over conduit length |
| `rebar_kg_per_m` | 0.994 | kg/m | linear weight of a #4 (1/2 in) bar |
| `anchor_bolts_per_column` | 8 | ea | usual base plate with 8 anchor bolts |
| `utp_per_data_point` | 40 | m | usual cable run from the rack to a data point |
| `patch_cords_per_point` | 2 | ea | one patch cord at the rack, one at the desk |
| `utp_per_camera` | 45 | m | usual cable run from the recorder to a camera |
| `refrigerant_per_unit` | 15 | m | usual line set between indoor and outdoor unit |
| `duct_perimeter` | 1.2 | m | perimeter of a usual 0.40 x 0.20 m duct |
