"""Drawing units: how many metres one drawing unit represents.

The DXF header declares the units (``$INSUNITS``), but real plans often get it wrong: a plan
drawn in metres is frequently saved with the millimetre template. The declared unit is therefore
checked against the size of the drawing: a building plan measures between a few metres and a
couple of kilometres. When the declaration is implausible (or missing), the most plausible unit
is inferred and a warning says so.
"""

from __future__ import annotations

from dataclasses import dataclass

# $INSUNITS code -> (name, metres per unit)
INSUNITS: dict[int, tuple[str, float]] = {
    1: ("inches", 0.0254),
    2: ("feet", 0.3048),
    4: ("millimetres", 0.001),
    5: ("centimetres", 0.01),
    6: ("metres", 1.0),
    14: ("decimetres", 0.1),
}

# Inferred units, in order of preference when several are plausible.
CANDIDATES: tuple[tuple[str, float], ...] = (
    ("metres", 1.0),
    ("millimetres", 0.001),
    ("centimetres", 0.01),
)

# Plausible size (largest side, metres) of the content of a construction plan.
PLAUSIBLE_EXTENT_M = (2.0, 2000.0)


@dataclass(frozen=True)
class DrawingUnits:
    name: str  # unit applied
    scale: float  # metres per drawing unit
    declared: str  # unit declared in the header ("unspecified" when absent)
    inferred: bool  # True when the declared unit was not used
    warning: str | None = None


def _plausible(extent: float, scale: float) -> bool:
    low, high = PLAUSIBLE_EXTENT_M
    return low <= extent * scale <= high


def resolve_units(insunits: int | None, extent: float) -> DrawingUnits:
    """Decide the unit of a drawing from its header code and the size of its content.

    ``extent`` is the largest side of the content in drawing units (0 when there is no
    geometry, in which case the header is trusted, or metres if it declares nothing).
    """
    declared = INSUNITS.get(insunits or 0)
    declared_name = declared[0] if declared else "unspecified"

    if declared and (extent <= 0 or _plausible(extent, declared[1])):
        return DrawingUnits(declared[0], declared[1], declared_name, inferred=False)

    for name, scale in CANDIDATES:
        if extent > 0 and _plausible(extent, scale):
            return DrawingUnits(
                name,
                scale,
                declared_name,
                inferred=True,
                warning=(
                    f"The drawing declares {declared_name} but measures {extent:,.1f} units; "
                    f"read as {name} ({extent * scale:,.1f} m). Check the scale if the "
                    f"quantities look wrong."
                ),
            )

    name, scale = declared or CANDIDATES[0]
    return DrawingUnits(
        name,
        scale,
        declared_name,
        inferred=declared is None,
        warning=(
            f"The drawing size ({extent:,.1f} units) is not plausible in any usual unit; "
            f"read as {name}. Check the scale before using the quantities."
        ),
    )
