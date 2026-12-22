"""The quantity model window: a plan's take-off drawn in 3D and linked to its line items.

The footprints come from the plan; heights and widths come from the take-off's values. Click an
element (or a layer in the list) to see what came from the plan, which values were assumed and
the line items it feeds. Try another wall height or founding depth and every number on the
screen is computed again by the same assemblies that fill the workbook; nothing changes in the
take-off until "Use these values". The projection lives in :mod:`projection`.
"""

from __future__ import annotations

import tkinter as tk
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk

from cubica.domain.engine import Assembly
from cubica.domain.model3d import QuantityModel
from cubica.domain.models import LayerClassification, LineItem
from cubica.domain.tables import ASSUMPTIONS
from cubica.domain.wording import count
from cubica.interfaces.gui import presenters
from cubica.interfaces.gui.projection import (
    LEGEND,
    Face,
    face_colour,
    ground_lines,
    label_points,
    mix,
    project,
    solid_colour,
)
from cubica.interfaces.gui.styles import size_window, ui_scale
from cubica.interfaces.gui.theme import (
    AMBER,
    AMBER_DARK,
    BODY,
    CANVAS,
    DATA,
    DIM,
    DIM_DARK,
    GRID,
    GRID_DARK,
    INK,
    LABEL,
    LINE,
    PAPER,
    RED,
    SMALL,
    TITLE,
)
from cubica.interfaces.gui.widgets import ChipRow, KpiTile, ScrolledFrame, caption, card, strong
from cubica.interfaces.language import t
from cubica.services.classification import CONFIDENT_SCORE

