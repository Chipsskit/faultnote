"""Cleaning text: secrets out, noise out, and one fingerprint for errors that mean the same."""

import hashlib
import re

_SECRETS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*"), "[token]"),  # a JSON web token
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[aws-key]"),
    (re.compile(r"\b(?:sk|pk|ghp|gho|glpat|xox[abp])[-_][\w-]{12,}"), "[key]"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]{8,}"), r"\1 [secret]"),
    (re.compile(r"(?i)(\b[a-z]+://[^\s:/@]+):[^\s@/]+@"), r"\1:[secret]@"),
    # password=…, "token": "…", api-key: …   The name stays, because it helps to explain the error.
    (
        re.compile(
            r"(?i)([\"']?\b[\w-]*(?:password|passwd|secret|token|api[-_]?key)[\"']?\s*[=:]\s*)"
            r"(\"[^\"]+\"|'[^']+'|[^\s,;&\"'}]+)"
        ),
        r"\1[secret]",
    ),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
]


def redact(text: str) -> str:
    """Removes secrets and email addresses. Runs before anything is stored or sent to a model."""
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text


_NOISE: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\x1b\[[0-9;]*m"), ""),  # terminal colours
    (re.compile(r"^\s*\d+ × .*$", re.M), ""),  # "16 × locator resolved to …"
    (re.compile(r"^\s*- unexpected value .*$", re.M), ""),
    (re.compile(r"^\s*(?:Call log:|- Expect \"|- attempting |- retrying |- waiting \d).*$", re.M), ""),
    (re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b"), "<id>"),
    (re.compile(r"\b\d+(?:\.\d+)?\s?(?:ms|s|seconds?)\b"), "<time>"),
    (re.compile(r":\d{2,5}(?=[/\s]|$)"), ":<port>"),
    (re.compile(r"[ \t]+"), " "),
    (re.compile(r"\n\s*\n+"), "\n"),
]


def normalize(message: str) -> str:
    """Drops what changes from run to run, such as times and ports, and keeps what identifies the error."""
    for pattern, replacement in _NOISE:
        message = pattern.sub(replacement, message)
    return message.strip()


def fingerprint(normalized: str) -> str:
    """The same short id for the same error text."""
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


def compact_page(snapshot: str) -> str:
    """Shortens a page snapshot: no element numbers, no empty wrappers."""
    snapshot = re.sub(r" \[(?:ref=\w+|cursor=\w+)\]", "", snapshot)
    lines = [line for line in snapshot.splitlines() if line.strip() not in {"- generic:", "- generic", ""}]
    return "\n".join(lines)


def split_identifiers(text: str) -> str:
    """`page.waitForResponse` also becomes `page wait For Response`, so plain words can find it."""
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return re.sub(r"[.()_/`]+", " ", words)


def shorten(text: str, limit: int) -> str:
    """Cuts the middle, because the start and the end of a log say the most."""
    if len(text) <= limit:
        return text
    half = max(0, (limit - 20) // 2)
    return f"{text[:half]}\n… cut …\n{text[-half:]}"
