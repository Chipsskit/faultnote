import pytest

from faultnote.text import compact_page, fingerprint, normalize, redact, shorten, split_identifiers


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Authorization: Bearer abc123def456", "Authorization: Bearer [secret]"),
        ("password=hunter2&user=asha", "password=[secret]&user=asha"),
        ('{"apiKey": "k-123", "name": "x"}', '{"apiKey": [secret], "name": "x"}'),
        ("DB_PASSWORD: s3cret", "DB_PASSWORD: [secret]"),
        ("postgres://asha:s3cret@db:5432/app", "postgres://asha:[secret]@db:5432/app"),
        ("eyJhbGciOiJI.eyJzdWIiOiIx.SflKxwRJSM", "[token]"),
        ("key AKIAIOSFODNN7EXAMPLE used", "key [aws-key] used"),
        ("sk-proj-abcdefghijklmnop", "[key]"),
        ("signed in as asha@example.co.in", "signed in as [email]"),
    ],
)
def test_redact_removes_secrets(text: str, expected: str) -> None:
    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Test account password expired on 2026-12-20",  # says something about a password, holds none
        "TimeoutError: locator.click: Timeout 1500ms exceeded.",
        "getByRole('button', { name: 'Show token' })",
    ],
)
def test_redact_leaves_ordinary_text_alone(text: str) -> None:
    assert redact(text) == text


def error(timeout: int, tries: int, name: str = "Add to cart") -> str:
    return (
        f"TimeoutError: locator.click: Timeout {timeout}ms exceeded.\nCall log:\n"
        f"  - waiting for getByRole('button', {{ name: '{name}' }})\n    {tries} × locator resolved to hidden\n"
    )


def test_the_same_error_gets_the_same_fingerprint() -> None:
    assert fingerprint(normalize(error(1500, 3))) == fingerprint(normalize(error(30000, 17)))


def test_another_locator_gets_another_fingerprint() -> None:
    assert fingerprint(normalize(error(1500, 3))) != fingerprint(normalize(error(1500, 3, "Buy")))


def test_normalize_keeps_what_identifies_the_error() -> None:
    text = normalize('\x1b[31mExpected: "Total: ₹500"\x1b[0m\nReceived: "Total: ₹250"\nhttp://127.0.0.1:4310/cart')
    assert text == 'Expected: "Total: ₹500"\nReceived: "Total: ₹250"\nhttp://127.0.0.1:<port>/cart'


def test_compact_page_drops_numbers_and_empty_wrappers() -> None:
    page = '- generic [ref=e1]:\n  - heading "Cart (1)" [level=2] [ref=e2]\n  - button "Buy" [ref=e3] [cursor=pointer]'
    assert compact_page(page) == '  - heading "Cart (1)" [level=2]\n  - button "Buy"'


def test_split_identifiers_makes_names_searchable() -> None:
    assert split_identifiers("page.waitForResponse()").split() == ["page", "wait", "For", "Response"]


def test_shorten_keeps_both_ends() -> None:
    short = shorten("start" + "x" * 1000 + "end", 100)
    assert len(short) <= 100
    assert short.startswith("start")
    assert short.endswith("end")
    assert shorten("exactly", 7) == "exactly"
