"""Command-line interface: ``python -m cubica <command>`` (or ``cubica <command>``)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from cubica import APP_NAME, __version__

LANGUAGE_HELP = "language of the workbook: en (default) or es"

USUAL_WORKFLOW = """
quick take-off of whole plans:
  takeoff       plans -> Excel workbook, with the points to review
  demo          the same on two demonstration plans written to a folder

usual workflow, element by element:
  1. inventory   is the information enough to bid?
  2. classify    what is on the plan?
  3. diagnose    which decisions do I have to make?
  4. measure / link / quantities

library.json and learned_layers.json are read from the data folder (next to the executable
when packaged). They are data files: edit them without rebuilding.
"""


def _print(text: str = "") -> None:
    sys.stdout.write(text + "\n")


def _cmd_inventory(args: argparse.Namespace) -> int:
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.infrastructure.json_files import write_json
    from cubica.interfaces.text_reports import inventory_report
    from cubica.services.inventory import build_inventory, summarize_plan

    plans = []
    for path in args.plans:
        if not Path(path).exists():
            _print(f"  not found: {path}")
            continue
        _print(f"  reading {Path(path).name}")
        plans.append(summarize_plan(read_drawing(path)))
    if not plans:
        return 1
    inventory = build_inventory(plans)
    _print(inventory_report(inventory))
    if args.output:
        write_json(args.output, inventory)
        _print(f"\n  Inventory saved to: {args.output}")
    return 0


def _cmd_classify(args: argparse.Namespace) -> int:
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.infrastructure.json_files import load_learned_layers
    from cubica.infrastructure.paths import learned_layers_path
    from cubica.interfaces.text_reports import classification_report, uncertain_layers_report
    from cubica.services.classification import CONFIDENT_SCORE, classify, discipline_summary

    memory = Path(args.learned) if args.learned else learned_layers_path()
    problems: list[str] = []
    learned = load_learned_layers(memory, problems)
    for problem in problems:
        _print(f"  WARNING: {problem}")
    if learned:
        _print(f"  memory: {len(learned)} layers learned from earlier projects")
    layers = classify(read_drawing(args.plan), learned)
    _print(classification_report(layers, discipline_summary(layers), CONFIDENT_SCORE))
    _print()
    _print(uncertain_layers_report(layers, str(memory), CONFIDENT_SCORE))
    return 0


def _cmd_diagnose(args: argparse.Namespace) -> int:
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.infrastructure.json_files import write_json
    from cubica.interfaces.text_reports import diagnosis_report
    from cubica.services.diagnosis import analyze

    result = analyze(read_drawing(args.plan))
    _print(f"  Layers with geometry: {len(result.layers)}")
    _print(f"  Views identified:     {len(result.views)}")
    for view in result.views[:10]:
        _print(f"      {view[:66]}")
    _print()
    _print(diagnosis_report(result))
    if args.output:
        write_json(args.output, result)
        _print(f"  Diagnosis saved to: {args.output}")
    return 0


def _cmd_measure(args: argparse.Namespace) -> int:
    from cubica.infrastructure.dxf.extraction import read_drawing
    from cubica.infrastructure.json_files import read_json, write_json
    from cubica.interfaces.text_reports import measurement_report
    from cubica.services.measurement import measure

    decisions = read_json(args.decisions)["decisions"] if args.decisions else None
    result = measure(read_drawing(args.plan), read_json(args.mapping), decisions)
    _print(measurement_report(result))
    write_json(args.output, result)
    _print(f"\n  Measurement saved to: {args.output}")
    _print("  The contract's measurement criteria are defined in the project package.")
    return 0


def _cmd_link(args: argparse.Namespace) -> int:
    from cubica.infrastructure.json_files import read_json, write_json
    from cubica.infrastructure.library_repository import load_library
    from cubica.interfaces.text_reports import package_report
    from cubica.services.linking import build_package

    package, warnings = build_package(
        read_json(args.measurement), read_json(args.link), load_library()
    )
    write_json(args.output, package)
    _print(package_report(package, warnings))
    _print(f"\n  Package saved to: {args.output}")
    if any("pending" in e for e in package["elements"]):
        _print("  Complete the fields listed as pending before computing quantities.")
    else:
        _print(f"  Ready for:  cubica quantities {args.output} Quantities.xlsx")
    return 0


def _cmd_quantities(args: argparse.Namespace) -> int:
    from cubica.infrastructure.excel.workbooks import write_project_workbook
    from cubica.infrastructure.json_files import read_json
    from cubica.infrastructure.library_repository import load_library
    from cubica.services.quantities import compute_project

    try:
        takeoff = compute_project(read_json(args.package), load_library())
    except FileNotFoundError:
        _print(f"  ERROR: file not found '{args.package}'")
        return 1
    except json.JSONDecodeError as exc:
        _print(
            f"  ERROR: JSON syntax error, line {exc.lineno}: {exc.msg}. Check commas and quotes."
        )
        return 1
    except (ValueError, KeyError) as exc:
        _print(f"  ERROR: {exc}")
        return 1
    try:
        detail, items = write_project_workbook(takeoff, args.output)
    except OSError as exc:  # usually the workbook is open in Excel
        _print(f"  ERROR: the workbook could not be written ({exc}). Close it and try again.")
        return 1
    _print(f"  OK - {detail} detail lines, {items} consolidated items")
    _print(f"  File written: {args.output}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    from cubica.infrastructure.library_repository import load_library, validate_library
    from cubica.infrastructure.paths import library_path
    from cubica.interfaces.text_reports import library_report

    path = args.library or library_path()
    _print(f"  file: {path}")
    problems = validate_library(path)
    _print(library_report(problems, None if problems else load_library(path)))
    return 1 if problems else 0


def _quick_takeoff(
    paths: list[str], learned: dict[str, str], output: str, language: str = "en"
) -> int:
    from cubica.domain.tables import ASSUMPTIONS
    from cubica.infrastructure.library_repository import load_library
    from cubica.infrastructure.locales import load_catalogue
    from cubica.interfaces.text_reports import quick_takeoff_report
    from cubica.services import quick_takeoff

    catalogue = load_catalogue(language)
    plans = quick_takeoff.analyse_files(paths, learned, notify=_print)
    if not plans:
        _print("  no DWG or DXF plan to read")
        return 1
    library = load_library()
    takeoff = quick_takeoff.compute(plans, library)
    _print(quick_takeoff_report(takeoff.consolidated, takeoff.warnings))
    if not takeoff.consolidated:
        return 1
    values = {key: a.value for key, a in ASSUMPTIONS.items()}
    count = quick_takeoff.write_workbook(
        takeoff, library, paths, values, output, translate=catalogue
    )
    _print(f"\n  {count} consolidated items written to: {output}")
    return 0


def _cmd_takeoff(args: argparse.Namespace) -> int:
    from cubica.infrastructure.json_files import load_learned_layers

    missing = [path for path in args.plans if not Path(path).exists()]
    for path in missing:
        _print(f"  not found: {path}")
    if missing:
        return 1
    problems: list[str] = []
    learned = load_learned_layers(args.learned, problems)
    for problem in problems:
        _print(f"  WARNING: {problem}")
    return _quick_takeoff(args.plans, learned, args.output, args.language)


def _cmd_demo(args: argparse.Namespace) -> int:
    from cubica.infrastructure.dxf.demo_plans import write_demo_plans

    folder = Path(args.folder)
    plans = write_demo_plans(folder)
    _print(f"  demonstration plans written to: {folder}")
    for plan in plans:
        _print(f"    {plan.name}")
    # no layer memory: the demonstration gives the same result on every computer
    return _quick_takeoff(
        [str(p) for p in plans], {}, str(folder / "Quantities.xlsx"), args.language
    )


def _cmd_gui(args: argparse.Namespace) -> int:
    from cubica.interfaces.gui.app import main as gui_main

    gui_main(args.language)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cubica",
        description=f"{APP_NAME} v{__version__} - construction quantities from drawings",
        epilog=USUAL_WORKFLOW,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p = sub.add_parser("takeoff", help="quick take-off of whole plans to an Excel workbook")
    p.add_argument("plans", nargs="+", help="DWG or DXF plans")
    p.add_argument("-o", "--output", default="Quantities.xlsx", help="workbook to write")
    p.add_argument("-a", "--learned", help="learned layers file (default: data folder)")
    p.add_argument("-l", "--language", default="en", help=LANGUAGE_HELP)
    p.set_defaults(func=_cmd_takeoff)

    p = sub.add_parser("demo", help="write two demonstration plans and take them off")
    p.add_argument("folder", nargs="?", default="cubica-demo", help="folder to write into")
    p.add_argument("-l", "--language", default="en", help=LANGUAGE_HELP)
    p.set_defaults(func=_cmd_demo)

    p = sub.add_parser("inventory", help="what can and cannot be quantified with these plans")
    p.add_argument("plans", nargs="+", help="DXF plans")
    p.add_argument("-o", "--output", help="write the inventory as JSON")
    p.set_defaults(func=_cmd_inventory)

    p = sub.add_parser("classify", help="what each layer of the plan represents")
    p.add_argument("plan", help="DXF plan")
    p.add_argument("-a", "--learned", help="learned layers file (default: data folder)")
    p.set_defaults(func=_cmd_classify)

    p = sub.add_parser("diagnose", help="situations that need a decision, with a suggestion")
    p.add_argument("plan", help="DXF plan")
    p.add_argument("-o", "--output", help="write the diagnosis as JSON")
    p.set_defaults(func=_cmd_diagnose)

    p = sub.add_parser("measure", help="measure the plan according to a layer mapping")
    p.add_argument("plan", help="DXF plan")
    p.add_argument("mapping", help="layer mapping JSON")
    p.add_argument("output", nargs="?", default="measurement.json")
    p.add_argument("-d", "--decisions", help="diagnosis JSON with an 'answer' per decision")
    p.set_defaults(func=_cmd_measure)

    p = sub.add_parser("link", help="turn a measurement into a project package")
    p.add_argument("measurement", help="measurement JSON")
    p.add_argument("link", help="link JSON")
    p.add_argument("output", nargs="?", default="package.json")
    p.set_defaults(func=_cmd_link)

    p = sub.add_parser("quantities", help="compute the quantity workbook of a project package")
    p.add_argument("package", help="project package JSON")
    p.add_argument("output", nargs="?", default="Quantities.xlsx")
    p.set_defaults(func=_cmd_quantities)

    p = sub.add_parser("validate", help="check the assembly library")
    p.add_argument("library", nargs="?", help="library JSON (default: data folder)")
    p.set_defaults(func=_cmd_validate)

    p = sub.add_parser("gui", help="open the desktop application")
    p.add_argument("-l", "--language", help="language of the window (default: the one last chosen)")
    p.set_defaults(func=_cmd_gui)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    _print(f"{APP_NAME} v{__version__}")
    from cubica.infrastructure.dxf.reader import UnreadableDrawingError
    from cubica.infrastructure.locales import DamagedCatalogueError, UnknownLanguageError

    try:
        return args.func(args)
    except (UnknownLanguageError, DamagedCatalogueError) as exc:
        _print(f"  ERROR: {exc}")
        return 1
    except UnreadableDrawingError as exc:
        _print(f"  ERROR: {exc}. Save the plan again as DXF from the CAD program.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
