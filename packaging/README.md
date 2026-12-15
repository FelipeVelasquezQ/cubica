# packaging

Builds the desktop executable with PyInstaller from the project's `.venv`.

| File | Contents |
|---|---|
| `build.bat` | Validates the library, builds `dist\Cubica.exe` and copies the editable data and the license next to it. |
| `cubica.spec` | PyInstaller specification (single-file, windowed). |
| `launcher.py` | Entry script used by the spec. |
| `assets/` | Icon and logo. |
