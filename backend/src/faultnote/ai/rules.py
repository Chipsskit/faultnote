"""Plain rules. They answer what needs no reading: a server that is down, a crash, a request still open.

They have three jobs: they go first and leave only the harder cases to the model, they stand in when
there is no model, and they are the baseline. A model that cannot beat them is not worth its cost.
"""

import re
from dataclasses import dataclass

from faultnote.ai.evidence import CaseFile, describe
from faultnote.models import Cause, Quote, Verdict

_UNREACHABLE = re.compile(r"ERR_CONNECTION_\w+|ERR_NAME_NOT_RESOLVED|ERR_ADDRESS_\w+|ECONNREFUSED|ENOTFOUND")
_CHANGE_WORDS = re.compile(r"(?i)\b(rename|update|change|ask for|new)\b")


def certain_cause(case: CaseFile) -> Verdict | None:
    """Only cases without doubt: the browser could not reach the app at all."""
    first_line = case.message.splitlines()[0] if case.message else ""
    if "page.goto" in first_line and (match := _UNREACHABLE.search(first_line)):
        return Verdict(
            cause=Cause.ENVIRONMENT,
            summary=f"The browser could not open the app ({match.group()}), so no test could run.",
            next_step="Check that the app is running and that the base URL is right, then run the tests again.",
            evidence=[Quote(source="error", quote=first_line)],
        )
    return None


def cause_from_error_text(message: str) -> Cause:
    """The simplest baseline: four rules that see only the error text."""
    if re.search(r"net::ERR|ECONNREFUSED|\b50[234]\b|unavailable", message):
        return Cause.ENVIRONMENT
    if re.search(r"not enabled|intercepts pointer|not stable|navigation.*exceeded", message, re.I):
        return Cause.TIMING
    if re.search(r"locator\.\w+: Timeout|element\(s\) not found|strict mode", message):
        return Cause.TEST_BUG
    return Cause.PRODUCT_BUG


@dataclass(frozen=True)
class _Finding:
    cause: Cause
    source: str
    pattern: str  # finds the line that proves it
    summary: str


def verdict_from_signals(case: CaseFile) -> Verdict | None:
    """Answers when the evidence holds a clear sign, and leaves everything else to the model."""
    finding = _find_signal(case)
    return _as_verdict(case, finding) if finding else None


def verdict_from_evidence(case: CaseFile) -> Verdict:
    """The strong baseline: always answers. Without a sign, it looks for words of change in the commit."""
    return _as_verdict(case, _find_signal(case) or _guess(case))


_NEXT_STEP = {
    Cause.ENVIRONMENT: "Ask the owner of the environment to look at it, then run the tests again.",
    Cause.TIMING: "Wait for the answer or the finished page in the test, and check why it is slow.",
    Cause.TEST_BUG: "Update the test to the new behaviour, after a short check that the change is intended.",
    Cause.PRODUCT_BUG: "Send this to the developers of the feature.",
}
_NOT_READY = r"not enabled|intercepts pointer|not stable"


def _as_verdict(case: CaseFile, finding: _Finding) -> Verdict:
    lines = describe(case).get(finding.source, "").splitlines()
    quote = next((line.strip() for line in lines if re.search(finding.pattern, line)), "")
    return Verdict(
        cause=finding.cause,
        summary=finding.summary,
        next_step=_NEXT_STEP[finding.cause],
        evidence=[Quote(source=finding.source, quote=quote)] if quote else [],
    )


def _find_signal(case: CaseFile) -> _Finding | None:
    """The order matters: a service that is down explains the slow page and the crash that follow from it."""
    statuses = [request["status"] for request in case.requests]
    errors = [request.get("error") or "" for request in case.requests]
    if _UNREACHABLE.search(case.message):
        return _Finding(Cause.ENVIRONMENT, "error", _UNREACHABLE.pattern, "The app could not be reached.")
    if any(_UNREACHABLE.search(error) for error in errors):
        return _Finding(Cause.ENVIRONMENT, "network", _UNREACHABLE.pattern, "The app stopped answering.")
    if any(status in (401, 403, 429, 502, 503, 504) for status in statuses):
        pattern = r"-> (401|403|429|50[234])"
        return _Finding(Cause.ENVIRONMENT, "network", pattern, "A service refused or did not answer.")
    if 500 in statuses:
        return _Finding(Cause.PRODUCT_BUG, "network", r"-> 500", "The server crashed on a request.")
    if any(line.startswith("uncaught:") for line in case.console):
        return _Finding(Cause.PRODUCT_BUG, "console", r"^uncaught:", "The page threw an error.")
    if case.status == "flaky":
        return _Finding(Cause.TIMING, "run", r"passed on the retry", "The test passed on the second try.")
    if any(status is None and not error for status, error in zip(statuses, errors, strict=True)):
        summary = "The test gave up while a request was still running."
        return _Finding(Cause.TIMING, "network", r"no answer yet", summary)
    if re.search(_NOT_READY, case.message):
        return _Finding(Cause.TIMING, "error", _NOT_READY, "The element was not ready yet.")
    return None


def _guess(case: CaseFile) -> _Finding:
    if _CHANGE_WORDS.search(case.commit_message):
        return _Finding(Cause.TEST_BUG, "commit", r"^Message:", "The commit changed this behaviour on purpose.")
    summary = "The page shows something the test did not expect."
    return _Finding(Cause.PRODUCT_BUG, "error", r"(?i)received|unexpected", summary)
