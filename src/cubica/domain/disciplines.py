"""Discipline catalog.

For each design discipline it defines:

    patterns      how its elements are recognised in a plan (drawing-content regexes); an element
                  the classifier also knows reuses its pattern from vocabulary.CONCEPT_PATTERNS
    units         the unit each element is measured in
    deductions    elements that exist by relationship even when not drawn
    requirements  information needed before the element can be quantified
    ranges        reference ranges to estimate what cannot be determined

Scope is quantifying third-party designs: counting and measuring what the design says to build.
It does not verify design calculations (circuit loads, pipe sizing, cooling capacity are the
responsibility of each discipline's designer).
"""

from __future__ import annotations

import re
from typing import NamedTuple

from cubica.domain.vocabulary import CONCEPT_PATTERNS


class Deduction(NamedTuple):
    if_present: str
    then_exists: str
    reason: str
    computed_from: str


class Requirement(NamedTuple):
    needs: str
    because: str


ARCHITECTURE = {
    "name": "Architecture",
    "patterns": {
        "wall": CONCEPT_PATTERNS["wall"],
        "door": CONCEPT_PATTERNS["door"],
        "window": CONCEPT_PATTERNS["window"],
        "floor": CONCEPT_PATTERNS["floor"],
        "ceiling": CONCEPT_PATTERNS["ceiling"],
        "facade": r"FACHADA|A-FAC",
        "stair": r"ESCALERA|A-ESC",
        "furniture": r"MOBILIARIO|MUEBLE|A-MOB",
    },
    "units": {
        "wall": "m2",
        "door": "ea",
        "window": "m2",
        "floor": "m2",
        "ceiling": "m2",
        "facade": "m2",
        "stair": "m2",
        "furniture": "ea",
    },
    "deductions": [
        Deduction(
            "wall", "render", "every wall is finished on its faces", "area x number of faces"
        ),
        Deduction("wall", "paint", "every rendered surface is painted", "rendered area"),
        Deduction("floor", "skirting", "floors end in a skirting", "perimeter minus openings"),
        Deduction("floor", "levelling_screed", "tiling needs a levelling screed", "floor area"),
        Deduction("door", "frame", "every door has a frame", "one per door"),
        Deduction("ceiling", "edge_angle", "ceilings end in a perimeter angle", "perimeter"),
    ],
    "requirements": {
        "wall_height": Requirement("section or elevation", "the plan gives length, not height"),
        "opening_schedule": Requirement(
            "door and window schedule", "defines dimensions and quantity per type"
        ),
        "floor_finish": Requirement(
            "finishes plan or schedule", "defines which material goes in each room"
        ),
    },
    "ranges": {
        "wall_height": {
            "housing": (2.20, 2.60),
            "institutional": (2.80, 3.50),
            "commercial": (3.00, 4.50),
        }
    },
}

