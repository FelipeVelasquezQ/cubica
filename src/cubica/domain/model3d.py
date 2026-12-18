"""The quantity model: the take-off drawn as solids.

Every solid is a piece of a classified layer. Its footprint comes from the plan; its levels and
widths come from the same assumptions the take-off uses, so the model shows what was quantified
and makes visible which dimension was measured and which was assumed. It is a check, not a
building model: only concepts with a volume or a surface are drawn.

Rules only: footprints are built by infrastructure/dxf/geometry.py, the view by interfaces/gui.
"""

from __future__ import annotations

from dataclasses import dataclass

from cubica.domain.models import Point

# Library defaults the model needs to place the grade beam (STR-BEAM-GRD): the trench is the
# beam section plus this allowance when no trench width is given, and the beam rests on blinding.
TRENCH_ALLOWANCE_M = 0.20
BLINDING_M = 0.05
# Steel profiles are drawn as lines: the model gives them this width only to make them visible.
PROFILE_WIDTH_M = 0.15
# A pedestal top this far below ground level, or above the floor, means the founding depth,
# footing depth and pedestal height do not describe the same foundation.
LEVEL_TOLERANCE_M = 0.15

AREA_CONCEPTS = frozenset({"footing", "pedestal", "column", "slab"})


@dataclass(frozen=True)
class Part:
    """How a classified layer stands in 3D: one entry per solid each footprint produces."""

    name: str  # footing, pedestal, excavation, beam, trench, wall, slab, column, profile
    material: str  # concrete | block | steel | earth
    shape: str  # outline: the drawn footprint | strip: the drawn line widened | centred: a square
    # on the footprint's centre
    width: float  # strip width or square side, metres (0 for outlines)
    z0: float
    z1: float
    assumed: tuple[str, ...]  # assumptions that set the levels or the width
    hollow: bool = False  # an excavation: drawn as an opening in the ground


@dataclass(frozen=True)
class Solid:
    layer: str
    concept: str
    name: str
    material: str
    footprint: tuple[Point, ...]  # counter-clockwise ring, metres
    z0: float
    z1: float
    assumed: tuple[str, ...]
    hollow: bool = False
    # where the footprint comes from: plan (a drawn outline), line (a drawn line, the width is
    # assumed) or assumed (the pedestal square on a footing)
    source: str = "plan"


@dataclass(frozen=True)
class QuantityModel:
    solids: tuple[Solid, ...]
    notes: tuple[str, ...]  # layers that are quantified but not drawn, and why
    checks: tuple[str, ...]  # what the model shows that the numbers alone do not


def parts(
    concept: str, values: dict[str, float], suspended: bool = False, concrete: bool = False
) -> list[Part]:
    """The solids one footprint (or one drawn line) of ``concept`` produces, from the take-off's
    assumptions. Concepts without a volume (devices, pipes, finishes) produce none.

    ``suspended``: a beam or slab above ground; ``concrete``: a column without a steel profile.
    """
    exc, ftg = values["excavation_depth"], values["footing_depth"]
    ped_top = -exc + ftg + values["pedestal_height"]
    column = values["column_height"]
    if concept == "footing":  # STR-FTG-ISO: footing at the founding depth, one pedestal on it
        return [
            Part("excavation", "earth", "outline", 0.0, -exc, 0.0, ("excavation_depth",), True),
            Part(
                "footing",
                "concrete",
                "outline",
                0.0,
                -exc,
                -exc + ftg,
                ("excavation_depth", "footing_depth"),
            ),
            Part(
                "pedestal",
                "concrete",
                "centred",
                values["pedestal_section"],
                -exc + ftg,
                ped_top,
                ("pedestal_section", "pedestal_height"),
            ),
        ]
    if concept == "pedestal":
        return [
            Part(
                "pedestal",
                "concrete",
                "outline",
                0.0,
                -exc + ftg,
                ped_top,
                ("excavation_depth", "footing_depth", "pedestal_height"),
            )
        ]
    if concept == "column":
        material = "concrete" if concrete else "steel"
        return [Part("column", material, "outline", 0.0, 0.0, column, ("column_height",))]
    if concept == "slab":
        slab = values["slab_thickness"]
        if suspended:  # STR-SLAB-SUS: on top of the columns
            used = ("column_height", "slab_thickness")
            return [Part("slab", "concrete", "outline", 0.0, column - slab, column, used)]
        return [Part("slab", "concrete", "outline", 0.0, 0.0, slab, ("slab_thickness",))]
    if concept == "wall":
        return [
            Part(
                "wall",
                "block",
                "strip",
                values["wall_thickness"],
                0.0,
                values["wall_height"],
                ("wall_thickness", "wall_height"),
            )
        ]
    if concept == "beam" and suspended:
        depth = values["beam_depth"]
        return [
            Part(
                "beam",
                "concrete",
                "strip",
                values["beam_width"],
                column - depth,
                column,
                ("beam_width", "beam_depth", "column_height"),
            )
        ]
    if concept == "beam":  # STR-BEAM-GRD: the beam lies on blinding at the bottom of its trench
        section = values["grade_beam_section"]
        bottom = -exc + BLINDING_M
        return [
            Part(
                "trench",
                "earth",
                "strip",
                section + TRENCH_ALLOWANCE_M,
                -exc,
                0.0,
                ("grade_beam_section", "excavation_depth"),
                True,
            ),
            Part(
                "beam",
                "concrete",
                "strip",
                section,
                bottom,
                bottom + section,
                ("grade_beam_section", "excavation_depth"),
            ),
        ]
    if concept in ("purlin", "steel_profile", "truss"):
        return [
            Part(
                "profile",
                "steel",
                "strip",
                PROFILE_WIDTH_M,
                column,
                column + PROFILE_WIDTH_M,
                ("column_height",),
            )
        ]
    return []


def model_checks(values: dict[str, float], concepts: set[str]) -> list[str]:
    """Inconsistencies between assumptions that only show once the pieces are stacked."""
    checks: list[str] = []
    if "footing" in concepts:
        exc, ftg, ped = (
            values["excavation_depth"],
            values["footing_depth"],
            values["pedestal_height"],
        )
        top = -exc + ftg + ped
        floor = values["slab_thickness"]
        if top < -LEVEL_TOLERANCE_M or top > floor + LEVEL_TOLERANCE_M:
            where = f"{-top:.2f} m below ground" if top < 0 else f"{top:.2f} m above ground"
            checks.append(
                f"Pedestals end {where}: founding depth {exc:.2f} m, footing {ftg:.2f} m and "
                f"pedestal {ped:.2f} m do not add up. A pedestal of {exc - ftg:.2f} m would reach "
                f"ground level; pedestal concrete is computed with {ped:.2f} m until it changes."
            )
    return checks
