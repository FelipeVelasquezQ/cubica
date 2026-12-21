# infrastructure

Adapters to the outside world.

| Module | Responsibility |
|---|---|
| `paths.py` | Where data files live (repository, or next to the packaged executable). |
| `library_repository.py` | Load and validate the assembly library (`data/library.json`). |
| `json_files.py` | Read/write JSON files; load and save the learned-layers memory (atomic write; a damaged file is a warning). |
| `locales.py` | Load a language catalogue (`data/locales/<code>.json`) and remember the chosen language (`settings.json`). |
| `dwg_converter.py` | DWG to DXF conversion through ODA File Converter. |
| `dxf/` | DXF reading, geometry and extraction into domain models. |
| `excel/` | Excel workbook writers. |
