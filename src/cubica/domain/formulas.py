"""Safe evaluator for the quantity formulas of the assembly library.

Formulas are data (``data/library.json``), so they must never reach ``eval``. This module parses
a formula with :mod:`ast` and *interprets* the tree itself, accepting only a whitelist of
expression nodes: literals, names, arithmetic, comparisons, boolean logic, inline ``if``,
subscripts, tuples/lists, generator expressions and calls to the functions explicitly provided
by the caller. Attribute access, lambdas, assignments, imports and any other construct are
rejected before evaluation.

Example::

    >>> evaluate("max(L, 2) * n if mode == 'full' else 0", {"L": 3, "n": 2, "mode": "full"},
    ...          functions={"max": max})
    6
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable, Iterator, Mapping
from functools import lru_cache
from typing import Any

MAX_POWER_EXPONENT = 64
MAX_FORMULA_LENGTH = 2000


class FormulaError(ValueError):
    """The formula is not allowed, or failed while being evaluated."""


_BINARY: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY: dict[type, Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Not: operator.not_,
}
_COMPARE: dict[type, Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda a, b: a in b,
    ast.NotIn: lambda a, b: a not in b,
}
_ALLOWED_NODES = (
    ast.Expression,
    ast.Constant,
    ast.Name,
    ast.Load,
    ast.Store,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.Compare,
    ast.IfExp,
    ast.Call,
    ast.Subscript,
    ast.Tuple,
    ast.List,
    ast.GeneratorExp,
    ast.comprehension,
    *_BINARY,
    *_UNARY,
    *_COMPARE,
)
# Runtime failures of a well-formed formula (bad data, division by zero, missing key...).
_RUNTIME_ERRORS = (ArithmeticError, TypeError, KeyError, IndexError, ValueError)


@lru_cache(maxsize=1024)
def parse(formula: str) -> ast.Expression:
    """Parse and validate ``formula``; raise :class:`FormulaError` if it is not allowed."""
    if not isinstance(formula, str):
        raise FormulaError(f"a formula must be text, got {type(formula).__name__}")
    if len(formula) > MAX_FORMULA_LENGTH:
        raise FormulaError(f"formula longer than {MAX_FORMULA_LENGTH} characters")
    try:
        tree = ast.parse(formula.strip(), mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"syntax error in '{formula}': {exc.msg}") from exc
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise FormulaError(f"'{type(node).__name__}' is not allowed in formulas: {formula}")
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.keywords):
            raise FormulaError(f"only plain calls to known functions are allowed: {formula}")
        if isinstance(node, ast.comprehension) and node.is_async:
            raise FormulaError(f"async comprehensions are not allowed: {formula}")
    return tree


def validate(formula: str, functions: Mapping[str, Callable] | None = None) -> None:
    """Check that ``formula`` is allowed and only calls known ``functions``."""
    tree = parse(formula)
    known = functions or {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.func.id not in known:
            raise FormulaError(f"unknown function '{node.func.id}' in: {formula}")


WHOLE_NUMBER_FUNCTIONS = ("ceil", "floor", "round")


def gives_whole_number(formula: str) -> bool:
    """Whether every result of ``formula`` is a whole number: a call to ``ceil``, ``floor`` or
    ``round``, an integer, or a choice (``a if c else b``) between such results."""

    def whole(node: ast.AST) -> bool:
        if isinstance(node, ast.IfExp):
            return whole(node.body) and whole(node.orelse)
        if isinstance(node, ast.Call):
            return node.func.id in WHOLE_NUMBER_FUNCTIONS and len(node.args) == 1
        return isinstance(node, ast.Constant) and type(node.value) is int

    return whole(parse(formula).body)


def referenced_names(formula: str) -> set[str]:
    """Variables a formula reads, excluding called functions and generator variables."""
    tree = parse(formula)
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    local = {
        n.id
        for comp in ast.walk(tree)
        if isinstance(comp, ast.comprehension)
        for n in ast.walk(comp.target)
        if isinstance(n, ast.Name)
    }
    return {
        n.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and id(n) not in called
    } - local


def evaluate(
    formula: str, names: Mapping[str, Any], functions: Mapping[str, Callable] | None = None
) -> Any:
    """Evaluate ``formula`` with the variables in ``names`` and the callable ``functions``."""
    tree = parse(formula)
    try:
        return _Interpreter(names, functions or {}).visit(tree.body)
    except FormulaError:
        raise
    except _RUNTIME_ERRORS as exc:
        raise FormulaError(f"{type(exc).__name__}: {exc}") from exc


class _Interpreter:
    def __init__(self, names: Mapping[str, Any], functions: Mapping[str, Callable]) -> None:
        self.scopes: list[Mapping[str, Any]] = [names]
        self.functions = functions

    def visit(self, node: ast.AST) -> Any:
        method = getattr(self, f"_{type(node).__name__}", None)
        if method is None:  # parse() already rejects these; kept as a second barrier
            raise FormulaError(f"'{type(node).__name__}' is not allowed in formulas")
        return method(node)

    # Leaves
    def _Constant(self, node: ast.Constant) -> Any:
        return node.value

    def _Name(self, node: ast.Name) -> Any:
        for scope in reversed(self.scopes):
            if node.id in scope:
                return scope[node.id]
        raise FormulaError(f"unknown name '{node.id}'")

    # Operators
    def _BinOp(self, node: ast.BinOp) -> Any:
        left, right = self.visit(node.left), self.visit(node.right)
        if (
            isinstance(node.op, ast.Pow)
            and isinstance(right, (int, float))
            and abs(right) > MAX_POWER_EXPONENT
        ):
            raise FormulaError(f"exponent {right} is too large")
        return _BINARY[type(node.op)](left, right)

    def _UnaryOp(self, node: ast.UnaryOp) -> Any:
        return _UNARY[type(node.op)](self.visit(node.operand))

    def _BoolOp(self, node: ast.BoolOp) -> Any:
        value = None
        for operand in node.values:  # short-circuit, returning the deciding operand
            value = self.visit(operand)
            if isinstance(node.op, ast.And) and not value:
                return value
            if isinstance(node.op, ast.Or) and value:
                return value
        return value

    def _Compare(self, node: ast.Compare) -> bool:
        left = self.visit(node.left)
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            right = self.visit(comparator)
            if not _COMPARE[type(op)](left, right):
                return False
            left = right
        return True

    def _IfExp(self, node: ast.IfExp) -> Any:
        return self.visit(node.body) if self.visit(node.test) else self.visit(node.orelse)

    # Containers
    def _Subscript(self, node: ast.Subscript) -> Any:
        return self.visit(node.value)[self.visit(node.slice)]

    def _Tuple(self, node: ast.Tuple) -> tuple:
        return tuple(self.visit(e) for e in node.elts)

    def _List(self, node: ast.List) -> list:
        return [self.visit(e) for e in node.elts]

    # Calls and generators
    def _Call(self, node: ast.Call) -> Any:
        name = node.func.id
        function = self.functions.get(name)
        if function is None:
            raise FormulaError(f"unknown function '{name}'")
        return function(*(self.visit(a) for a in node.args))

    def _GeneratorExp(self, node: ast.GeneratorExp) -> Iterator[Any]:
        # materialised eagerly so errors surface inside evaluate(), not in the caller
        return iter(list(self._generate(node.generators, 0, node.elt)))

    def _generate(self, generators: list[ast.comprehension], index: int, elt: ast.AST):
        if index == len(generators):
            yield self.visit(elt)
            return
        comp = generators[index]
        for item in self.visit(comp.iter):
            scope: dict[str, Any] = {}
            _bind(comp.target, item, scope)
            self.scopes.append(scope)
            try:
                if all(self.visit(condition) for condition in comp.ifs):
                    yield from self._generate(generators, index + 1, elt)
            finally:
                self.scopes.pop()


def _bind(target: ast.AST, value: Any, scope: dict[str, Any]) -> None:
    if isinstance(target, ast.Name):
        scope[target.id] = value
    elif isinstance(target, (ast.Tuple, ast.List)):
        values = list(value)
        if len(values) != len(target.elts):
            raise FormulaError("cannot unpack: wrong number of values")
        for sub_target, sub_value in zip(target.elts, values, strict=True):
            _bind(sub_target, sub_value, scope)
    else:
        raise FormulaError("only names and tuples can be loop targets")
