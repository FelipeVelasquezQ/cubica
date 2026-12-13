"""Drawing unit resolution: the header is checked against the size of the drawing."""

from __future__ import annotations

import pytest

from cubica.domain.units import resolve_units


@pytest.mark.parametrize(
    ("insunits", "extent", "name", "inferred"),
    [
        (6, 45.0, "metres", False),  # declared metres, 45 m building
        (4, 45_000.0, "millimetres", False),  # declared millimetres, 45 m building
        (5, 4_500.0, "centimetres", False),
        (4, 45.0, "metres", True),  # mm template on a plan drawn in metres (common)
        (0, 45.0, "metres", True),  # no declaration
        (0, 45_000.0, "millimetres", True),
        (6, 0.0, "metres", False),  # no geometry: trust the header
    ],
)
def test_resolve_units(insunits, extent, name, inferred):
    units = resolve_units(insunits, extent)
    assert (units.name, units.inferred) == (name, inferred)
    assert (units.warning is not None) == inferred


def test_implausible_size_keeps_the_header_and_warns():
    units = resolve_units(6, 1e9)
    assert units.name == "metres"
    assert "not plausible" in units.warning
