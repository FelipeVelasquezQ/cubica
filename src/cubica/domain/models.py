"""Value objects exchanged between layers.

Services return these objects; interfaces render them; infrastructure serialises them
(:func:`dataclasses.asdict` gives the JSON form written by the CLI).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from cubica.domain.engine import Criterion

Point = tuple[float, float]
BBox = tuple[float, float, float, float]  # x_min, y_min, x_max, y_max

# --------------------------------------------------------------------------
# Drawing content (produced by infrastructure/dxf, in drawing units)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Shape:
    """A measurable entity of model space: line, polyline, arc or circle."""

    layer: str
    kind: str  # DXF type: LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE
    length: float  # closed polylines include their closing segment
    open_length: float  # without the closing segment (still used by classification/inventory)
    closed: bool
    vertices: int
    bbox: BBox | None
    anchor: Point | None  # first vertex or centre; used to find nearby labels


@dataclass(frozen=True)
class BlockInsert:
    layer: str
    block: str
    position: Point | None


@dataclass(frozen=True)
class TextNote:
    text: str  # formatting codes removed
    position: Point | None


@dataclass
class Drawing:
    """Everything the services need from a DXF file."""

    path: str
    entities: list[Shape | BlockInsert]  # model-space order
    texts: list[TextNote]
    block_sizes: dict[str, tuple[float, float]]  # width, height of each inserted block
    layer_names: list[str]  # layer table, including layers without geometry
    warnings: list[str] = field(default_factory=list)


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
    typical: float
    concept: str | None
    discipline: str | None
    confidence: int
    evidence: tuple[Evidence, ...]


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


@dataclass(frozen=True)
class ConsolidatedLine:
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
