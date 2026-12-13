"""Quick take-off: turns classified layers into line items.

Every line item states whether its value came from the plan or from an assumption, so the two
can never be confused:

    MEASURED   comes from the plan: lengths, counts and areas.
    ASSUMED    is not on the plan: thicknesses, heights, linear weights. Each value carries its
               provenance and can be changed.

A quantity is never invented silently: when data is missing, the item is flagged as assumed and
the source of the assumption is shown.
"""

from __future__ import annotations

import collections

from cubica.domain.tables import ASSUMPTIONS, DEFAULT_PURLIN_PROFILE, PROFILE_WEIGHTS

# concept -> [(description, unit, formula over the available variables)]
TAKEOFF_RULES: dict[str, list[tuple[str, str, str]]] = {
    "footing": [
        ("Footing concrete", "m3", "area * footing_depth"),
        ("Lean-concrete blinding", "m2", "area * 1.10"),
        ("Excavation", "m3", "area * 1.30 * excavation_depth"),
        ("Compacted backfill", "m3", "area*1.30*excavation_depth - area*footing_depth"),
        ("Haul-off of surplus material", "m3", "area * 1.30 * excavation_depth"),
    ],
    "pedestal": [
        ("Pedestal concrete", "m3", "count * pedestal_section**2 * pedestal_height"),
    ],
    "beam": [
        ("Beam concrete", "m3", "length * grade_beam_section**2"),
        ("Beam excavation", "m3", "length * (grade_beam_section+0.20) * excavation_depth"),
    ],
    "column": [
        ("Steel column", "kg", "count * column_height * weight"),
        ("Base plate", "ea", "count"),
        ("Anchor bolts", "ea", "count * 8"),
    ],
    "purlin": [
        ("Roof purlin", "kg", "length * weight"),
        ("Sag rods", "kg", "length * 0.05"),
    ],
    "steel_profile": [
        ("Structural steel profiles", "kg", "length * weight"),
    ],
    "truss": [
        ("Steel truss", "kg", "length * weight"),
    ],
    "slab": [
        ("Slab", "m2", "area"),
        ("Slab concrete", "m3", "area * slab_thickness"),
        ("Shrinkage mesh", "kg", "area * 2.20"),
    ],
    "wall": [
        ("Wall", "m2", "length * wall_height"),
        ("Render", "m2", "length * wall_height * 2"),
    ],
    "rebar": [
        ("Reinforcing steel", "kg", "length * 0.99"),
    ],
    # plumbing
    "plumbing_pipe": [
        ("Pipe", "m", "length"),
        ("Pipe fittings", "ls", "length * pipe_fittings"),
    ],
    "sanitary_fixture": [
        ("Sanitary fixture", "ea", "count"),
        ("Water supply point", "pt", "count"),
        ("Drainage point", "pt", "count"),
    ],
    "inspection_box": [("Inspection box", "ea", "count")],
    "plumbing_point": [("Plumbing point", "pt", "count")],
    # electrical
    "light_fixture": [("Light fixture", "ea", "count"), ("Lighting outlet", "ea", "count")],
    "outlet": [("Receptacle", "ea", "count"), ("Power outlet", "ea", "count")],
    "switch": [("Switch", "ea", "count")],
    "panelboard": [("Panelboard", "ea", "count")],
    "conduit": [("Conduit", "m", "length"), ("Conduit fittings", "ls", "length * 0.15")],
    "service_feeder": [("Service feeder", "m", "length")],
    # voice, data and security
    "data_point": [
        ("Data point", "ea", "count"),
        ("UTP cable", "m", "count * 40"),
        ("Patch cord", "ea", "count * 2"),
    ],
    "rack": [("Communications rack", "ea", "count")],
    "camera": [("Camera", "ea", "count"), ("Camera UTP cable", "m", "count * 45")],
    # hvac
    "hvac_unit": [
        ("HVAC unit", "ea", "count"),
        ("Refrigerant piping", "m", "count * 15"),
    ],
    "duct": [("Sheet-metal duct", "m2", "length * 1.20")],
    "grille": [("Grille or diffuser", "ea", "count")],
    # architecture
    "floor": [("Floor finish", "m2", "area")],
    "ceiling": [("Ceiling", "m2", "area")],
    "door": [("Door", "ea", "count")],
    "window": [("Window", "m2", "area")],
}