STRUCTURE = {
    "name": "Structure",
    "patterns": {
        "footing": CONCEPT_PATTERNS["footing"],
        "pedestal": CONCEPT_PATTERNS["pedestal"],
        "grade_beam": r"VIGA.*CIM|VC-|E-VCI",
        "column": CONCEPT_PATTERNS["column"],
        "beam": CONCEPT_PATTERNS["beam"],
        "purlin": CONCEPT_PATTERNS["purlin"],
        "truss": CONCEPT_PATTERNS["truss"],
        "slab": CONCEPT_PATTERNS["slab"],
        "structural_wall": r"MURO ?EST|PANTALLA",
        "bracing": r"RIOSTRA|CONTRAVIENTO|TENSOR",
    },
    "units": {
        "footing": "m3",
        "pedestal": "m3",
        "grade_beam": "m3",
        "column": "kg",
        "beam": "kg",
        "purlin": "kg",
        "truss": "kg",
        "slab": "m2",
        "structural_wall": "m3",
        "bracing": "kg",
    },
    "deductions": [
        Deduction("pedestal", "column", "every pedestal receives a column", "pedestal count"),
        Deduction("footing", "excavation", "every footing needs excavation", "footprint x depth"),
        Deduction(
            "footing", "blinding", "every footing is cast on blinding", "footprint + overbreak"
        ),
        Deduction(
            "footing",
            "backfill",
            "excavated volume not occupied is backfilled",
            "excavation minus occupied",
        ),
        Deduction(
            "footing", "haul_off", "surplus material is hauled off", "excavation minus backfill"
        ),
        Deduction("grade_beam", "excavation", "grade beams need excavation", "section x length"),
        Deduction(
            "column", "base_plate", "every steel column sits on a base plate", "one per column"
        ),
        Deduction(
            "column", "anchor_bolts", "every base plate has anchor bolts", "4 to 14 per plate"
        ),
        Deduction("purlin", "sag_rod", "purlins are braced with sag rods", "1 to 2 per bay"),
        Deduction("truss", "purlin", "roofs on trusses carry purlins", "width / spacing"),
        Deduction("slab", "mesh", "slabs carry shrinkage mesh", "area x kg/m2"),
        Deduction(
            "slab", "shear_connector", "composite sections need connectors", "beam length / spacing"
        ),
    ],
    "requirements": {
        "reinforcing_steel": Requirement("bar schedule", "without it there are no kg of rebar"),
        "column_height": Requirement("elevation, section or level table", "columns are vertical"),
        "footing_depth": Requirement(
            "section or footing schedule", "the plan gives the footprint, not the thickness"
        ),
        "excavation_depth": Requirement(
            "section or founding note", "natural ground level is not shown on plan"
        ),
        "truss_breakdown": Requirement(
            "truss detail or member table", "chords and diagonals cannot be weighed without it"
        ),
        "purlin_thickness": Requirement(
            "complete label or detail", "the gauge defines the linear weight"
        ),
    },
    "ranges": {
        "column_height": {
            "1 storey": (3.00, 4.00),
            "1 storey + roof": (4.50, 6.50),
            "2 storeys": (6.00, 8.00),
            "long span": (7.00, 11.00),
        },
        "footing_depth": {
            "up to 1.20 m": (0.30, 0.40),
            "1.20 to 2.00 m": (0.35, 0.50),
            "over 2.00 m": (0.45, 0.70),
        },
        "excavation_depth": {"shallow foundation": (0.80, 1.50)},
    },
}

PLUMBING = {
    "name": "Plumbing",
    "patterns": {
        "supply_pipe": r"SUMINISTRO|AGUA ?FRIA|AF-|PF\+?UAD|H-SUM",
        "hot_water_pipe": r"AGUA ?CALIENTE|AC-|H-CAL",
        "sanitary_pipe": r"SANITARI|AGUAS ?NEGRAS|AN-|H-SAN",
        "storm_pipe": r"LLUVIA|AGUAS ?LLUVIAS|AL-|H-LLU",
        "fire_protection": r"RCI|CONTRA ?INCEND|ROCIADOR|SPRINK|GABINETE",
        "fixture": CONCEPT_PATTERNS["sanitary_fixture"],
        "point": CONCEPT_PATTERNS["plumbing_point"],
        "box": CONCEPT_PATTERNS["inspection_box"],
        "tank": r"TANQUE|CISTERNA|EQUIPO ?DE ?PRESION",
    },
    "units": {
        "supply_pipe": "m",
        "hot_water_pipe": "m",
        "sanitary_pipe": "m",
        "storm_pipe": "m",
        "fire_protection": "m",
        "fixture": "ea",
        "point": "pt",
        "box": "ea",
        "tank": "ea",
    },
    "deductions": [
        Deduction(
            "fixture", "supply_point", "every fixture needs a supply point", "one per fixture"
        ),
        Deduction("fixture", "drain_point", "every fixture needs a drain point", "one per fixture"),
        Deduction(
            "fixture", "faucets", "every fixture has faucets and accessories", "one per fixture"
        ),
        Deduction(
            "sanitary_pipe",
            "box",
            "sanitary networks need inspection boxes",
            "every 15 to 20 m and at changes of direction",
        ),
        Deduction(
            "supply_pipe",
            "fittings",
            "every network has elbows, tees and reducers",
            "15 to 25% of the length",
        ),
        Deduction("storm_pipe", "downpipe", "roofs drain through downpipes", "one per roof area"),
        Deduction("supply_pipe", "valve", "each branch has a shut-off valve", "one per branch"),
        Deduction("tank", "pressure_set", "tanks need a pressure set", "one per tank"),
    ],
    "requirements": {
        "diameters": Requirement("diameter label per run", "the diameter sets the price per metre"),
        "riser_height": Requirement(
            "section, isometric or number of floors", "risers are vertical"
        ),
        "fixture_schedule": Requirement("sanitary fixture schedule", "defines type and quantity"),
        "isometric": Requirement("isometric or diagram", "defines fittings and real development"),
    },
    "ranges": {
        "riser_height": {"per floor": (2.80, 3.50)},
        "fittings_pct": {"supply network": (0.15, 0.25), "sanitary network": (0.10, 0.20)},
    },
}

