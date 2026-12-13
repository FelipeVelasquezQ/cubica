"""Architecture rules enforced as tests (see CLAUDE.md, section 3)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "src" / "cubica"

pytestmark = pytest.mark.skipif(
    not PACKAGE.is_dir(),
    reason="src/cubica does not exist yet (created by the restructuring phase)",
)

IO_LIBRARIES = {"ezdxf", "openpyxl", "tkinter"}

# layer -> top-level modules / cubica sub-packages it must not import
FORBIDDEN_IMPORTS = {
    "domain": IO_LIBRARIES
    | {"cubica.services", "cubica.infrastructure", "cubica.interfaces", "subprocess"},
    "services": {"tkinter", "cubica.interfaces"},
    "infrastructure": {"tkinter", "cubica.services", "cubica.interfaces"},
}

# layer -> call names that must not appear
FORBIDDEN_CALLS = {
    "domain": {"print", "open", "exit", "input"},
    "services": {"print", "exit", "input"},
    "infrastructure": {"print", "exit", "input"},
}

ALWAYS_FORBIDDEN_CALLS = {"eval", "exec", "compile"}

# Folders that must carry a README.md (user-facing documentation requirement).
DOCUMENTED_ROOTS = ("src", "tests", "data", "examples", "packaging", "docs", ".claude")
UNDOCUMENTED = {"__pycache__", "golden", "synthetic"}


def _modules(layer: str | None = None) -> list[Path]:
    base = PACKAGE / layer if layer else PACKAGE
    return sorted(base.rglob("*.py"))


def _imports(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def _calls(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                names.add(func.id)
            elif isinstance(func, ast.Attribute):
                names.add(func.attr)
    return names


def _violates(module: str, forbidden: set[str]) -> bool:
    return any(module == f or module.startswith(f + ".") for f in forbidden)


@pytest.mark.parametrize("layer", sorted(FORBIDDEN_IMPORTS))
def test_layer_imports(layer: str) -> None:
    problems = []
    for path in _modules(layer):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for module in _imports(tree):
            if _violates(module, FORBIDDEN_IMPORTS[layer]):
                problems.append(f"{path.relative_to(ROOT)} imports {module}")
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("layer", sorted(FORBIDDEN_CALLS))
def test_layer_calls(layer: str) -> None:
    problems = []
    for path in _modules(layer):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        bad = _calls(tree) & FORBIDDEN_CALLS[layer]
        if bad:
            problems.append(f"{path.relative_to(ROOT)} calls {sorted(bad)}")
    assert not problems, "\n".join(problems)


def test_no_dynamic_code_execution() -> None:
    problems = []
    for path in _modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        bad = {
            n.func.id
            for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        } & ALWAYS_FORBIDDEN_CALLS
        if bad:
            problems.append(f"{path.relative_to(ROOT)} calls {sorted(bad)}")
    assert not problems, "\n".join(problems)


def test_services_do_not_parse_file_formats() -> None:
    """Services work on models; reading DXF and writing Excel belong to infrastructure."""
    problems = []
    for path in _modules("services"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for module in _imports(tree):
            if _violates(module, {"ezdxf", "openpyxl"}):
                problems.append(f"{path.relative_to(ROOT)} imports {module}")
    assert not problems, "\n".join(problems)


def test_no_bare_exception_swallowing() -> None:
    """`except Exception: pass` hides failures; tolerated errors must leave a warning."""
    problems = []
    for path in _modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ExceptHandler)
                and len(node.body) == 1
                and isinstance(node.body[0], ast.Pass)
            ):
                problems.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not problems, "silent except blocks:\n" + "\n".join(problems)


def test_every_folder_has_a_readme() -> None:
    missing = []
    for root_name in DOCUMENTED_ROOTS:
        base = ROOT / root_name
        if not base.is_dir():
            continue
        for folder in [base, *(p for p in base.rglob("*") if p.is_dir())]:
            parts = folder.relative_to(ROOT).parts
            if UNDOCUMENTED & set(parts) or any(p.endswith(".egg-info") for p in parts):
                continue
            if not (folder / "README.md").is_file() and not (folder / "SKILL.md").is_file():
                missing.append(str(folder.relative_to(ROOT)))
    assert not missing, "folders without README.md:\n" + "\n".join(missing)


# third-party I/O library -> the only package allowed to import it
IO_OWNERS = {
    "ezdxf": "infrastructure/dxf",
    "openpyxl": "infrastructure/excel",
    "tkinter": "interfaces/gui",
}


@pytest.mark.parametrize("library", sorted(IO_OWNERS))
def test_io_libraries_stay_in_their_adapter(library: str) -> None:
    owner = PACKAGE / IO_OWNERS[library]
    problems = []
    for path in _modules():
        if owner in path.parents:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(_violates(module, {library}) for module in _imports(tree)):
            problems.append(str(path.relative_to(ROOT)))
    assert not problems, f"{library} imported outside {IO_OWNERS[library]}:\n" + "\n".join(problems)


def test_geometry_is_not_reimplemented() -> None:
    """Distances and polyline traversal live only in infrastructure/dxf/geometry.py."""
    geometry = PACKAGE / "infrastructure" / "dxf" / "geometry.py"
    problems = []
    for path in _modules():
        if path == geometry:
            continue
        calls = _calls(ast.parse(path.read_text(encoding="utf-8")))
        bad = calls & {"dist", "get_points", "hypot"}
        if bad:
            problems.append(f"{path.relative_to(ROOT)} calls {sorted(bad)}")
    assert not problems, "\n".join(problems)
