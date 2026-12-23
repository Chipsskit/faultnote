"""Puts the lab's planted faults into the database, the way a real team's runs would arrive."""

import json
from dataclasses import dataclass
from typing import Any

from faultnote.ai.evidence import CaseFile, load_case
from faultnote.models import Confirmation, RunUpload
from faultnote.services import Services
from faultnote.store import projects, runs

SETS = {"dev": "shop", "test": "loans"}


@dataclass(frozen=True)
class EvalCase:
    fault: str
    cause: str
    case: CaseFile


async def load_cases(services: Services, split: str) -> list[EvalCase]:
    """One case for each planted fault: its biggest failure group.

    A slow catalogue breaks five tests in four different ways, a renamed label only one. Asking once for
    each fault keeps one fault from counting more than another.

    dev:  the shop, without memory.
    test: the loan desk. Its memory holds the confirmed shop failures, never one of its own.
    """
    app = SETS[split]
    lab = services.settings.backend_dir.parent / "lab" / "data"
    answers: list[dict[str, Any]] = json.loads((lab / "answer-key.json").read_text(encoding="utf-8"))
    async with services.pool.connection() as conn:
        await conn.execute("DELETE FROM projects WHERE name = %s", (f"evaluation-{split}",))
        project_id = await projects.create_project(conn, f"evaluation-{split}", f"evaluation-{split}")

    async def upload(name: str) -> int:
        run = RunUpload.model_validate_json((lab / f"{name}.json").read_bytes())
        return (await services.ingest(project_id, run))[0]

    if split == "test":
        for answer in answers:
            if answer["app"] == SETS["dev"]:
                run_id = await upload(answer["id"])
                async with services.pool.connection() as conn:
                    for group in await runs.run_groups(conn, run_id):
                        confirmation = Confirmation(cause=answer["cause"], note=answer["why"])
                        await runs.confirm_cause(conn, project_id, group["id"], confirmation)
    for file in sorted(lab.glob(f"{app}-history-*.json")):
        await upload(file.stem)

    cases: list[EvalCase] = []
    for answer in answers:
        if answer["app"] != app:
            continue
        run_id = await upload(answer["id"])
        async with services.pool.connection() as conn:
            group = (await runs.run_groups(conn, run_id))[0]
            case = await load_case(conn, project_id, group["id"])
            assert case is not None
            cases.append(EvalCase(answer["id"], answer["cause"], case))
    return cases
