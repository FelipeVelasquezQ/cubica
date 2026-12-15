"""What every view of the main window has: a title for the header, a refresh and a busy state."""

from __future__ import annotations

import tkinter as tk
from typing import TYPE_CHECKING

from cubica.interfaces.gui.theme import CANVAS

if TYPE_CHECKING:
    from cubica.interfaces.gui.app import CubicaApp


class View(tk.Frame):
    """One step of the work. Views read the application's state and call its actions; they
    never run a service themselves."""

    title = ""

    def __init__(self, parent: tk.Misc, app: CubicaApp) -> None:
        super().__init__(parent, bg=CANVAS)
        self.app = app

    def subtitle(self) -> str:
        return ""

    def refresh(self) -> None:
        """Show the application's current state."""

    def set_busy(self, busy: bool) -> None:
        """Disable the view's actions while a worker runs."""
