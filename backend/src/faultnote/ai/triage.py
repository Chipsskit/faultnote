"""Explains one failure: rules first, then the model, then checks.

There are two ways to use the model:
- workflow: our code collects all evidence, and the model answers once.
- agent: the model chooses which evidence to read, step by step, and then answers.
Both end in the same checks. `evals/` measures which one is worth its cost.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from faultnote.ai import tools
from faultnote.ai.checks import check_verdict
from faultnote.ai.evidence import CaseFile, as_prompt, describe, fit_budget
from faultnote.ai.llm import ChatModel, Message, Reply
from faultnote.ai.prompts import load_prompt
from faultnote.ai.rules import certain_cause, verdict_from_evidence, verdict_from_signals
from faultnote.models import Cause, CheckedVerdict, Verdict

Step = dict[str, Any]
OnStep = Callable[[Step], Awaitable[None]]


@dataclass(frozen=True)
class Outcome:
    verdict: CheckedVerdict
    method: Literal["rule", "workflow", "agent"]
    model: str | None = None
    prompt_version: str | None = None


@dataclass
class Triage:
    model: ChatModel | None
    prompts_dir: Path
    prompt_version: str
    method: Literal["workflow", "agent"]
    search_docs: tools.DocSearch
    on_step: OnStep
    evidence_budget: int = 9_000
    max_steps: int = 6
    rules_first: bool = True  # a clear sign needs no model, and costs nothing
    only: tuple[str, ...] | None = None  # the evaluation hides evidence to see how much it matters
    _items: dict[str, str] = field(default_factory=dict)

    async def explain(self, case: CaseFile) -> Outcome:
        items = {name: text for name, text in describe(case).items() if self.only is None or name in self.only}
        self._items = fit_budget(items, self.evidence_budget)
        await self._step("evidence", "collect", detail=", ".join(self._items))

        if (certain := certain_cause(case)) is not None:
            await self._step("rule", "certain cause", detail=certain.summary)
            return Outcome(await self._checked(certain, self._items, need_deciding=False), "rule")
        if self.model is None or self.rules_first:
            verdict = verdict_from_evidence(case) if self.model is None else verdict_from_signals(case)
            if verdict:
                await self._step("rule", "evidence rules", detail=verdict.summary)
                return Outcome(await self._checked(verdict, self._items, need_deciding=False), "rule")
            await self._step("rule", "no clear sign", detail="The rules found no clear sign, so the model reads.")

        assert self.model is not None
        checked = await (self._run_agent() if self.method == "agent" else self._run_workflow())
        return Outcome(checked, self.method, self.model.name, self.prompt_version)

    # --- Workflow: one call with everything ------------------------------------------------------

    async def _run_workflow(self) -> CheckedVerdict:
        messages: list[Message] = [
            {"role": "system", "content": load_prompt(self.prompts_dir, self.prompt_version, "workflow")},
            {"role": "user", "content": as_prompt(self._items)},
        ]
        for _ in range(2):  # the second try only happens when the answer does not fit the schema
            reply = await self._ask(messages, schema=Verdict.model_json_schema())
            try:
                return await self._checked(parse_verdict(reply.text), self._items)
            except ValueError as error:
                await self._step("check", "wrong format", error=str(error))
                messages += [
                    {"role": "assistant", "content": reply.text},
                    {
                        "role": "user",
                        "content": f"That is not valid. {error} Answer again with valid JSON only.",
                    },
                ]
        return self._undecided("The model did not return a valid answer.")

    # --- Agent: the model chooses its evidence ---------------------------------------------------

    async def _run_agent(self) -> CheckedVerdict:
        seen: dict[str, str] = {name: self._items[name] for name in ("error", "test") if name in self._items}
        messages: list[Message] = [
            {"role": "system", "content": load_prompt(self.prompts_dir, self.prompt_version, "agent")},
            {"role": "user", "content": as_prompt(seen)},
        ]
        time_to_answer = False
        for step in range(1, self.max_steps + 1):
            if time_to_answer or step == self.max_steps:
                specs = [tools.SUBMIT.spec()]
                reply = await self._ask(messages, tools=specs, must_use_tool=True)
            else:
                specs = [*(tool.spec() for tool in tools.TOOLS), tools.SUBMIT.spec()]
                reply = await self._ask(messages, tools=specs)
            messages.append(_assistant_message(reply))
            if not reply.tool_calls:
                # It talks instead of working, and usually goes on like that. So it has to answer now.
                messages.append({"role": "user", "content": "Finish now with submit_verdict."})
                time_to_answer = True
            reading = any(call.name != tools.SUBMIT.name for call in reply.tool_calls)
            for call in reply.tool_calls:
                if call.name == tools.SUBMIT.name and reading:
                    # Small models ask for evidence and answer in the same breath, so they cannot have read it.
                    result = "Not accepted. Read the results of the other tools first, then call submit_verdict."
                    await self._step("check", "answered too early")
                elif call.name == tools.SUBMIT.name:
                    try:
                        return await self._checked(parse_verdict(call.arguments), seen)
                    except ValueError as error:
                        result = f"Not accepted. {error}"
                        await self._step("check", "wrong format", error=str(error))
                else:
                    result = await self._use_tool(call.name, call.arguments, seen)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
        return self._undecided(f"The model did not decide within {self.max_steps} steps.")

    async def _use_tool(self, name: str, arguments: str, seen: dict[str, str]) -> str:
        """A failed tool is not the end. The model reads the error and can try something else."""
        try:
            found = await tools.run_tool(name, arguments, self._items, self.search_docs)
        except ValueError as error:
            await self._step("tool", name[:80], error=str(error))
            return f"Error: {error}"
        seen.update(found)
        await self._step("tool", name, detail=", ".join(found))
        return as_prompt(found)

    # --- Shared ----------------------------------------------------------------------------------

    async def _ask(self, messages: list[Message], **options: Any) -> Reply:
        assert self.model is not None
        reply = await self.model.complete(messages, **options)
        await self.on_step(
            {
                "kind": "model",
                "name": reply.model,
                "detail": ", ".join(call.name for call in reply.tool_calls) or reply.text[:2_000],
                "input_tokens": reply.input_tokens,
                "output_tokens": reply.output_tokens,
                "cost_usd": reply.cost_usd,
                "latency_ms": reply.latency_ms,
                "error": None,
            }
        )
        return reply

    async def _checked(
        self, verdict: Verdict, evidence: dict[str, str], *, need_deciding: bool = True
    ) -> CheckedVerdict:
        checked = check_verdict(verdict, evidence, need_deciding=need_deciding)
        detail = f"{len(checked.evidence)} of {len(verdict.evidence)} quotes found in the evidence"
        await self._step("check", "quotes", detail="\n".join([detail, *checked.notes]))
        return checked

    def _undecided(self, reason: str) -> CheckedVerdict:
        return CheckedVerdict(
            cause=Cause.NEEDS_HUMAN,
            summary="FaultNote could not decide on a cause.",
            next_step="Look at the evidence on this page.",
            evidence=[],
            notes=[reason],
        )

    async def _step(self, kind: str, name: str, *, detail: str = "", error: str | None = None) -> None:
        await self.on_step(
            {
                "kind": kind,
                "name": name,
                "detail": detail,
                "input_tokens": None,
                "output_tokens": None,
                "cost_usd": None,
                "latency_ms": 0,
                "error": error,
            }
        )


def parse_verdict(text: str) -> Verdict:
    """Reads the model's JSON. Raises ValueError with a message that helps the model to correct itself."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        raise ValueError("There is no JSON object in the answer.")
    try:
        return Verdict.model_validate(json.loads(text[start : end + 1]))
    except json.JSONDecodeError as error:
        raise ValueError(f"The JSON is broken: {error.msg}.") from error
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors()[:3])
        raise ValueError(f"Some fields are wrong: {problems}.") from error


def _assistant_message(reply: Reply) -> Message:
    message: Message = {"role": "assistant", "content": reply.text}
    if reply.tool_calls:
        message["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {"name": call.name, "arguments": _readable(call.arguments)},
                **({"extra_content": call.extra} if call.extra else {}),
            }
            for call in reply.tool_calls
        ]
    return message


def _readable(arguments: str) -> str:
    """A model can write broken JSON. Sent back like that, some servers refuse the whole conversation."""
    try:
        return arguments if isinstance(json.loads(arguments), dict) else "{}"
    except json.JSONDecodeError:
        return "{}"
