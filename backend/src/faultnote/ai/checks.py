"""Checks a verdict before anyone sees it. The model proposes, this code decides what may stay."""

import re

from faultnote.models import Cause, CheckedVerdict, Quote, Verdict

_MIN_QUOTE = 6

# The same error text can come from any cause (docs/03-ai-deep-dive.md has the numbers), so an answer that
# only repeats the error has not explained anything. A similar failure is a hint about another run, and a
# page of the docs says nothing about this one.
_NOT_DECIDING = ("error", "test", "similar", "doc:")


def check_verdict(verdict: Verdict, evidence: dict[str, str], *, need_deciding: bool = True) -> CheckedVerdict:
    """Keeps only quotes that really stand in the evidence. Without a useful one, a person has to decide."""
    kept: list[Quote] = []
    notes: list[str] = []
    for quote in verdict.evidence:
        source = _find(quote, evidence)
        if source is None:
            notes.append(f'Removed a quote that is not in the evidence: "{quote.quote[:120]}"')
            continue
        if source != quote.source:
            notes.append(f'Corrected the source of a quote from "{quote.source[:40]}" to "{source}"')
        found = Quote(source=source, quote=quote.quote.strip())
        if found not in kept:
            kept.append(found)

    cause = verdict.cause
    if cause is not Cause.NEEDS_HUMAN:
        reason = ""
        if not kept:
            reason = "no quote could be verified"
        elif need_deciding and all(quote.source.startswith(_NOT_DECIDING) for quote in kept):
            reason = "no quote shows what happened in this run beyond the error itself"
        if reason:
            notes.append(f'Changed "{cause}" to "needs_human", because {reason}')
            cause = Cause.NEEDS_HUMAN
    return CheckedVerdict(
        cause=cause,
        summary=verdict.summary.strip()[:600],
        next_step=verdict.next_step.strip()[:400],
        evidence=kept[:3],
        notes=notes,
    )


def _find(quote: Quote, evidence: dict[str, str]) -> str | None:
    """The item that contains these words. The one the model named is tried first."""
    wanted = _plain(quote.quote)
    if len(wanted) < _MIN_QUOTE:
        return None
    order = sorted(evidence, key=lambda name: name != quote.source)
    return next((name for name in order if wanted in _plain(evidence[name])), None)


def _plain(text: str) -> str:
    """Words and signs, one space between them. Quote marks, spacing and letter case do not decide
    whether a quote is real. Every word and every number does.
    """
    text = text.replace("→", "->").casefold()
    return " ".join(re.findall(r"\w+|[^\w\s\"'`“”‘’…]", text))
