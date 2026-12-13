@echo off
REM ============================================================
REM  CUBICA - Construir la aplicacion de escritorio
REM  Genera Cubica.exe con interfaz grafica, sin consola.
REM  Se corre UNA VEZ, en un equipo con Python instalado.
REM ============================================================
setlocal
cd /d "%~dp0"

echo.
echo  ============================================
echo   CUBICA - Construir aplicacion de escritorio
echo  ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo  ERROR: Python no esta instalado o no esta en el PATH.
    goto fin
)

echo  [1/3] Instalando dependencias...
python -m pip install --upgrade pyinstaller openpyxl ezdxf
if errorlevel 1 goto fin
echo.

echo  [2/3] Compilando... (tarda varios minutos)
python -m PyInstaller ^
    --onefile ^
    --windowed ^
    --name Cubica ^
    --clean ^
    --noconfirm ^
    --icon cubica.ico ^
    --hidden-import openpyxl ^
    --hidden-import ezdxf ^
    --hidden-import ezdxf.recover ^
    --hidden-import motor ^
    --hidden-import biblioteca ^
    --hidden-import cubica ^
    --hidden-import lector ^
    --hidden-import puente ^
    --hidden-import inventario ^
    --hidden-import clasificador ^
    --hidden-import diagnostico ^
    --hidden-import especialidades ^
    --hidden-import conversor ^
    --hidden-import marca ^
    --hidden-import armador ^
    --collect-submodules ezdxf ^
    Cubica_GUI.py
if errorlevel 1 goto fin
echo.

echo  [3/3] Armando la carpeta de distribucion...
copy /Y biblioteca.json "dist\" >nul
copy /Y aprendido.json "dist\" >nul
copy /Y LEEME.md "dist\" >nul
if not exist "dist\plantillas" mkdir "dist\plantillas"
copy /Y plantillas\*.json "dist\plantillas\" >nul 2>&1

echo.
echo  ============================================
echo   LISTO
echo  ============================================
echo.
echo   La aplicacion quedo en la carpeta dist:
echo.
echo     Cubica.exe        doble clic para abrirla
echo     biblioteca.json   las tipologias, editable
echo     aprendido.json    memoria de capas
echo.
echo   Copie esa carpeta al equipo destino.
echo   No hace falta instalar Python alli.
echo.
echo   Para tenerla en el escritorio: clic derecho sobre
echo   Cubica.exe, Enviar a, Escritorio (crear acceso directo).
echo.
start "" "%~dp0dist"

:fin
echo.
pause
