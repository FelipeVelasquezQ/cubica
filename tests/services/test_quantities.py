"""Project take-off: consolidation by cost code and unit, and the library checks behind it."""

from __future__ import annotations

import json

import pytest

from cubica.infrastructure.library_repository import validate_library
from cubica.services.quantities import compute_project


def _package(blinding: str) -> dict:
    return {
        "measurement_criteria": {"MC_BLINDING": blinding},
        "elements": [
            {
                "mark": "Z-1",
                "assembly": "STR-FTG-ISO",
                "parameters": {
                    "N": 2, "Lx": 1.5, "Ly": 1.5, "h": 0.4,
                    "a": 0.3, "b": 0.3, "h_ped": 0.8, "H_exc": 1.2,
                },
            },
            {
                "mark": "GB-1",
                "assembly": "STR-BEAM-GRD",
                "parameters": {"L": 10.0, "b": 0.3, "h": 0.5, "H_exc": 0.9},
            },
        ],
    }  # fmt: skip


def _blinding(takeoff):
    return [(i.unit, i.quantity) for i in takeoff.items if i.cost_code == "02.02.01"]


def test_blinding_by_area_has_one_unit(library):
    # footing (1.50 + 0.10)^2 x 2 = 5.12 m2; beam 10 x (0.30 + 0.10) = 4.00 m2
    assert _blinding(compute_project(_package("m2"), library)) == [("m2", 9.12)]


def test_blinding_by_volume_never_adds_square_metres(library):
    # footing 5.12 m2 x 0.05 = 0.256 m3; beam 4.00 m2 x 0.05 = 0.200 m3 -> 0.456 m3.
    # The beam blinding is converted to m3 before it is added.
    assert _blinding(compute_project(_package("m3"), library)) == [("m3", 0.46)]
    details = compute_project(_package("m3"), library).detail
    assert {d.unit for d in details if d.cost_code == "02.02.01"} == {"m3"}


def test_same_cost_code_in_two_units_is_kept_apart(library):
    takeoff = compute_project(_package("m3"), library)
    keys = [(i.cost_code, i.unit) for i in takeoff.items]
    assert len(keys) == len(set(keys))


def _library_file(tmp_path, second_unit: str) -> str:
    def assembly(aid, unit):
        return {
            "id": aid,
            "name": aid,
            "parameters": [{"code": "L", "name": "Length", "unit": "m"}],
            "quantities": [
                {"code": "Q", "name": "Q", "unit": unit, "formula": "L", "cost_code": "9.9"}
            ],
        }

    path = tmp_path / "library.json"
    data = {"assemblies": [assembly("A", "m2"), assembly("B", second_unit)]}
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize(("unit", "valid"), [("m2", True), ("m3", False)])
def test_validation_rejects_a_cost_code_with_two_units(tmp_path, unit, valid):
    problems = validate_library(_library_file(tmp_path, unit))
    assert (problems == []) is valid
    if not valid:
        assert any("9.9" in p and "m2" in p and "m3" in p for p in problems)


def test_real_library_has_one_unit_per_cost_code():
    assert validate_library() == []


def _write(tmp_path, *assemblies) -> str:
    path = tmp_path / "library.json"
    path.write_text(json.dumps({"assemblies": list(assemblies)}), encoding="utf-8")
    return str(path)


def _assembly(aid: str, chapter: str, quantity: dict) -> dict:
    parameters = [{"code": "L", "name": "Length", "unit": "m"}]
    return {
        "id": aid,
        "name": aid,
        "chapter": chapter,
        "parameters": parameters,
        "quantities": [{"name": "Q", "formula": "L", "unit": "m", **quantity}],
    }


@pytest.mark.parametrize(
    ("formula", "valid"),
    [("L / 0.08", False), ("ceil(L / 0.08)", True), ("ceil(L) if L > 1 else 0", True)],
)
def test_validation_asks_counts_to_be_whole(tmp_path, formula, valid):
    quantity = {"code": "N", "unit": "ea", "formula": formula, "cost_code": "05.01.02"}
    problems = validate_library(_write(tmp_path, _assembly("A", "05 - Masonry", quantity)))
    assert (problems == []) is valid


def test_validation_rejects_a_chapter_numbered_two_ways(tmp_path):
    a = _assembly("A", "03 - Concrete", {"code": "Q1", "cost_code": "03.05.01"})
    b = _assembly("B", "03 - Concrete", {"code": "Q2", "cost_code": "3.4"})
    (problem,) = validate_library(_write(tmp_path, a, b))
    assert "03 - Concrete" in problem and "3.4" in problem


def test_masonry_blocks_are_whole(library):
    values = library["ARC-WALL-MAS"].compute({"L": 10, "H": 2.8, "e": 0.15, "openings": []}, {})
    # 10 x 2.80 = 28 m2 / (0.40 x 0.20 m per block with joints) = 350 x 1.05 waste = 367.5 -> 368
    assert values["BLOCKS"]["value"] == 368
