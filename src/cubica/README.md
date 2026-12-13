# cubica

The application package, organised in layers whose dependencies point inwards:

| Folder | Role |
|---|---|
| `domain/` | Pure business rules (assemblies, vocabulary, disciplines, assumptions). |
| `services/` | Use cases: classify, diagnose, inventory, measure, link, compute quantities. |
| `infrastructure/` | Files and external programs: DXF, DWG conversion, Excel, JSON, paths. |
| `interfaces/` | Command-line interface and Tkinter desktop application. |

`__init__.py` holds the version; `__main__.py` makes `python -m cubica` run the CLI.
