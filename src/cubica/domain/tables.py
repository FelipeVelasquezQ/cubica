"""Reference tables: profile weights and default assumptions.

Assumptions are the values a plan usually does not contain (thicknesses, heights, spacings).
Each one carries its unit and where the default comes from, so every quantity that depends on
it can be traced and challenged.
"""

from __future__ import annotations

from typing import NamedTuple


class Assumption(NamedTuple):
    value: float
    unit: str
    source: str


# Linear weight of deformed reinforcing bars, kg/m, by bar number (eighths of an inch).
REBAR_WEIGHT: dict[int, float] = {3: 0.560, 4: 0.994, 5: 1.552, 6: 2.235, 7: 3.042, 8: 3.973}

# Default values, all reviewable from the user interface.
ASSUMPTIONS: dict[str, Assumption] = {
    "footing_depth": Assumption(0.35, "m", "usual depth for 1.20 to 2.00 m footings"),
    "excavation_depth": Assumption(1.00, "m", "usual founding depth for shallow foundations"),
    "blinding_thickness": Assumption(0.05, "m", "standard lean-concrete blinding"),
    "pedestal_height": Assumption(0.85, "m", "usual pedestal height"),
    "pedestal_section": Assumption(0.45, "m", "follows the column section"),
    "grade_beam_section": Assumption(0.35, "m", "usual grade beam section"),
    "beam_width": Assumption(0.30, "m", "usual suspended beam width"),
    "beam_depth": Assumption(0.45, "m", "usual suspended beam depth (span / 12 for 5.4 m)"),
    "column_height": Assumption(3.60, "m", "usual floor-to-floor height"),
    "slab_thickness": Assumption(0.10, "m", "usual 10 cm slab, on grade or on steel deck"),
    "wall_height": Assumption(2.80, "m", "usual clear height"),
    "wall_thickness": Assumption(0.15, "m", "usual block masonry partition"),
    "purlin_spacing": Assumption(1.10, "m", "usual purlin spacing"),
    "purlin_weight": Assumption(
        7.03, "kg/m", "PHR C 203x67 channel, the usual purlin when the layer names no profile"
    ),
    "waste": Assumption(0.05, "-", "fabrication waste"),
    "pipe_fittings": Assumption(0.20, "-", "fittings over pipe length"),
    # direct-rule quantities: a plan shows the devices, not the cable or pipe that serves them
    "conduit_fittings": Assumption(0.15, "-", "fittings over conduit length"),
    "rebar_kg_per_m": Assumption(REBAR_WEIGHT[4], "kg/m", "linear weight of a #4 (1/2 in) bar"),
    "anchor_bolts_per_column": Assumption(8, "ea", "usual base plate with 8 anchor bolts"),
    "utp_per_data_point": Assumption(40, "m", "usual cable run from the rack to a data point"),
    "patch_cords_per_point": Assumption(2, "ea", "one patch cord at the rack, one at the desk"),
    "utp_per_camera": Assumption(45, "m", "usual cable run from the recorder to a camera"),
    "refrigerant_per_unit": Assumption(15, "m", "usual line set between indoor and outdoor unit"),
    "duct_perimeter": Assumption(1.20, "m", "perimeter of a usual 0.40 x 0.20 m duct"),
}

# Linear weight per steel profile designation, kg/m.
PROFILE_WEIGHTS: dict[str, float] = {
    "IPE160": 15.8,
    "IPE180": 18.8,
    "IPE200": 22.4,
    "IPE220": 26.2,
    "IPE240": 30.7,
    "IPE270": 36.1,
    "IPE300": 42.2,
    "IPE330": 49.1,
    "IPE360": 57.1,
    "IPE400": 66.3,
    "IPE450": 77.6,
    "IPE500": 90.7,
    "HEA160": 30.4,
    "HEA200": 42.3,
    "HEA240": 60.3,
    "HEA260": 68.2,
    "HEA280": 76.4,
    "HEA300": 88.3,
    "HEA340": 105.0,
    "HEA400": 125.0,
    "PHRC-203X67": 7.03,
    "TR-100X100X3": 8.79,
    "TR-100X200X5": 21.98,
    "TR-150X150X6": 26.4,
    "TR-100X150X4": 14.8,
    "TR-50X100X3": 6.71,
}
