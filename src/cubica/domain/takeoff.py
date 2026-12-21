"""Quick take-off: turns classified layers into line items.

Every line item states whether its value came from the plan or from an assumption, so the two
can never be confused:

    MEASURED   comes from the plan: lengths, counts and areas.
    ASSUMED    is not on the plan: thicknesses, heights, linear weights. Each value carries its
               provenance and can be changed.

Two routes produce the items, both traceable:

* **Assemblies** - concepts with a matching assembly of the library (footings, grade beams,
  slabs, walls, floors, ceilings, roof purlins) are computed by the parametric engine, with the
  same formulas, cost codes and measurement criteria as a full project.
* **Direct rules** - the remaining concepts (devices, fixtures, pipes, steel profiles...) use a
  short formula over the measured count, length or area.

A quantity is never invented or dropped silently: missing data, failing formulas and unknown
weights all produce a warning.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, replace

from cubica.domain.engine import Assembly
from cubica.domain.formulas import FormulaError, evaluate, referenced_names
from cubica.domain.models import ConsolidatedLine, LayerClassification, LineItem
from cubica.domain.tables import ASSUMPTIONS, PROFILE_WEIGHTS
from cubica.domain.vocabulary import SUSPENDED_BEAM, beam_level, suspended_slab_mark
from cubica.domain.wording import count

MEASURED = "measured"
MEASURED_AND_ASSUMED = "measured + assumed"

# Route 1: concepts computed with an assembly of the library


@dataclass(frozen=True)
class AssemblyMapping:
    """How a classified layer becomes the parameters of a library assembly."""

    assembly: str
    measure: str  # what the plan must provide: area | length | count
    parameters: Callable[[LayerClassification, dict[str, float]], dict[str, float]]
    assumptions: tuple[str, ...]  # keys of ASSUMPTIONS used by ``parameters``


def _footing_parameters(layer: LayerClassification, v: dict[str, float]) -> dict[str, float]:
    # Footings of equal plan area are treated as square: concrete, excavation and steel depend
    # on the area; only formwork depends (slightly) on the proportions.
    side = math.sqrt(layer.area / layer.pieces)
    return {
        "N": layer.pieces,
        "Lx": round(side, 3),
        "Ly": round(side, 3),
        "h": v["footing_depth"],
        "a": v["pedestal_section"],
        "b": v["pedestal_section"],
        "h_ped": v["pedestal_height"],
        "H_exc": v["excavation_depth"],
    }


def _purlin_parameters(layer: LayerClassification, v: dict[str, float]) -> dict[str, float]:
    return {
        "n_purlins": layer.entities,
        "L_purlin": layer.length,
        # the profile named on the layer, else the usual purlin (see DEFAULT_PURLIN_MAPPING)
        "kg_purlin": profile_weight(layer.layer) or v["purlin_weight"],
    }


ASSEMBLY_MAPPINGS: dict[str, AssemblyMapping] = {
    "footing": AssemblyMapping(
        "STR-FTG-ISO",
        "area",
        _footing_parameters,
        ("footing_depth", "pedestal_section", "pedestal_height", "excavation_depth"),
    ),
    "beam": AssemblyMapping(
        "STR-BEAM-GRD",
        "length",
        lambda layer, v: {
            "L": layer.length,
            "b": v["grade_beam_section"],
            "h": v["grade_beam_section"],
            "H_exc": v["excavation_depth"],
        },
        ("grade_beam_section", "excavation_depth"),
    ),
    "slab": AssemblyMapping(
        "STR-SLAB-SOG",
        "area",
        lambda layer, v: {"area": layer.area, "e": v["slab_thickness"]},
        ("slab_thickness",),
    ),
    "wall": AssemblyMapping(
        "ARC-WALL-MAS",
        "length",
        # openings are not on a plan as data: the gross wall is measured and a warning says so
        lambda layer, v: {
            "L": layer.length,
            "H": v["wall_height"],
            "e": v["wall_thickness"],
            "openings": [],
        },
        ("wall_height", "wall_thickness"),
    ),
    "floor": AssemblyMapping("ARC-FLR-TIL", "area", lambda layer, _v: {"area": layer.area}, ()),
    "ceiling": AssemblyMapping("ARC-CLG-SUS", "area", lambda layer, _v: {"area": layer.area}, ()),
    "purlin": AssemblyMapping("STR-ROOF-STL", "length", _purlin_parameters, ()),
}

# Beams are grade beams unless their layer or labels say they are suspended (see
# vocabulary.beam_level); a suspended beam has no excavation, blinding or backfill.
SUSPENDED_BEAM_MAPPING = AssemblyMapping(
    "STR-BEAM-SUS",
    "length",
    lambda layer, v: {"L": layer.length, "b": v["beam_width"], "h": v["beam_depth"]},
    ("beam_width", "beam_depth"),
)


# Slabs whose layer or labels say they are suspended (vocabulary.suspended_slab_mark): no
# subbase; formwork and shoring follow the contract criterion; reinforcing steel needs the design.
SUSPENDED_SLAB_MAPPING = AssemblyMapping(
    "STR-SLAB-SUS",
    "area",
    lambda layer, v: {"area": layer.area, "e": v["slab_thickness"]},
    ("slab_thickness",),
)


# Columns whose layer names no steel profile and that are drawn as closed outlines are concrete
# columns: square, with the plan area of each outline, and the usual column height.
CONCRETE_COLUMN_MAPPING = AssemblyMapping(
    "STR-COL-RECT",
    "area",
    lambda layer, v: {
        "N": layer.pieces,
        "a": round(math.sqrt(layer.area / layer.pieces), 3),
        "b": round(math.sqrt(layer.area / layer.pieces), 3),
        "H": v["column_height"],
    },
    ("column_height",),
)


def is_concrete_column(layer: LayerClassification) -> bool:
    """A column layer with no steel profile in its name and closed outlines to measure."""
    return (
        layer.concept == "column"
        and profile_weight(layer.layer) is None
        and layer.pieces > 0
        and layer.area > 0
    )


# Purlins on a layer that names no profile weigh the usual purlin: an assumption, named on the
# line item and asked in the application.
DEFAULT_PURLIN_MAPPING = replace(ASSEMBLY_MAPPINGS["purlin"], assumptions=("purlin_weight",))


def is_suspended_slab(layer: LayerClassification) -> bool:
    """Whether a slab layer is quantified as a suspended slab rather than a slab on grade."""
    return (
        layer.concept == "slab"
        and suspended_slab_mark([layer.layer, *(e.text for e in layer.evidence)]) is not None
    )


def is_suspended_beam(layer: LayerClassification) -> bool:
    """Whether a beam layer is quantified as suspended beams rather than grade beams."""
    return beam_level([layer.layer, *(e.text for e in layer.evidence)]) == "suspended"


def _mapping_for(layer: LayerClassification) -> tuple[AssemblyMapping, list[str]]:
    """The assembly mapping of a classified layer, and the warning its choice needs."""
    if is_concrete_column(layer):
        return CONCRETE_COLUMN_MAPPING, [
            f"{layer.layer}: no steel profile in the layer name, so the columns are quantified "
            f"as concrete, square, with the plan area of each outline; if they are steel, name "
            f"the profile on the layer (for example 'COLUMNAS HEA200') and compute again"
        ]
    mapping = ASSEMBLY_MAPPINGS[layer.concept]
    if layer.concept == "purlin" and profile_weight(layer.layer) is None:
        return DEFAULT_PURLIN_MAPPING, []
    if layer.concept == "slab":
        if is_suspended_slab(layer):
            mark = suspended_slab_mark([layer.layer, *(e.text for e in layer.evidence)])
            return SUSPENDED_SLAB_MAPPING, [
                f"{layer.layer}: quantified as a solid suspended slab because of '{mark}' (no "
                f"subbase); its reinforcing steel is not computed, it needs the slab design. If "
                f"it is a slab on grade, rename the layer (for example 'PLACA CONTRAPISO') and "
                f"compute again"
            ]
        return mapping, []
    if layer.concept != "beam":
        return mapping, []
    texts = [layer.layer, *(e.text for e in layer.evidence)]
    level = beam_level(texts)
    if level == "suspended":
        mark = next(t for t in texts if SUSPENDED_BEAM.search(t))
        return SUSPENDED_BEAM_MAPPING, [
            f"{layer.layer}: quantified as suspended beams (no excavation, blinding or backfill) "
            f"because of '{mark}'; if they are grade beams, rename the layer (for example "
            f"'VIGAS CIMENTACION') and compute again"
        ]
    if level is None:
        return mapping, [
            f"{layer.layer}: quantified as grade beams (with excavation, blinding and backfill) "
            f"because nothing on the layer or its labels says the level; if they are suspended "
            f"beams, rename the layer (for example 'VIGAS AEREAS') and compute again"
        ]
    return mapping, []


# Layers whose entities are elements that can be counted (blocks, closed outlines). A layer of
# loose lines does not say how many doors or devices it draws.
COUNTABLE_BEHAVIOURS = frozenset({"point", "area"})

# Concepts whose direct rules all describe steel: without a profile on the layer the element may
# be concrete, and a base plate or anchor bolts would be invented.
STEEL_ONLY_CONCEPTS = frozenset({"column"})

# Concepts whose assembly deducts openings that a plan does not list.
GROSS_MEASUREMENT = frozenset({"wall"})

# Concepts measured by the length of every drawn line: if the element is drawn by both faces,
# the length is doubled. The diagnosis detects outlines; the user decides.
DRAWN_BY_FACES = frozenset({"beam", "wall"})

# Route 2: direct rules

# concept -> [(description, unit, formula over count, length, area, weight and assumptions)].
# Every number that is not on the plan is a named assumption of tables.ASSUMPTIONS, never a
# literal: the line item then says which values it used and the user can change them.
DIRECT_RULES: dict[str, list[tuple[str, str, str]]] = {
    "pedestal": [
        ("Pedestal concrete", "m3", "count * pedestal_section**2 * pedestal_height"),
    ],
    "column": [
        ("Steel column", "kg", "count * column_height * weight"),
        ("Base plate", "ea", "count"),
        ("Anchor bolts", "ea", "count * anchor_bolts_per_column"),
    ],
    "steel_profile": [
        ("Structural steel profiles", "kg", "length * weight"),
    ],
    "truss": [
        ("Steel truss", "kg", "length * weight"),
    ],
    "rebar": [
        ("Reinforcing steel", "kg", "length * rebar_kg_per_m"),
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
    "conduit": [
        ("Conduit", "m", "length"),
        ("Conduit fittings", "ls", "length * conduit_fittings"),
    ],
    "service_feeder": [("Service feeder", "m", "length")],
    "grounding": [("Grounding conductor", "m", "length")],
    # voice, data and security
    "data_point": [
        ("Data point", "ea", "count"),
        ("UTP cable", "m", "count * utp_per_data_point"),
        ("Patch cord", "ea", "count * patch_cords_per_point"),
    ],
    "rack": [("Communications rack", "ea", "count")],
    "camera": [("Camera", "ea", "count"), ("Camera UTP cable", "m", "count * utp_per_camera")],
    "access_control": [("Access control point", "ea", "count")],
    "detection": [("Fire detection device", "ea", "count")],
    # hvac
    "hvac_unit": [
        ("HVAC unit", "ea", "count"),
        ("Refrigerant piping", "m", "count * refrigerant_per_unit"),
    ],
    "duct": [("Sheet-metal duct", "m2", "length * duct_perimeter")],
    "grille": [("Grille or diffuser", "ea", "count")],
    "exhaust_fan": [("Exhaust fan", "ea", "count")],
    # architecture: a plan shows how many doors and windows there are, not their elevation area
    "door": [("Door", "ea", "count")],
    "window": [("Window", "ea", "count")],
}


def profile_weight(layer: str) -> float | None:
    """Linear weight (kg/m) of the steel profile a layer name designates, or ``None``.

    The designation must stand as a whole token: spaces, dashes and underscores inside it are
    ignored ("IPE 200", "IPE-200"), but it is not found inside a longer word or number
    ("IPE2000", "TIPE200").
    """
    name = layer.upper()
    for designation, weight in PROFILE_WEIGHTS.items():
        pattern = r"[\s_-]*".join(map(re.escape, designation.replace("-", "")))
        if re.search(rf"(?<![A-Z0-9]){pattern}(?![A-Z0-9])", name):
            return weight
    return None


def _direct_rule_assumptions(concept: str) -> set[str]:
    used: set[str] = set()
    for _description, _unit, formula in DIRECT_RULES.get(concept, []):
        used |= referenced_names(formula)
    return used & set(ASSUMPTIONS)


def required_assumptions(classification: list[LayerClassification]) -> list[str]:
    """Assumptions needed to quantify THIS plan, in the order of :data:`ASSUMPTIONS`.

    Asking for all of them every time would be a survey; only those used by the line items
    this plan will produce are requested.
    """
    needed: set[str] = set()
    for layer in classification:
        if layer.concept in ASSEMBLY_MAPPINGS:
            needed |= set(_mapping_for(layer)[0].assumptions)
        elif layer.concept:
            needed |= _direct_rule_assumptions(layer.concept)
    return [key for key in ASSUMPTIONS if key in needed]


def _measured_value(layer: LayerClassification, measure: str) -> float:
    return {"area": layer.area, "length": layer.length, "count": layer.count}[measure]


def _assembly_items(
    layer: LayerClassification,
    mapping: AssemblyMapping,
    values: dict[str, float],
    library: dict[str, Assembly],
    criteria: dict[str, str],
) -> tuple[list[LineItem], list[str]]:
    if not _measured_value(layer, mapping.measure) or (
        mapping.measure == "area" and not layer.pieces
    ):
        return [], [
            f"{layer.layer}: {layer.concept} is measured by {mapping.measure} and the layer has "
            f"none (an area needs closed outlines or blocks); nothing was computed"
        ]
    assembly = library.get(mapping.assembly)
    if assembly is None:
        return [], [f"{layer.layer}: assembly {mapping.assembly} is not in the library"]
    try:
        result = assembly.compute(mapping.parameters(layer, values), criteria)
    except ValueError as exc:
        return [], [f"{layer.layer}: {assembly.id} could not be computed ({exc})"]

    supplied = mapping.parameters(layer, values)
    defaults = {
        p.code: f"{p.code}={p.default}"
        for p in assembly.parameters
        if p.code not in supplied and p.default is not None
    }
    formulas = {q.code: q.formula for q in assembly.quantities}
    items = []
    for code, q in result.items():
        # non-billable quantities feed later formulas; a criterion may cancel an item (zero)
        if not (q["billable"] and q["value"]):
            continue
        # library defaults this quantity really uses, through the quantities it chains on
        used = {defaults[name] for name in _names_used(code, formulas) if name in defaults}
        assumed = tuple(sorted(set(mapping.assumptions) | used))
        items.append(
            LineItem(
                layer=layer.layer,
                concept=layer.concept,
                description=q["name"],
                unit=q["unit"],
                quantity=round(q["value"], 2),
                origin=MEASURED_AND_ASSUMED if assumed else MEASURED,
                assumptions=assumed,
                formula=q["formula"],
                cost_code=q["cost_code"],
                assembly=assembly.id,
            )
        )
    return items, []


def _names_used(code: str, formulas: dict[str, str]) -> set[str]:
    """Names a quantity reads, directly or through the earlier quantities it chains on."""
    names, pending = set(), [code]
    while pending:
        formula = formulas.get(pending.pop())
        for name in referenced_names(formula) if formula else ():
            if name not in names:
                names.add(name)
                pending.append(name)
    return names


def _direct_items(
    layer: LayerClassification, values: dict[str, float]
) -> tuple[list[LineItem], list[str]]:
    weight = profile_weight(layer.layer)
    context = {
        **values,
        "count": layer.count,
        "length": layer.length,
        "area": layer.area,
        "weight": weight or 0.0,
    }
    items: list[LineItem] = []
    warnings: list[str] = []
    if layer.concept in STEEL_ONLY_CONCEPTS and weight is None:
        described = ", ".join(f"'{d}'" for d, _unit, _formula in DIRECT_RULES[layer.concept])
        warnings.append(
            f"{layer.layer}: no steel profile in the layer name, so the elements may be concrete; "
            f"{described} were not computed. Name the profile on the layer (for example "
            f"'COLUMNAS HEA200') or quantify concrete columns by hand"
        )
        return items, warnings
    for description, unit, formula in DIRECT_RULES[layer.concept]:
        used = referenced_names(formula)
        if "count" in used and layer.behaviour not in COUNTABLE_BEHAVIOURS:
            warnings.append(
                f"{layer.layer}: '{description}' counts elements, and the layer is drawn with "
                f"loose lines ({layer.behaviour}); count them on the plan"
            )
            continue
        if "weight" in used and weight is None:
            warnings.append(
                f"{layer.layer}: the linear weight could not be inferred from the layer name; "
                f"line item '{description}' was not computed"
            )
            continue
        try:
            value = evaluate(formula, context)
        except FormulaError as exc:
            warnings.append(f"{layer.layer}: line item '{description}' failed ({exc})")
            continue
        if not value or value <= 0:
            measured = next((m for m in ("area", "length", "count") if m in used), "measure")
            warnings.append(
                f"{layer.layer}: line item '{description}' is zero (the layer has no {measured})"
            )
            continue
        assumed = tuple(sorted(used & set(ASSUMPTIONS)))
        items.append(
            LineItem(
                layer=layer.layer,
                concept=layer.concept,
                description=description,
                unit=unit,
                quantity=round(value, 2),
                origin=MEASURED_AND_ASSUMED if assumed else MEASURED,
                assumptions=assumed,
                formula=formula,
            )
        )
    return items, warnings


def build_line_items(
    classification: list[LayerClassification],
    library: dict[str, Assembly],
    assumptions: dict[str, float] | None = None,
    criteria: dict[str, str] | None = None,
) -> tuple[list[LineItem], list[str]]:
    """Turn the classifier output into line items.

    ``library`` provides the assemblies; ``assumptions`` override the default values of
    :data:`ASSUMPTIONS`; ``criteria`` are the contract's measurement criteria (assembly
    defaults otherwise). Returns ``(items, warnings)``.
    """
    values = {key: a.value for key, a in ASSUMPTIONS.items()}
    if assumptions:
        values.update(assumptions)
    criteria = criteria or {}

    items: list[LineItem] = []
    warnings: list[str] = []
    unclassified = [layer for layer in classification if layer.concept is None and layer.entities]
    if unclassified:  # one warning, longest first, so it does not bury the important ones
        unclassified.sort(key=lambda layer: -layer.length)
        listed = "; ".join(
            f"{layer.layer} ({count(layer.entities, 'entity', 'entities')}, {layer.length:,.1f} m)"
            for layer in unclassified
        )
        warnings.append(
            f"Unclassified layers, not quantified ({count(len(unclassified), 'layer')}, "
            f"longest first): {listed}"
        )
    for layer in classification:
        concept = layer.concept
        if concept is None:
            continue
        if concept in ASSEMBLY_MAPPINGS or is_concrete_column(layer):
            mapping, choice_warnings = _mapping_for(layer)
            new_items, new_warnings = _assembly_items(layer, mapping, values, library, criteria)
            new_warnings = choice_warnings + new_warnings
        elif concept in DIRECT_RULES:
            new_items, new_warnings = _direct_items(layer, values)
        else:
            new_items, new_warnings = (
                [],
                [
                    f"{layer.layer}: recognised as {concept}, which has no take-off rule yet; "
                    f"quantify it manually"
                ],
            )
        if concept in GROSS_MEASUREMENT and new_items:
            new_warnings.append(
                f"{layer.layer}: {concept} measured gross; deduct door and window openings"
            )
        if layer.nested:
            new_warnings.append(
                f"{layer.layer}: {count(layer.nested, 'closed outline')} drawn inside other "
                f"outlines (pedestals, openings or duplicates) not counted as pieces or area"
            )
        if concept in DRAWN_BY_FACES and new_items:
            new_warnings.append(
                f"{layer.layer}: the {concept} length adds every drawn line "
                f"({layer.length:,.1f} m); if it is drawn by both faces, halve it"
            )
        items += new_items
        warnings += new_warnings
    warnings += [
        f"{layer}: pedestal concrete is also computed with each footing (pedestal_section x "
        f"pedestal_height); if these pedestals sit on those footings, they are counted twice: "
        f"remove one of the two"
        for layer in double_counted_pedestals(items)
    ]
    return items, warnings


def double_counted_pedestals(items: list[LineItem]) -> list[str]:
    """Pedestal layers whose concrete may be counted twice: the footing assembly already
    includes one pedestal per footing."""
    if not any(i.concept == "footing" for i in items):
        return []
    return list(dict.fromkeys(i.layer for i in items if i.concept == "pedestal"))


def consolidation_key(cost_code: str | None, description: str, unit: str) -> tuple:
    """The one consolidation rule of CUBICA (screen, workbook and project packages): one line
    per cost code and unit; items without a cost code, one line per description and unit.
    Quantities in different units are never added together."""
    return (cost_code, "" if cost_code else description, unit)


def consolidate(items: list[LineItem]) -> list[ConsolidatedLine]:
    """Add up line items by :func:`consolidation_key`, keeping the traceability of each one."""
    grouped: dict[tuple, dict] = {}
    for item in items:
        entry = grouped.setdefault(
            consolidation_key(item.cost_code, item.description, item.unit),
            {
                "description": item.description,
                "quantity": 0.0,
                "layers": set(),
                "assumptions": set(),
            },
        )
        entry["quantity"] += item.quantity
        entry["layers"].add(item.layer)
        entry["assumptions"].update(item.assumptions)
    return [
        ConsolidatedLine(
            cost_code=cost_code,
            description=entry["description"],
            unit=unit,
            quantity=round(entry["quantity"], 2),
            layers=tuple(sorted(entry["layers"])),
            assumptions=tuple(sorted(entry["assumptions"])),
        )
        for (cost_code, _description, unit), entry in grouped.items()
    ]
