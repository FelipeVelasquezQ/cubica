"""Shared pytest fixtures: golden-file comparison, synthetic DXF factory, sample plans."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_DIR = Path(__file__).resolve().parent / "golden"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Rewrite golden files with the current output instead of comparing.",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "samples: needs the sample DWG plans (CUBICA_SAMPLES_DIR)")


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
    """Compare data with tests/golden/<name>.json, or rewrite it with --update-golden."""
    update = request.config.getoption("--update-golden")

    def check(name: str, data) -> None:
        path = GOLDEN_DIR / f"{name}.json"
        data = _normalise(data)
        if update or not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            if not update:
                pytest.fail(f"golden file {path.name} did not exist; it was created - rerun")
            return
        expected = json.loads(path.read_text(encoding="utf-8"))
        assert data == expected, f"output differs from golden file {path.name}"

    return check


# --------------------------------------------------------------------------
# Synthetic drawing
# --------------------------------------------------------------------------


def build_synthetic_plan(path: Path) -> Path:
    """Write a small structural plan (drawing units: metres) that exercises every pipeline.

    Contents are deterministic: footings as closed polylines, pedestals as blocks,
    purlins, beams with one outlier, light fixtures as blocks, walls, an empty
    profile layer and annotation layers that must be ignored.
    """
    import ezdxf

    doc = ezdxf.new("R2010", setup=False)
    doc.header["$INSUNITS"] = 6  # metres
    msp = doc.modelspace()
    for name in ("ZAPATAS", "PEDESTALES", "PHRC-203X67", "VIGAS", "LUMINARIAS", "MUROS",
                 "COTAS", "IPE300", "TEXTOS"):
        doc.layers.add(name)

    # footings: 4 closed squares 1.5 x 1.5 with a label next to each
    for i in range(4):
        x = i * 6.0
        msp.add_lwpolyline([(x, 0), (x + 1.5, 0), (x + 1.5, 1.5), (x, 1.5)], close=True,
                           dxfattribs={"layer": "ZAPATAS"})
        msp.add_text("ZAPATA Z-1", dxfattribs={"layer": "TEXTOS", "insert": (x + 0.2, 0.4)})

    # pedestal block 0.45 x 0.45 inserted 6 times
    blk = doc.blocks.new("PED45")
    blk.add_lwpolyline([(0, 0), (0.45, 0), (0.45, 0.45), (0, 0.45)], close=True)
    for i in range(6):
        msp.add_blockref("PED45", (i * 4.0, 10.0), dxfattribs={"layer": "PEDESTALES"})

    # purlins: 10 lines of 6 m
    for i in range(10):
        msp.add_line((0, 20 + i * 1.1), (6, 20 + i * 1.1), dxfattribs={"layer": "PHRC-203X67"})
    msp.add_text("CORREA PHR C 203x67x2.5", dxfattribs={"layer": "TEXTOS", "insert": (1, 20.3)})

    # beams: 8 lines of 4..5.4 m and one 400 m outlier
    for i in range(8):
        msp.add_line((30, i * 2.0), (34 + i * 0.2, i * 2.0), dxfattribs={"layer": "VIGAS"})
    msp.add_line((30, 40), (430, 40), dxfattribs={"layer": "VIGAS"})

    # light fixtures: 12 block inserts
    lamp = doc.blocks.new("LAMPARA_LED")
    lamp.add_circle((0, 0), 0.15)
    for i in range(12):
        msp.add_blockref("LAMPARA_LED", (50 + (i % 4) * 3.0, (i // 4) * 3.0),
                         dxfattribs={"layer": "LUMINARIAS"})

    # walls: rectangle 8 x 5 as four lines
    for a, b in (((60, 0), (68, 0)), ((68, 0), (68, 5)), ((68, 5), (60, 5)), ((60, 5), (60, 0))):
        msp.add_line(a, b, dxfattribs={"layer": "MUROS"})
    msp.add_text("MURO EN MAMPOSTERIA", dxfattribs={"layer": "TEXTOS", "insert": (61, 1)})

    # annotation that must be ignored
    for i in range(3):
        msp.add_line((0, -5 - i), (20, -5 - i), dxfattribs={"layer": "COTAS"})
    msp.add_text("PLANTA DE CIMENTACION ESC 1:75", dxfattribs={"layer": "TEXTOS", "insert": (0, -10)})
    msp.add_arc((80, 0), 2.0, 0, 90, dxfattribs={"layer": "VIGAS"})

    doc.saveas(path)
    return path


@pytest.fixture(scope="session")
def synthetic_plan(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_synthetic_plan(tmp_path_factory.mktemp("plans") / "synthetic_plan.dxf")


# --------------------------------------------------------------------------
# Sample plans (real third-party DWG files, never versioned)
# --------------------------------------------------------------------------


def _sample_dxfs() -> list[Path]:
    folder = os.environ.get("CUBICA_SAMPLES_DIR")
    if not folder or not Path(folder).is_dir():
        return []
    import conversor

    dwgs = sorted(str(p) for p in Path(folder).glob("*.dwg"))
    if not dwgs or not conversor.buscar_oda():
        return []
    return [Path(p) for p in conversor.preparar(dwgs)]


@pytest.fixture(scope="session")
def sample_plans() -> list[Path]:
    plans = _sample_dxfs()
    if not plans:
        pytest.skip("set CUBICA_SAMPLES_DIR to a folder of DWG plans (and install ODA)")
    return plans
