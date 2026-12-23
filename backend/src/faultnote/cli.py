"""Commands: `faultnote migrate | docs | project | demo | prepare | serve`."""

import argparse
import asyncio
import json
import secrets
from datetime import timedelta

import uvicorn

from faultnote.ai.knowledge import read_docs, store_docs
from faultnote.config import Settings
from faultnote.models import Confirmation, RunUpload
from faultnote.services import Services, open_services
from faultnote.store import projects, runs


def main() -> None:
    parser = argparse.ArgumentParser(prog="faultnote", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="create or update the database tables")
    commands.add_parser("docs", help="load the Playwright docs into the search index")
    project = commands.add_parser("project", help="create a project and print its API key")
    project.add_argument("name")
    project.add_argument("--daily-limit", type=int, default=50)
    commands.add_parser("demo", help="fill the demo project with the lab's runs")
    commands.add_parser("prepare", help="docs and demo, but only what is missing")
    serve = commands.add_parser("serve", help="start the web server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.command == "serve":
        uvicorn.run("faultnote.api.app:create_app", factory=True, host=args.host, port=args.port, access_log=False)
    else:
        asyncio.run(_run(args))


async def _run(args: argparse.Namespace) -> None:
    async with open_services(Settings()) as services:  # opening the services also migrates
        if args.command == "migrate":
            print("The database is up to date.")
        elif args.command == "docs":
            print(f"Stored {await load_docs(services)} pieces of documentation.")
        elif args.command == "project":
            key = f"fn_{secrets.token_urlsafe(24)}"
            async with services.pool.connection() as conn:
                await projects.create_project(conn, args.name, key, args.daily_limit)
            print(f"API key for {args.name}, shown only once: {key}")
        elif args.command == "demo":
            print(f"The demo project holds {await load_demo(services)} runs.")
        elif args.command == "prepare":
            async with services.pool.connection() as conn:
                stored = await (await conn.execute("SELECT 1 FROM doc_chunks LIMIT 1")).fetchone()
            if not stored:
                await load_docs(services)
            if services.settings.demo:
                await load_demo(services)
            print("Ready.")


async def load_docs(services: Services) -> int:
    chunks = read_docs(services.settings.knowledge_dir / "playwright")
    return await store_docs(services.pool, services.embedder, chunks)


# What a team would see on a normal Monday: a history, a few explained failures, and new red runs.
_CONFIRMED = ("shop-01", "shop-05", "shop-10", "shop-14")
_NEW = ("shop-03", "shop-08", "shop-12", "shop-13", "loans-05", "loans-07", "loans-11", "loans-17")


async def load_demo(services: Services) -> int:
    lab = services.settings.backend_dir.parent / "lab" / "data"
    answers = {case["id"]: case for case in json.loads((lab / "answer-key.json").read_text(encoding="utf-8"))}
    async with services.pool.connection() as conn:
        project_id = await projects.create_project(conn, "Demo", services.settings.demo_key, daily_model_limit=100)
    history = sorted(file.stem for file in lab.glob("*-history-*.json"))
    for minutes, name in enumerate([*history, *_CONFIRMED, *_NEW]):
        upload = RunUpload.model_validate_json((lab / f"{name}.json").read_bytes())
        # The lab gives every fault the same time. A real CI would run them one after another.
        upload.run.started_at += timedelta(minutes=7 * minutes)
        run_id, created = await services.ingest(project_id, upload)
        if created and name in _CONFIRMED:
            confirmation = Confirmation(cause=answers[name]["cause"], note=answers[name]["why"])
            async with services.pool.connection() as conn:
                for group in await runs.run_groups(conn, run_id):
                    await runs.confirm_cause(conn, project_id, group["id"], confirmation)
    async with services.pool.connection() as conn:
        return len(await runs.list_runs(conn, project_id, 100))
