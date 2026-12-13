# tests

Run with `.venv\Scripts\python -m pytest -q`.

| Folder | Contents |
|---|---|
| `architecture/` | Layer rules enforced on the source code (imports, forbidden calls, READMEs). |
| `regression/` | Golden-file tests that freeze the numbers CUBICA computes. |
| `unit/` | Fast tests of single modules (formulas, geometry, reader, units). |
| `services/` | Use cases on purpose-built drawings: areas, units, take-off warnings, closed loops. |
| `interfaces/` | CLI and GUI smoke tests. |
| `fixtures/` | Generated test drawings. |

`conftest.py` provides the shared fixtures. Tests marked `samples` use real DWG plans that are
never committed: set `CUBICA_SAMPLES_DIR` to a folder of DWG files (needs ODA File Converter).