ELECTRICAL = {
    "name": "Electrical",
    "patterns": {
        "light_fixture": CONCEPT_PATTERNS["light_fixture"],
        "outlet": CONCEPT_PATTERNS["outlet"],
        "switch": CONCEPT_PATTERNS["switch"],
        "outlet_box": r"SALIDA|VENTILADOR",
        "panelboard": CONCEPT_PATTERNS["panelboard"],
        "service_feeder": CONCEPT_PATTERNS["service_feeder"],
        "conduit": CONCEPT_PATTERNS["conduit"],
        "pull_box": r"CAJA ?DE ?PASO|CAJA ?DE ?INSPEC",
        "grounding": CONCEPT_PATTERNS["grounding"],
        "substation": r"SUBESTACION|TRANSFORMADOR|CELDA",
        "emergency": r"EMERGENCIA|SALIDA ?DE ?EMERGENCIA|EXIT",
    },
    "units": {
        "light_fixture": "ea",
        "outlet": "ea",
        "switch": "ea",
        "outlet_box": "ea",
        "panelboard": "ea",
        "service_feeder": "m",
        "conduit": "m",
        "pull_box": "ea",
        "grounding": "ls",
        "substation": "ls",
        "emergency": "ea",
    },
    "deductions": [
        Deduction(
            "light_fixture", "lighting_outlet", "every fixture needs its outlet", "one per fixture"
        ),
        Deduction(
            "outlet", "power_outlet", "every receptacle needs its outlet", "one per receptacle"
        ),
        Deduction(
            "light_fixture",
            "switch",
            "lighting is controlled by switches",
            "one per lighting circuit",
        ),
        Deduction(
            "outlet_box",
            "conductor",
            "every outlet is fed by a conductor",
            "conduit length x number of wires",
        ),
        Deduction(
            "conduit",
            "fittings",
            "conduit runs have bends, couplings and connectors",
            "10 to 20% of the length",
        ),
        Deduction("panelboard", "breaker", "each circuit has its breaker", "one per circuit"),
        Deduction(
            "panelboard", "service_feeder", "every panel is fed from upstream", "one per panel"
        ),
        Deduction("panelboard", "grounding", "every panel is grounded", "one per panel"),
        Deduction("pull_box", "cover", "every box has a cover", "one per box"),
    ],
    "requirements": {
        "load_schedule": Requirement(
            "load schedule per panel", "defines circuits, wire sizes and breakers"
        ),
        "wire_size": Requirement(
            "wire size label per circuit", "the gauge sets the price per metre"
        ),
        "single_line_diagram": Requirement(
            "single-line diagram", "defines the hierarchy of panels and feeders"
        ),
        "mounting_height": Requirement(
            "height legend or section",
            "receptacles, switches and fixtures sit at different heights",
        ),
    },
    "ranges": {
        "mounting_height": {
            "receptacle": (0.30, 0.40),
            "switch": (1.10, 1.40),
            "light fixture": (2.50, 3.50),
        },
        "fittings_pct": {"conduit": (0.10, 0.20)},
    },
}

