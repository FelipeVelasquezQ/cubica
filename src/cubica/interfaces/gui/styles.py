"""ttk styles of the desktop application, built once from the palette in :mod:`theme`.

Naming: ``<Role>.T<Widget>``. Surfaces are ink (header), white (rail, cards) and a light grey
canvas behind the cards; amber is the only solid colour of a button (the main action).
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from cubica.interfaces.gui.theme import (
    AMBER,
    BODY,
    CANVAS,
    CAPTION,
    DIM,
    DIM_DARK,
    DISABLED_TEXT,
    GRID,
    INK,
    INK_2,
    LABEL,
    LINE,
    PAPER,
    PAPER_2,
    RED,
    RED_SOFT,
    SMALL,
    TITLE,
)

SELECTED_ROW = "#E7EDF7"


def ui_scale(widget: tk.Misc) -> float:
    """The screen's scale setting (1.0 at 96 DPI, 1.5 at 150 %), in Windows' quarter steps.

    Fonts follow the DPI by themselves because they are sized in points; sizes in pixels use this.
    """
    return max(1.0, round(widget.winfo_fpixels("1i") / 96 * 4) / 4)


def size_window(window: tk.Wm, width: int, height: int, min_width: int, min_height: int) -> None:
    """Size ``window`` for a 96-DPI layout, scaled to the screen and kept inside it."""
    scale = ui_scale(window)
    room_w, room_h = int(window.winfo_screenwidth() * 0.95), int(window.winfo_screenheight() * 0.9)
    window.minsize(min(int(min_width * scale), room_w), min(int(min_height * scale), room_h))
    window.geometry(f"{min(int(width * scale), room_w)}x{min(int(height * scale), room_h)}")


HEADING = ("Segoe UI Semibold", 16)


def apply_styles(root: tk.Misc) -> ttk.Style:
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    _surfaces(style)
    _labels(style)
    _buttons(style)
    _inputs(style)
    _tables(style, ui_scale(root))
    return style


def _surfaces(style: ttk.Style) -> None:
    style.configure("TFrame", background=CANVAS)
    style.configure("Canvas.TFrame", background=CANVAS)
    style.configure("Header.TFrame", background=INK)
    style.configure("Footer.TFrame", background=PAPER)
    style.configure("TSeparator", background=GRID)
    style.configure("TProgressbar", background=AMBER, troughcolor=GRID, borderwidth=0, thickness=3)


def _labels(style: ttk.Style) -> None:
    style.configure("TLabel", background=CANVAS, foreground=INK, font=BODY)
    style.configure("Heading.TLabel", background=CANVAS, foreground=INK, font=HEADING)
    style.configure("Dim.TLabel", background=CANVAS, foreground=DIM, font=SMALL)
    style.configure("Caption.TLabel", background=CANVAS, foreground=DIM, font=CAPTION)
    # on cards
    style.configure("CardTitle.TLabel", background=PAPER, foreground=INK, font=TITLE)
    style.configure("CardDim.TLabel", background=PAPER, foreground=DIM, font=SMALL)
    # on the ink header
    style.configure("HeaderTitle.TLabel", background=INK, foreground="white", font=LABEL)
    style.configure("HeaderNote.TLabel", background=INK, foreground=DIM_DARK, font=SMALL)
    # footer
    style.configure("Footer.TLabel", background=PAPER, foreground=DIM, font=SMALL)


def _buttons(style: ttk.Style) -> None:
    flat = {"borderwidth": 0, "relief": "flat", "focuscolor": INK}
    # main action: amber, the only solid colour of the interface
    style.configure(
        "Action.TButton",
        font=LABEL,
        padding=(16, 8),
        background=AMBER,
        foreground=INK,
        **flat,
    )
    style.map(
        "Action.TButton",
        background=[("disabled", GRID), ("active", "#F0AC3E")],
        foreground=[("disabled", DISABLED_TEXT)],
    )
    # secondary action on light surfaces
    style.configure(
        "Light.TButton",
        font=BODY,
        padding=(12, 6),
        background=PAPER,
        foreground=INK,
        bordercolor=GRID,
        lightcolor=PAPER,
        darkcolor=PAPER,
        borderwidth=1,
        relief="solid",
    )
    style.map(
        "Light.TButton",
        background=[("disabled", PAPER), ("active", PAPER_2)],
        foreground=[("disabled", DISABLED_TEXT)],
    )
    style.configure("TButton", font=BODY, padding=(12, 6))
    # the chosen option of a group (filters, decisions): solid ink
    style.configure(
        "Chosen.TButton", font=BODY, padding=(12, 6), background=INK, foreground="white", **flat
    )
    style.map(
        "Chosen.TButton",
        background=[("disabled", GRID), ("active", INK_2)],
        foreground=[("disabled", DISABLED_TEXT)],
    )
    # secondary action on the ink header
    style.configure(
        "Ghost.TButton",
        font=BODY,
        padding=(14, 7),
        background=INK,
        foreground="white",
        bordercolor=LINE,
        lightcolor=INK,
        darkcolor=INK,
        borderwidth=1,
        relief="solid",
    )
    style.map(
        "Ghost.TButton",
        background=[("disabled", INK), ("active", INK_2)],
        foreground=[("disabled", DIM)],
    )
    # a link inside a card
    style.configure(
        "Link.TButton",
        font=(BODY[0], SMALL[1], "underline"),
        padding=(0, 2),
        background=PAPER,
        foreground=LINE,
        **flat,
    )
    style.map("Link.TButton", background=[("active", PAPER)], foreground=[("active", INK)])


def _inputs(style: ttk.Style) -> None:
    style.configure("TEntry", padding=(6, 4), fieldbackground=PAPER, bordercolor=GRID)
    style.configure("Value.TEntry", padding=(8, 4), fieldbackground=PAPER, bordercolor=GRID)
    style.configure(
        "Invalid.TEntry", padding=(8, 4), fieldbackground=RED_SOFT, bordercolor=RED, lightcolor=RED
    )
    style.configure("TCombobox", padding=(6, 3))
    style.configure("Card.TCheckbutton", background=PAPER, foreground=INK, font=SMALL)
    style.configure("Card.TRadiobutton", background=PAPER, foreground=INK, font=SMALL)


def _tables(style: ttk.Style, scale: float) -> None:
    style.configure(
        "Table.Treeview",
        font=SMALL,
        rowheight=int(30 * scale),
        background=PAPER,
        fieldbackground=PAPER,
        foreground=INK,
        bordercolor=GRID,
        borderwidth=0,
    )
    style.map(
        "Table.Treeview",
        background=[("selected", SELECTED_ROW)],
        foreground=[("selected", INK)],
    )
    style.configure(
        "Table.Treeview.Heading",
        font=CAPTION,
        background=PAPER_2,
        foreground=DIM,
        relief="flat",
        borderwidth=0,
        padding=(8, 6),
    )
    style.map("Table.Treeview.Heading", background=[("active", PAPER_2)])
    style.configure(
        "Small.Treeview",
        font=SMALL,
        rowheight=int(24 * scale),
        background=PAPER,
        fieldbackground=PAPER,
    )
    style.map(
        "Small.Treeview", background=[("selected", SELECTED_ROW)], foreground=[("selected", INK)]
    )
    style.configure(
        "Small.Treeview.Heading", font=CAPTION, background=PAPER_2, foreground=DIM, relief="flat"
    )
