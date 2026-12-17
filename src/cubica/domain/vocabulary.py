"""Vocabulary used to recognise what a drawing contains.

Patterns match *drawing content* (layer names, block names, labels written next to the
geometry). Drawings come from offices that write in different languages, so the patterns keep
the words found in real plans (Spanish and English). Everything else in the code base is English.

A label is what the designer wrote next to an element. It is far more stable than the layer
name because it is addressed to the builder.
"""

from __future__ import annotations

import re

# Concept -> case-insensitive regex over labels, block names and layer names. The single
# vocabulary: the discipline inventory (disciplines.py) reuses these patterns.
CONCEPT_PATTERNS: dict[str, str] = {
    # steel profiles and sections
    "steel_profile": r"\b(IPE|HEA|HEB|HEM|UPN|IPN|W\d|HSS|PHR|PTE|TR-?\d)\s?\d",
    "tube": r"\bTUBO\b|\bTUB\b|\bØ?\s?\d+\s?[\"']\s?x",
    "rebar": r"\bVARILLA\b|\b#\s?\d\b|\bN\.?\s?\d\b|Ø\s?\d+/\d+",
    "mesh": r"\bMALLA\b|ELECTROSOLDADA",
    # concrete
    "footing": r"\bZAPATAS?\b|\bZ-?\d|\bE-ZAP",
    "pedestal": r"\bPEDESTAL(ES)?\b|\bDADOS?\b",
    "beam": r"\bVIGAS?\b|\bVG-?\d|\bV-?\d+\b|\bVC-?\d|\bE-VIG",
    "column": r"\bCOLUMNAS?\b|\bCOL\b|\bC-?\d+\b|\bE-COL",
    "slab": r"\bLOSAS?\b|\bPLACAS?\b|STEEL ?DECK|ALIGERADA|MACIZA|\bE-LOS",
    "wall": r"\bMUROS?\b|MAMPOST|\bTABIQUES?\b|PANTALLA|\bPARED(ES)?\b|\bA-MUR|\bWALLS?\b",
    "truss": r"\bCERCHAS?\b|ARMADURA|CORDON (SUPERIOR|INFERIOR)",
    "purlin": r"\bCORREAS?\b|\bPERLIN(ES)?\b",
    # architecture
    "door": r"\bPUERTAS?\b|\bP-?\d+\b(?!.*PERNO)|\bA-PUE|\bDOORS?\b",
    "window": r"\bVENTANAS?\b|\bV-?\d+\b|VENTANERIA|\bA-VEN|\bWINDOWS?\b",
    "floor": r"\bPISOS?\b|ENCHAPE|BALDOSA|PORCELANATO|GUARDAESCOBA|\bA-PIS",
    "ceiling": r"CIELOS? ?RASOS?|CIELORRASO|\bDRYWALL\b|SUPERBOARD|\bA-CIE|\bCEILINGS?\b",
    # plumbing
    "sanitary_fixture": r"SANITARIO|LAVAMANOS|ORINAL|LAVAPLATOS|\bDUCHA\b|LAVADERO|POCETA",
    "plumbing_pipe": (
        r"\bPVC\b|\bCPVC\b|PF ?\+? ?UAD|PRESION|SANITARIA|AGUAS? (LLUVIAS?|NEGRAS?|SERVIDAS?)"
    ),
    "plumbing_point": r"\bPUNTO\b.*(HIDRAUL|SANITARI)|\bPTO\b",
    "inspection_box": r"CAJA ?DE ?INSPEC|\bSIFON\b|REGISTRO",
    # electrical
    "light_fixture": r"LUMINARIA|\bLAMPARAS?\b|\bLED\b|BOMBILL|REFLECTOR|\bE-ILU|\bLIGHT(S|ING)?\b",
    "outlet": r"TOMA ?CORRIENTE|\bTOMAS?\b|\bTOMACORR|\bE-TOM|\bOUTLETS?\b",
    "switch": r"INTERRUPTOR|\bSUICHES?\b|CONMUTABLE|\bE-INT|\bSWITCH(ES)?\b",
    "panelboard": r"\bTABLEROS?\b|\bTD-?\d|\bTG-?\d|\bBREAKER\b|TOTALIZADOR|\bPANELBOARD",
    "service_feeder": r"ACOMETIDA|ALIMENTADOR|\b\d+x\d+\+\d",
    "conduit": r"\bEMT\b|\bIMC\b|CONDUIT|BANDEJA ?PORTA|CANALETA",
    "grounding": r"PUESTA ?A ?TIERRA|\bSPT\b|MALLA ?DE ?TIERRA|COPPERWELD",
    # voice, data and security
    "data_point": r"PUNTO ?DE ?RED|\bRJ ?45\b|CAT ?6|CAT ?5|UTP|\bVD-",
    "rack": r"\bRACK\b|PATCH ?PANEL|GABINETE ?DE ?COMUN",
    "camera": r"\bCAMARAS?\b|\bCCTV\b|\bDOMOS?\b|\bBULLET\b|\bPTZ\b|\bNVR\b|\bDVR\b",
    "access_control": r"CONTROL ?DE ?ACCESO|LECTORA|BIOMETR|TORNIQUETE",
    "detection": r"DETECTOR|\bHUMO\b|\bALARMA\b|PULSADOR|\bSIRENA\b",
    # hvac
    "hvac_unit": (
        r"UNIDAD ?(INTERIOR|EXTERIOR)|EVAPORAD|CONDENSAD|MINISPLIT|CASSETTE|FAN ?COIL"
        r"|\bVRF\b|CHILLER"
    ),
    "duct": r"\bDUCTO\b|LAMINA ?GALVAN|\bDUCT\b",
    "grille": r"\bREJILLAS?\b|\bDIFUSOR(ES)?\b|\bLOUVERS?\b|\bGRILLES?\b",
    "exhaust_fan": r"EXTRACTOR|VENTILADOR ?MECANICO|\bEXHAUST",
}

