"""Quantity take-off of a project package with the parametric engine.

A project package declares the contract's measurement criteria and a list of elements, each one
pointing to an assembly of the library with its parameters. The result keeps a detail line per
quantity (for traceability) and a consolidation per cost code (for pricing).
"""

from __future__ import annotations

import collections

from cubica.domain.engine import Assembly, Criterion
from cubica.domain.models import ConsolidatedItem, DetailLine, ProjectTakeoff


def compute_project(package: dict, library: dict[str, Assembly]) -> ProjectTakeoff:
    """Compute every element of ``package`` and consolidate the results by cost code."""
    project_criteria = package["measurement_criteria"]

    known: dict[str, Criterion] = {}
    for assembly in library.values():
        for c in assembly.criteria:
            known[c.code] = c
    criteria = [(c, project_criteria.get(code, c.default)) for code, c in sorted(known.items())]

    detail: list[DetailLine] = []
    consolidated = collections.defaultdict(lambda: {"name": "", "unit": "", "value": 0.0})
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
            # Consolidation is per cost code: one item may receive contributions from several
            # assemblies (blinding under footings and beams, global reinforcing steel).
            entry = consolidated[q["cost_code"]]
            if not entry["name"]:
                entry["name"] = q["name"]
                entry["unit"] = q["unit"]
            entry["value"] += q["value"]

    items = [
        ConsolidatedItem(
            cost_code=code, description=d["name"], unit=d["unit"], quantity=round(d["value"], 2)
        )
        for code, d in sorted(consolidated.items(), key=lambda item: str(item[0]))
    ]
    return ProjectTakeoff(
        project=package.get("project", {}), criteria=criteria, detail=detail, items=items
    )
