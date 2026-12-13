# data

Editable data, read at run time (copied next to `Cubica.exe` when packaged):

| File | Contents |
|---|---|
| `library.json` | Assembly library: parameters, measurement criteria, quantity formulas, catalogs. |
| `learned_layers.json` | Layer name to concept decisions confirmed in earlier projects. |

Check the library after editing it: `python -m cubica validate`.
