"""Shared pytest fixtures: golden-file comparison, synthetic DXF plan and sample plans."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from tests.fixtures.synthetic import build_synthetic_plan

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = Path(__file__).resolve().parent / "regression" / "golden"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Rewrite golden files with the current output instead of comparing.",
    )


def _normalise(value):
    """Round floats so golden files are stable across platforms."""
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {str(k): _normalise(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalise(v) for v in value]
    return value


@pytest.fixture
def golden(request: pytest.FixtureRequest):
    """Compare data with ``tests/regression/golden/<name>.json``.

    ``pytest --update-golden`` rewrites the file instead; use it only for intended changes.
    """
    update = request.config.getoption("--update-golden")

    def check(name: str, data) -> None:
        path = GOLDEN_DIR / f"{name}.json"
        data = _normalise(data)
        if update or not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
            path.write_text(text, encoding="utf-8", newline="\n")
            if not update:
                pytest.fail(f"golden file {path.name} did not exist; it was created - rerun")
            return
        expected = json.loads(path.read_text(encoding="utf-8"))
        assert data == expected, f"output differs from golden file {path.name}"

    return check


@pytest.fixture(scope="session")
def synthetic_plan(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_synthetic_plan(tmp_path_factory.mktemp("plans") / "synthetic_plan.dxf")


@pytest.fixture(scope="session")
def example_project() -> dict:
    return json.loads((ROOT / "examples" / "example_project.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def library():
    from cubica.infrastructure.library_repository import load_library

    return load_library(ROOT / "data" / "library.json")


# --------------------------------------------------------------------------
# Sample plans: real third-party DWG files, never versioned (opt-in)
# --------------------------------------------------------------------------


@pytest.fixture(scope="session")
def sample_plans() -> list[Path]:
    from cubica.infrastructure import dwg_converter

    folder = os.environ.get("CUBICA_SAMPLES_DIR")
    if not folder or not Path(folder).is_dir():
        pytest.skip("set CUBICA_SAMPLES_DIR to a folder of DWG plans")
    if not dwg_converter.find_oda():
        pytest.skip("ODA File Converter is not installed")
    dwgs = sorted(str(p) for p in Path(folder).glob("*.dwg"))
    if not dwgs:
        pytest.skip(f"no DWG files in {folder}")
    return [Path(p) for p in dwg_converter.prepare(dwgs)]
