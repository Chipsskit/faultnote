"""The code that measures has to be right too."""

from pathlib import Path

import pytest

from conftest import ScriptedModel
from evals.recorder import NotRecordedError, RecordedModel
from evals.report import END, START, as_markdown, build_report, put_between_marks, short_table
from evals.scoring import Answer, bootstrap, mean_reciprocal_rank, recall_at, score
from faultnote.ai.llm import ModelError


def test_right_wrong_and_asked_are_three_things() -> None:
    numbers = score(
        [
            Answer("a", "timing", "timing", "timing", quotes=2, quotes_found=1, model_calls=1, seconds=2),
            Answer("b", "timing", "needs_human", "product_bug", quotes=2, model_calls=1, seconds=4),
            Answer("c", "test_bug", "timing", "timing"),
            Answer("d", "test_bug", "test_bug", "test_bug"),
        ]
    )
    assert (numbers["correct"], numbers["wrong"], numbers["asked"]) == (0.5, 0.25, 0.25)
    assert numbers["wrong_without_checks"] == 0.5
    assert numbers["per_cause"] == {"test_bug": 0.5, "timing": 0.5}
    assert numbers["confusion"]["timing"] == {"needs_human": 1, "timing": 1}
    assert numbers["quotes_found"] == 0.25
    assert numbers["median_seconds"] == 3


def test_search_numbers() -> None:
    ranks = [1, 4, None, 2]
    assert (recall_at(ranks, 1), recall_at(ranks, 5)) == (0.25, 0.75)
    assert mean_reciprocal_rank(ranks) == pytest.approx((1 + 1 / 4 + 1 / 2) / 4, abs=1e-4)


def test_the_interval_is_wide_for_few_cases() -> None:
    low, high = bootstrap([1.0] * 10 + [0.0] * 10)
    assert low < 0.35
    assert high > 0.65
    assert bootstrap([1.0] * 10) == [1.0, 1.0]


async def test_a_recording_answers_without_the_model(tmp_path: Path) -> None:
    file = tmp_path / "scripted.jsonl"
    question = [{"role": "user", "content": "Why?"}]
    first = await RecordedModel("m", file, ScriptedModel([("get_page", {})])).complete(question)
    again = await RecordedModel("m", file).complete(question)
    assert again == first
    with pytest.raises(NotRecordedError):
        await RecordedModel("m", file).complete([{"role": "user", "content": "Why not?"}])


async def test_the_evaluation_waits_when_the_free_limit_is_reached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []

    async def note(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr("evals.recorder.asyncio.sleep", note)
    busy = ModelError("The model server answered 429: slow down")
    question = [{"role": "user", "content": "Why?"}]
    reply = await RecordedModel("m", tmp_path / "m.jsonl", ScriptedModel(busy, "Because.")).complete(question)
    assert reply.text == "Because."
    assert waits == [60]
    wrong_key = ScriptedModel(ModelError("The model server answered 401"))
    with pytest.raises(ModelError, match="401"):
        await RecordedModel("m", tmp_path / "n.jsonl", wrong_key).complete(question)


def test_the_report_can_be_written_from_nothing() -> None:
    assert "Evaluation results" in as_markdown(build_report([], None, None, None))


def test_the_report_warns_about_a_tiny_model() -> None:
    answers = [Answer("a", "timing", "timing", "timing")]
    row = {"split": "dev", "method": "workflow-v2", "label": "Model", "model": "qwen3-0.6b", **score(answers)}
    report = build_report([row], None, None, None)
    assert "one of the smallest models" in report["model_notes"][0]
    assert "one of the smallest models" in as_markdown(report)


def test_the_readme_gets_the_new_table_and_keeps_its_text() -> None:
    row = {"split": "test", "label": "Rules", "model": None, **score([Answer("a", "timing", "timing", "timing")])}
    table = short_table(build_report([row], None, None, None))
    assert "| Rules | 100% | 0% | 0% |" in table
    text = put_between_marks(f"Before {START} old {END} after", table)
    assert text.startswith("Before ")
    assert text.endswith(" after")
    assert "old" not in text
    assert put_between_marks(text, table) == text