VOICE_DATA = {
    "name": "Voice and data",
    "patterns": {
        "data_point": CONCEPT_PATTERNS["data_point"],
        "rack": CONCEPT_PATTERNS["rack"],
        "conduit": CONCEPT_PATTERNS["conduit"],
        "backbone": r"BACKBONE|FIBRA|TRONCAL",
        "wifi": r"WIFI|AP-|ACCESS ?POINT|INALAMBR",
        "telephony": r"TELEFON|VOIP",
    },
    "units": {
        "data_point": "ea",
        "rack": "ea",
        "conduit": "m",
        "backbone": "m",
        "wifi": "ea",
        "telephony": "ea",
    },
    "deductions": [
        Deduction(
            "data_point",
            "utp_cable",
            "every point is cabled to the rack",
            "distance to rack x 1.15",
        ),
        Deduction(
            "data_point", "patch_cord", "every point has patch cords at both ends", "two per point"
        ),
        Deduction(
            "data_point", "patch_port", "every point uses a patch panel port", "one per point"
        ),
        Deduction("data_point", "certification", "every point is certified", "one per point"),
        Deduction(
            "rack", "cable_manager", "racks carry horizontal cable managers", "one per 24 ports"
        ),
        Deduction("rack", "backbone", "each rack links to the main one", "one per secondary rack"),
        Deduction("conduit", "fittings", "conduit runs have bends and couplings", "10 to 20%"),
    ],
    "requirements": {
        "rack_location": Requirement("plan with rack location", "defines the length of each cable"),
        "category": Requirement("category specification", "CAT6 and CAT6A are priced differently"),
        "diagram": Requirement("network diagram", "defines backbone and hierarchy"),
    },
    "ranges": {
        "cable_length": {"average per point": (25.0, 55.0)},
        "cable_slack": {"factor over distance": (1.10, 1.20)},
    },
}

SECURITY = {
    "name": "CCTV and security",
    "patterns": {
        "camera": CONCEPT_PATTERNS["camera"],
        "access_control": CONCEPT_PATTERNS["access_control"],
        "detection": CONCEPT_PATTERNS["detection"],
        "recorder": r"NVR|DVR|GRABADOR|SERVIDOR ?DE ?VIDEO",
        "conduit": CONCEPT_PATTERNS["conduit"],
        "monitor": r"MONITOR|PANTALLA|VIDEOWALL",
    },
    "units": {
        "camera": "ea",
        "access_control": "ea",
        "detection": "ea",
        "recorder": "ea",
        "conduit": "m",
        "monitor": "ea",
    },
    "deductions": [
        Deduction(
            "camera", "utp_cable", "every IP camera is cabled to the NVR", "distance to rack x 1.15"
        ),
        Deduction("camera", "poe_port", "every IP camera needs a PoE port", "one per camera"),
        Deduction("camera", "mount", "every camera has a mounting bracket", "one per camera"),
        Deduction("recorder", "storage", "the recorder needs disks", "according to retention days"),
        Deduction("detection", "panel", "detectors connect to an alarm panel", "one per zone"),
        Deduction(
            "access_control", "lock", "every access point has a lock", "one per controlled door"
        ),
        Deduction("conduit", "fittings", "conduit runs have bends and couplings", "10 to 20%"),
    ],
    "requirements": {
        "nvr_location": Requirement("plan with NVR location", "defines the length of each cable"),
        "retention_days": Requirement("retention specification", "defines storage capacity"),
        "camera_type": Requirement(
            "camera schedule", "fixed, dome and PTZ are priced very differently"
        ),
    },
    "ranges": {"cable_length": {"average per camera": (30.0, 70.0)}},
}

