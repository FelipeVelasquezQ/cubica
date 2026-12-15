"""Link between a plan measurement and a project package.

Takes the output of :mod:`cubica.services.measurement` and builds a project package ready for
:mod:`cubica.services.quantities`, recording the origin of every value.

Golden rule: what comes from the plan is recorded as ``measured_on_plan``. What the assembly
needs and the plan does not give is listed as ``pending`` and must be completed by hand before
quantities are computed.

Link file::

    {"project": {...}, "measurement_criteria": {...},
     "elements": [{"mark": "Light roof", "assembly": "STR-ROOF-STL",
                   "from_measurement": {"n_purlins": "Roof purlin.count"},
                   "fixed_parameters": {"kg_purlin": 6.44}}]}
"""

from __future__ import annotations

from cubica.domain.engine import Assembly
from cubica.domain.wording import count


def build_package(
    measurement: dict, link: dict, library: dict[str, Assembly]
) -> tuple[dict, list[str]]:
    """Return ``(package, warnings)``."""
    measured = {
        m["mark"]: m for m in measurement.get("measurements", []) if m.get("status") == "MEASURED"
    }
    empty = [
        m["mark"] for m in measurement.get("measurements", []) if m.get("status") != "MEASURED"
    ]

    package: dict = {
        "project": link.get("project", {}),
        "measurement_criteria": link.get("measurement_criteria", {}),
        "elements": [],
    }
    warnings = [
        f"EMPTY LAYER: '{mark}' has no geometry on the plan. "
        f"Check the layer mapping before continuing."
        for mark in empty
    ]

    for entry in link.get("elements", []):
        assembly_id = entry["assembly"]
        assembly = library.get(assembly_id)
        if assembly is None:
            warnings.append(f"UNKNOWN ASSEMBLY: '{assembly_id}'")
            continue

        parameters = dict(entry.get("fixed_parameters", {}))
        pending: list[str] = []

        # parameters taken from the plan measurement
        for target, source in entry.get("from_measurement", {}).items():
            # split on the LAST dot: marks may contain dots (e.g. "PHR C 203x67x2.5")
            if "." not in source:
                pending.append(f"{target} (reference '{source}' has no field; use 'Mark.field')")
                continue
            mark, field_name = source.rsplit(".", 1)
            m = measured.get(mark)
            if m is None:
                available = ", ".join(sorted(measured)) or "none"
                pending.append(
                    f"{target} (measurement '{mark}' does not exist. Available: {available})"
                )
                continue
            value = m.get(field_name)
            if value is None:
                pending.append(f"{target} (measurement '{mark}' has no '{field_name}')")
                continue
            parameters[target] = value

        # check against the assembly definition
        # a parameter already reported as missing from the measurement is not listed twice
        reported = {entry.split(" ", 1)[0] for entry in pending}
        for p in assembly.parameters:
            missing = p.required and p.code not in parameters and p.default is None
            if missing and p.code not in reported:
                pending.append(f"{p.code} - {p.name} ({p.unit})")

        element = {
            "mark": entry.get("mark", assembly_id),
            "assembly": assembly_id,
            "origin": "measured_on_plan" if entry.get("from_measurement") else "manual_entry",
            "plan": measurement.get("plan") or link.get("plan", ""),
            "revision": measurement.get("revision") or link.get("revision", ""),
            "parameters": parameters,
        }
        if pending:
            element["pending"] = pending
            warnings.append(
                f"'{element['mark']}' needs {count(len(pending), 'value')} "
                "the plan does not provide"
            )
        package["elements"].append(element)

    return package, warnings
