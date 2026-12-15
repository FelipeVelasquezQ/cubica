"""Visual identity of the desktop application.

The logo is an isometric cube drawn the way it would be drawn on a plan: three faces in
projection, no perspective, with the inner edge visible, and a dimension line - what sets the
cube apart is that it is measured. The palette starts from drawing paper: white background, grid
grey and construction-line blue. The accent is an annotation amber, the colour used to mark what
must be reviewed.
"""

from __future__ import annotations

import math

# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------
INK = "#12203A"  # very dark blue: side panel and cube faces
INK_2 = "#1B2E4F"  # one step lighter: relief inside the panel
LINE = "#2C4770"  # construction-line blue
FACE = "#5B84C4"  # top face of the cube, the one receiving light
DIM = "#7C8BA1"  # dimension grey: secondary text on light background
DIM_DARK = "#8FA2BF"  # dimension grey on the dark panel
GRID = "#E4E8EF"  # grid grey: borders and separators
GRID_DARK = "#2A3C5C"  # grid on dark background
PAPER = "#FFFFFF"  # work area background
PAPER_2 = "#F7F9FC"  # light block background
AMBER = "#E09B2D"  # accent: what needs review
GREEN = "#3FA96B"  # confirmed
RED = "#D9584A"  # error
# tints and darker tones for text and chips on light backgrounds
CANVAS = "#F3F5F9"  # background behind the cards of a view
AMBER_DARK = "#A86A10"  # amber text: assumed values, points to review
AMBER_SOFT = "#FCF3E3"  # amber chip and highlighted row
GREEN_DARK = "#2E7D50"  # green text: measured, confirmed
GREEN_SOFT = "#E8F5EE"
RED_DARK = "#B23A2E"  # red text: errors, possible double counts
RED_SOFT = "#FBEDEB"

# --------------------------------------------------------------------------
# Typography: Segoe UI for the interface (system font, nothing to install) and Consolas for
# tabular data, because quantities must line up.
# --------------------------------------------------------------------------
DISPLAY = ("Segoe UI Semibold", 24)
TITLE = ("Segoe UI Semibold", 13)
BODY = ("Segoe UI", 11)
SMALL = ("Segoe UI", 10)
DATA = ("Consolas", 11)
LABEL = ("Segoe UI Semibold", 10)  # card titles, emphasised table cells
CAPTION = ("Segoe UI Semibold", 8)  # upper-case section captions
FIGURE = ("Segoe UI Semibold", 20)  # the number of a KPI tile


def draw_logo(
    canvas,
    x,
    y,
    side=26,
    ink=INK,
    line=LINE,
    top_face=None,
    background=None,
    dimensions=True,
    amber=AMBER,
    grid=None,
) -> None:
    """Draw the isometric cube on a Tkinter canvas.

    ``(x, y)`` is the top vertex. Standard isometric projection: 30 degrees over the horizontal,
    so the horizontal offset is ``side*cos(30)`` and the vertical one ``side/2``.
    """
    dx = side * math.cos(math.radians(30))
    dy = side / 2
    top_colour = top_face or FACE

    # background grid: the cube sits on the drawing grid
    if grid:
        pitch = side * 0.9
        for i in range(-2, 3):
            canvas.create_line(
                x - dx * 1.9, y + dy + i * pitch, x + dx * 1.9, y + dy + i * pitch, fill=grid
            )
            canvas.create_line(
                x + i * pitch, y - dy * 0.9, x + i * pitch, y + side * 2.3, fill=grid
            )

    top = (x, y)
    left = (x - dx, y + dy)
    right = (x + dx, y + dy)
    centre = (x, y + side)
    left_low = (x - dx, y + dy + side)
    right_low = (x + dx, y + dy + side)
    bottom = (x, y + side * 2)

    canvas.create_polygon(*top, *right, *centre, *left, fill=top_colour, outline=top_colour)
    canvas.create_polygon(*left, *centre, *bottom, *left_low, fill=line, outline=line)
    canvas.create_polygon(*centre, *right, *right_low, *bottom, fill=ink, outline=ink)
    edge = background or PAPER
    for a, b in ((top, centre), (left, centre), (right, centre), (centre, bottom)):
        canvas.create_line(*a, *b, fill=edge, width=1)

    if not dimensions:
        return
    gap = side * 0.55
    x1 = x + dx + gap
    canvas.create_line(x + dx + 3, y + dy, x1 + 4, y + dy, fill=amber)
    canvas.create_line(x + dx + 3, y + dy + side, x1 + 4, y + dy + side, fill=amber)
    canvas.create_line(x1, y + dy + 3, x1, y + dy + side - 3, fill=amber)
    for yy, sign in ((y + dy, 1), (y + dy + side, -1)):
        canvas.create_polygon(
            x1, yy, x1 - 2.5, yy + 5 * sign, x1 + 2.5, yy + 5 * sign, fill=amber, outline=amber
        )
