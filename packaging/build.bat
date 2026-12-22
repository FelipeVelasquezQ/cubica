@echo off
REM CUBICA - build the desktop application (dist\Cubica.exe)
REM Uses the project's virtual environment (.venv); run from anywhere.
setlocal
cd /d "%~dp0.."

set PY=.venv\Scripts\python.exe
if not exist "%PY%" (
    echo  ERROR: .venv not found. Create it first:
    echo      py -V:3.12 -m venv .venv
    echo      .venv\Scripts\python -m pip install -e .[dev]
    exit /b 1
)

echo  [1/3] Checking the assembly library...
"%PY%" -m cubica validate >nul
if errorlevel 1 (
    echo  ERROR: data\library.json has problems. Run: %PY% -m cubica validate
    exit /b 1
)

echo  [2/3] Building Cubica.exe (this takes a few minutes)...
"%PY%" -m PyInstaller --clean --noconfirm --distpath dist --workpath build packaging\cubica.spec
if errorlevel 1 exit /b 1

echo  [3/3] Copying the editable data next to the executable...
copy /Y data\library.json dist\ >nul
if not exist dist\locales mkdir dist\locales
copy /Y data\locales\*.json dist\locales\ >nul
REM the layer memory belongs to the user: never overwrite it on a rebuild
if not exist dist\learned_layers.json copy data\learned_layers.json dist\ >nul
if not exist dist\templates mkdir dist\templates
copy /Y examples\templates\*.json dist\templates\ >nul
copy /Y examples\example_project.json dist\templates\ >nul
copy /Y LICENSE dist\LICENSE.txt >nul

echo.
echo  Done. dist\ contains:
echo      Cubica.exe            the application (double click)
echo      library.json          assemblies (editable, no rebuild needed)
echo      learned_layers.json   layer memory
echo      locales\             language catalogues (es.json: Spanish)
echo      templates\            example project, mapping and link files
echo      LICENSE.txt           MIT license
endlocal
