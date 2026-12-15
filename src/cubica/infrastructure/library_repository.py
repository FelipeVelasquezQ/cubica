"""Loading and validation of the assembly library (``library.json``).

The library is plain data, editable without programming. This module turns it into engine
objects and reports every structural problem it can detect before a project is computed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from cubica.domain.engine import (
    FORMULA_CONSTANTS,
    FORMULA_FUNCTIONS,
    Assembly,
    Catalog,
    Criterion,
    Parameter,
    Quantity,
)
from cubica.domain.formulas import FormulaError, gives_whole_number, referenced_names, validate
from cubica.infrastructure.paths import library_path

# Cost code of the CUBICA chapters: chapter, sub-chapter, item ("03.05.01").
COST_CODE = re.compile(r"\d\d\.\d\d\.\d\d")


def _assembly(d: dict) -> Assembly:
    return Assembly(
        id=d["id"],
        name=d["name"],
        chapter=d.get("chapter", ""),
        version=str(d.get("version", "1.0")),
        parameters=[Parameter(**p) for p in d.get("parameters", [])],
        criteria=[Criterion(**c) for c in d.get("criteria", [])],
        quantities=[
            Quantity(
                **{
                    **q,
                    "alt_cost_code": tuple(q["alt_cost_code"]) if q.get("alt_cost_code") else None,
                }
            )
            for q in d.get("quantities", [])
        ],
        catalogs=[
            Catalog(
                parameter=c["parameter"],
                unit=c["unit"],
                factor=c.get("factor", 1.0),
                items={k: tuple(v) for k, v in c["items"].items()},
            )
            for c in d.get("catalogs", [])
        ],
    )


def _read(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def load_library(path: Path | str | None = None) -> dict[str, Assembly]:
    """Load the library and return its assemblies by id."""
    data = _read(Path(path) if path else library_path())
    library: dict[str, Assembly] = {}
    for d in data.get("assemblies", []):
        assembly = _assembly(d)
        if assembly.id in library:
            raise ValueError(f"Duplicate assembly: {assembly.id}")
        library[assembly.id] = assembly
    return library


def validate_library(path: Path | str | None = None) -> list[str]:
    """Check the library and return the list of problems found (empty when valid)."""
    path = Path(path) if path else library_path()
    try:
        data = _read(path)
    except FileNotFoundError:
        return [f"File not found: '{path}'"]
    except json.JSONDecodeError as exc:
        return [f"JSON syntax error, line {exc.lineno}: {exc.msg}. Check commas and quotes."]

    problems: list[str] = []
    seen: set[str] = set()
    # cost code -> {units it is measured in: (unit, "[assembly] quantity")}
    units_by_cost_code: dict[str, dict[str, str]] = {}
    # chapter -> {numbering style: "[assembly] code"}
    numbering: dict[str, dict[bool, str]] = {}
    for d in data.get("assemblies", []):
        aid = d.get("id", "(no id)")
        if aid in seen:
            problems.append(f"[{aid}] is declared twice")
        seen.add(aid)

        for key in ("id", "name"):
            if not d.get(key):
                problems.append(f"[{aid}] missing required field '{key}'")

        try:
            assembly = _assembly(d)
        except (KeyError, TypeError, ValueError) as exc:
            problems.append(f"[{aid}] could not be built: {exc}")
            continue

        names = {p.code for p in assembly.parameters}
        names |= {c.code for c in assembly.criteria}
        names |= set(FORMULA_CONSTANTS)
        quantity_codes: list[str] = []

        for q in assembly.quantities:
            if q.code in quantity_codes:
                problems.append(f"[{aid}] quantity '{q.code}' declared twice")
            try:
                validate(q.formula, FORMULA_FUNCTIONS)
            except FormulaError as exc:
                problems.append(f"[{aid}] formula of '{q.code}' is not valid: {exc}")
                quantity_codes.append(q.code)
                continue
            missing = referenced_names(q.formula) - names - set(quantity_codes)
            if missing:
                problems.append(
                    f"[{aid}] formula of '{q.code}' uses {sorted(missing)}, which are not "
                    f"parameters, criteria or earlier quantities"
                )
            criteria = {c.code: c for c in assembly.criteria}
            if q.alt_cost_code:
                code = q.alt_cost_code[0]
                if code not in criteria:
                    problems.append(
                        f"[{aid}] '{q.code}' points to criterion '{code}', which is not declared"
                    )
            if q.unit == "ea" and not q.code.startswith("_") and not gives_whole_number(q.formula):
                problems.append(
                    f"[{aid}] '{q.code}' counts units (ea): round its formula with ceil(...)"
                )
            for cost_code in filter(None, [q.cost_code, q.alt_cost_code and q.alt_cost_code[2]]):
                numbering.setdefault(assembly.chapter, {}).setdefault(
                    bool(COST_CODE.fullmatch(cost_code)), f"[{aid}] {cost_code}"
                )
            if q.unit_from and q.unit_from not in criteria:
                problems.append(
                    f"[{aid}] '{q.code}' takes its unit from criterion '{q.unit_from}', "
                    f"which is not declared"
                )
            elif q.billable:
                # a unit chosen by a criterion is one unit per option, never "m2/m3"
                unit = "/".join(criteria[q.unit_from].options) if q.unit_from else q.unit
                codes = [q.cost_code, q.alt_cost_code[2] if q.alt_cost_code else None]
                for cost_code in filter(None, codes):
                    units_by_cost_code.setdefault(cost_code, {}).setdefault(
                        unit, f"[{aid}] {q.code}"
                    )
            quantity_codes.append(q.code)

        parameter_codes = {p.code for p in assembly.parameters}
        for catalog in assembly.catalogs:
            if catalog.parameter not in parameter_codes:
                problems.append(f"[{aid}] catalog '{catalog.parameter}' has no matching parameter")
            for key, value in catalog.items.items():
                if len(value) != 2:
                    problems.append(
                        f"[{aid}] item '{key}' of catalog '{catalog.parameter}' "
                        f"must be [name, cost_code]"
                    )

        for c in assembly.criteria:
            if c.default not in c.options:
                problems.append(
                    f"[{aid}] criterion '{c.code}' has default '{c.default}', "
                    f"which is not among its options {c.options}"
                )

    # one numbering per chapter: "03.05.01" and "3.4" in one chapter sort and group apart
    for chapter, styles in sorted(numbering.items()):
        if len(styles) > 1:
            problems.append(
                f"chapter '{chapter}' mixes cost codes like {styles[True]} and {styles[False]}: "
                f"number the whole chapter one way"
            )

    # quantities under one cost code are added together, so they must share a unit
    for cost_code, units in sorted(units_by_cost_code.items()):
        if len(units) > 1:
            where = ", ".join(f"{unit} ({source})" for unit, source in sorted(units.items()))
            problems.append(f"cost code '{cost_code}' is measured in different units: {where}")
    return problems
