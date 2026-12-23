"""The evaluation. `python -m evals.run --help` lists the parts.

It needs a database. With a model in `.env` it asks the model and records the answers. With `--replay`
it only uses recordings, so it runs without a key.
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from evals.ask_eval import run_ask
from evals.injection_eval import run_injection
from evals.recorder import NotRecordedError, RecordedModel
from evals.report import as_markdown, build_report, put_between_marks, short_table
from evals.retrieval_eval import run_retrieval
from evals.triage_eval import METHODS, run_triage
from faultnote.ai.llm import ModelError, OpenAICompatibleModel
from faultnote.config import Settings
from faultnote.services import Services, open_services

HERE = Path(__file__).parent
RESULTS = HERE / "results"


def save(part: str, data: Any) -> None:
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{part}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def load(part: str) -> Any:
    file = RESULTS / f"{part}.json"
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None


def recorded_model(settings: Settings, name: str | None, replay: bool) -> RecordedModel:
    name = name or settings.llm_model or "none"
    inner = None if replay or not settings.has_model else OpenAICompatibleModel(settings)
    return RecordedModel(name, HERE / "recordings" / f"{name.replace('/', '_')}.jsonl", inner)


async def triage(services: Services, args: argparse.Namespace) -> None:
    model = recorded_model(services.settings, args.model, args.replay)
    order = list(METHODS)
    for method in args.methods or order:
        try:
            [row] = await run_triage(services, args.split, [method], model)
        except ModelError as error:
            # The answers so far are recorded, so the next run goes on from here.
            print(f"{args.split:5} {method:15} not finished. {error}", flush=True)
            continue
        key = (row["split"], row["method"], row["model"])  # other models, splits and methods keep their rows
        kept = [old for old in load("triage") or [] if (old["split"], old["method"], old["model"]) != key]
        save("triage", sorted([*kept, row], key=lambda r: (r["split"], r["model"] or "", order.index(r["method"]))))


GATED = "workflow-v2"


async def gate(services: Services, model: RecordedModel) -> None:
    """The prompt regression test. It replays the recorded answers and compares the score with the saved one."""
    saved = next(
        row for row in load("triage") if (row["split"], row["method"], row["model"]) == ("dev", GATED, model.name)
    )
    try:
        [fresh] = await run_triage(services, "dev", [GATED], model)
    except NotRecordedError:
        sys.exit("The prompt or the evidence has changed. Run `make eval` with a model and commit the new results.")
    worse = [
        f"{name}: {saved[name]:.0%} before, {fresh[name]:.0%} now"
        for name, sign in (("correct", 1), ("wrong", -1))
        if (fresh[name] - saved[name]) * sign < 0
    ]
    if worse:
        sys.exit("The score got worse. " + "; ".join(worse))
    print("The score is not worse than the saved one.")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parts = parser.add_subparsers(dest="part", required=True)
    parts.add_parser("retrieval", help="search quality")
    causes = parts.add_parser("triage", help="does it name the true cause?")
    causes.add_argument("--split", choices=("dev", "test"), default="dev")
    causes.add_argument("--methods", nargs="+", choices=METHODS)
    causes.add_argument("--model", help="name of the recordings, when it differs from the one in .env")
    causes.add_argument("--replay", action="store_true", help="only use recorded answers")
    for name, text in (("ask", "answers about the docs"), ("injection", "orders hidden in a page")):
        part = parts.add_parser(name, help=text)
        part.add_argument("--model")
        part.add_argument("--replay", action="store_true")
    check = parts.add_parser("gate", help="fail when the recorded answers score worse than the saved result")
    check.add_argument("--model")
    check.set_defaults(replay=True)
    parts.add_parser("report", help="write report.json, REPORT.md and the table in the README")
    args = parser.parse_args()

    if args.part == "report":
        report = build_report(load("triage") or [], *(load(part) for part in ("retrieval", "ask", "injection")))
        save("report", report)
        (RESULTS / "REPORT.md").write_text(as_markdown(report), encoding="utf-8")
        readme = HERE.parent.parent / "README.md"
        readme.write_text(put_between_marks(readme.read_text(encoding="utf-8"), short_table(report)), encoding="utf-8")
        return

    async with open_services(Settings()) as services:
        if args.part == "retrieval":
            save("retrieval", await run_retrieval(services))
        elif args.part == "triage":
            await triage(services, args)
        else:
            model = recorded_model(services.settings, args.model, args.replay)
            if args.part == "ask":
                save("ask", await run_ask(services, model))
            elif args.part == "injection":
                save("injection", await run_injection(services, model))
            else:
                await gate(services, model)
                return
    print(f"Saved at {datetime.now(UTC):%Y-%m-%d %H:%M} UTC")


if __name__ == "__main__":
    asyncio.run(main())
