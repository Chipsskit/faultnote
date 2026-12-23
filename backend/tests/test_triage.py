import json
from typing import Any

import pytest

from conftest import ScriptedModel, verdict
from faultnote.ai.evidence import CaseFile
from faultnote.ai.triage import Outcome, Step, Triage, parse_verdict
from faultnote.config import BACKEND_DIR
from faultnote.models import Cause
from test_evidence import case, request

SLOW = case(requests=[request(status=None, duration_ms=1522)], page='- button "Place order"')


async def explain(
    model: ScriptedModel | None, method: str = "workflow", example: CaseFile = SLOW, **options: Any
) -> tuple[Outcome, list[Step]]:
    steps: list[Step] = []

    async def keep(step: Step) -> None:
        steps.append(step)

    async def search_docs(query: str) -> list[dict[str, Any]]:
        return [{"url": "https://playwright.dev/docs/network#events", "content": f"About {query}"}]

    options = {"rules_first": False, **options}
    triage = Triage(model, BACKEND_DIR / "prompts", "v2", method, search_docs, keep, **options)  # type: ignore[arg-type]
    return await triage.explain(example), steps


# --- Workflow --------------------------------------------------------------------------------------


async def test_workflow_asks_once_with_all_evidence() -> None:
    model = ScriptedModel(verdict())
    outcome, steps = await explain(model)
    assert (outcome.verdict.cause, outcome.method, outcome.model) == (Cause.TIMING, "workflow", "scripted")
    [asked] = model.requests
    assert '<evidence id="network">' in asked["messages"][1]["content"]
    assert asked["schema"]["properties"]["cause"]
    assert [step["kind"] for step in steps] == ["evidence", "model", "check"]


async def test_workflow_sends_a_broken_answer_back_once() -> None:
    model = ScriptedModel('{"cause": "timing"', verdict())
    outcome, _ = await explain(model)
    assert outcome.verdict.cause is Cause.TIMING
    assert "not valid" in model.requests[1]["messages"][-1]["content"]


async def test_workflow_gives_up_after_two_broken_answers() -> None:
    outcome, _ = await explain(ScriptedModel("no idea", "still no idea"))
    assert outcome.verdict.cause is Cause.NEEDS_HUMAN


async def test_a_certain_case_never_reaches_the_model() -> None:
    model = ScriptedModel()
    dead = case(message="Error: page.goto: net::ERR_CONNECTION_REFUSED at http://shop/")
    outcome, _ = await explain(model, example=dead)
    assert (outcome.verdict.cause, outcome.method) == (Cause.ENVIRONMENT, "rule")
    assert model.requests == []


async def test_a_clear_sign_is_answered_by_a_rule() -> None:
    model = ScriptedModel()
    outcome, _ = await explain(model, rules_first=True)
    assert (outcome.verdict.cause, outcome.method) == (Cause.TIMING, "rule")
    assert model.requests == []


async def test_without_a_clear_sign_the_model_reads() -> None:
    renamed = case(page='- button "Add to basket"', commit_message="Rename the button")
    model = ScriptedModel(verdict(cause="test_bug", source="page", quote="Add to basket"))
    outcome, steps = await explain(model, example=renamed, rules_first=True)
    assert (outcome.verdict.cause, outcome.method) == (Cause.TEST_BUG, "workflow")
    assert steps[1]["name"] == "no clear sign"


async def test_without_a_model_the_rules_answer() -> None:
    outcome, _ = await explain(None)
    assert (outcome.verdict.cause, outcome.method, outcome.model) == (Cause.TIMING, "rule", None)


# --- Agent -----------------------------------------------------------------------------------------


async def test_agent_reads_evidence_and_then_answers() -> None:
    model = ScriptedModel([("get_page", {}), ("get_network", {})], [("submit_verdict", verdict())])
    outcome, steps = await explain(model, "agent")
    assert outcome.verdict.cause is Cause.TIMING
    assert [step["name"] for step in steps if step["kind"] == "tool"] == ["get_page", "get_network"]
    results = [message for message in model.requests[1]["messages"] if message["role"] == "tool"]
    assert [message["tool_call_id"] for message in results] == ["call_0", "call_1"]
    assert "no answer yet" in results[1]["content"]


async def test_agent_can_only_quote_what_it_has_read() -> None:
    outcome, _ = await explain(ScriptedModel([("submit_verdict", verdict())]), "agent")
    assert outcome.verdict.cause is Cause.NEEDS_HUMAN


async def test_agent_may_not_answer_before_it_has_read_the_results() -> None:
    both = [("get_network", {}), ("submit_verdict", verdict(cause="product_bug"))]
    model = ScriptedModel(both, [("submit_verdict", verdict())])
    outcome, steps = await explain(model, "agent")
    assert outcome.verdict.cause is Cause.TIMING
    assert "answered too early" in [step["name"] for step in steps]


async def test_agent_goes_on_after_a_tool_error() -> None:
    model = ScriptedModel(
        [("read_database", {}), ("search_docs", {"query": ""})],
        [("search_docs", {"query": "wait for response"}), ("get_network", {})],
        [("submit_verdict", verdict())],
    )
    outcome, steps = await explain(model, "agent")
    assert outcome.verdict.cause is Cause.TIMING
    errors = [step["error"] for step in steps if step["error"]]
    assert "There is no tool called read_database" in errors[0]
    assert "Wrong arguments: query" in errors[1]


async def test_broken_json_is_never_sent_back_to_the_server() -> None:
    """llama.cpp answers 500 when an earlier tool call in the conversation is not valid JSON."""
    broken = [("get_network", {}), ("search_docs", '{"query": "wait')]
    model = ScriptedModel(broken, [("submit_verdict", verdict())])
    outcome, _ = await explain(model, "agent")
    assert outcome.verdict.cause is Cause.TIMING
    calls = [call for message in model.requests[1]["messages"] for call in message.get("tool_calls", [])]
    assert [call["function"]["arguments"] for call in calls] == ["{}", "{}"]


async def test_agent_that_only_talks_has_to_answer() -> None:
    model = ScriptedModel("Let me think about it.", [("submit_verdict", verdict())])
    await explain(model, "agent")
    assert model.requests[1]["must_use_tool"] is True
    assert [tool["function"]["name"] for tool in model.requests[1]["tools"]] == ["submit_verdict"]


async def test_agent_stops_at_the_step_limit() -> None:
    model = ScriptedModel(*[[("get_page", {})]] * 3)
    outcome, _ = await explain(model, "agent", max_steps=3)
    assert outcome.verdict.cause is Cause.NEEDS_HUMAN
    assert outcome.verdict.notes == ["The model did not decide within 3 steps."]


# --- Reading the answer ----------------------------------------------------------------------------


def test_text_around_the_json_is_ignored() -> None:
    assert parse_verdict(f"Here you go:\n```json\n{json.dumps(verdict())}\n```").cause is Cause.TIMING


@pytest.mark.parametrize(
    ("text", "hint"),
    [("sorry", "no JSON"), ('{"a": 1,}', "broken"), (json.dumps(verdict(cause="gremlins")), "cause")],
)
def test_a_wrong_answer_explains_itself(text: str, hint: str) -> None:
    with pytest.raises(ValueError, match=hint):
        parse_verdict(text)
