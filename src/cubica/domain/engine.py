"""Parametric assembly engine.

An *assembly* is a reusable construction element (isolated footing, masonry wall, roof...)
described by parameters, contract measurement criteria and chained quantity formulas. The engine
keeps three concerns apart: geometry (formulas), measurement criteria (contract) and price (cost
items, priced outside CUBICA).

Formulas are evaluated by :mod:`cubica.domain.formulas` (never ``eval``) with the assembly
parameters, the project criteria and the quantities already computed, which allows chaining.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import ceil, floor, sqrt
from typing import Any

from cubica.domain.formulas import FormulaError, evaluate

# Linear weight of deformed reinforcing bars, kg/m, by bar number (eighths of an inch).
REBAR_WEIGHT = {3: 0.560, 4: 0.994, 5: 1.552, 6: 2.235, 7: 3.042, 8: 3.973}


def rebar_weight(bar_number: int, length: float, count: float) -> float:
    """Kilograms of steel for ``count`` bars of size ``#bar_number`` and ``length`` metres."""
    return REBAR_WEIGHT[int(bar_number)] * length * count


# Functions a formula may call.
FORMULA_FUNCTIONS: dict[str, Any] = {
    "floor": floor,
    "ceil": ceil,
    "sqrt": sqrt,
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "sum": sum,
    "rebar_weight": rebar_weight,
    "float": float,
    "int": int,
    "len": len,
}

# Constant tables a formula may read.
FORMULA_CONSTANTS: dict[str, Any] = {"REBAR_WEIGHT": REBAR_WEIGHT}


@dataclass
class Parameter:
    code: str
    name: str
    unit: str
    required: bool = True
    default: Any = None
    min: float | None = None
    max: float | None = None

    def validate(self, value: Any) -> Any:
        if value is None:
            if self.required:
                raise ValueError(f"Required parameter without a value: {self.code} ({self.name})")
            return self.default
        if isinstance(value, (int, float)):
            if self.min is not None and value < self.min:
                raise ValueError(f"{self.code} = {value} is below the minimum {self.min}")
            if self.max is not None and value > self.max:
                raise ValueError(f"{self.code} = {value} is above the maximum {self.max}")
        return value


@dataclass
class Criterion:
    """Contract decision, configured once per project."""

    code: str
    question: str
    options: list[str]
    default: str
    affects: list[str] = field(default_factory=list)


@dataclass
class Quantity:
    code: str
    name: str
    unit: str
    formula: str
    cost_code: str | None = None
    billable: bool = True  # False = intermediate quantity used by later formulas
    note: str = ""
    # Alternative cost code when the contract groups items:
    # (criterion_code, value_that_activates_it, alternative_cost_code)
    alt_cost_code: tuple | None = None
    # Criterion whose value is the unit (e.g. blinding paid in m2 or m3 by contract).
    unit_from: str | None = None

    def effective_unit(self, criteria: dict) -> str:
        """Unit that applies under the project's measurement criteria."""
        return str(criteria[self.unit_from]) if self.unit_from else self.unit

    def effective_cost_code(self, criteria: dict) -> str | None:
        """Cost code that applies under the project's measurement criteria."""
        if self.alt_cost_code:
            code, value, alternative = self.alt_cost_code
            if criteria.get(code) == value:
                return alternative
        return self.cost_code


@dataclass
class Catalog:
    """Generates one quantity per entry of a dictionary parameter.

    Used for chapters measured by device count or by pipe run per diameter, where the number of
    items depends on the project: electrical outlets, sanitary fixtures, pipes by diameter.
    """

    parameter: str  # dict parameter {key: quantity}
    unit: str
    items: dict  # key -> (name, cost_code)
    factor: float | str = 1.0  # common multiplier; may be a formula

    def expand(self, values: dict) -> dict:
        factor = self.factor
        if isinstance(factor, str):
            try:
                factor = evaluate(factor, values, FORMULA_FUNCTIONS)
            except FormulaError as exc:
                raise ValueError(f"catalog factor '{self.parameter}' failed: {exc}") from exc
        data = values.get(self.parameter) or {}
        if not isinstance(data, dict):
            raise ValueError(
                f"Parameter '{self.parameter}' must be a dictionary {{key: quantity}}, "
                f"got {type(data).__name__}"
            )
        output, unknown = {}, []
        for key, amount in data.items():
            if key not in self.items:
                unknown.append(key)
                continue
            name, cost_code = self.items[key]
            output[key] = {
                "name": name,
                "unit": self.unit,
                "value": amount * factor,
                "cost_code": cost_code,
                "billable": True,
                "formula": f"{self.parameter}['{key}']",
                "note": "",
            }
        if unknown:
            raise ValueError(
                f"Unknown keys in '{self.parameter}': {', '.join(unknown)}. "
                f"Valid: {', '.join(sorted(self.items))}"
            )
        return output


@dataclass
class Assembly:
    id: str
    name: str
    chapter: str
    parameters: list[Parameter]
    quantities: list[Quantity]
    criteria: list[Criterion] = field(default_factory=list)
    catalogs: list[Catalog] = field(default_factory=list)
    version: str = "1.0"

    def compute(self, values: dict, project_criteria: dict) -> dict:
        namespace: dict[str, Any] = dict(FORMULA_CONSTANTS)

        # 1. validated parameters
        for p in self.parameters:
            namespace[p.code] = p.validate(values.get(p.code, p.default))

        # 2. criteria: the project's value, otherwise the assembly default
        for c in self.criteria:
            namespace[c.code] = project_criteria.get(c.code, c.default)

        # 3. chained quantities, in declaration order
        result = {}
        for q in self.quantities:
            try:
                value = evaluate(q.formula, namespace, FORMULA_FUNCTIONS)
            except FormulaError as exc:
                raise ValueError(f"[{self.id}] formula of {q.code} failed: {exc}") from exc
            namespace[q.code] = value
            effective = {c.code: namespace[c.code] for c in self.criteria}
            result[q.code] = {
                "name": q.name,
                "unit": q.effective_unit(effective),
                "value": value,
                "cost_code": q.effective_cost_code(effective),
                "billable": q.billable,
                "formula": q.formula,
                "note": q.note,
            }
        # 4. catalogs: one quantity per entry declared by the project
        for catalog in self.catalogs:
            for key, q in catalog.expand(namespace).items():
                result[f"{catalog.parameter}:{key}"] = q

        return result
