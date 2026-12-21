"""Open the window in Spanish on the demo plans, visit every step and the 3D model, and print
as JSON every text the window asked the catalogue for and the catalogue did not cover.

Run in its own process by ``test_gui_language.py``: Tk cannot reliably host a second window in
the process of the other GUI tests. Exit code 3 means no display.
"""

from __future__ import annotations

import dataclasses
import json
import sys
import time
import tkinter as tk
from pathlib import Path

from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.translation import Catalogue
from cubica.infrastructure.dxf.demo_plans import write_demo_plans
from cubica.infrastructure.locales import load_catalogue
from cubica.interfaces.language import use

asked: set[str] = set()


class Recording(Catalogue):
    def __call__(self, text: str) -> str:
        if not self.covers(text):
            asked.add(text)
        return super().__call__(text)


def main(folder: Path) -> int:
    spanish = load_catalogue("es")
    use(Recording(**{f.name: getattr(spanish, f.name) for f in dataclasses.fields(Catalogue)}))
    from cubica.interfaces.gui.app import CubicaApp

    try:
        app = CubicaApp()
    except tk.TclError:
        return 3
    app.withdraw()

    def idle() -> None:
        app.update()
        while app.busy:
            app.update()
            time.sleep(0.02)
        app.update()

    app._add_plans([str(p) for p in write_demo_plans(folder)])
    idle()
    for view in ("plans", "layers", "values"):
        app.show_view(view)
        app.update()
    app.assumptions = {key: a.value for key, a in ASSUMPTIONS.items()}
    app.compute()
    idle()
    app.show_view("quantities")
    app.show_model()
    idle()
    app.destroy()
    print(json.dumps(sorted(asked), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
