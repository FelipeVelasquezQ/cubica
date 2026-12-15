"""Plain-text rendering of service results, shared by the CLI and the GUI result panel."""

from __future__ import annotations

from cubica.domain.diagnostics import RULES
from cubica.domain.disciplines import REFERENCE_RANGES
from cubica.domain.models import (
    ConsolidatedLine,
    DiagnosisResult,
    InventoryResult,
    LayerClassification,
    MeasurementResult,
)

VIEW_ORDER = ("foundation", "floor_framing", "roof", "elevation", "bar_schedule", "detail")


def layer_measure(layer: LayerClassification) -> str:
    """What a layer measures in its own unit: area for area layers, length for linear ones,
    a count for point-like ones."""
    if layer.unit == "m2":
        return f"{layer.area:,.2f}"
    if layer.unit == "m":
        return f"{layer.length:,.1f}"
    return str(layer.entities)


def classification_report(
    layers: list[LayerClassification], discipline_scores: dict[str, int], confident_score: int = 3
) -> str:
    top = ", ".join(f"{k} ({v})" for k, v in list(discipline_scores.items())[:3])
    lines = [f"  DISCIPLINE: {top or 'undetermined'}", ""]
    lines.append(
        f"  {'LAYER':26s}{'BEHAVIOUR':16s}{'UNIT':5s}{'COUNT':>7s}{'MEASURE':>11s}  WHAT IT IS"
    )
    lines.append("  " + "-" * 88)
    for layer in layers:
        measure = layer_measure(layer)
        flag = "" if layer.confidence >= confident_score else "   <-- confirm"
        lines.append(
            f"  {layer.layer[:25]:26s}{layer.behaviour:16s}{layer.unit:5s}"
            f"{layer.entities:7d}{measure:>11s}  {layer.concept or '?'}{flag}"
        )
    return "\n".join(lines)


def uncertain_layers_report(
    layers: list[LayerClassification], memory_file: str, confident_score: int = 3
) -> str:
    doubtful = [layer for layer in layers if layer.confidence < confident_score]
    lines = []
    if doubtful:
        lines.append(f"  {len(doubtful)} layer(s) without enough evidence. Confirm what they are:")
        for layer in doubtful[:10]:
            hint = layer.evidence[0] if layer.evidence else None
            lines.append(
                f"    {layer.layer[:30]:32s} behaviour {layer.behaviour}"
                + (f" - hint: {hint.text}" if hint else "")
            )
        lines.append("")
        lines.append("    Record the answer in the memory file and it will not be asked again.")
    lines.append(f"  To save a decision, add to {memory_file}:")
    lines.append('      { "LAYER-NAME": "concept" }')
    return "\n".join(lines)


def open_decision_warnings(result: DiagnosisResult) -> list[str]:
    """One point to review per open decision that changes a quantity: until it is decided, the
    take-off measures the plan as drawn (a 400 m drawing leftover included)."""
    return [
        f"{d.layer}: {RULES[d.rule].title.lower()} ({d.detail}) is included in the quantities "
        f"as drawn, {d.impact_m:,.1f} m. Check it on the plan."
        for d in result.decisions
        if d.impact_m
    ]


def diagnosis_report(result: DiagnosisResult, show_questions: bool = True) -> str:
    decisions = result.decisions
    if not decisions:
        return "  NO PENDING DECISIONS - the plan can be quantified directly."
    lines = [f"  DECISIONS REQUIRED: {len(decisions)}", ""]
    for i, d in enumerate(decisions, 1):
        rule = RULES[d.rule]
        lines.append(f"  {i}. {rule.title} - {d.layer}")
        lines.append(f"     {d.detail}")
        if d.impact_m:
            lines.append(f"     impact: {d.impact_m:,.1f} m")
        if show_questions:
            lines.append(f"     {rule.question}")
        if rule.options:
            lines.append(
                "     "
                + "  ".join(
                    f"[{o}]" + (" <- suggested" if o == d.suggested else "") for o in rule.options
                )
            )
        elif show_questions:
            lines.append("     (open answer)")
        lines.append("")
    return "\n".join(lines)


