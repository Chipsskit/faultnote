import pytest

from faultnote.ai.checks import check_verdict
from faultnote.ai.evidence import describe
from faultnote.ai.rules import cause_from_error_text, certain_cause, verdict_from_evidence
from faultnote.models import Cause
from test_evidence import case, request


def test_an_app_that_cannot_be_opened_needs_no_model() -> None:
    found = certain_cause(case(message="Error: page.goto: net::ERR_CONNECTION_REFUSED at http://shop:1/\nCall log:"))
    assert found is not None
    assert found.cause is Cause.ENVIRONMENT


@pytest.mark.parametrize(
    "message", ["Error: page.goto: Timeout 3000ms exceeded.", "expect(page).toHaveText('net::ERR_CONNECTION_REFUSED')"]
)
def test_anything_less_certain_goes_to_the_model(message: str) -> None:
    assert certain_cause(case(message=message)) is None


@pytest.mark.parametrize(
    ("changes", "cause"),
    [
        ({"requests": [request(status=503)]}, Cause.ENVIRONMENT),
        ({"requests": [request(status=None, error="net::ERR_CONNECTION_RESET")]}, Cause.ENVIRONMENT),
        ({"requests": [request(status=500)]}, Cause.PRODUCT_BUG),
        ({"console": ["uncaught: x is not defined"]}, Cause.PRODUCT_BUG),
        ({"status": "flaky"}, Cause.TIMING),
        ({"requests": [request(status=None)]}, Cause.TIMING),
        ({"message": "locator.click: element is not enabled"}, Cause.TIMING),
        ({"commit_message": "Rename the button"}, Cause.TEST_BUG),
        ({"message": "Expected: 1\nReceived: 2"}, Cause.PRODUCT_BUG),
    ],
)
def test_evidence_rules(changes: dict[str, object], cause: Cause) -> None:
    example = case(**changes)
    found = verdict_from_evidence(example)
    assert found.cause is cause
    # The quote has to pass the same check as a quote from a model.
    assert check_verdict(found, describe(example), need_deciding=False).cause is cause


@pytest.mark.parametrize(
    ("message", "cause"),
    [
        ("page.goto: net::ERR_CONNECTION_REFUSED", Cause.ENVIRONMENT),
        ("locator.click: Timeout. element is not stable", Cause.TIMING),
        ("locator.click: Timeout 1500ms exceeded", Cause.TEST_BUG),
        ("Expected: 500 Received: 250", Cause.PRODUCT_BUG),
    ],
)
def test_error_text_rules(message: str, cause: Cause) -> None:
    assert cause_from_error_text(message) is cause
