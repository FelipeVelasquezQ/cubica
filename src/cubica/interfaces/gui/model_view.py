"""The quantity model window: a plan's take-off drawn in 3D and linked to its line items.

Click an element to see what came from the plan, which values were assumed and the line items it
feeds. The view is isometric (no perspective, like a drawing) and turns in 45 degree steps; the
solids are drawn back to front on a Tk canvas, so it needs no graphics library.
"""

from __future__ import annotations

import math
import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from cubica.domain.model3d import QuantityModel, Solid
from cubica.domain.models import LayerClassification, LineItem, Point
from cubica.domain.tables import ASSUMPTIONS
from cubica.infrastructure.dxf.geometry import path_length
from cubica.interfaces.gui.theme import (
    AMBER,
    BODY,
    DATA,
    DIM,
    DIM_DARK,
    GRID,
    GRID_DARK,
    INK,
    PAPER,
    PAPER_2,
    SMALL,
    TITLE,
)
from cubica.services.classification import CONFIDENT_SCORE

MATERIAL_COLOURS = {
    "concrete": "#A9B6C8",
    "block": "#C98A64",
    "steel": "#6F95D0",
    "earth": "#6A5640",
}
PLAN_COLOUR = "#E6ECF5"  # a footprint drawn on the plan
LEGEND = {
    "material": [(c, name) for name, c in MATERIAL_COLOURS.items()],
    "origin": [
        (PLAN_COLOUR, "outline drawn on the plan"),
        ("#E3C38E", "line on the plan, width assumed"),
        (AMBER, "assumed: heights, widths, pedestals"),
    ],
}
DIMMED = 0.72  # how far the elements outside the selection fade into the background
ROTATE_STEP = 45
FIT_MARGIN = 40
GROUND_TOLERANCE_M = 0.001


# --------------------------------------------------------------------------
# Projection: an isometric view turned by an azimuth, drawn back to front
# --------------------------------------------------------------------------

COS30 = math.cos(math.radians(30))


@dataclass(frozen=True)
class Face:
    solid: int  # index in the model's solids
    points: tuple[Point, ...]  # view coordinates in metres; y grows down the screen
    kind: str  # top | side | floor (an excavation's bottom) | wall (an excavation's far wall)
    light: float  # 1 = full light


def view_point(u: float, v: float, z: float) -> Point:
    """Isometric view of a plan point: the viewer looks from -u, -v, down at 30 degrees."""
    return (u - v) * COS30, -(u + v) * 0.5 - z


def turned(azimuth: float):
    """The plan rotation of the view, as a function of a plan point."""
    cos, sin = math.cos(math.radians(azimuth)), math.sin(math.radians(azimuth))
    return lambda p: (p[0] * cos - p[1] * sin, p[0] * sin + p[1] * cos)


def project(solids: tuple[Solid, ...], azimuth: float = 0.0) -> list[Face]:
    """Visible faces of ``solids`` in drawing order (back to front) for a view turned by
    ``azimuth`` degrees. Excavations come first: they are openings that solids stand in."""
    plan = turned(azimuth)
    rings = [[plan(p) for p in s.footprint] for s in solids]

    def depth(i: int) -> float:  # the farther from the viewer, the larger
        return sum(u + v for u, v in rings[i]) / len(rings[i])

    def level(s: Solid) -> int:
        # back to front alone fails for a large slab, whose centre can lie behind a wall that
        # stands in front of it: draw by levels first (pits, below ground, slabs, the rest)
        if s.hollow:
            return 0
        if s.z1 <= GROUND_TOLERANCE_M:
            return 1
        return 2 if s.concept == "slab" else 3

    order = sorted(range(len(solids)), key=lambda i: (level(solids[i]), -depth(i), solids[i].z0))
    faces: list[Face] = []
    for i in order:
        s, ring = solids[i], rings[i]
        for j, a in enumerate(ring):
            b = ring[(j + 1) % len(ring)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = path_length([a, b], closed=False)
            if not length:
                continue
            # on a counter-clockwise ring the outward normal is (dy, -dx): the side faces the
            # viewer when dx - dy > 0; an excavation shows the inside of its far walls instead
            quad = (
                view_point(*a, s.z0),
                view_point(*b, s.z0),
                view_point(*b, s.z1),
                view_point(*a, s.z1),
            )
            lit = max(0.0, -dy / length)  # light comes from the -v side
            if s.hollow and dx - dy < 0:
                faces.append(Face(i, quad, "wall", 0.7 + 0.25 * max(0.0, dy / length)))
            elif not s.hollow and dx - dy > 0:
                faces.append(Face(i, quad, "side", 0.58 + 0.27 * lit))
        if s.hollow:
            faces.append(Face(i, tuple(view_point(*p, s.z0) for p in ring), "floor", 0.55))
        else:
            faces.append(Face(i, tuple(view_point(*p, s.z1) for p in ring), "top", 1.0))
    return faces


def _rgb(colour: str) -> tuple[int, int, int]:
    return int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)


