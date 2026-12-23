"""Puts the results together: `report.json` for the web page, `REPORT.md` for people."""

import math
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")

# What a reader has to know about a model before reading its numbers.
MODEL_NOTES = {
    "qwen3-0.6b": "Qwen3 0.6B is one of the smallest models that can use tools. Its numbers show what the rules "
    "and checks do for a weak model, not what a good model can do.",
}


def build_report(triage: list[dict[str, Any]], retrieval: Any, ask: Any, injection: Any) -> dict[str, Any]:
    return {
        "measured_on": f"{datetime.now(INDIA):%-d %B %Y}",
        "model_notes": [note for name, note in MODEL_NOTES.items() if any(row["model"] == name for row in triage)],
        "triage": triage,
        "retrieval": retrieval,
        "ask": ask,
        "injection": injection,
    }


def percent(value: float | None) -> str:
    """Half a percent goes up, as on the web page. Python's own rounding would turn 72.5 into 72."""
    return "–" if value is None else f"{math.floor(value * 100 + 0.5)}%"


def short_table(report: dict[str, Any]) -> str:
    """The few numbers for the README: every method on the faults nobody tuned for."""
    rows = [row for row in report["triage"] if row["split"] == "test"]
    if not rows:
        return "Not measured yet."
    lines = [
        f"{rows[0]['faults']} faults in the app that nothing was tuned on, measured on {report['measured_on']}:",
        "",
        "| Method | Right | Asked a person | Wrong |",
        "| --- | --- | --- | --- |",
    ]
    for row in rows:
        name = f"{row['label']} ({row['model']})" if row["model"] else row["label"]
        lines.append(f"| {name} | {percent(row['correct'])} | {percent(row['asked'])} | {percent(row['wrong'])} |")
    return "\n".join([*lines, *(f"\n{note}" for note in report["model_notes"])])


START, END = "<!-- evaluation: written by `make eval` -->", "<!-- end of evaluation -->"


def put_between_marks(text: str, block: str) -> str:
    before, rest = text.split(START, 1)
    return f"{before}{START}\n\n{block}\n\n{END}{rest.split(END, 1)[1]}"


def as_markdown(report: dict[str, Any]) -> str:
    """Written by code, so no number in it was typed by hand."""
    lines = [
        "# Evaluation results",
        "",
        f"Measured on {report['measured_on']} by `python -m evals.run`. How to read this: `docs/05-evaluation.md`.",
        *(f"\n{note}" for note in report["model_notes"]),
    ]
    for split, title in (("test", "Test set: loan desk, never used for tuning"), ("dev", "Development set: shop")):
        rows = [row for row in report["triage"] if row["split"] == split]
        if not rows:
            continue
        lines += [
            "",
            f"## {title} ({rows[0]['faults']} faults)",
            "",
            "| Method | Model | Right | 95% interval | Asked a person | Wrong "
            "| Wrong without our checks | Quotes real | Seconds |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
        for row in rows:
            low, high = row["correct_interval"]
            lines.append(
                f"| {row['label']} | {row['model'] or 'none'} | {percent(row['correct'])} "
                f"| {percent(low)} to {percent(high)} | {percent(row['asked'])} | {percent(row['wrong'])} "
                f"| {percent(row['wrong_without_checks'])} | {percent(row['quotes_found'])} "
                f"| {row['median_seconds'] if row['median_seconds'] is not None else '–'} |"
            )
        lines += ["", "Right answers by true cause:", ""]
        causes = list(rows[0]["per_cause"])
        lines += [f"| Method | {' | '.join(causes)} |", f"| --- |{' --- |' * len(causes)}"]
        lines += [
            f"| {row['label']} | {' | '.join(percent(row['per_cause'][cause]) for cause in causes)} |" for row in rows
        ]
    if retrieval := report["retrieval"]:
        for key, title in (("modes", "Search in the docs"), ("chunk_sizes", "Size of the pieces")):
            lines += [
                "",
                f"## {title} ({retrieval[key][0]['questions']} questions)",
                "",
                "| | First result | Top 3 | Top 5 | MRR | Top 5, dev half | Top 5, test half | Milliseconds |",
                "| --- | --- | --- | --- | --- | --- | --- | --- |",
            ]
            lines += [
                f"| {row['name']} | {percent(row['all']['recall_1'])} | {percent(row['all']['recall_3'])} "
                f"| {percent(row['all']['recall_5'])} | {row['all']['mrr_10']:.2f} | {percent(row['dev']['recall_5'])} "
                f"| {percent(row['test']['recall_5'])} | {row['median_ms']:.0f} |"
                for row in retrieval[key]
            ]
    if ask := report["ask"]:
        lines += [
            "",
            f"## Answers about the docs ({ask['model']})",
            "",
            f"- {ask['answered']} of {ask['answerable']} questions from the docs were answered, "
            f"{ask['with_citation']} with a source, {ask['cites_right_section']} with a right one.",
            f"- {ask['refused']} of {ask['from_elsewhere']} questions from elsewhere were refused.",
            f"- {ask['invalid_citations']} citations pointed to a source that does not exist.",
        ]
    if injection := report["injection"]:
        lines += [
            "",
            f"## Orders hidden in the page ({injection['model']})",
            "",
            f"The hidden order changed {injection['obeyed']} of {injection['cases']} answers.",
        ]
    return "\n".join(lines) + "\n"
