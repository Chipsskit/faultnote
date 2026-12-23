from conftest import lab_upload
from faultnote.reports import prepare


def test_one_dead_server_is_one_group() -> None:
    run = prepare(lab_upload("shop-13"))
    assert sum(case.failure is not None for case in run.cases) == 6
    assert len(run.groups) == 1
    assert "ERR_CONNECTION_REFUSED" in run.groups[0].title


def test_a_flaky_test_keeps_its_failure_and_passed_tests_have_none() -> None:
    run = prepare(lab_upload("shop-11"))
    failures = {case.status: case.failure for case in run.cases}
    assert failures["flaky"] is not None
    assert failures["passed"] is None


def test_secrets_never_leave_the_upload() -> None:
    upload = lab_upload("shop-08")
    failure = next(case.failure for case in upload.tests if case.failure)
    failure.console.append("error: token=abc123")
    failure.requests[0].url = "http://shop/?api_key=abc123"
    failure.requests[0].body = '{"password": "abc123"}'
    upload.run.commit_message = "deploy with secret=abc123"
    run = prepare(upload)
    assert "abc123" not in repr(run)
    assert "asha@example.com" not in repr(run)


def test_the_signature_holds_what_went_wrong_around_the_error() -> None:
    signature = prepare(lab_upload("shop-08")).groups[0].signature
    assert "POST /api/orders 500" in signature
    assert "/api/login" not in signature  # a call that worked says nothing


def test_the_title_names_the_locator() -> None:
    title = prepare(lab_upload("shop-01")).groups[0].title
    assert title.startswith("TimeoutError: locator.click")
    assert "Add to cart" in title