def mix(a: str, b: str, t: float) -> str:
    """``a`` moved a fraction ``t`` towards ``b``."""
    return "#" + "".join(
        f"{round(x + (y - x) * t):02x}" for x, y in zip(_rgb(a), _rgb(b), strict=True)
    )


def shade(colour: str, light: float) -> str:
    return "#" + "".join(f"{min(255, round(x * light)):02x}" for x in _rgb(colour))


def face_colour(solid: Solid, face: Face, mode: str) -> str:
    """Material mode colours by what is built; origin mode by where each dimension comes from:
    a top face shows the footprint's source, a side face its height (always assumed)."""
    if mode == "material":
        base = MATERIAL_COLOURS.get(solid.material, PLAN_COLOUR)
    elif solid.hollow:
        base = mix(AMBER, INK, 0.45)
    elif face.kind == "top":
        base = {"plan": PLAN_COLOUR, "line": LEGEND["origin"][1][0]}.get(solid.source, AMBER)
    else:
        base = AMBER
    return shade(base, face.light)


# --------------------------------------------------------------------------
# Window
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanModel:
    """What the window shows for one plan."""

    name: str
    model: QuantityModel
    layers: tuple[LayerClassification, ...]
    items: tuple[LineItem, ...]


class ModelWindow(tk.Toplevel):
    def __init__(
        self,
        master: tk.Misc,
        plans: list[PlanModel],
        values: dict[str, float],
        user_values: set[str],
    ) -> None:
        super().__init__(master)
        self.title("3D quantity model")
        self.configure(bg=PAPER)
        self.geometry("1180x760")
        self.minsize(900, 600)
        self.plans = plans
        self.values = values
        self.user_values = user_values
        self.plan = plans[0]
        self.azimuth = 0
        self.mode = tk.StringVar(value="material")
        self.show_slabs = tk.BooleanVar(value=True)
        self.selected: str | None = None
        self._faces: list[Face] = []
        self._items: dict[int, int] = {}  # canvas item -> face index
        self._scale, self._offset = 1.0, (0.0, 0.0)
        self._view_box = (0.0, 0.0, 1.0, 1.0)
        self._auto_fit = True
        self._press: tuple[int, int] | None = None
        self._dragged = False
        self._build()
        self.show_plan(0)

    # ------------------------------------------------------------------
    def _build(self) -> None:
        style = ttk.Style(self)
        style.configure("Model.TRadiobutton", background=PAPER, foreground=INK, font=SMALL)
        style.configure("Model.Treeview", font=SMALL, rowheight=22)
        style.configure("Model.Treeview.Heading", font=SMALL)
        style.configure("Model.TLabel", background=PAPER_2, foreground=INK, font=SMALL)
        style.configure("ModelTitle.TLabel", background=PAPER_2, foreground=INK, font=TITLE)
        style.configure(
            "ModelSection.TLabel", background=PAPER_2, foreground=DIM, font=("Segoe UI Semibold", 9)
        )
        style.configure("ModelPanel.TFrame", background=PAPER_2)

        bar = ttk.Frame(self, padding=(14, 10))
        bar.pack(fill="x")
        ttk.Label(bar, text="Plan", font=SMALL).pack(side="left")
        self.plan_box = ttk.Combobox(
            bar, values=[p.name for p in self.plans], state="readonly", width=28, font=SMALL
        )
        self.plan_box.set(self.plan.name)
        # by position: two plans may share a file name (taken from different folders)
        self.plan_box.bind(
            "<<ComboboxSelected>>", lambda _e: self.show_plan(self.plan_box.current())
        )
        self.plan_box.pack(side="left", padx=(6, 18))
        for text, step in (("⟲ Turn", -ROTATE_STEP), ("Turn ⟳", ROTATE_STEP)):
            ttk.Button(
                bar, text=text, style="Light.TButton", command=lambda s=step: self.rotate(s)
            ).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Fit", style="Light.TButton", command=self.fit).pack(
            side="left", padx=(0, 18)
        )
        for text, value in (("Material", "material"), ("Plan or assumed", "origin")):
            ttk.Radiobutton(
                bar,
                text=text,
                value=value,
                variable=self.mode,
                style="Model.TRadiobutton",
                command=self.recolour,
            ).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(
            bar,
            text="Slabs",
            variable=self.show_slabs,
            style="Model.TRadiobutton",
            command=self._show_slabs,
        ).pack(side="left", padx=(8, 0))

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        panel = ttk.Frame(body, style="ModelPanel.TFrame", width=360, padding=(18, 14))
        panel.pack(side="right", fill="y")
        panel.pack_propagate(False)
        self.canvas = tk.Canvas(body, bg=INK, highlightthickness=0, cursor="hand2")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind(
            "<MouseWheel>", lambda e: self.zoom(1.15 if e.delta > 0 else 1 / 1.15, e.x, e.y)
        )
        self.canvas.bind("<Button-4>", lambda e: self.zoom(1.15, e.x, e.y))
        self.canvas.bind("<Button-5>", lambda e: self.zoom(1 / 1.15, e.x, e.y))
        self.canvas.bind("<Configure>", lambda _e: self._auto_fit and self.fit())
        self.bind("<Left>", lambda _e: self.rotate(-ROTATE_STEP))
        self.bind("<Right>", lambda _e: self.rotate(ROTATE_STEP))
        self.bind("<Escape>", lambda _e: self.select_layer(None))

        self.layer_title = ttk.Label(panel, style="ModelTitle.TLabel", wraplength=320)
        self.layer_title.pack(anchor="w")
        self.layer_info = ttk.Label(panel, style="Model.TLabel", wraplength=320, foreground=DIM)
        self.layer_info.pack(anchor="w", pady=(2, 10))
        ttk.Label(panel, text="FROM THE PLAN", style="ModelSection.TLabel").pack(anchor="w")
        self.from_plan = ttk.Label(panel, style="Model.TLabel", wraplength=320, font=DATA)
        self.from_plan.pack(anchor="w", pady=(2, 10))
        ttk.Label(panel, text="ASSUMED", style="ModelSection.TLabel").pack(anchor="w")
        self.assumed = ttk.Label(panel, style="Model.TLabel", wraplength=320)
        self.assumed.pack(anchor="w", pady=(2, 10))
        ttk.Label(panel, text="LINE ITEMS", style="ModelSection.TLabel").pack(anchor="w")
        table_row = ttk.Frame(panel, style="ModelPanel.TFrame")
        table_row.pack(fill="x", pady=(4, 12))
        self.table = ttk.Treeview(
            table_row, columns=("unit", "qty"), height=7, style="Model.Treeview", selectmode="none"
        )
        self.table.heading("#0", text="Description", anchor="w")
        self.table.heading("unit", text="Unit")
        self.table.heading("qty", text="Quantity", anchor="e")
        self.table.column("#0", width=190)
        self.table.column("unit", width=40, anchor="center")
        self.table.column("qty", width=80, anchor="e")
        self.table.tag_configure("assumed", foreground="#A86A10")
        scroll = ttk.Scrollbar(table_row, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side="left", fill="x", expand=True)
        scroll.pack(side="left", fill="y")
        ttk.Label(panel, text="CHECKS", style="ModelSection.TLabel").pack(anchor="w")
        self.checks = ttk.Label(panel, style="Model.TLabel", wraplength=320, justify="left")
        self.checks.pack(anchor="w", pady=(2, 0))

    # ------------------------------------------------------------------
    def show_plan(self, index: int) -> None:
        self.plan = self.plans[index]
        self.selected = None
        self._auto_fit = True
        self.redraw()
        self._show_layer()
        checks = [f"⚠ {c}" for c in self.plan.model.checks]
        checks += [f"· {n}" for n in self.plan.model.notes]
        self.checks.config(
            text="\n".join(checks) or "Nothing to report: the stacked pieces agree.",
            foreground="#A86A10" if self.plan.model.checks else DIM,
        )

    def rotate(self, step: int) -> None:
        self.azimuth = (self.azimuth + step) % 360
        self._auto_fit = True
        self.redraw()

    def redraw(self) -> None:
        """Project the model again and draw it from scratch (plan, turn)."""
        c = self.canvas
        c.delete("all")
        self._items = {}
        solids = self.plan.model.solids
        self._faces = project(solids, self.azimuth)
        points = [p for f in self._faces for p in f.points]
        if not points:
            c.create_text(
                24,
                24,
                anchor="nw",
                fill=DIM_DARK,
                font=BODY,
                text="Nothing to draw: no classified layer of this plan has a volume.",
            )
            return
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        self._view_box = (min(xs), min(ys), max(xs), max(ys))
        self._scale, self._offset = 1.0, (0.0, 0.0)
        self._draw_ground(solids)
        for n, face in enumerate(self._faces):
            flat = [v for p in face.points for v in p]
            concept = solids[face.solid].concept
            item = c.create_polygon(*flat, tags=("scene", "face", f"concept:{concept}"))
            self._items[item] = n
        self._show_slabs()
        self.recolour()
        self.fit()

    def _draw_ground(self, solids: tuple[Solid, ...]) -> None:
        """A grid at ground level under the model, every 1, 2, 5, 10... metres."""
        xs = [p[0] for s in solids for p in s.footprint]
        ys = [p[1] for s in solids for p in s.footprint]
        x0, y0, x1, y1 = min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2
        span = max(x1 - x0, y1 - y0)
        pitch = next((p for p in (1, 2, 5, 10, 20, 50, 100, 200, 500) if span / p <= 30), 1000)
        plan = turned(self.azimuth)
        lines = [((x, y0), (x, y1)) for x in _steps(x0, x1, pitch)]
        lines += [((x0, y), (x1, y)) for y in _steps(y0, y1, pitch)]
        for a, b in lines:
            pa, pb = view_point(*plan(a), 0.0), view_point(*plan(b), 0.0)
            self.canvas.create_line(*pa, *pb, fill=GRID_DARK, tags=("scene", "ground"))

    def _show_slabs(self) -> None:
        """Slabs can be hidden to see the foundations under them."""
        state = "normal" if self.show_slabs.get() else "hidden"
        self.canvas.itemconfig("concept:slab", state=state)

    def recolour(self) -> None:
        """Colour every face for the colour mode and the selection (no new projection)."""
        mode = self.mode.get()
        solids = self.plan.model.solids
        background = INK
        for item, n in self._items.items():
            face = self._faces[n]
            solid = solids[face.solid]
            colour = face_colour(solid, face, mode)
            if self.selected and solid.layer != self.selected:
                colour = mix(colour, background, DIMMED)
            self.canvas.itemconfig(item, fill=colour, outline=colour)
        self._draw_legend()

    def _draw_legend(self) -> None:
        c = self.canvas
        c.delete("legend")
        y = 16
        for colour, text in LEGEND[self.mode.get()]:
            c.create_rectangle(16, y, 28, y + 12, fill=colour, outline=colour, tags="legend")
            c.create_text(36, y + 6, text=text, anchor="w", fill=GRID, font=SMALL, tags="legend")
            y += 20
        turn = f" · turned {self.azimuth}°" if self.azimuth else ""
        c.create_text(
            16,
            y + 6,
            anchor="w",
            fill=DIM_DARK,
            font=SMALL,
            tags="legend",
            text=f"{len(self.plan.model.solids)} solids{turn} · drag to move, wheel to zoom",
        )

    # ------------------------------------------------------------------
    # Zoom and pan act on the drawn items only: the model is not projected again.
    def fit(self) -> None:
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width < 50 or height < 50:  # not laid out yet: fitted again on <Configure>
            width, height = 800, 600
        x0, y0, x1, y1 = self._view_box
        scale = min(
            (width - 2 * FIT_MARGIN) / max(x1 - x0, 1e-6),
            (height - 2 * FIT_MARGIN) / max(y1 - y0, 1e-6),
        )
        offset = (width / 2 - (x0 + x1) / 2 * scale, height / 2 - (y0 + y1) / 2 * scale)
        self._transform(scale, offset)
        self._auto_fit = True

    def zoom(self, factor: float, x: float, y: float) -> None:
        ox, oy = self._offset
        self._transform(self._scale * factor, (x + (ox - x) * factor, y + (oy - y) * factor))
        self._auto_fit = False

    def _transform(self, scale: float, offset: tuple[float, float]) -> None:
        """Move the drawn items from the current scale and offset to these ones."""
        factor = scale / self._scale
        self.canvas.scale("scene", 0, 0, factor, factor)
        ox, oy = self._offset
        self.canvas.move("scene", offset[0] - ox * factor, offset[1] - oy * factor)
        self._scale, self._offset = scale, offset

    def _on_press(self, event: tk.Event) -> None:
        self._press, self._dragged = (event.x, event.y), False

    def _on_drag(self, event: tk.Event) -> None:
        if self._press is None:
            return
        dx, dy = event.x - self._press[0], event.y - self._press[1]
        if not self._dragged and abs(dx) + abs(dy) < 4:
            return
        self._dragged = True
        self._transform(self._scale, (self._offset[0] + dx, self._offset[1] + dy))
        self._press = (event.x, event.y)
        self._auto_fit = False

    def _on_release(self, event: tk.Event) -> None:
        if not self._dragged:
            self.select_layer(self.layer_at(event.x, event.y))
        self._press = None

    def layer_at(self, x: float, y: float) -> str | None:
        """The layer of the front-most face under a canvas point."""
        for item in reversed(self.canvas.find_overlapping(x - 1, y - 1, x + 1, y + 1)):
            if item in self._items and self.canvas.itemcget(item, "state") != "hidden":
                return self.plan.model.solids[self._faces[self._items[item]].solid].layer
        return None

    # ------------------------------------------------------------------
    def select_layer(self, layer: str | None) -> None:
        self.selected = layer
        self.recolour()
        self._show_layer()

    def _show_layer(self) -> None:
        self.table.delete(*self.table.get_children())
        layer = next((x for x in self.plan.layers if x.layer == self.selected), None)
        if layer is None:
            self.layer_title.config(text=self.plan.name)
            self.layer_info.config(text="Click an element to see where its quantities come from.")
            layers = {s.layer for s in self.plan.model.solids}
            self.from_plan.config(text=f"{len(layers)} layer(s) drawn")
            self.assumed.config(text="—")
            self._list_items(self.plan.items)
            return
        solids = [s for s in self.plan.model.solids if s.layer == layer.layer]
        self.layer_title.config(text=layer.layer)
        recognised = layer.confidence >= CONFIDENT_SCORE
        self.layer_info.config(
            text=f"{layer.concept} · {layer.discipline or 'no discipline'} · "
            + ("recognised" if recognised else "to confirm (Confirm layers…)")
        )
        measured = [f"{layer.entities} entities"]
        if layer.pieces:
            measured.append(f"{layer.pieces} pieces, {layer.area:,.2f} m2")
        if layer.length:
            measured.append(f"{layer.length:,.2f} m drawn")
        self.from_plan.config(text="\n".join(measured))
        names = sorted({name for s in solids for name in s.assumed})
        self.assumed.config(text="\n".join(self._assumption_line(n) for n in names) or "—")
        self._list_items([i for i in self.plan.items if i.layer == layer.layer])

    def _list_items(self, items: tuple[LineItem, ...] | list[LineItem]) -> None:
        """Line items in the table; amber when they use an assumed value."""
        for item in items:
            self.table.insert(
                "",
                "end",
                text=item.description,
                values=(item.unit, f"{item.quantity:,.2f}"),
                tags=("assumed",) if item.assumptions else (),
            )

    def _assumption_line(self, name: str) -> str:
        default = ASSUMPTIONS.get(name)
        unit = default.unit if default else ""
        value = self.values.get(name, default.value if default else 0.0)
        changed = name in self.user_values and default and value != default.value
        whose = "changed" if changed else "default"
        return f"{name.replace('_', ' ').capitalize()}: {value:.2f} {unit} ({whose})"


def _steps(start: float, end: float, pitch: float) -> list[float]:
    first = math.ceil(start / pitch) * pitch
    return [first + i * pitch for i in range(int((end - first) // pitch) + 1)]
