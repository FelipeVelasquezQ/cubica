"""Closed loops: diagnosis answers reach the measurement; confirmed layers reach the memory."""

from __future__ import annotations

from cubica.infrastructure.dxf.extraction import read_drawing
from cubica.infrastructure.json_files import load_learned_layers, save_learned_layers
from cubica.services.classification import classify
from cubica.services.diagnosis import analyze
from cubica.services.linking import build_package
from cubica.services.measurement import measure

MAPPING = {"elements": [{"mark": "Beams", "layer": "VIGAS", "rule": "length"}]}


def _beams(result):
    return next(m for m in result.measurements if m.mark == "Beams")


def test_discarding_outliers_changes_the_measurement(synthetic_plan):
    drawing = read_drawing(synthetic_plan)
    decisions = [{**vars(d), "answer": "discard"} for d in analyze(drawing).decisions]
    plain = _beams(measure(drawing, MAPPING))
    decided = measure(drawing, MAPPING, decisions)
    assert plain.total_length > 400  # includes the 400 m drawing leftover
    assert _beams(decided).total_length == round(plain.total_length - 400, 2)
    assert any("outlier(s) discarded" in w for w in decided.warnings)


def test_outline_decision_sets_the_rule(synthetic_plan):
    decisions = [{"rule": "OUTLINE_DRAWN", "layer": "VIGAS", "answer": "outline"}]
    result = measure(read_drawing(synthetic_plan), MAPPING, decisions)
    assert _beams(result).rule == "outline"


def test_unanswered_and_unsupported_decisions(synthetic_plan):
    decisions = [
        {"rule": "OUTLIER_ENTITY", "layer": "VIGAS"},  # no answer: ignored
        {"rule": "AMBIGUOUS_BLOCK", "layer": "PED45", "answer": "pedestal"},
    ]
    result = measure(read_drawing(synthetic_plan), MAPPING, decisions)
    assert any("not applied automatically" in w for w in result.warnings)


def test_confirmed_layers_are_remembered(synthetic_plan, tmp_path):
    memory = tmp_path / "learned_layers.json"
    save_learned_layers({"vigas": "beam"}, memory)
    assert save_learned_layers({"VIGAS": "beam", "PEDESTALES": "pedestal"}, memory) == 2
    learned = load_learned_layers(memory)
    assert learned == {"PEDESTALES": "pedestal", "VIGAS": "beam"}
    layers = {layer.layer: layer for layer in classify(read_drawing(synthetic_plan), learned)}
    assert layers["VIGAS"].concept == "beam" and layers["PEDESTALES"].concept == "pedestal"


def test_missing_measurements_are_listed_once(library):
    link = {
        "elements": [
            {
                "mark": "Roof",
                "assembly": "STR-ROOF-STL",
                "from_measurement": {"n_purlins": "Missing.count"},
            }
        ]
    }
    package, _ = build_package({"measurements": []}, link, library)
    pending = package["elements"][0]["pending"]
    assert sum(p.startswith("n_purlins") for p in pending) == 1  # was listed twice
