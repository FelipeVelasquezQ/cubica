"""Value objects exchanged between layers."""

from __future__ import annotations

from dataclasses import dataclass, field

from cubica.domain.engine import Criterion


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
