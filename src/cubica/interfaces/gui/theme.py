"""Visual identity of the desktop application.

The logo is an isometric cube drawn the way it would be drawn on a plan: three faces in
projection, no perspective, with the inner edge visible, and a dimension line - what sets the
cube apart is that it is measured. The palette starts from drawing paper: white background, grid
grey and construction-line blue. The accent is an annotation amber, the colour used to mark what
must be reviewed.
"""

from __future__ import annotations

import math

# Palette
INK = "#12203A"  # very dark blue: side panel and cube faces
INK_2 = "#1B2E4F"  # one step lighter: relief inside the panel
LINE = "#2C4770"  # construction-line blue
FACE = "#5B84C4"  # top face of the cube, the one receiving light
DIM = "#7C8BA1"  # dimension grey: secondary text on light background
DIM_DARK = "#8FA2BF"  # dimension grey on the dark panel
DISABLED_TEXT = "#56657C"  # text of a disabled button: 4.8:1 on GRID, still readable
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

# Typography: Segoe UI for the interface (system font, nothing to install) and Consolas for
# tabular data, because quantities must line up.
DISPLAY = ("Segoe UI Semibold", 24)
TITLE = ("Segoe UI Semibold", 13)
BODY = ("Segoe UI", 11)
SMALL = ("Segoe UI", 10)
DATA = ("Consolas", 11)
LABEL = ("Segoe UI Semibold", 10)  # card titles, emphasised table cells
CAPTION = ("Segoe UI Semibold", 8)  # upper-case section captions
FIGURE = ("Segoe UI Semibold", 20)  # the number of a KPI tile


# Brand mark colours: top, left and right faces, then the dimension line.
MARK_ON_PAPER = (FACE, LINE, INK, AMBER)
MARK_ON_INK = ("#9DBBEA", FACE, LINE, "#F0B04A")


def draw_logo(canvas, x, y, side=26, colours=MARK_ON_PAPER, dimension=True) -> None:
    """Draw the brand mark on a Tkinter canvas, centred on the cube's middle vertex ``(x, y)``.

    An isometric cube of edge ``side`` (30 degrees over the horizontal) whose three faces are
    shrunk towards their own centres, leaving thin gaps, and an amber dimension line with
    45-degree ticks at its right. Same geometry as the SVG marks in ``packaging/assets``.
    """
    w = side * math.cos(math.radians(30))  # half the cube's width
    h = side / 2
    faces = (
        ((0, -side), (w, -h), (0, 0), (-w, -h)),  # top
        ((-w, -h), (0, 0), (0, side), (-w, h)),  # left
        ((0, 0), (w, -h), (w, h), (0, side)),  # right
    )
    inradius = side * math.sin(math.radians(60)) / 2
    shrink = (inradius - side * 0.04) / inradius  # gap between faces: 8 % of the edge
    for face, colour in zip(faces, colours[:3], strict=True):
        fx = sum(px for px, _ in face) / 4
        fy = sum(py for _, py in face) / 4
        points = []
        for px, py in face:
            points += [x + fx + (px - fx) * shrink, y + fy + (py - fy) * shrink]
        canvas.create_polygon(*points, fill=colour, outline=colour)

    if not dimension:
        return
    width = max(1, round(side * 0.065))
    line_x = x + w + side * 0.275
    low, high = y - h + side * 0.04, y + h - side * 0.04
    tick = side * 0.105
    stroke = {"fill": colours[3], "width": width, "capstyle": "round"}
    canvas.create_line(line_x, low - side * 0.075, line_x, high + side * 0.075, **stroke)
    for end in (low, high):  # 45-degree architectural ticks
        canvas.create_line(line_x - tick, end + tick, line_x + tick, end - tick, **stroke)
