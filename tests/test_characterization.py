"""Characterization tests: freeze what the application computes TODAY.

They do not claim the numbers are right (several are known to be wrong); they make
sure restructuring and refactoring do not change them by accident. Deliberate
behaviour changes regenerate the golden files with ``pytest --update-golden``.

Golden data is language independent (order, numbers, cost codes), so it survives the
translation of identifiers.
"""

from __future__ import annotations

import json

import pytest

from conftest import ROOT


# --------------------------------------------------------------------------
# Parametric engine (library + example project)
# --------------------------------------------------------------------------


def test_library_is_valid():
    import biblioteca

    assert biblioteca.validar() == []
    assert len(biblioteca.cargar()) == 25


def test_engine_example_project(golden):
    import biblioteca

    library = biblioteca.cargar()
    project = json.loads((ROOT / "proyecto_ejemplo.json").read_text(encoding="utf-8"))
    rows = []
    for index, element in enumerate(project["elementos"]):
        result = library[element["tipologia"]].calcular(
            element["parametros"], project["criterios_medida"]
        )
        remap = element.get("remapeo_apu") or {}
        for code, q in result.items():
            rows.append([index, q["valor"], q["unidad"], remap.get(code, q["item_apu"]),
                         q["facturable"]])
    golden("engine_example_project", rows)


def test_engine_workbook(tmp_path, golden):
    import openpyxl

    import cubica

    out = tmp_path / "quantities.xlsx"
    detail, consolidated = cubica.generar(str(ROOT / "proyecto_ejemplo.json"), str(out))
    sheet = openpyxl.load_workbook(out).worksheets[1]
    totals = [[r[0], r[3]] for r in sheet.iter_rows(min_row=4, values_only=True) if r[3] is not None]
    golden("engine_workbook", {"detail_rows": detail, "items": consolidated, "totals": totals})


# --------------------------------------------------------------------------
# GUI pipeline (classifier -> quantity builder) on a synthetic plan
# --------------------------------------------------------------------------


def _gui_pipeline(path, learned=None, assumptions=None):
    import armador
    import clasificador

    classification, _ = clasificador.clasificar(str(path), learned or {})
    items, warnings = armador.armar(classification, assumptions)
    consolidated = armador.consolidar(items)
    return classification, items, warnings, consolidated


def test_gui_pipeline_synthetic(synthetic_plan, golden):
    classification, items, warnings, consolidated = _gui_pipeline(synthetic_plan)
    golden(
        "gui_pipeline_synthetic",
        {
            "layers": [[c["entidades"], c["longitud"], c["confianza"]] for c in classification],
            "items": [[i["cantidad"], i["unidad"], len(i["asumidos"])] for i in items],
            "consolidated": [[c["cantidad"], c["unidad"]] for c in consolidated],
            "warnings": len(warnings),
        },
    )


def test_gui_pipeline_workbook(synthetic_plan, tmp_path):
    import armador

    _, _, warnings, consolidated = _gui_pipeline(synthetic_plan)
    out = tmp_path / "gui.xlsx"
    assert armador.a_excel(consolidated, warnings, {}, str(out), proyecto="test") == len(consolidated)
    assert out.stat().st_size > 0


def test_diagnosis_synthetic(synthetic_plan, golden):
    import diagnostico

    result = diagnostico.analizar(str(synthetic_plan))
    golden(
        "diagnosis_synthetic",
        sorted([d["impacto_m"], len(d["detalle"]) > 0] for d in result["decisiones"]),
    )


def test_inventory_synthetic(synthetic_plan, golden):
    import inventario

    inv = inventario.inventariar([inventario.leer(str(synthetic_plan))])
    golden(
        "inventory_synthetic",
        {
            "detected": len(inv["detectado"]),
            "deduced": len(inv["deducido"]),
            "unknown": len(inv["no_determinable"]),
        },
    )


# --------------------------------------------------------------------------
# Sample plans (opt-in: CUBICA_SAMPLES_DIR)
# --------------------------------------------------------------------------


@pytest.mark.samples
def test_gui_pipeline_samples(sample_plans, golden):
    summary = {}
    for plan in sample_plans:
        classification, items, warnings, consolidated = _gui_pipeline(plan)
        summary[plan.stem] = {
            "layers": len(classification),
            "items": sorted(round(c["cantidad"], 2) for c in consolidated),
            "warnings": len(warnings),
        }
    golden("gui_pipeline_samples", summary)


@pytest.mark.samples
def test_diagnosis_and_inventory_samples(sample_plans, golden):
    import diagnostico
    import inventario

    summary = {}
    for plan in sample_plans:
        decisions = diagnostico.analizar(str(plan))["decisiones"]
        inv = inventario.inventariar([inventario.leer(str(plan))])
        summary[plan.stem] = [len(decisions), len(inv["detectado"]), len(inv["deducido"])]
    golden("analysis_samples", summary)
