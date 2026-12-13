"""Entry script for the packaged executable (PyInstaller needs a script, not a module)."""

from cubica.interfaces.gui.app import main

if __name__ == "__main__":
    main()
