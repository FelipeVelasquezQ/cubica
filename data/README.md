# data

Editable data, read at run time (copied next to `Cubica.exe` when packaged):

| File | Contents |
|---|---|
| `library.json` | Assembly library: parameters, measurement criteria, quantity formulas, catalogs. |
| `learned_layers.json` | Layer name to concept decisions confirmed in earlier projects. Ships empty; a rebuild never overwrites the user's copy. |
| `locales/` | Language catalogues: how the window and the workbook word CUBICA's English texts (`es.json`: Spanish). |
| `settings.json` | The language chosen in the window. Written by the application, not versioned. |

Check the library after editing it: `python -m cubica validate`. Besides formulas and names, it
checks that every cost code is measured in a single unit (a quantity whose unit is chosen by a
criterion declares it with `"unit_from"`), that each chapter numbers its cost codes one way
(`03.05.01`, or the contract's own `3.4` throughout), and that counts in `ea` are whole
(`ceil(...)`).
