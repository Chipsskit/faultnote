"""How often does each method name the true cause?"""

import re
from typing import Any

from evals.dataset import EvalCase, load_cases
from evals.recorder import RecordedModel
from evals.scoring import Answer, score
from faultnote.ai.rules import cause_from_error_text, verdict_from_evidence, verdict_from_signals
from faultnote.ai.triage import Step, Triage
from faultnote.models import Cause
from faultnote.services import Services

METHODS = {
    "rules-error": "Rules on the error text",
    "rules-evidence": "Rules on all evidence",
    "rules-clear": "Rules on clear signs, else ask",
    "model-error": "Model, error text only",
    "workflow-v1": "Model, all evidence, first prompt",
    "workflow-v2": "Model, all evidence, second prompt",
    "agent-v2": "Agent that picks its evidence",
    "cascade-v2": "Rules first, then the model",
    "cascade_agent-v2": "Rules first, then the agent",
}


async def run_triage(services: Services, split: str, methods: list[str], model: RecordedModel) -> list[dict[str, Any]]:
    cases = await load_cases(services, split)
    rows = []
    for method in methods:
        answers = [await _answer(services, case, method, model) for case in cases]
        numbers = score(answers)
        rows.append(
            {
                "split": split,
                "method": method,
                "label": METHODS[method],
                "model": None if method.startswith("rules") else model.name,
                **numbers,
                "cases": [
                    {"fault": a.fault, "expected": a.expected, "cause": a.cause, "proposed": a.proposed}
                    for a in answers
                ],
            }
        )
        print(
            f"{split:5} {method:15} correct {numbers['correct']:.0%}  wrong {numbers['wrong']:.0%}  "
            f"asked {numbers['asked']:.0%}  (without checks: correct {numbers['correct_without_checks']:.0%}, "
            f"wrong {numbers['wrong_without_checks']:.0%})",
            flush=True,
        )
    return rows


async def _answer(services: Services, item: EvalCase, method: str, model: RecordedModel) -> Answer:
    if method == "rules-error":
        cause = str(cause_from_error_text(item.case.message))
        return Answer(item.fault, item.cause, cause, cause)
    if method == "rules-evidence":
        cause = str(verdict_from_evidence(item.case).cause)
        return Answer(item.fault, item.cause, cause, cause)
    if method == "rules-clear":
        verdict = verdict_from_signals(item.case)
        cause = str(verdict.cause if verdict else Cause.NEEDS_HUMAN)
        return Answer(item.fault, item.cause, cause, cause)

    steps: list[Step] = []

    async def keep(step: Step) -> None:
        steps.append(step)

    name, version = method.split("-")
    settings = services.settings
    triage = Triage(
        model=model,
        prompts_dir=settings.prompts_dir,
        prompt_version="v2" if name == "model" else version,
        method="agent" if "agent" in name else "workflow",
        search_docs=services.triage(keep).search_docs,
        on_step=keep,
        evidence_budget=settings.evidence_budget_chars,
        max_steps=settings.agent_max_steps,
        rules_first="cascade" in name,
        only=("error", "test") if name == "model" else None,  # the same prompt, blind to the rest
    )
    checked = (await triage.explain(item.case)).verdict
    calls = [step for step in steps if step["kind"] == "model"]
    found, total = _quotes(steps)
    changed = next((match for note in checked.notes if (match := re.match(r'Changed "(\w+)"', note))), None)
    costs = [step["cost_usd"] for step in calls]
    return Answer(
        fault=item.fault,
        expected=item.cause,
        cause=str(checked.cause),
        proposed=changed.group(1) if changed else str(checked.cause),
        quotes=total,
        quotes_found=found,
        seconds=sum(step["latency_ms"] for step in calls) / 1000,
        input_tokens=sum(step["input_tokens"] for step in calls),
        output_tokens=sum(step["output_tokens"] for step in calls),
        cost_usd=sum(costs) if costs and None not in costs else None,
        model_calls=len(calls),
    )


def _quotes(steps: list[Step]) -> tuple[int, int]:
    for step in reversed(steps):
        if step["name"] == "quotes" and (match := re.match(r"(\d+) of (\d+) quotes", step["detail"])):
            return int(match.group(1)), int(match.group(2))
    return 0, 0
