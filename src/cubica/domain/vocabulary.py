"""Vocabulary used to recognise what a drawing contains.

Patterns match *drawing content* (layer names, block names, labels written next to the
geometry). Drawings come from offices that write in different languages, so the patterns keep
the words found in real plans (Spanish and English). Everything else in the code base is English.

A label is what the designer wrote next to an element. It is far more stable than the layer
name because it is addressed to the builder.
"""

from __future__ import annotations

import re

# Concept -> case-insensitive regex over labels, block names and layer names.
CONCEPT_PATTERNS: dict[str, str] = {
    # steel profiles and sections
    "steel_profile": r"\b(IPE|HEA|HEB|HEM|UPN|IPN|W\d|HSS|PHR|PTE|TR-?\d)\s?\d",
    "tube": r"\bTUBO\b|\bTUB\b|\bØ?\s?\d+\s?[\"']\s?x",
    "rebar": r"\bVARILLA\b|\b#\s?\d\b|\bN\.?\s?\d\b|Ø\s?\d+/\d+",
    "mesh": r"\bMALLA\b|ELECTROSOLDADA",
    # concrete
    "footing": r"\bZAPATA\b|\bZ-?\d",
    "pedestal": r"\bPEDESTAL\b|\bDADO\b",
    "beam": r"\bVIGA\b|\bVG-?\d|\bV-?\d+\b|\bVC-?\d",
    "column": r"\bCOLUMNA\b|\bCOL\b|\bC-?\d+\b",
    "slab": r"\bLOSA\b|\bPLACA\b|STEEL ?DECK|ALIGERADA|MACIZA",
    "wall": r"\bMURO\b|MAMPOST|\bTABIQUE\b|PANTALLA",
    "truss": r"\bCERCHA\b|ARMADURA|CORDON (SUPERIOR|INFERIOR)",
    "purlin": r"\bCORREA\b|\bPERLIN\b",
    # architecture
    "door": r"\bPUERTA\b|\bP-?\d+\b(?!.*PERNO)",
    "window": r"\bVENTANA\b|\bV-?\d+\b|VENTANERIA",
    "floor": r"\bPISO\b|ENCHAPE|BALDOSA|PORCELANATO|GUARDAESCOBA",
    "ceiling": r"CIELO ?RASO|\bDRYWALL\b|SUPERBOARD",
    # plumbing
    "sanitary_fixture": r"SANITARIO|LAVAMANOS|ORINAL|LAVAPLATOS|\bDUCHA\b|LAVADERO|POCETA",
    "plumbing_pipe": (
        r"\bPVC\b|\bCPVC\b|PF ?\+? ?UAD|PRESION|SANITARIA|AGUAS? (LLUVIAS?|NEGRAS?|SERVIDAS?)"
    ),
    "plumbing_point": r"\bPUNTO\b.*(HIDRAUL|SANITARI)|\bPTO\b",
    "inspection_box": r"CAJA ?DE ?INSPEC|\bSIFON\b|REGISTRO",
    # electrical
    "light_fixture": r"LUMINARIA|\bLAMPARA\b|\bLED\b|BOMBILL|REFLECTOR",
    "outlet": r"TOMA ?CORRIENTE|\bTOMA\b|\bTOMACORR",
    "switch": r"INTERRUPTOR|\bSUICHE\b|CONMUTABLE",
    "panelboard": r"\bTABLERO\b|\bTD-?\d|\bTG-?\d|\bBREAKER\b|TOTALIZADOR",
    "service_feeder": r"ACOMETIDA|ALIMENTADOR|\b\d+x\d+\+\d",
    "conduit": r"\bEMT\b|\bIMC\b|CONDUIT|BANDEJA ?PORTA|CANALETA",
    "grounding": r"PUESTA ?A ?TIERRA|\bSPT\b|MALLA ?DE ?TIERRA|COPPERWELD",
    # voice, data and security
    "data_point": r"PUNTO ?DE ?RED|\bRJ ?45\b|CAT ?6|CAT ?5|UTP",
    "rack": r"\bRACK\b|PATCH ?PANEL|GABINETE ?DE ?COMUN",
    "camera": r"\bCAMARA\b|\bCCTV\b|\bDOMO\b|\bPTZ\b|\bNVR\b|\bDVR\b",
    "access_control": r"CONTROL ?DE ?ACCESO|LECTORA|BIOMETR|TORNIQUETE",
    "detection": r"DETECTOR|\bHUMO\b|\bALARMA\b|PULSADOR|\bSIRENA\b",
    # hvac
    "hvac_unit": (
        r"UNIDAD ?(INTERIOR|EXTERIOR)|EVAPORAD|CONDENSAD|MINISPLIT|CASSETTE|FAN ?COIL"
        r"|\bVRF\b|CHILLER"
    ),
    "duct": r"\bDUCTO\b|LAMINA ?GALVAN|\bDUCT\b",
    "grille": r"\bREJILLA\b|\bDIFUSOR\b|\bLOUVER\b",
    "exhaust_fan": r"EXTRACTOR|VENTILADOR ?MECANICO",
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
