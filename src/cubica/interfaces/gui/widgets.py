"""Small widgets shared by the views: cards, KPI tiles, step buttons, tables, scrolled areas."""

from __future__ import annotations

import sys
import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import font as tkfont
from tkinter import ttk

from cubica.interfaces.gui.styles import ui_scale
from cubica.interfaces.gui.theme import (
    AMBER,
    AMBER_DARK,
    AMBER_SOFT,
    CANVAS,
    CAPTION,
    DATA,
    DIM,
    FIGURE,
    GREEN,
    GREEN_DARK,
    GRID,
    INK,
    INK_2,
    LABEL,
    LINE,
    PAPER,
    RED_DARK,
    SMALL,
)
from cubica.interfaces.language import t

TONES = {"": INK, "warn": AMBER_DARK, "bad": RED_DARK, "ok": GREEN_DARK}


def card(parent: tk.Misc, padding: int = 16) -> tk.Frame:
    """A white panel with a grey border; children go inside with ``padding`` around them."""
    frame = tk.Frame(
        parent, bg=PAPER, highlightthickness=1, highlightbackground=GRID, highlightcolor=GRID
    )
    frame.configure(padx=padding, pady=padding)
    return frame


class KpiTile(tk.Frame):
    """A number with a caption and an optional note (a delta, a warning)."""

    def __init__(self, parent: tk.Misc, caption: str) -> None:
        super().__init__(
            parent, bg=PAPER, highlightthickness=1, highlightbackground=GRID, highlightcolor=GRID
        )
        self.configure(padx=16, pady=12)
        self.figure = tk.Label(self, bg=PAPER, fg=INK, font=FIGURE, anchor="w")
        self.figure.pack(fill="x")
        self.caption = tk.Label(self, text=t(caption), bg=PAPER, fg=DIM, font=SMALL, anchor="w")
        self.caption.pack(fill="x")
        self.note = tk.Label(self, bg=PAPER, fg=DIM, font=SMALL, anchor="w")

    def set(self, figure: str, tone: str = "", caption: str | None = None, note: str = "") -> None:
        self.figure.config(text=figure, fg=TONES[tone])
        if caption is not None:
            self.caption.config(text=t(caption))
        self.note.config(text=t(note), fg=TONES["warn"] if note.startswith(("+", "-")) else DIM)
        if note:
            self.note.pack(fill="x")
        else:
            self.note.pack_forget()


class StepButton(tk.Frame):
    """One step of the rail: a numbered badge (a tick when done) and a name with a note."""

    BADGE = 22

    def __init__(self, parent: tk.Misc, number: int, text: str, command: Callable[[], None]):
        super().__init__(parent, bg=PAPER, cursor="hand2", padx=10, pady=7)
        self.number, self.text, self.command = number, t(text), command
        self.badge = tk.Canvas(
            self, width=self.BADGE, height=self.BADGE, bg=PAPER, highlightthickness=0
        )
        self.badge.pack(side="left", anchor="n")
        self.texts = tk.Frame(self, bg=PAPER)
        self.texts.pack(side="left", fill="x", padx=(10, 0))
        self.label = tk.Label(self.texts, bg=PAPER, fg=INK, font=("Segoe UI", 11), anchor="w")
        self.label.pack(anchor="w")
        self.note = tk.Label(self.texts, bg=PAPER, fg=AMBER_DARK, font=SMALL, anchor="w")
        for widget in (self, self.badge, self.texts, self.label, self.note):
            widget.bind("<Button-1>", lambda _e: self.command())
        self.state, self.current = "todo", False
        self.set()

    def set(self, state: str | None = None, note: str | None = None, current: bool | None = None):
        """``state``: todo, attention or done; ``current``: the view on screen."""
        self.state = state or self.state
        self.current = self.current if current is None else current
        if note is not None:
            self.note.config(text=t(note))
            if note:
                self.note.pack(anchor="w")
            else:
                self.note.pack_forget()
        background = "#E7EDF7" if self.current else PAPER
        for widget in (self, self.badge, self.texts, self.label, self.note):
            widget.config(bg=background)
        font = ("Segoe UI Semibold", 11) if self.current else ("Segoe UI", 11)
        self.label.config(text=self.text, font=font)
        self._draw_badge()

    def _draw_badge(self) -> None:
        c, size = self.badge, self.BADGE
        c.delete("all")
        if self.state == "done" and not self.current:
            c.create_oval(1, 1, size - 1, size - 1, fill=GREEN, outline=GREEN)
            c.create_line(7, 11, 10, 14, 16, 8, fill="white", width=2)
            return
        fill, outline, text = {
            "attention": (AMBER_SOFT, AMBER, AMBER_DARK),
            "todo": (PAPER, GRID, DIM),
        }.get(self.state, (PAPER, GRID, DIM))
        if self.current:
            fill, outline, text = INK, INK, "white"
        c.create_oval(1, 1, size - 1, size - 1, fill=fill, outline=outline)
        c.create_text(size / 2, size / 2, text=str(self.number), fill=text, font=CAPTION)


def fit_column(
    tree: ttk.Treeview, column: str, texts: Sequence[str], minimum: int, maximum: int
) -> None:
    """Widen ``column`` to its longest text, between ``minimum`` and ``maximum`` pixels, so
    layer names are read whole. Measured in the table font (``SMALL``)."""
    measure = tkfont.Font(root=tree, font=SMALL).measure
    indent = 36 if column == "#0" else 16  # the tree column also holds the open/close sign
    scale = ui_scale(tree)
    width = max([int(minimum * scale), *(measure(text) + indent for text in texts)])
    tree.column(column, width=min(width, int(maximum * scale)))


