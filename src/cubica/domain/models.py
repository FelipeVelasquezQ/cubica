"""Value objects exchanged between layers.

Services return these objects; interfaces render them; infrastructure serialises them
(:func:`dataclasses.asdict` gives the JSON form written by the CLI).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Any

from cubica.domain.engine import Criterion
from cubica.domain.units import DrawingUnits

Point = tuple[float, float]
BBox = tuple[float, float, float, float]  # x_min, y_min, x_max, y_max

# --------------------------------------------------------------------------
# Drawing content (produced by infrastructure/dxf, already converted to metres)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Shape:
    """A measurable entity of model space: line, polyline, arc or circle."""

    layer: str
    kind: str  # DXF type: LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE
    length: float  # closed polylines include their closing segment
    area: float  # enclosed area of closed polylines and circles, otherwise 0
    closed: bool
    vertices: int
    bbox: BBox | None
    anchor: Point | None  # first vertex or centre; used to find nearby labels
    # the drawn path, arcs sampled as short chords (a closed path does not repeat its first
    # point); used to draw the quantity model, never to measure
    path: tuple[Point, ...] = ()


@dataclass(frozen=True)
class BlockInsert:
    layer: str
    block: str
    position: Point | None
    size: tuple[float, float] | None  # footprint (width, height) including the insert scale
    bbox: BBox | None = None  # where the footprint lies on the plan (insert point, scale, turn)

    @property
    def footprint(self) -> float:
        return self.size[0] * self.size[1] if self.size else 0.0


@dataclass(frozen=True)
class TextNote:
    text: str  # formatting codes removed
    position: Point | None


@dataclass
class Drawing:
    """Everything the services need from a DXF file."""

    path: str
    units: DrawingUnits
    entities: list[Shape | BlockInsert]  # model-space order
    texts: list[TextNote]
    layer_names: list[str]  # layer table, including layers without geometry
    warnings: list[str] = field(default_factory=list)

    @property
    def block_sizes(self) -> dict[str, tuple[float, float]]:
        """Footprint of each block, taken from its first insert that has geometry."""
        sizes: dict[str, tuple[float, float]] = {}
        for entity in self.entities:
            if isinstance(entity, BlockInsert) and entity.size and entity.block not in sizes:
                sizes[entity.block] = entity.size
        return sizes


# --------------------------------------------------------------------------
# Classification and quick take-off
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Evidence:
    signal: str  # label | block | layer | learned
    concept: str
    text: str


@dataclass(frozen=True)
class LayerClassification:
    layer: str
    behaviour: str
    unit: str
    entities: int
    length: float
    area: float  # closed outlines plus block footprints, m2
    pieces: int  # closed outlines plus blocks with geometry (footings, slabs, rooms...)
    typical: float
    concept: str | None
    discipline: str | None
    confidence: int
    evidence: tuple[Evidence, ...]
    nested: int = 0  # closed outlines inside another outline: not counted in pieces or area


@dataclass(frozen=True)
class LineItem:
    layer: str
    concept: str
    description: str
    unit: str
    quantity: float
    origin: str  # measured | measured + assumed
    assumptions: tuple[str, ...]
    formula: str
    cost_code: str | None = None  # set when the item comes from a library assembly
    assembly: str | None = None
    plan: str = ""  # file the layer comes from


@dataclass(frozen=True)
class ConsolidatedLine:
    cost_code: str | None
    description: str
    unit: str
    quantity: float
    layers: tuple[str, ...]
    assumptions: tuple[str, ...]


# --------------------------------------------------------------------------
# Diagnosis and inventory
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Decision:
    rule: str  # key of cubica.domain.diagnostics.RULES
    layer: str
    detail: str
    impact_m: float
    suggested: str | None


@dataclass
class DiagnosisResult:
    layers: dict[str, dict[str, float]]  # layer -> {"entities", "length"}
    views: list[str]
    decisions: list[Decision]


@dataclass(frozen=True)
class DeducedElement:
    element: str
    because: str
    computed_from: str
    based_on: str


@dataclass(frozen=True)
class MissingData:
    data: str
    requires: str
    because: str


@dataclass
class InventoryResult:
    discipline: str
    discipline_key: str
    scores: dict[str, int]
    views: dict[str, list[str]]
    detected: dict[str, Any]
    deduced: list[DeducedElement]
    undeterminable: list[MissingData]
    labels: dict[str, int]


# --------------------------------------------------------------------------
# Measurement by mapping
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class LayerMeasurement:
    entities: int
    length: float
    axis_length: float
    half_length: float
    median: float
    min: float
    max: float
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ElementMeasurement:
    mark: str
    layer: str
    status: str  # MEASURED | EMPTY_LAYER
    assembly: str | None = None
    parameter: str | None = None
    rule: str | None = None
    count: int = 0
    total_length: float = 0.0
    unit_length: float = 0.0
    individual_lengths: tuple[float, ...] = ()
    warning: str | None = None


@dataclass
class MeasurementResult:
    plan: str
    revision: str
    layer_inventory: dict[str, LayerMeasurement]
    measurements: list[ElementMeasurement]
    warnings: list[str]


# --------------------------------------------------------------------------
# Project take-off (parametric engine)
# --------------------------------------------------------------------------


@dataclass
class DetailLine:
    mark: str
    assembly: str
    plan: str
    revision: str
    origin: str
    cost_code: str | None
    description: str
    unit: str
    quantity: float
    formula: str
    assumptions: tuple[str, ...] = ()  # values not on the plan that this line used


@dataclass
class ConsolidatedItem:
    cost_code: str | None
    description: str
    unit: str
    quantity: float


@dataclass
class ProjectTakeoff:
    project: dict
    criteria: list[tuple[Criterion, str]]  # (criterion, value applied)
    detail: list[DetailLine] = field(default_factory=list)
    items: list[ConsolidatedItem] = field(default_factory=list)


# --------------------------------------------------------------------------
# Quick take-off of one plan
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PlanAnalysis:
    """One plan ready for the quick take-off: diagnosed as drawn, classified as measured."""

    path: str
    drawing: Drawing  # as read: what the diagnosis looks at
    measured: Drawing  # without the lines discarded by the user's answers: measured and drawn
    layers: list[LayerClassification]
    diagnosis: DiagnosisResult
    answers: dict[tuple[str, str], str] = field(default_factory=dict)  # (rule, layer) -> option
    notes: list[str] = field(default_factory=list)  # what the answers changed, never silent

    @property
    def name(self) -> str:
        return PurePath(self.path).name

    @property
    def open_decisions(self) -> list[Decision]:
        """The decisions the user has not answered yet."""
        return [d for d in self.diagnosis.decisions if (d.rule, d.layer) not in self.answers]