# Concept -> discipline it belongs to.
CONCEPT_DISCIPLINE: dict[str, str] = {
    "steel_profile": "structure",
    "tube": "structure",
    "rebar": "structure",
    "mesh": "structure",
    "footing": "structure",
    "pedestal": "structure",
    "beam": "structure",
    "column": "structure",
    "slab": "structure",
    "wall": "architecture",
    "truss": "structure",
    "purlin": "structure",
    "door": "architecture",
    "window": "architecture",
    "floor": "architecture",
    "ceiling": "architecture",
    "sanitary_fixture": "plumbing",
    "plumbing_pipe": "plumbing",
    "plumbing_point": "plumbing",
    "inspection_box": "plumbing",
    "light_fixture": "electrical",
    "outlet": "electrical",
    "switch": "electrical",
    "panelboard": "electrical",
    "service_feeder": "electrical",
    "conduit": "electrical",
    "grounding": "electrical",
    "data_point": "voice_data",
    "rack": "voice_data",
    "camera": "security",
    "access_control": "security",
    "detection": "security",
    "hvac_unit": "hvac",
    "duct": "hvac",
    "grille": "hvac",
    "exhaust_fan": "hvac",
}

# "V-1" marks a beam (viga) on a structural plan and a window (ventana) on an architectural one.
# A match that rests only on this mark counts for the concept the geometry fits: a beam is drawn
# as lines, a window as a block or an outline.
SHARED_MARK = re.compile(r"\bV-?\d+\b", re.IGNORECASE)
LINEAR_BEHAVIOURS = ("linear_regular", "linear_variable")
SHARED_MARK_CONCEPTS = {"beam": True, "window": False}  # concept -> drawn as lines


def matching_concepts(text: str, behaviour: str) -> list[str]:
    """Concepts whose pattern matches ``text`` on a layer whose geometry behaves as ``behaviour``.

    A match that disappears without the shared mark ("V-1") counts only for the concept the
    geometry fits.
    """
    unmarked = None
    found = []
    for concept, pattern in CONCEPT_PATTERNS.items():
        if not re.search(pattern, text, re.IGNORECASE):
            continue
        linear = SHARED_MARK_CONCEPTS.get(concept)
        if linear is not None and linear != (behaviour in LINEAR_BEHAVIOURS):
            if unmarked is None:
                unmarked = SHARED_MARK.sub(" ", text)
            if not re.search(pattern, unmarked, re.IGNORECASE):
                continue
        found.append(concept)
    return found


