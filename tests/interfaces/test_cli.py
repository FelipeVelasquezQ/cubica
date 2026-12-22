"""Every CLI command runs end to end on the synthetic plan and the example project."""

from __future__ import annotations

import json
import re

import openpyxl

from cubica.interfaces.cli import main

ROOT_EXAMPLES = "examples"


def test_validate(capsys):
    assert main(["validate"]) == 0
    assert "NO ERRORS - 26 assemblies loaded" in capsys.readouterr().out


def test_quantities_writes_the_workbook(tmp_path, capsys):
    out = tmp_path / "q.xlsx"
    assert main(["quantities", f"{ROOT_EXAMPLES}/example_project.json", str(out)]) == 0
    assert "consolidated items" in capsys.readouterr().out
    assert openpyxl.load_workbook(out).sheetnames == [
        "Project",
        "Quantities",
        "Measurement criteria",
        "Detail per element",
    ]


def test_quantities_reports_a_missing_file(tmp_path, capsys):
    assert main(["quantities", str(tmp_path / "none.json"), str(tmp_path / "q.xlsx")]) == 1
    assert "file not found" in capsys.readouterr().out


def test_plan_commands(synthetic_plan, tmp_path, capsys):
    plan = str(synthetic_plan)
    assert main(["classify", plan, "--learned", str(tmp_path / "none.json")]) == 0
    assert main(["diagnose", plan, "-o", str(tmp_path / "d.json")]) == 0
    assert main(["inventory", plan, "-o", str(tmp_path / "i.json")]) == 0
    out = capsys.readouterr().out
    assert "BEHAVIOUR" in out and "DECISIONS REQUIRED" in out and "DETECTED AND MEASURABLE" in out
    assert json.loads((tmp_path / "d.json").read_text(encoding="utf-8"))["decisions"]
    assert "detected" in json.loads((tmp_path / "i.json").read_text(encoding="utf-8"))


def test_measure_link_quantities_chain(synthetic_plan, tmp_path, library):
    mapping = {
        "plan": "S-1",
        "revision": "0",
        "elements": [
            {"mark": "Purlin", "layer": "PHRC-203X67", "rule": "axis"},
            {"mark": "Beam", "layer": "VIGAS", "rule": "length"},
        ],
    }
    link = {
        "project": {"name": "Test"},
        "measurement_criteria": {},
        "elements": [
            {
                "mark": "Roof",
                "assembly": "STR-ROOF-STL",
                "from_measurement": {
                    "n_purlins": "Purlin.count",
                    "L_purlin": "Purlin.total_length",
                    "n_trusses": "Beam.count",
                    "truss_span": "Beam.unit_length",
                },
                "fixed_parameters": {"L_bracing": 10, "roof_area": 100},
            }
        ],
    }
    paths = {name: tmp_path / name for name in ("map.json", "link.json", "m.json", "p.json")}
    paths["map.json"].write_text(json.dumps(mapping), encoding="utf-8")
    paths["link.json"].write_text(json.dumps(link), encoding="utf-8")
    assert main(["measure", str(synthetic_plan), str(paths["map.json"]), str(paths["m.json"])]) == 0
    assert main(["link", str(paths["m.json"]), str(paths["link.json"]), str(paths["p.json"])]) == 0
    package = json.loads(paths["p.json"].read_text(encoding="utf-8"))
    assert package["elements"][0]["parameters"]["n_purlins"] == 10
    assert "pending" not in package["elements"][0]
    assert main(["quantities", str(paths["p.json"]), str(tmp_path / "q.xlsx")]) == 0


def test_quantities_reports_a_workbook_open_in_excel(tmp_path, capsys, monkeypatch):
    import cubica.infrastructure.excel.workbooks as workbooks

    def locked(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied", str(tmp_path / "q.xlsx"))

    monkeypatch.setattr(workbooks, "write_project_workbook", locked)
    out = str(tmp_path / "q.xlsx")
    assert (
        main(["quantities", f"{ROOT_EXAMPLES}/example_project.json", out]) == 1
    )  # an error code, not a crash
    assert "could not be written" in capsys.readouterr().out


def test_classify_warns_about_a_damaged_layer_memory(synthetic_plan, tmp_path, capsys):
    memory = tmp_path / "learned.json"
    memory.write_text("{", encoding="utf-8")
    assert main(["classify", str(synthetic_plan), "--learned", str(memory)]) == 0
    assert "damaged" in capsys.readouterr().out


def test_takeoff_writes_the_workbook(synthetic_plan, tmp_path, capsys):
    out = tmp_path / "q.xlsx"
    memory = str(tmp_path / "none.json")
    assert main(["takeoff", str(synthetic_plan), "-o", str(out), "--learned", memory]) == 0
    assert "CONSTRUCTION QUANTITIES" in capsys.readouterr().out
    assert "Quantities" in openpyxl.load_workbook(out).sheetnames


def test_takeoff_reports_a_missing_plan(tmp_path, capsys):
    assert main(["takeoff", str(tmp_path / "none.dxf")]) == 1
    assert "not found" in capsys.readouterr().out


def test_demo_writes_plans_and_workbook(tmp_path, capsys):
    assert main(["demo", str(tmp_path)]) == 0
    assert "7 points to review" in capsys.readouterr().out
    names = {p.name for p in tmp_path.iterdir()}
    assert {"Warehouse_ground_floor.dxf", "Warehouse_roof.dxf", "Quantities.xlsx"} <= names


def test_demo_writes_the_workbook_in_spanish(tmp_path):
    import openpyxl

    assert main(["demo", str(tmp_path), "--language", "es"]) == 0
    book = openpyxl.load_workbook(tmp_path / "Quantities.xlsx")
    assert book.sheetnames[:2] == ["Proyecto", "Cantidades"]
    review = [row[0].value for row in book["Revisión"].iter_rows(min_row=4)]
    english = re.compile(r"\b(the|is|was|line item|measured)\b")
    assert review and not [text for text in review if english.search(text)]


def test_an_unknown_language_is_refused(tmp_path, capsys):
    assert main(["demo", str(tmp_path), "--language", "fr"]) == 1
    assert "No catalogue for language 'fr'" in capsys.readouterr().out


def test_takeoff_reports_an_unreadable_plan(tmp_path, capsys):
    plan = tmp_path / "plan.dxf"
    plan.write_bytes(b"AutoCAD Binary DXF\r\n\x1a\x00" + b"\xff" * 50)
    assert main(["takeoff", str(plan), "-o", str(tmp_path / "out.xlsx")]) == 1
    assert "plan.dxf could not be read as DXF" in capsys.readouterr().out
