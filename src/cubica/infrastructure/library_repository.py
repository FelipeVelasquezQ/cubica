"""Loading and validation of the assembly library (``library.json``).

The library is plain data, editable without programming. This module turns it into engine
objects and reports every structural problem it can detect before a project is computed.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from cubica.domain.engine import (
    FORMULA_FUNCTIONS,
    Assembly,
    Catalog,
    Criterion,
    Parameter,
    Quantity,
)
from cubica.infrastructure.paths import library_path

PYTHON_KEYWORDS = {"if", "else", "and", "or", "not", "in", "for", "None", "True", "False", "is"}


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
        names |= set(FORMULA_FUNCTIONS)
        quantity_codes: list[str] = []

        for q in assembly.quantities:
            if q.code in quantity_codes:
                problems.append(f"[{aid}] quantity '{q.code}' declared twice")
            # names used by the formula, ignoring string literals and generator variables
            expr = re.sub(r"'[^']*'|\"[^\"]*\"", " ", q.formula)
            local_names = set(re.findall(r"\bfor\s+([A-Za-z_][A-Za-z_0-9]*)", expr))
            used = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", expr))
            used -= PYTHON_KEYWORDS | local_names
            missing = used - names - set(quantity_codes)
            if missing:
                problems.append(
                    f"[{aid}] formula of '{q.code}' uses {sorted(missing)}, which are not "
                    f"parameters, criteria or earlier quantities"
                )
            if q.alt_cost_code:
                code = q.alt_cost_code[0]
                if code not in {c.code for c in assembly.criteria}:
                    problems.append(
                        f"[{aid}] '{q.code}' points to criterion '{code}', which is not declared"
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
    return problems
