"""Turns answers into numbers."""

import random
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from statistics import mean, median
from typing import Any

NEEDS_HUMAN = "needs_human"


@dataclass(frozen=True)
class Answer:
    fault: str
    expected: str
    cause: str  # after our checks
    proposed: str  # what the method said before the checks
    quotes: int = 0
    quotes_found: int = 0
    seconds: float = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    model_calls: int = 0


def score(answers: list[Answer]) -> dict[str, Any]:
    correct = [float(answer.cause == answer.expected) for answer in answers]
    called = [answer for answer in answers if answer.model_calls]
    costs = [answer.cost_usd for answer in called if answer.cost_usd is not None]
    quotes = sum(answer.quotes for answer in answers)
    per_cause: dict[str, list[float]] = defaultdict(list)
    confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for answer, value in zip(answers, correct, strict=True):
        per_cause[answer.expected].append(value)
        confusion[answer.expected][answer.cause] += 1

    def share(test: Callable[[Answer], bool]) -> float:
        return round(mean(float(test(answer)) for answer in answers), 4)

    return {
        "faults": len(answers),
        "correct": round(mean(correct), 4),
        "correct_interval": bootstrap(correct),
        # Wrong and asked are different mistakes: a wrong cause can hide a real bug, a question costs minutes.
        "wrong": share(lambda a: a.cause not in (a.expected, NEEDS_HUMAN)),
        "asked": share(lambda a: a.cause == NEEDS_HUMAN),
        "correct_without_checks": share(lambda a: a.proposed == a.expected),
        "wrong_without_checks": share(lambda a: a.proposed not in (a.expected, NEEDS_HUMAN)),
        "per_cause": {cause: round(mean(values), 4) for cause, values in sorted(per_cause.items())},
        "confusion": {cause: dict(sorted(row.items())) for cause, row in sorted(confusion.items())},
        "quotes": quotes,
        "quotes_found": round(sum(answer.quotes_found for answer in answers) / quotes, 4) if quotes else None,
        "median_seconds": round(median(answer.seconds for answer in called), 1) if called else None,
        "mean_input_tokens": round(mean(answer.input_tokens for answer in called)) if called else None,
        "mean_output_tokens": round(mean(answer.output_tokens for answer in called)) if called else None,
        "mean_model_calls": round(mean(answer.model_calls for answer in called), 1) if called else None,
        "mean_cost_usd": round(mean(costs), 6) if costs else None,
    }


def bootstrap(values: list[float], rounds: int = 4_000) -> list[float]:
    """A 95% interval: draw the same number of faults again and again, and see how the average moves."""
    draw = random.Random(7)  # noqa: S311
    means = sorted(mean(draw.choices(values, k=len(values))) for _ in range(rounds))
    return [round(means[int(rounds * 0.025)], 4), round(means[int(rounds * 0.975)], 4)]


# --- Search ----------------------------------------------------------------------------------------


def recall_at(ranks: list[int | None], k: int) -> float:
    """How often a right section is among the first k results."""
    return round(mean(float(rank is not None and rank <= k) for rank in ranks), 4)


def mean_reciprocal_rank(ranks: list[int | None]) -> float:
    """1 for a hit in first place, 1/2 for second place, and so on. 0 for no hit."""
    return round(mean(1 / rank if rank else 0.0 for rank in ranks), 4)