def table(
    parent: tk.Misc,
    columns: Sequence[tuple[str, str, int, str]],
    height: int = 10,
    style: str = "Table.Treeview",
    tree_heading: tuple[str, int] | None = None,
) -> ttk.Treeview:
    """A Treeview with a vertical scroll bar, packed in ``parent``.

    ``columns`` are ``(id, heading, width, anchor)``. With ``tree_heading`` the first column is
    the tree column (for grouped rows), otherwise it is hidden.
    """
    frame = tk.Frame(parent, bg=PAPER)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(
        frame,
        columns=[c[0] for c in columns],
        show="tree headings" if tree_heading else "headings",
        height=height,
        style=style,
    )
    scale = ui_scale(tree)
    if tree_heading:
        tree.heading("#0", text=t(tree_heading[0]).upper(), anchor="w")
        tree.column("#0", width=int(tree_heading[1] * scale), stretch=False)
    for key, heading, width, anchor in columns:
        tree.heading(key, text=t(heading).upper(), anchor=anchor)
        tree.column(key, width=int(width * scale), anchor=anchor, stretch=anchor == "w")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="left", fill="y")
    return tree


def report_text(parent: tk.Misc) -> tk.Text:
    """A read-only looking text area for reports, with both scroll bars: report lines are wide
    and must not be cut at the window's edge."""
    frame = tk.Frame(parent, bg=PAPER, highlightthickness=1, highlightbackground=GRID)
    frame.pack(fill="both", expand=True)
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    text = tk.Text(
        frame,
        wrap="none",
        font=DATA,
        bg=PAPER,
        fg=INK,
        relief="flat",
        highlightthickness=0,
        padx=18,
        pady=14,
        insertbackground=INK,
        spacing1=1,
    )
    down = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    across = ttk.Scrollbar(frame, orient="horizontal", command=text.xview)
    text.configure(yscrollcommand=down.set, xscrollcommand=across.set)
    text.grid(row=0, column=0, sticky="nsew")
    down.grid(row=0, column=1, sticky="ns")
    across.grid(row=1, column=0, sticky="ew")
    text.tag_config("title", foreground=INK, font=("Segoe UI Semibold", 14))
    text.tag_config("ok", foreground=GREEN_DARK, font=(DATA[0], DATA[1], "bold"))
    text.tag_config("bad", foreground=RED_DARK, font=(DATA[0], DATA[1], "bold"))
    text.tag_config("warn", foreground=AMBER_DARK, font=(DATA[0], DATA[1], "bold"))
    text.tag_config("faint", foreground=DIM)
    return text


class ScrolledFrame(tk.Frame):
    """A vertically scrolled area: put children in ``self.inner``."""

    def __init__(self, parent: tk.Misc, background: str = CANVAS) -> None:
        super().__init__(parent, bg=background)
        self.canvas = tk.Canvas(self, bg=background, highlightthickness=0)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=background)
        window = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.inner.bind(
            "<Configure>", lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(window, width=e.width))
        for widget in (self.canvas, self.inner):
            widget.bind("<Enter>", lambda _e: self._wheel(True))
            widget.bind("<Leave>", lambda _e: self._wheel(False))

    def _wheel(self, on: bool) -> None:
        if not on:
            self.canvas.unbind_all("<MouseWheel>")
            self.canvas.unbind_all("<Button-4>")
            self.canvas.unbind_all("<Button-5>")
            return
        step = 1 if sys.platform.startswith("linux") else 120
        self.canvas.bind_all(
            "<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / step), "units")
        )
        self.canvas.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-3, "units"))
        self.canvas.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(3, "units"))


class ChipRow(tk.Frame):
    """A row of values to choose one from: the default is ringed, the chosen one is amber."""

    def __init__(
        self,
        parent: tk.Misc,
        values: Sequence[float],
        default: float,
        chosen: float,
        command: Callable[[float], None],
        background: str = INK,
    ) -> None:
        super().__init__(parent, bg=background)
        self.chips: dict[float, tk.Label] = {}
        self.default, self.command = default, command
        for value in values:
            chip = tk.Label(
                self,
                text=f"{value:.2f}",
                font=DATA,
                padx=12,
                pady=6,
                cursor="hand2",
                highlightthickness=1,
            )
            chip.pack(side="left", padx=(0, 6))
            chip.bind("<Button-1>", lambda _e, v=value: self.command(v))
            self.chips[value] = chip
        self.choose(chosen)

    def choose(self, chosen: float) -> None:
        for value, chip in self.chips.items():
            on = abs(value - chosen) < 1e-9
            ring = "white" if abs(value - self.default) < 1e-9 else LINE
            chip.config(
                bg=AMBER if on else INK_2,
                fg=INK if on else "white",
                highlightbackground=AMBER if on else ring,
                highlightcolor=ring,
            )


def caption(parent: tk.Misc, text: str, background: str = PAPER) -> tk.Label:
    """An upper-case section caption."""
    return tk.Label(parent, text=t(text).upper(), bg=background, fg=DIM, font=CAPTION, anchor="w")


def elide(text: str, width: int, font: tuple = LABEL, root: tk.Misc | None = None) -> str:
    """``text`` shortened in the middle to fit ``width`` pixels, keeping its end (a file name
    keeps its extension) instead of breaking it inside a word."""
    measure = tkfont.Font(root=root, font=font).measure
    if measure(text) <= width:
        return text
    for keep in range(len(text) - 1, 1, -1):
        tail = (keep + 1) // 2
        candidate = text[: keep - tail] + "…" + text[-tail:]
        if measure(candidate) <= width:
            return candidate
    return "…"


def strong(parent: tk.Misc, text: str = "", background: str = PAPER, **options) -> tk.Label:
    return tk.Label(parent, text=t(text), bg=background, fg=INK, font=LABEL, anchor="w", **options)