HVAC = {
    "name": "HVAC",
    "patterns": {
        "indoor_unit": r"UNIDAD ?INTERIOR|EVAPORAD|FAN ?COIL|MINISPLIT|CASSETTE",
        "outdoor_unit": r"UNIDAD ?EXTERIOR|CONDENSAD|CHILLER|VRF",
        "duct": CONCEPT_PATTERNS["duct"],
        "grille": CONCEPT_PATTERNS["grille"],
        "refrigerant_pipe": r"REFRIGERANTE|LINEA ?DE ?REFRIG|COBRE",
        "exhaust_fan": CONCEPT_PATTERNS["exhaust_fan"],
        "control": r"TERMOSTATO|CONTROL|BMS",
    },
    "units": {
        "indoor_unit": "ea",
        "outdoor_unit": "ea",
        "duct": "m2",
        "grille": "ea",
        "refrigerant_pipe": "m",
        "exhaust_fan": "ea",
        "control": "ea",
    },
    "deductions": [
        Deduction(
            "indoor_unit",
            "refrigerant_pipe",
            "each unit connects through a refrigerant line",
            "distance to the outdoor unit",
        ),
        Deduction(
            "indoor_unit",
            "condensate_drain",
            "each indoor unit needs a condensate drain",
            "to the nearest drain point",
        ),
        Deduction("indoor_unit", "control", "each unit has a thermostat", "one per unit or zone"),
        Deduction("indoor_unit", "mount", "each unit has a mounting bracket", "one per unit"),
        Deduction("outdoor_unit", "base", "outdoor units sit on a base or bracket", "one per unit"),
        Deduction("duct", "insulation", "ducts are thermally insulated", "duct area"),
        Deduction("duct", "hanger", "ducts hang from supports", "every 1.5 to 2.5 m"),
        Deduction(
            "indoor_unit", "commissioning", "the system needs balancing and start-up", "lump sum"
        ),
    ],
    "requirements": {
        "capacity": Requirement("equipment schedule with capacity", "BTU or TR sets the price"),
        "line_lengths": Requirement(
            "plan with outdoor unit locations", "defines refrigerant line length"
        ),
        "duct_gauge": Requirement("sheet gauge specification", "defines the weight per m2"),
        "schematic": Requirement("schematic or diagram", "defines the system and its components"),
    },
    "ranges": {
        "refrigerant_length": {"average per unit": (8.0, 25.0)},
        "duct_weight": {"gauge 26 sheet (kg/m2)": (4.5, 5.5), "gauge 24 sheet (kg/m2)": (6.0, 7.0)},
    },
}

DISCIPLINES: dict[str, dict] = {
    "architecture": ARCHITECTURE,
    "structure": STRUCTURE,
    "plumbing": PLUMBING,
    "electrical": ELECTRICAL,
    "voice_data": VOICE_DATA,
    "security": SECURITY,
    "hvac": HVAC,
}


def detect_discipline(layers, labels, views) -> dict[str, int]:
    """Score each discipline by how many of its patterns appear in the drawing."""
    text = " ".join(list(layers) + list(labels) + list(views)).upper()
    scores = {
        key: sum(1 for pattern in d["patterns"].values() if re.search(pattern, text, re.IGNORECASE))
        for key, d in DISCIPLINES.items()
    }
    return dict(sorted(scores.items(), key=lambda item: -item[1]))


# ==========================================================================
# Structural package inventory (fixed relationships of any structure)
# --------------------------------------------------------------------------
# They do not depend on the project: if there are pedestals there are columns, if there are
# footings there is excavation. This is what reveals what is missing when only one plan arrives.
# ==========================================================================

