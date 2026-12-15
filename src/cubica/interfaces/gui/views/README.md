# views

One view per step of the work in the main window. Views read the application's state, show it
and call the application's actions; they never run a service or a business rule themselves.

| Module | Step |
|---|---|
| `base.py` | `View`: title for the header, `refresh()` and `set_busy()`. |
| `plans.py` | 1 · Plans: one card per plan (units declared or inferred, layers recognised, decisions open) and the activity log. |
| `layers.py` | 2 · What is on the plan: layers with their evidence, confirmed in place and remembered; decisions answered with buttons; a preview of the plan coloured by concept. |
| `values.py` | 3 · Assumed values (not on the plan): the ones this take-off uses first, grouped by discipline, with the line items each one feeds; inline validation. |
| `quantities.py` | 4 · Quantities: figures, a table grouped by chapter with the origin of each line, the trace of the selected line and the points to review. |
