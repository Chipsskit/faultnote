"""Turns an upload into rows: secrets removed, errors cleaned, equal failures grouped."""

from dataclasses import dataclass

from faultnote.models import CaseUpload, FailureUpload, PageRequest, RunInfo, RunUpload
from faultnote.text import compact_page, fingerprint, normalize, redact


@dataclass(frozen=True)
class PreparedFailure:
    fingerprint: str
    message: str
    snippet: str
    page_snapshot: str
    console: list[str]
    requests: list[PageRequest]


@dataclass(frozen=True)
class PreparedCase:
    key: str
    title: str
    status: str
    duration_ms: int
    retries: int
    failure: PreparedFailure | None


@dataclass(frozen=True)
class PreparedGroup:
    fingerprint: str
    title: str
    signature: str


@dataclass(frozen=True)
class PreparedRun:
    info: RunInfo
    cases: list[PreparedCase]
    groups: list[PreparedGroup]


def prepare(upload: RunUpload) -> PreparedRun:
    cases = [_prepare_case(case) for case in upload.tests]
    groups: dict[str, PreparedGroup] = {}
    for case in cases:
        if case.failure and case.failure.fingerprint not in groups:
            groups[case.failure.fingerprint] = PreparedGroup(
                case.failure.fingerprint, _title(case.failure.message), signature(case.failure)
            )
    info = upload.run.model_copy(update={"commit_message": redact(upload.run.commit_message)})
    return PreparedRun(info, cases, list(groups.values()))


def _prepare_case(case: CaseUpload) -> PreparedCase:
    failure = case.failure if case.status in ("failed", "flaky") else None
    return PreparedCase(
        key=case.key,
        title=case.title,
        status=case.status,
        duration_ms=case.duration_ms,
        retries=case.retries,
        failure=_prepare_failure(failure) if failure else None,
    )


def _prepare_failure(failure: FailureUpload) -> PreparedFailure:
    message = redact(failure.message).strip()
    return PreparedFailure(
        fingerprint=fingerprint(normalize(message)),
        message=message,
        snippet=redact(failure.snippet).strip("\n"),
        page_snapshot=compact_page(redact(failure.page_snapshot)),
        console=[redact(line) for line in failure.console],
        requests=[
            request.model_copy(
                update={
                    "url": redact(request.url),
                    "body": redact(request.body) if request.body else None,
                    "error": redact(request.error) if request.error else None,
                }
            )
            for request in failure.requests
        ],
    )


def _title(message: str) -> str:
    """One line for a list: the error, and the locator it was looking for."""
    lines = [line.strip() for line in message.splitlines() if line.strip()]
    title = lines[0] if lines else "Unknown error"
    for line in lines[1:]:
        for prefix in ("Locator:", "- waiting for "):
            if line.startswith(prefix):
                return f"{title.removeprefix('Error: ')}: {line.removeprefix(prefix).strip()}"[:300]
    return title.removeprefix("Error: ")[:300]


def signature(failure: PreparedFailure) -> str:
    """The text that similar-failure search compares: the error plus whatever went wrong around it."""
    parts = [normalize(failure.message)]
    parts += [normalize(line) for line in failure.console[:5]]
    for request in failure.requests:
        path = request.url.split("?")[0].split("/", 3)[-1]
        if request.error or request.status is None:
            parts.append(f"{request.method} /{path} {request.error or 'no answer yet'}")
        elif request.status >= 400:
            parts.append(f"{request.method} /{path} {request.status} {request.body or ''}")
    return "\n".join(dict.fromkeys(parts))[:4_000]