PLAN_DEDUCTIONS: list[Deduction] = [
    Deduction("pedestal", "column", "every pedestal receives a column", "pedestal count"),
    Deduction(
        "footing", "excavation", "every footing needs excavation", "footprint x founding depth"
    ),
    Deduction(
        "footing",
        "blinding",
        "every footing is cast on lean-concrete blinding",
        "footprint + overbreak",
    ),
    Deduction(
        "footing",
        "backfill",
        "excavated volume not occupied is backfilled",
        "excavation minus occupied volumes",
    ),
    Deduction(
        "footing",
        "haul_off",
        "surplus material is hauled off",
        "excavation minus backfill, with bulking",
    ),
    Deduction(
        "grade_beam", "excavation", "grade beams need excavation", "section x length x depth"
    ),
    Deduction("column", "base_plate", "every steel column sits on a base plate", "one per column"),
    Deduction(
        "column",
        "anchor_bolts",
        "every base plate has anchor bolts",
        "4 to 14 per plate depending on the profile",
    ),
    Deduction("purlin", "sag_rod", "purlins are braced with sag rods", "1 to 2 lines per bay"),
    Deduction(
        "roof_beam", "purlin", "the roof rests on purlins over the beams", "width / typical spacing"
    ),
    Deduction("truss", "purlin", "roofs on trusses carry purlins", "width / typical spacing"),
    Deduction("steel_deck", "mesh", "steel deck slabs carry shrinkage mesh", "area x kg/m2"),
    Deduction(
        "steel_deck",
        "shear_connector",
        "composite sections need shear connectors",
        "beam length / spacing",
    ),
]

# What is needed before each line item can be quantified.
PLAN_REQUIREMENTS: dict[str, Requirement] = {
    "reinforcing_steel": Requirement("bar schedule", "without it there are no kg of rebar at all"),
    "column_height": Requirement(
        "elevation, section or level table",
        "a column appears on plan as a square; its length is vertical",
    ),
    "footing_depth": Requirement(
        "foundation section or footing schedule", "the plan gives the footprint, not the thickness"
    ),
    "excavation_depth": Requirement(
        "foundation section or founding note", "natural ground level does not appear on plan"
    ),
    "truss_breakdown": Requirement(
        "truss detail or member table", "chords, posts and diagonals cannot be weighed without it"
    ),
    "purlin_thickness": Requirement(
        "complete label or purlin detail", "the gauge defines the linear weight"
    ),
    "floor_area": Requirement("floor framing plan", "defines steel deck, mesh and connector area"),
}

# Typical ranges to estimate what cannot be determined.
REFERENCE_RANGES: dict[str, dict[str, tuple[float, float]]] = {
    "column_height": {
        "1 storey": (3.00, 4.00),
        "1 storey + gable roof": (4.50, 6.50),
        "2 storeys": (6.00, 8.00),
        "sports hall / long span": (7.00, 11.00),
    },
    "footing_depth": {
        "footing up to 1.20 m wide": (0.30, 0.40),
        "footing 1.20 to 2.00 m": (0.35, 0.50),
        "footing over 2.00 m": (0.45, 0.70),
    },
    "excavation_depth": {"shallow foundation": (0.80, 1.50)},
    "purlin_spacing": {"light roof": (0.90, 1.20)},
}

# View title -> view class (first match wins).
VIEW_CLASSES: list[tuple[str, str]] = [
    ("foundation", r"CIMENTACI|ZAPATA|PEDESTAL"),
    ("floor_framing", r"ENTREPISO|VIGAS INTERMEDIAS|N\+[1-4]\."),
    ("roof", r"CUBIERTA|N\+[5-9]\.|CERCHA"),
    ("elevation", r"ELEVACI|ALZADO|CORTE|SECCI|P[OÓ]RTICO"),
    ("bar_schedule", r"DESPIECE|LISTA DE HIERROS|CUADRO"),
    ("detail", r"DETALLE"),
]
