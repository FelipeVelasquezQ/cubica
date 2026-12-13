---
name: cubica-package
description: Build and verify the Windows executable (dist\Cubica.exe) with PyInstaller. Use when preparing a build for manual testing, screenshots or a release.
---

# cubica-package

## 1. Preconditions
- The `cubica-verify` skill passes.
- `__version__` in `src/cubica/__init__.py` is updated if this is a release.

## 2. Build
```bat
packaging\build.bat
```
The script uses `.venv` only (never the global Python), builds from `packaging\cubica.spec` and
copies `data\library.json`, `data\learned_layers.json` and `examples\templates\` next to the exe.

## 3. Verify the output
`dist\` must contain:
- `Cubica.exe`
- `library.json`, `learned_layers.json` (editable without rebuilding)
- `templates\` (project, mapping and link templates)

## 4. Launch check
1. Start `dist\Cubica.exe`; the result panel must show the number of assemblies loaded and whether
   DWG conversion (ODA File Converter) is available.
2. Open one plan from `CUBICA_SAMPLES_DIR`, run *Compute quantities*, export to a temp folder.
3. Close the app. Report the exe size and any warning from `build\cubica\warn-cubica.txt` that
   mentions a project module.

`dist\` and `build\` are git-ignored; never commit them.
