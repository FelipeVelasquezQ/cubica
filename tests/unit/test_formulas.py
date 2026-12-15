"""The safe formula evaluator: Python semantics for the allowed subset, rejection of the rest."""

from __future__ import annotations

import copy
import math

import pytest

from cubica.domain import engine
from cubica.domain.formulas import FormulaError, evaluate, gives_whole_number, parse, validate

FUNCTIONS = {"max": max, "min": min, "sum": sum, "sqrt": math.sqrt, "float": float}


@pytest.mark.parametrize(
    ("formula", "names", "expected"),
    [
        ("2 + 3 * 4 - 1", {}, 13),
        ("2 ** 3 / 4", {}, 2.0),
        ("7 // 2 + 7 % 2", {}, 4),
        ("-x + +y", {"x": 2, "y": 5}, 3),
        ("a if mode == 'full' else b", {"a": 1, "b": 2, "mode": "full"}, 1),
        ("a if mode != 'full' else b", {"a": 1, "b": 2, "mode": "full"}, 2),
        ("0 < x <= 10", {"x": 10}, True),
        ("0 < x < 10", {"x": 10}, False),
        ("k in ('a', 'b') and not flag", {"k": "a", "flag": False}, True),
        ("x or 5", {"x": 0}, 5),
        ("max(a, b) + min(a, b)", {"a": 2, "b": 7}, 9),
        ("table[3] * 2", {"table": {3: 0.5}}, 1.0),
        ("sum(v[0] * v[1] for v in rows)", {"rows": [(1, 2), (3, 4)]}, 14),
        ("sum(a * b for a, b in rows if a > 1)", {"rows": [(1, 2), (3, 4)]}, 12),
        ("sum(x * y for x in [1, 2] for y in [10, 20])", {}, 90),
        ("sqrt(float(n))", {"n": 16}, 4.0),
    ],
)
def test_evaluates_allowed_subset(formula, names, expected):
    assert evaluate(formula, names, FUNCTIONS) == expected


def test_short_circuit_skips_the_failing_branch():
    assert evaluate("0 if n == 0 else 10 / n", {"n": 0}) == 0
    assert evaluate("n == 0 or 10 / n", {"n": 0}) is True


def test_generator_variables_do_not_leak():
    with pytest.raises(FormulaError, match="unknown name 'v'"):
        evaluate("sum(v for v in xs) + v", {"xs": [1]}, FUNCTIONS)


@pytest.mark.parametrize(
    "formula",
    [
        "__import__('os')",
        "x.__class__",
        "(lambda: 1)()",
        "[i for i in range(3)]",
        "{'a': 1}",
        "max(a, key=b)",
        "x := 3",
        "f'{x}'",
        "open('file')",
    ],
)
def test_rejects_everything_else(formula):
    with pytest.raises(FormulaError):
        evaluate(formula, {"x": 1, "a": 1, "b": 1}, FUNCTIONS)


@pytest.mark.parametrize(
    ("formula", "names"),
    [
        ("1 / n", {"n": 0}),
        ("t['missing']", {"t": {}}),
        ("unknown + 1", {}),
        ("2 ** 1000", {}),
        ("'a' * 'b'", {}),
    ],
)
def test_runtime_failures_become_formula_errors(formula, names):
    with pytest.raises(FormulaError):
        evaluate(formula, names, FUNCTIONS)


def test_validate_reports_unknown_functions():
    validate("max(a, 1)", FUNCTIONS)
    with pytest.raises(FormulaError, match="unknown function 'cos'"):
        validate("cos(a)", FUNCTIONS)


def test_parse_is_cached():
    assert parse("a + 1") is parse("a + 1")


# Equivalence with Python's own evaluation over the whole assembly library


def _python_oracle(formula, names, functions=None):
    """Reference semantics: Python's eval (tests only; never used by the application)."""
    return eval(formula, {"__builtins__": {}, **(functions or {}), **names}, {})


def _project_variants(example_project, library):
    """The example project once per option of every measurement criterion."""
    yield example_project
    criteria = {c.code: c for a in library.values() for c in a.criteria}
    for code, criterion in sorted(criteria.items()):
        for option in criterion.options:
            variant = copy.deepcopy(example_project)
            variant["measurement_criteria"][code] = option
            yield variant


def _compute_all(project, library):
    return [
        library[e["assembly"]].compute(e["parameters"], project["measurement_criteria"])
        for e in project["elements"]
    ]


def test_engine_matches_python_semantics(library, example_project, monkeypatch):
    variants = list(_project_variants(example_project, library))
    assert len(variants) > 40
    safe = [_compute_all(v, library) for v in variants]
    monkeypatch.setattr(engine, "evaluate", _python_oracle)
    reference = [_compute_all(v, library) for v in variants]
    assert safe == reference


@pytest.mark.parametrize(
    ("formula", "whole"),
    [
        ("ceil(A / 0.08)", True),
        ("floor(L / s) + 1", False),  # a sum: not checked, so not trusted
        ("ceil(A) if c == 'yes' else 0", True),
        ("ceil(A) if c == 'yes' else 0.0", False),
        ("A / 0.08", False),
        ("round(A, 2)", False),  # rounded to decimals
        ("3", True),
    ],
)
def test_whole_number_formulas(formula, whole):
    assert gives_whole_number(formula) is whole