# Layers that only carry annotation: never construction work.
ANNOTATION_LAYER = re.compile(
    r"^(EJES?|COTAS?|TEXTOS?|DIMS?|LEjes|G-ANNO|Defpoints|VARIOS|MACHETA|0)$|ANNO|_ANOT|HATCH",
    re.IGNORECASE,
)

# Value stored in the layer memory to mark a layer that is not construction work.
IGNORE_CONCEPT = "_ignore"

# Names of steel profiles, on layers or in labels (IPE300, HEA200, PHR C 203x67, TR-150X150X6...).
PROFILE_NAME = re.compile(r"^(IPE|HEA|HEB|PHR|TR-|PTE|TUB|HSS|W\d|C\d+X)", re.IGNORECASE)

# Purlin profiles (cold-formed PHR sections) among the profile names.
PURLIN_PROFILE = re.compile(r"^PHR", re.IGNORECASE)

# Level of a beam layer: grade beams carry earthworks (excavation, blinding, backfill),
# suspended beams do not. Matched against the layer name and the labels next to it.
FOUNDATION_BEAM = re.compile(
    r"CIMENT|FUNDAC|FOUNDATION|\bGRADE\b|AMARRE|RIOSTRA|\bVC-?\d|\bVF-?\d", re.IGNORECASE
)
SUSPENDED_BEAM = re.compile(
    r"A[EÉ]REAS?\b|ENTREPISO|ELEVAD|SUSPEND|\bNIVEL\b|\bLEVEL\b|\bN\s?\+\s?\d|\bVA-?\d",
    re.IGNORECASE,
)


# A suspended slab says so in words. Level marks ("NIVEL 1", "N+0.15") also appear on a slab on
# grade, so they do not count here.
SUSPENDED_SLAB = re.compile(r"A[EÉ]REAS?\b|ENTREPISO|ELEVAD|SUSPEND", re.IGNORECASE)
SLAB_ON_GRADE = re.compile(r"CONTRAPISO|ON GRADE|SOBRE TERRENO", re.IGNORECASE)


def suspended_slab_mark(texts: list[str]) -> str | None:
    """The text that says a slab is suspended, or None (also when another says it is on grade)."""
    if any(SLAB_ON_GRADE.search(t) for t in texts):
        return None
    return next((t for t in texts if SUSPENDED_SLAB.search(t)), None)


def beam_level(texts: list[str]) -> str | None:
    """``"foundation"``, ``"suspended"`` or ``None`` when the texts do not say the level.

    Foundation evidence wins: a grade beam label is more specific than a level mark.
    """
    if any(FOUNDATION_BEAM.search(t) for t in texts):
        return "foundation"
    if any(SUSPENDED_BEAM.search(t) for t in texts):
        return "suspended"
    return None


# Layers of structural elements that the diagnosis inspects besides profile layers.
STRUCTURAL_LAYER = re.compile(r"^(VIGA|COLUMNA|ZAPAT|CERCHA|CORREA)", re.IGNORECASE)

# Titles of drawing views (plans, sections, elevations, details, schedules).
VIEW_TITLE = re.compile(
    r"^(PLANTA|CORTE|ELEVACI|ALZADO|DETALLE|DESPIECE|SECCI|LISTA)", re.IGNORECASE
)
MAX_VIEW_TITLE_LENGTH = 80
MAX_PROFILE_LABEL_LENGTH = 40

# Block or layer names of footings, pedestals and columns placed as blocks. Repeated blocks
# without such a name (furniture, fixtures, symbols) are not structural candidates.
STRUCTURAL_BLOCK = re.compile(
    r"ZAPAT|PEDEST|DADO|COLUMN|FOOT|FTG|PIER|^PED\d|^Z-?\d|^C-?\d", re.IGNORECASE
)