def profile_weight(layer: str, concept: str) -> float | None:
    """Infer the linear weight (kg/m) from the layer name."""
    compact = layer.upper().replace(" ", "")
    for designation, weight in PROFILE_WEIGHTS.items():
        if designation.replace("-", "") in compact.replace("-", ""):
            return weight
    if concept == "purlin":
        return PROFILE_WEIGHTS[DEFAULT_PURLIN_PROFILE]
    return None


def required_assumptions(classification: list[dict]) -> list[str]:
    """Assumptions needed to quantify THIS plan.

    Asking for all of them every time would be a survey; only those used by the line items
    this plan will produce are requested.
    """
    needed: list[str] = []
    seen: set[str] = set()
    for layer in classification:
        concept = layer.get("concept")
        if not concept or concept not in TAKEOFF_RULES or concept in seen:
            continue
        seen.add(concept)
        for _description, _unit, formula in TAKEOFF_RULES[concept]:
            for key in ASSUMPTIONS:
                if key in formula and key not in needed:
                    needed.append(key)
    return needed


def build_line_items(
    classification: list[dict], assumptions: dict | None = None
) -> tuple[list[dict], list[str]]:
    """Turn the classifier output into line items.

    Returns ``(items, warnings)``. Each item says whether its value came from the plan or from
    an assumption.
    """
    values = {key: a.value for key, a in ASSUMPTIONS.items()}
    if assumptions:
        values.update(assumptions)

    items: list[dict] = []
    warnings: list[str] = []

    for layer in classification:
        concept = layer.get("concept")
        if not concept or concept not in TAKEOFF_RULES:
            if concept is None and layer["entities"] > 5:
                warnings.append(
                    f"Unclassified layer: {layer['layer']} "
                    f"({layer['entities']} entities, {layer['length']:,.1f} m)"
                )
            continue

        context = dict(values)
        context["count"] = layer["entities"]
        context["length"] = layer["length"]
        # an area layer measures area; a linear layer measures length
        context["area"] = layer["length"] if layer["behaviour"] == "area" else 0.0
        weight = profile_weight(layer["layer"], concept)
        context["weight"] = weight or 0.0

        for description, unit, formula in TAKEOFF_RULES[concept]:
            try:
                value = eval(formula, {"__builtins__": {}}, context)
            except Exception:
                continue
            if not value or value <= 0:
                continue
            tokens = set(
                formula.replace("*", " ")
                .replace("+", " ")
                .replace("-", " ")
                .replace("(", " ")
                .replace(")", " ")
                .split()
            )
            assumed = sorted(tokens & set(ASSUMPTIONS))
            if "weight" in tokens and weight is None:
                warnings.append(
                    f"{layer['layer']}: the linear weight could not be inferred; "
                    f"line item '{description}' was not computed"
                )
                continue
            items.append(
                {
                    "layer": layer["layer"],
                    "concept": concept,
                    "description": description,
                    "unit": unit,
                    "quantity": round(value, 2),
                    "origin": "measured" if not assumed else "measured + assumed",
                    "assumptions": assumed,
                    "formula": formula,
                }
            )

    return items, warnings


def consolidate(items: list[dict]) -> list[dict]:
    """Add up identical line items while keeping the traceability of each one."""
    grouped: collections.OrderedDict = collections.OrderedDict()
    for item in items:
        key = (item["description"], item["unit"])
        if key not in grouped:
            grouped[key] = {
                "description": item["description"],
                "unit": item["unit"],
                "quantity": 0.0,
                "layers": [],
                "assumptions": set(),
            }
        grouped[key]["quantity"] += item["quantity"]
        grouped[key]["layers"].append(item["layer"])
        grouped[key]["assumptions"].update(item["assumptions"])
    output = []
    for entry in grouped.values():
        entry["quantity"] = round(entry["quantity"], 2)
        entry["assumptions"] = sorted(entry["assumptions"])
        entry["layers"] = sorted(set(entry["layers"]))
        output.append(entry)
    return output
