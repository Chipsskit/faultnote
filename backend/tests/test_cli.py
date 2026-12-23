"""The commands someone types on the first day."""

import sys

import pytest

from conftest import WordEmbedder
from faultnote import cli
from faultnote.config import Settings


@pytest.fixture
def run(settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(cli, "Settings", lambda: settings.model_copy(update={"demo": True}))
    monkeypatch.setattr("faultnote.services.MiniLmEmbedder", lambda _: WordEmbedder())

    def command(*arguments: str) -> str:
        monkeypatch.setattr(sys, "argv", ["faultnote", *arguments])
        cli.main()
        return capsys.readouterr().out

    return command


def test_a_new_project_gets_a_key_that_is_shown_once(run) -> None:  # type: ignore[no-untyped-def]
    first, second = run("project", "Payments"), run("project", "Payments")
    assert "fn_" in first
    assert first != second


def test_prepare_fills_an_empty_database_and_can_run_again(run) -> None:  # type: ignore[no-untyped-def]
    assert "Ready." in run("prepare")
    assert "Ready." in run("prepare")
    assert "28 runs" in run("demo")