def inventory_report(inv: InventoryResult) -> str:
    views = inv.views
    lines = [f"  DISCIPLINE DETECTED: {inv.discipline}"]
    scores = inv.scores
    others = [f"{k} ({v})" for k, v in list(scores.items())[1:4] if v > 0]
    if others:
        lines.append(f"    other matches: {', '.join(others)}")
    lines += ["", "  VIEWS IN THE PACKAGE"]
    for key in VIEW_ORDER:
        found = views.get(key, [])
        flag = "OK     " if found else "MISSING"
        lines.append(f"    [{flag}] {key:14s} {len(found) if found else ''}")

    lines += ["", "  DETECTED AND MEASURABLE"]
    for key, value in inv.detected.items():
        if key == "steel_profiles":
            for name, d in sorted(value.items(), key=lambda item: -item[1]["length"])[:8]:
                lines.append(f"    {name[:26]:28s} {d['entities']:5d} ent   {d['length']:10,.1f} m")
        elif key == "purlin" and "gross_length" in value:
            lines.append(
                f"    {'purlin':28s} {'':5s}       {value['gross_length']:10,.1f} m  (gross)"
            )
        elif "unit" in value:
            refs = " - ".join(value["references"])[:40]
            measure = (
                f"{value['length']:,.1f} m" if value["length"] > 0 else f"{value['entities']} ent"
            )
            lines.append(f"    {key:28s} {measure:>14s}   {refs}")
        elif "count" in value:
            lines.append(
                f"    {key:28s} {value['count']:5d} ea    {' - '.join(value['types'])[:38]}"
            )
        else:
            lines.append(f"    {key:28s}       {value.get('note', '')}")

    if inv.deduced:
        lines += ["", "  DEDUCED - exists by relationship, even if not drawn"]
        for d in inv.deduced:
            lines.append(f"    {d.element:20s} {d.because}")
            lines.append(f"    {'':20s} computed from: {d.computed_from}")

    if inv.undeterminable:
        lines += ["", "  NOT DETERMINABLE WITH THIS PACKAGE"]
        for m in inv.undeterminable:
            lines.append(f"    {m.data:20s} requires: {m.requires}")
            lines.append(f"    {'':20s} {m.because}")
        lines += ["", "  REFERENCE RANGES"]
        for m in inv.undeterminable:
            ranges = REFERENCE_RANGES.get(m.data)
            if not ranges:
                continue
            lines.append(f"    {m.data}:")
            for case, (low, high) in ranges.items():
                lines.append(f"        {case:34s} {low:5.2f} - {high:5.2f} m")
    return "\n".join(lines)


def measurement_report(result: MeasurementResult) -> str:
    flagged = {k: v for k, v in result.layer_inventory.items() if v.warnings}
    lines = [f"  Layers with geometry: {len(result.layer_inventory)}"]
    for warning in result.warnings:
        lines.append(f"  warning: {warning}")
    if flagged:
        lines += ["", f"  DIAGNOSIS - {len(flagged)} layer(s) need review:"]
        for name, info in list(flagged.items())[:8]:
            lines.append(f"    {name}")
            lines += [f"       - {w}" for w in info.warnings]
        if len(flagged) > 8:
            lines.append(f"    ... and {len(flagged) - 8} more (see the output file)")
    lines.append("  " + "-" * 62)
    lines.append(f"  {'MARK':22s}{'RULE':10s}{'COUNT':>6s}{'TOTAL LENGTH':>14s}")
    lines.append("  " + "-" * 62)
    empty = 0
    for m in result.measurements:
        if m.status == "EMPTY_LAYER":
            lines.append(f"  {m.mark[:21]:22s}{'-':10s}{'-':>6s}{'EMPTY LAYER':>14s}")
            empty += 1
        else:
            lines.append(f"  {m.mark[:21]:22s}{m.rule:10s}{m.count:6d}{m.total_length:14,.2f}")
    lines.append("  " + "-" * 62)
    if empty:
        lines += [
            "",
            f"  ATTENTION: {empty} mapped layer(s) have no geometry.",
            "  Check the layer inventory in the output file.",
        ]
    return "\n".join(lines)


def package_report(package: dict, warnings: list[str]) -> str:
    complete = [e for e in package["elements"] if "pending" not in e]
    lines = [
        f"  Elements generated: {len(package['elements'])}",
        f"  Complete:           {len(complete)}",
        f"  Missing data:       {len(package['elements']) - len(complete)}",
    ]
    for e in package["elements"]:
        status = "OK" if "pending" not in e else "MISSING"
        lines.append(f"    [{status:7s}] {e['mark']}")
        lines += [f"              -> {p}" for p in e.get("pending", [])]
    if warnings:
        lines += ["", "  WARNINGS:"] + [f"    - {w}" for w in warnings]
    return "\n".join(lines)


def library_report(problems: list[str], library: dict | None) -> str:
    if problems:
        lines = [f"  {len(problems)} PROBLEM(S):", ""]
        return "\n".join(lines + [f"   - {p}" for p in problems])
    chapters: dict[str, list[str]] = {}
    for assembly in library.values():
        chapters.setdefault(assembly.chapter, []).append(assembly.id)
    lines = [f"  NO ERRORS - {len(library)} assemblies loaded", ""]
    for chapter in sorted(chapters):
        lines.append(f"  {chapter}")
        lines += [f"      {aid}" for aid in sorted(chapters[chapter])]
    return "\n".join(lines)


def quick_takeoff_report(consolidated: list[ConsolidatedLine], warnings: list[str]) -> str:
    if not consolidated:
        return (
            "  No quantities were obtained from these plans.\n"
            "  Review the classification: the layers may not have been recognised."
        )
    lines = [
        "  CONSTRUCTION QUANTITIES",
        f"  {'CODE':10s}{'DESCRIPTION':38s}{'UNIT':6s}{'QUANTITY':>14s}   ORIGIN",
    ]
    lines.append("  " + "-" * 96)
    for item in consolidated:
        origin = (
            "measured on the plan"
            if not item.assumptions
            else "uses " + ", ".join(item.assumptions)
        )
        lines.append(
            f"  {item.cost_code or '-':10s}{item.description[:37]:38s}{item.unit:6s}"
            f"{item.quantity:14,.2f}   {origin}"
        )
    if warnings:
        lines += ["", f"  {len(warnings)} point(s) to review:"] + [f"    {w}" for w in warnings]
    return "\n".join(lines)
