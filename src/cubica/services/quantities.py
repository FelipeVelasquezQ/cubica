"""Quantity take-off of a project package with the parametric engine.

A project package declares the contract's measurement criteria and a list of elements, each one
pointing to an assembly of the library with its parameters. The result keeps a detail line per
quantity (for traceability) and a consolidation per cost code (for pricing).
"""

from __future__ import annotations

import collections

from cubica.domain.engine import Assembly, Criterion
from cubica.domain.models import ConsolidatedItem, DetailLine, LineItem, ProjectTakeoff
from cubica.domain.takeoff import consolidation_key
from cubica.domain.wording import count


def compute_project(package: dict, library: dict[str, Assembly]) -> ProjectTakeoff:
    """Compute every element of ``package`` and consolidate the results by cost code."""
    project_criteria = package["measurement_criteria"]

    known: dict[str, Criterion] = {}
    for assembly in library.values():
        for c in assembly.criteria:
            known[c.code] = c
    criteria = [(c, project_criteria.get(code, c.default)) for code, c in sorted(known.items())]

    detail: list[DetailLine] = []
    consolidated = collections.defaultdict(lambda: {"name": "", "value": 0.0})
    pending = [e["mark"] for e in package["elements"] if e.get("pending")]
    if pending:
        raise ValueError(
            f"Pending values in {count(len(pending), 'element')}: {', '.join(pending[:10])}. "
            f"Complete them before computing quantities."
        )
    for element in package["elements"]:
        assembly = library[element["assembly"]]
        result = assembly.compute(element["parameters"], project_criteria)
        # The same assembly may feed different chapters (an annex building repeats the main
        # structure under its own coding). The remap changes the cost code without touching
        # the assembly.
        remap = element.get("cost_code_remap") or {}
        for code, q in result.items():
            if code in remap:
                q["cost_code"] = remap[code]
        for q in result.values():
            if not q["billable"]:
                continue
            # a measurement criterion may cancel an item (formwork inside the cost item);
            # it is not carried to the consolidation with a zero quantity
            if not q["value"]:
                continue
            detail.append(
                DetailLine(
                    mark=element["mark"],
                    assembly=assembly.id,
                    plan=element.get("plan", ""),
                    revision=element.get("revision", ""),
                    origin=element.get("origin", ""),
                    cost_code=q["cost_code"],
                    description=q["name"],
                    unit=q["unit"],
                    quantity=q["value"],
                    formula=q["formula"],
                )
            )
            # one item may receive contributions from several assemblies (blinding under
            # footings and beams, global reinforcing steel): see consolidation_key
            entry = consolidated[consolidation_key(q["cost_code"], q["name"], q["unit"])]
            if not entry["name"]:
                entry["name"] = q["name"]
            entry["value"] += q["value"]

    items = [
        ConsolidatedItem(
            cost_code=code, description=d["name"], unit=unit, quantity=round(d["value"], 2)
        )
        for (code, _description, unit), d in sorted(
            consolidated.items(), key=lambda kv: (str(kv[0][0]), kv[0][1], kv[0][2])
        )
    ]
    return ProjectTakeoff(
        project=package.get("project", {}), criteria=criteria, detail=detail, items=items
    )


def takeoff_from_line_items(
    items: list[LineItem],
    library: dict[str, Assembly],
    project: dict,
    criteria: dict[str, str] | None = None,
) -> ProjectTakeoff:
    """Build the project take-off of a quick take-off, ready for the project workbook.

    Items computed with a library assembly keep its cost code; direct items have none and are
    consolidated by description and unit.
    """
    criteria = criteria or {}
    used = {item.assembly for item in items if item.assembly}
    known = {c.code: c for aid in sorted(used) for c in library[aid].criteria}
    applied = [(c, criteria.get(code, c.default)) for code, c in sorted(known.items())]

    detail = [
        DetailLine(
            mark=item.layer,
            assembly=item.assembly or "-",
            plan=item.plan,
            revision="",
            origin=item.origin,
            cost_code=item.cost_code,
            description=item.description,
            unit=item.unit,
            quantity=item.quantity,
            formula=item.formula,
            assumptions=item.assumptions,
        )
        for item in items
    ]
    totals: dict[tuple, float] = {}
    names: dict[tuple, str] = {}
    for item in items:
        key = consolidation_key(item.cost_code, item.description, item.unit)
        totals[key] = totals.get(key, 0.0) + item.quantity
        names.setdefault(key, item.description)
    ordered = sorted(totals, key=lambda key: (key[0] is None, str(key[0]), key[1]))
    consolidated = [
        ConsolidatedItem(
            cost_code=key[0], description=names[key], unit=key[2], quantity=round(totals[key], 2)
        )
        for key in ordered
    ]
    return ProjectTakeoff(project=project, criteria=applied, detail=detail, items=consolidated)
