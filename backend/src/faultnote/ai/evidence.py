"""Collects what is known about one failure and writes it as short numbered facts.

Raw data is hard to read, for people and for models. `{"status": null, "duration_ms": 1522}` becomes
"no answer yet after 1522 ms". Every item has an id, so a verdict can say where its evidence is.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from faultnote.db import Conn
from faultnote.store import runs, search
from faultnote.text import shorten


@dataclass(frozen=True)
class CaseFile:
    """Everything the database knows about one failure group."""

    group_id: int
    project_id: int
    test_title: str
    status: str
    message: str
    snippet: str
    page: str
    console: list[str]
    requests: list[dict[str, Any]]
    commit_message: str
    changed_files: list[str]
    results: list[tuple[str, str]]  # title and status of every test in this run
    history: list[tuple[datetime, str]]  # earlier results of this test, newest first
    similar: list[dict[str, Any]]


async def load_case(conn: Conn, project_id: int, group_id: int) -> CaseFile | None:
    group = await runs.get_group(conn, project_id, group_id)
    if group is None:
        return None
    # One group means one error, so its first failure stands for all of them.
    failure = (await runs.group_failures(conn, group_id))[0]
    history = await runs.history_of_test(conn, project_id, failure["test_key"], group["started_at"])
    results = await runs.run_results(conn, group["run_id"])
    return CaseFile(
        group_id=group_id,
        project_id=project_id,
        test_title=failure["title"],
        status=failure["status"],
        message=failure["message"],
        snippet=failure["snippet"],
        page=failure["page_snapshot"],
        console=failure["console"],
        requests=failure["requests"],
        commit_message=group["commit_message"],
        changed_files=group["changed_files"],
        results=[(row["title"], row["status"]) for row in results],
        history=[(row["started_at"], row["status"]) for row in history],
        similar=[dict(row) for row in await search.similar_failures(conn, project_id, group_id, group["signature"])],
    )


# The order of this list is the order in the prompt. The error comes first, hints come last.
EVIDENCE_IDS = ("error", "test", "page", "network", "console", "commit", "run", "history", "similar")


def describe(case: CaseFile) -> dict[str, str]:
    """All evidence of a case, by id. Items without content are left out."""
    writers = {
        "error": _error,
        "test": lambda c: c.snippet,
        "page": lambda c: c.page,
        "network": _network,
        "console": lambda c: "\n".join(c.console),
        "commit": _commit,
        "run": _run,
        "history": _history,
        "similar": _similar,
    }
    items = {name: writers[name](case).strip("\n").rstrip() for name in EVIDENCE_IDS}
    return {name: text for name, text in items.items() if text}


def _error(case: CaseFile) -> str:
    return f'Test: "{case.test_title}"\n{shorten(case.message, 1_800)}'


def _network(case: CaseFile) -> str:
    lines = []
    for request in case.requests:
        parts = urlsplit(request["url"])
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        if request.get("error"):
            path = f"{parts.netloc}{path}"
            result = f"failed: {request['error']}"
        elif request["status"] is None:
            result = f"no answer yet after {request['duration_ms']} ms, when the test stopped"
        else:
            result = f"{request['status']} after {request['duration_ms']} ms"
            if request.get("body"):
                result += f", answer: {request['body']}"
        lines.append(f"{request['method']} {path} -> {result}")
    return "\n".join(lines)


def _commit(case: CaseFile) -> str:
    files = ", ".join(case.changed_files[:15]) or "unknown"
    return f"Message: {case.commit_message or '(none)'}\nChanged files: {files}"


def _run(case: CaseFile) -> str:
    bad = [title for title, status in case.results if status != "passed"]
    text = f"{len(bad)} of {len(case.results)} tests did not pass in this run: {'; '.join(bad)}"
    if case.status == "flaky":
        text += "\nThis test failed first and passed on the retry."
    return text


def _history(case: CaseFile) -> str:
    if not case.history:
        return "No earlier runs of this test."
    words = [status for _, status in reversed(case.history)]
    unstable = sum(status != "passed" for status in words)
    return f"The {len(words)} earlier runs, oldest first: {', '.join(words)}. Not passed at once: {unstable}."


def _similar(case: CaseFile) -> str:
    lines = []
    for row in case.similar:
        note = f" Note: {row['confirmed_note']}" if row["confirmed_note"] else ""
        lines.append(f"Confirmed as {row['confirmed_cause']}: {row['title']}.{note}")
    return "\n".join(lines)


def fit_budget(items: dict[str, str], budget: int) -> dict[str, str]:
    """Shortens the longest item again and again until everything fits. Short facts stay whole."""
    fitted = dict(items)
    while (excess := sum(map(len, fitted.values())) - budget) > 0:
        longest = max(fitted, key=lambda name: len(fitted[name]))
        size = len(fitted[longest])
        if size <= 400:
            break
        fitted[longest] = shorten(fitted[longest], max(300, size - excess - 20))
    return fitted


def as_prompt(items: dict[str, str]) -> str:
    """Marks where each item starts and ends. The text inside cannot close its own box."""
    boxes = []
    for name, text in items.items():
        safe = text.replace("</evidence", "<\\/evidence").replace("<evidence", "<\\evidence")
        boxes.append(f'<evidence id="{name}">\n{safe}\n</evidence>')
    return "\n\n".join(boxes)
