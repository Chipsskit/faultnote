import pytest

from conftest import verdict
from faultnote.ai.checks import check_verdict
from faultnote.models import Cause, Verdict

EVIDENCE = {
    "error": "Error: expect(locator).toBeVisible() failed\nTimeout: 1500ms",
    "network": 'POST /api/orders -> 500 after 14 ms, answer: {"error":"no id"}',
    "similar": "Confirmed as timing: Timeout. Note: The cart is slow.",
}


def check(**changes: str) -> tuple[Cause, list[str], list[str]]:
    checked = check_verdict(Verdict.model_validate(verdict(**changes)), EVIDENCE)
    return checked.cause, [quote.source for quote in checked.evidence], checked.notes


def test_a_real_quote_stays() -> None:
    assert check(cause="product_bug", quote="POST /api/orders -> 500") == (Cause.PRODUCT_BUG, ["network"], [])


@pytest.mark.parametrize("quote", ["post /api/orders  →  500", "answer: {'error': 'no id'}", "“POST /api/orders”"])
def test_spacing_quote_marks_and_case_do_not_matter(quote: str) -> None:
    assert check(quote=quote)[1] == ["network"]


@pytest.mark.parametrize("quote", ["POST /api/orders -> 503", "The server crashed", "500", ""])
def test_a_quote_that_is_not_there_turns_the_answer_into_a_question(quote: str) -> None:
    cause, sources, notes = check(quote=quote)
    assert cause is Cause.NEEDS_HUMAN
    assert sources == []
    assert "Removed a quote" in notes[0]


def test_a_wrong_source_is_corrected() -> None:
    cause, sources, notes = check(source="page", quote="500 after 14 ms")
    assert (cause, sources) == (Cause.TIMING, ["network"])
    assert notes == ['Corrected the source of a quote from "page" to "network"']


@pytest.mark.parametrize(("source", "quote"), [("error", "Timeout: 1500ms"), ("similar", "The cart is slow")])
def test_the_error_and_hints_alone_decide_nothing(source: str, quote: str) -> None:
    cause, sources, notes = check(source=source, quote=quote)
    assert (cause, sources) == (Cause.NEEDS_HUMAN, [source])
    assert "beyond the error itself" in notes[0]


def test_a_rule_may_rely_on_the_error() -> None:
    proposal = Verdict.model_validate(verdict(cause="environment", source="error", quote="Timeout: 1500ms"))
    assert check_verdict(proposal, EVIDENCE, need_deciding=False).cause is Cause.ENVIRONMENT


def test_an_honest_no_needs_no_evidence() -> None:
    proposal = Verdict.model_validate({**verdict(cause="needs_human"), "evidence": []})
    assert check_verdict(proposal, EVIDENCE).notes == []