DIMMED = 0.72  # how far the elements outside the selection fade into the background
ROTATE_STEP = 90  # quarter turns: in between, the walls of a plan drawn square show edge-on
FIT_MARGIN = 48
MAX_LABELS = 8
KPI_COUNT = 4
PANEL_WIDTH = 420
WRAP = PANEL_WIDTH - 60
WHAT_IF = ("wall_height", "excavation_depth")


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
        trial: Callable[[dict[str, float]], list[PlanModel]] | None = None,
        run: Callable | None = None,
        apply: Callable[[dict[str, float]], None] | None = None,
        library: dict[str, Assembly] | None = None,
    ) -> None:
        """``trial(values)`` builds the plans again with other values, on a worker started by
        ``run(work, done, status)``; ``apply(values)`` makes them the take-off's values.
        ``library`` names the library parameters the line items used."""
        super().__init__(master)
        self.title("3D quantity model")
        self.configure(bg=CANVAS)
        size_window(self, 1280, 820, 1000, 640)
        self.base = plans  # with the take-off's values
        self.plans = plans  # with the values being tried
        self.values = values
        self.trying = dict(values)
        self.user_values = user_values
        self.library = library or {}
        self._trial, self._run, self._apply = trial, run, apply
        self.busy = False  # set by the app while any worker runs: one worker at a time
        self.index = 0
        self.plan = plans[0]
        self.azimuth = 0
        self.mode = tk.StringVar(value="material")
        self.show_slabs = tk.BooleanVar(value=True)
        self.selected: str | None = None
        self._faces: list[Face] = []
        self._items: dict[int, int] = {}  # canvas item -> face index
        self._swatches: dict[str, tk.PhotoImage] = {}
        self._scale, self._offset = 1.0, (0.0, 0.0)
        self._view_box = (0.0, 0.0, 1.0, 1.0)
        self._auto_fit = True
        self._press: tuple[int, int] | None = None
        self._dragged = False
        self._build()
        self.show_plan(0)

    # Layout
    def _build(self) -> None:
        self._build_toolbar()
        tiles = tk.Frame(self, bg=CANVAS)
        tiles.pack(fill="x", padx=16, pady=(12, 0))
        self.tiles = [KpiTile(tiles, "") for _ in range(KPI_COUNT)]
        for n, tile in enumerate(self.tiles):
            tile.grid(row=0, column=n, sticky="nsew", padx=(0 if n == 0 else 10, 0))
            tiles.columnconfigure(n, weight=1, uniform="tiles")

        body = tk.Frame(self, bg=CANVAS)
        body.pack(fill="both", expand=True, padx=16, pady=12)
        side = ScrolledFrame(body)
        side.configure(width=int(PANEL_WIDTH * ui_scale(self)))
        side.pack(side="right", fill="y", padx=(12, 0))
        side.pack_propagate(False)
        self._build_panel(side.inner)

        stage = tk.Frame(body, bg=INK)
        stage.pack(side="left", fill="both", expand=True)
        self.what_if = tk.Frame(stage, bg=INK, padx=16, pady=12)
        self.what_if.pack(side="bottom", fill="x")
        self.canvas = tk.Canvas(stage, bg=INK, highlightthickness=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True)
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

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self, bg=PAPER, padx=16, pady=10)
        bar.pack(fill="x")
        ttk.Label(bar, text=t("Plan"), style="CardDim.TLabel").pack(side="left")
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
        ttk.Button(bar, text=t("Fit"), style="Light.TButton", command=self.fit).pack(
            side="left", padx=(0, 18)
        )
        for text, value in (("Material", "material"), ("Plan or assumed", "origin")):
            ttk.Radiobutton(
                bar,
                text=t(text),
                value=value,
                variable=self.mode,
                style="Card.TRadiobutton",
                command=self.recolour,
            ).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(
            bar,
            text=t("Slabs"),
            variable=self.show_slabs,
            style="Card.TCheckbutton",
            command=self._show_slabs,
        ).pack(side="left", padx=(8, 0))
        self.btn_use = ttk.Button(
            bar, text=t("Use these values"), style="Action.TButton", command=self.use_values
        )
        tk.Frame(self, bg=GRID, height=1).pack(fill="x")

    def _build_panel(self, panel: tk.Frame) -> None:
        box = card(panel, padding=0)
        box.pack(fill="x", padx=(0, 14))
        self.layer_list = ttk.Treeview(
            box, columns=("measure",), show="tree", height=6, style="Small.Treeview"
        )
        scale = ui_scale(self)
        self.layer_list.column("#0", width=int(200 * scale))
        self.layer_list.column("measure", width=int(130 * scale), anchor="e")
        self.layer_list.pack(fill="x", padx=6, pady=6)
        self.layer_list.bind("<<TreeviewSelect>>", lambda _e: self._list_selected())

        detail = card(panel, padding=14)
        detail.pack(fill="x", padx=(0, 14), pady=(12, 0))
        self.layer_title = ttk.Label(detail, style="CardTitle.TLabel", wraplength=WRAP)
        self.layer_title.pack(anchor="w")
        self.layer_info = ttk.Label(detail, style="CardDim.TLabel", wraplength=WRAP)
        self.layer_info.pack(anchor="w", pady=(2, 10))
        tk.Label(detail, text=t("From the plan"), bg=PAPER, fg=LINE, font=LABEL).pack(anchor="w")
        self.from_plan = tk.Label(
            detail, bg=PAPER, fg=INK, font=SMALL, justify="left", wraplength=WRAP
        )
        self.from_plan.pack(anchor="w", pady=(2, 8))
        tk.Label(detail, text=t("Assumed"), bg=PAPER, fg=AMBER_DARK, font=LABEL).pack(anchor="w")
        self.assumed = tk.Frame(detail, bg=PAPER)
        self.assumed.pack(fill="x", pady=(2, 0))
        self.assumed.columnconfigure(0, weight=1)
        rows = tk.Frame(detail, bg=PAPER)
        rows.pack(fill="x", pady=(12, 0))
        self.table = ttk.Treeview(
            rows, columns=("qty", "change"), height=7, style="Small.Treeview", selectmode="none"
        )
        self.table.heading("#0", text=t("LINE ITEM"), anchor="w")
        self.table.heading("qty", text=t("QUANTITY"), anchor="e")
        self.table.heading("change", text=t("CHANGE"), anchor="e")
        scale = ui_scale(self)
        self.table.column("#0", width=int(200 * scale))
        self.table.column("qty", width=int(95 * scale), anchor="e")
        self.table.column("change", width=int(60 * scale), anchor="e")
        self.table.tag_configure("changed", foreground=AMBER_DARK)
        scroll = ttk.Scrollbar(rows, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side="left", fill="x", expand=True)
        scroll.pack(side="left", fill="y")

        self.seen = card(panel, padding=14)
        self.seen.pack(fill="x", padx=(0, 14), pady=(12, 0))

    # Drawing
    def show_plan(self, index: int) -> None:
        self.index = index
        self.plan = self.plans[index]
        self.selected = None
        self._auto_fit = True
        self.redraw()
        self._fill_layers()
        self._show_layer()
        self._fill_seen()
        self._fill_figures()
        self._fill_what_if()

    def rotate(self, step: int) -> None:
        self.azimuth = (self.azimuth + step) % 360
        self._auto_fit = True
        self.redraw()

    def redraw(self) -> None:
        """Project the model again and draw it from scratch (plan, turn, values)."""
        c = self.canvas
        c.delete("all")
        self._items = {}
        solids = self.plan.model.solids
        self._faces = project(solids, self.azimuth)
        points = [p for f in self._faces for p in f.points]
        if not points:
            self._draw_empty()
            return
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        self._view_box = (min(xs), min(ys), max(xs), max(ys))
        self._scale, self._offset = 1.0, (0.0, 0.0)
        for a, b in ground_lines(solids, self.azimuth):
            c.create_line(*a, *b, fill=GRID_DARK, tags=("scene", "ground"))
        for n, face in enumerate(self._faces):
            flat = [v for p in face.points for v in p]
            concept = solids[face.solid].concept
            item = c.create_polygon(*flat, tags=("scene", "face", f"concept:{concept}"))
            self._items[item] = n
        self._draw_labels()
        self._show_slabs()
        self.recolour()
        self.fit()

    def _draw_empty(self) -> None:
        """A plan with nothing to draw says why, instead of an empty canvas."""
        quantified = [x for x in self.plan.layers if x.concept]
        self.canvas.create_text(
            28, 28, anchor="nw", fill="white", font=TITLE, text=t("Nothing to draw for this plan")
        )
        self.canvas.create_text(
            28,
            58,
            anchor="nw",
            fill=DIM_DARK,
            font=BODY,
            width=520,
            text=t(
                f"{count(len(quantified), 'layer')} quantified, none with a volume (devices, "
                f"pipes, finishes). Their line items are listed on the right; 'Not drawn' says why."
            ),
        )

    def _draw_labels(self) -> None:
        """Each layer's name and what the plan gives for it, above its tallest solid."""
        layers = {x.layer: x for x in self.plan.layers}
        points = label_points(self.plan.model.solids, self.azimuth)
        pieces = Counter(s.layer for s in self.plan.model.solids)
        # the layers with most pieces first: they keep their label when two collide
        for layer in sorted(points, key=lambda name: -pieces[name])[:MAX_LABELS]:
            x, y = points[layer]
            found = layers.get(layer)
            text = f"{layer}\n{presenters.measure_text(found)}" if found else layer
            # a dark plate behind the text keeps it readable on light faces; it is fitted to
            # the text in _declutter, because text keeps its size when the scene is zoomed
            self.canvas.create_rectangle(
                x, y, x, y, fill=INK, outline="", tags=("scene", "plate", f"plate:{layer}")
            )
            self.canvas.create_text(
                x,
                y - 8,
                anchor="s",
                text=text,
                fill="white",
                font=SMALL,
                justify="center",
                tags=("scene", "label", f"label:{layer}"),
            )

    def _show_slabs(self) -> None:
        """Slabs can be hidden to see the foundations under them."""
        state = "normal" if self.show_slabs.get() else "hidden"
        self.canvas.itemconfig("concept:slab", state=state)

    def recolour(self) -> None:
        """Colour every face for the colour mode and the selection (no new projection)."""
        mode = self.mode.get()
        solids = self.plan.model.solids
        for item, n in self._items.items():
            face = self._faces[n]
            solid = solids[face.solid]
            colour = face_colour(solid, face, mode)
            if self.selected and solid.layer != self.selected:
                colour = mix(colour, INK, DIMMED)
            self.canvas.itemconfig(item, fill=colour, outline=colour)
        self.canvas.itemconfig("label", fill=DIM_DARK if self.selected else "white")
        if self.selected:
            self.canvas.itemconfig(f"label:{self.selected}", fill=AMBER)
            self.canvas.tag_raise(f"plate:{self.selected}")
            self.canvas.tag_raise(f"label:{self.selected}")
        self._declutter()
        self._draw_legend()

    def _draw_legend(self) -> None:
        c = self.canvas
        c.delete("legend")
        if not self._faces:
            return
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
            text=t(f"{len(self.plan.model.solids)} solids{turn} · drag to move, wheel to zoom"),
        )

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
        self._declutter()

    def _declutter(self) -> None:
        """Hide the labels that would cover one shown before them: the selected layer's first,
        then the others by number of pieces. Labels keep their size when zooming, so this runs
        after every move, and fits each label's plate to its text."""
        c = self.canvas
        labels = list(c.find_withtag("label"))
        selected = c.find_withtag(f"label:{self.selected}") if self.selected else ()
        labels = [*selected, *(item for item in labels if item not in selected)]
        kept: list[tuple[int, int, int, int]] = []
        for item in labels:
            layer = next(t for t in c.gettags(item) if t.startswith("label:"))[len("label:") :]
            c.itemconfig(item, state="normal")
            box = c.bbox(item)
            hidden = not box or any(_overlap(box, other) for other in kept)
            c.itemconfig(item, state="hidden" if hidden else "normal")
            plate = f"plate:{layer}"
            c.itemconfig(plate, state="hidden" if hidden else "normal")
            if not hidden:
                kept.append(box)
                x0, y0, x1, y1 = box
                c.coords(plate, x0 - 4, y0 - 2, x1 + 4, y1 + 2)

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

    # Panel
    def select_layer(self, layer: str | None) -> None:
        self.selected = layer
        self.recolour()
        self._show_layer()
        if layer and self.layer_list.exists(layer):
            if self.layer_list.selection() != (layer,):
                self.layer_list.selection_set(layer)
        elif self.layer_list.selection():
            self.layer_list.selection_remove(*self.layer_list.selection())

    def _list_selected(self) -> None:
        selected = self.layer_list.selection()
        layer = selected[0] if selected else None
        if layer != self.selected:
            self.select_layer(layer)

    def _swatch(self, colour: str) -> tk.PhotoImage:
        if colour not in self._swatches:
            size = int(12 * ui_scale(self))
            image = tk.PhotoImage(master=self, width=size, height=size)
            image.put(colour, to=(0, 0, size, size))
            self._swatches[colour] = image
        return self._swatches[colour]

    def _fill_layers(self) -> None:
        """One row per drawn layer, in the colour of its material, with what the plan gives."""
        tree = self.layer_list
        tree.delete(*tree.get_children())
        layers = {x.layer: x for x in self.plan.layers}
        colours: dict[str, str] = {}
        for s in self.plan.model.solids:
            if not s.hollow:
                colours.setdefault(s.layer, solid_colour(s))
        for layer, colour in colours.items():
            found = layers.get(layer)
            tree.insert(
                "",
                "end",
                iid=layer,
                text=f"  {layer}",
                image=self._swatch(colour),
                values=(t(presenters.measure_text(found)) if found else "",),
            )
        tree.configure(height=max(1, min(len(colours), 8)))

    def _base_plan(self) -> PlanModel:
        """The plan on screen as computed with the take-off's values."""
        return self.base[self.index] if self.index < len(self.base) else self.plan

    def _show_layer(self) -> None:
        self.table.delete(*self.table.get_children())
        layer = next((x for x in self.plan.layers if x.layer == self.selected), None)
        base = self._base_plan()
        if layer is None:
            self.layer_title.config(text=self.plan.name)
            self.layer_info.config(text=t("Click an element or a layer to trace its quantities."))
            drawn = {s.layer for s in self.plan.model.solids}
            self.from_plan.config(
                text=t(
                    f"{count(len(drawn), 'layer')} drawn\n"
                    f"{count(len(self.plan.layers), 'layer')} read"
                )
            )
            names = sorted({n for s in self.plan.model.solids for n in s.assumed})
            self._list_items(self.plan.items, base.items)
        else:
            self.layer_title.config(text=layer.layer)
            recognised = layer.confidence >= CONFIDENT_SCORE
            self.layer_info.config(
                text=t(
                    f"{presenters.concept_label(layer.concept)} · "
                    f"{presenters.discipline_name(layer.discipline)} · "
                    + ("recognised" if recognised else "to confirm in Layers")
                )
            )
            measured = [f"{layer.entities} entities"]
            if layer.pieces:
                measured.append(f"{layer.pieces} pieces, {layer.area:,.2f} m2")
            if layer.length:
                measured.append(f"{layer.length:,.2f} m drawn")
            self.from_plan.config(text=t("\n".join(measured)))
            solids = [s for s in self.plan.model.solids if s.layer == layer.layer]
            names = sorted({n for s in solids for n in s.assumed})
            self._list_items(
                [i for i in self.plan.items if i.layer == layer.layer],
                [i for i in base.items if i.layer == layer.layer],
            )
        self._fill_assumed(names)

    def _list_items(self, items, base_items) -> None:
        """Line items with their quantity, and how much the values being tried move them."""
        before = {(i.layer, i.description, i.unit): i.quantity for i in base_items}
        for item in items:
            key = (item.layer, item.description, item.unit)
            delta = round(item.quantity - before.get(key, 0.0), 2)
            self.table.insert(
                "",
                "end",
                text=t(item.description),
                values=(t(f"{item.quantity:,.2f} {item.unit}"), f"{delta:+,.2f}" if delta else "—"),
                tags=("changed",) if delta else (),
            )

    def assumption_state(self, name: str) -> str:
        """``trying`` (another value is being tried), ``changed`` (the user's value) or
        ``default`` (the usual value)."""
        default = ASSUMPTIONS.get(name)
        value = self.trying.get(name, default.value if default else 0.0)
        if value != self.values.get(name, value):
            return "trying"
        if name in self.user_values and default and value != default.value:
            return "changed"
        return "default"

    def _fill_assumed(self, names: list[str]) -> None:
        """One row per assumed value: name, value, and whether it is the usual one."""
        for child in self.assumed.winfo_children():
            child.destroy()
        if not names:
            tk.Label(self.assumed, text=t("No value assumed"), bg=PAPER, fg=DIM, font=SMALL).grid(
                row=0, column=0, sticky="w"
            )
            return
        colours = {"trying": AMBER_DARK, "changed": INK, "default": DIM}
        symbols = presenters.symbol_names(self.library, {i.assembly for i in self.plan.items})
        for row, name in enumerate(names):
            label, value = presenters.assumption_entry(name, self.trying, symbols)
            state = self.assumption_state(name)
            tk.Label(
                self.assumed,
                text=t(label),
                bg=PAPER,
                fg=INK,
                font=SMALL,
                wraplength=WRAP - 170,
                justify="left",
            ).grid(row=row, column=0, sticky="w")
            tk.Label(self.assumed, text=t(value), bg=PAPER, fg=INK, font=DATA).grid(
                row=row, column=1, sticky="e"
            )
            tk.Label(self.assumed, text=t(state), bg=PAPER, fg=colours[state], font=SMALL).grid(
                row=row, column=2, sticky="e", padx=(10, 0)
            )

    def _fill_seen(self) -> None:
        """What the model shows that the numbers alone do not, and what it does not draw."""
        box = self.seen
        for child in box.winfo_children():
            child.destroy()
        strong(box, "Seen in the model").pack(anchor="w")
        checks = self.plan.model.checks
        if not checks:
            tk.Label(
                box,
                text=t("Nothing to report: the stacked pieces agree."),
                bg=PAPER,
                fg=DIM,
                font=SMALL,
            ).pack(anchor="w", pady=(4, 0))
        for text in checks:
            self._dot_line(box, RED, text)
        if self.plan.model.notes:
            caption(box, "Not drawn").pack(anchor="w", pady=(12, 0))
            for text in self.plan.model.notes:
                self._dot_line(box, DIM, text)

    @staticmethod
    def _dot_line(parent: tk.Frame, colour: str, text: str) -> None:
        row = tk.Frame(parent, bg=PAPER)
        row.pack(fill="x", pady=(6, 0))
        tk.Label(row, text="●", bg=PAPER, fg=colour, font=SMALL).pack(side="left", anchor="n")
        tk.Label(
            row, text=t(text), bg=PAPER, fg=INK, font=SMALL, wraplength=WRAP - 20, justify="left"
        ).pack(side="left", padx=(6, 0))

    def _fill_figures(self) -> None:
        """The plan's quantities that the values being tried move most (else the largest)."""
        shown = presenters.changes(list(self._base_plan().items), list(self.plan.items))
        for n, tile in enumerate(self.tiles):
            if n < len(shown):
                c = shown[n]
                tile.set(
                    f"{c.quantity:,.2f} {c.unit}",
                    caption=c.description,
                    note=presenters.delta_text(c.delta),
                )
                tile.grid()
            else:
                tile.grid_remove()

    # What if: other values, computed again
    def _fill_what_if(self) -> None:
        for child in self.what_if.winfo_children():
            child.destroy()
        used = {n for s in self.plan.model.solids for n in s.assumed}
        keys = [k for k in WHAT_IF if k in used]
        if not keys or self._trial is None or self._run is None:
            self.what_if.pack_forget()
            return
        self.what_if.pack(side="bottom", fill="x", before=self.canvas)
        for column, key in enumerate(keys):
            group = tk.Frame(self.what_if, bg=INK)
            group.grid(row=0, column=column, sticky="w", padx=(0, 28))
            tk.Label(
                group,
                text=t(f"What if the {presenters.name_of(key).lower()} is…"),
                bg=INK,
                fg=GRID,
                font=SMALL,
            ).pack(anchor="w", pady=(0, 6))
            ChipRow(
                group,
                presenters.trial_steps(self.values[key]),
                default=ASSUMPTIONS[key].value,
                chosen=self.trying[key],
                command=lambda v, k=key: self.try_value(k, v),
            ).pack(anchor="w")
        tk.Label(
            self.what_if,
            text=t(
                "Ringed: the usual value. Every number here is computed again by the same "
                "assemblies that fill the workbook; the take-off changes only with "
                "'Use these values'."
            ),
            bg=INK,
            fg=DIM_DARK,
            font=SMALL,
            wraplength=640,
            justify="left",
        ).grid(row=1, column=0, columnspan=len(keys), sticky="w", pady=(8, 0))

    def try_value(self, key: str, value: float) -> None:
        """Compute the plans again with ``key`` = ``value``, on a worker."""
        if self._trial is None or self._run is None or self.busy:
            return
        trying = {**self.trying, key: value}
        trial = self._trial
        self._run(
            lambda: trial(trying),
            lambda plans: self.show_trial(trying, plans),
            "Computing again…",
        )

    def show_trial(self, trying: dict[str, float], plans: list[PlanModel]) -> None:
        """Show the plans computed with the values being tried."""
        if not self.winfo_exists():
            return
        self.trying, self.plans = trying, plans
        selected = self.selected
        self.show_plan(min(self.index, len(plans) - 1))
        if selected:
            self.select_layer(selected)
        if self.trying != self.values and self._apply is not None:
            self.btn_use.pack(side="right")
        else:
            self.btn_use.pack_forget()

    def use_values(self) -> None:
        if self._apply is not None and not self.busy:
            self._apply(dict(self.trying))

    def set_busy(self, busy: bool) -> None:
        """While the app computes, the values cannot be tried or used."""
        self.busy = busy
        self.btn_use.config(state="disabled" if busy else "normal")


def _overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    """Whether two canvas boxes (x0, y0, x1, y1) cover each other."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
