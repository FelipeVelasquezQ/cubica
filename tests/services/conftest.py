"""Small purpose-built drawings for the service tests."""

from __future__ import annotations

import ezdxf
import pytest


@pytest.fixture
def make_plan(tmp_path):
    """Return a builder: ``make_plan(draw, insunits=6) -> path`` where ``draw(doc, msp)``."""

    def build(draw, insunits: int = 6, name: str = "plan.dxf"):
        doc = ezdxf.new("R2010", setup=False)
        doc.header["$INSUNITS"] = insunits
        draw(doc, doc.modelspace())
        path = tmp_path / name
        doc.saveas(path)
        return path

    return build
