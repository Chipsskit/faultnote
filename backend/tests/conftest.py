"""Shared test parts. Unit tests need nothing. Database tests need Postgres with pgvector:

    docker compose up -d db      or set FAULTNOTE_TEST_DATABASE_URL

Without a database they are skipped on your machine, and fail in CI.
"""

import hashlib
import json
import math
import os
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

from faultnote.ai.embedder import DIMENSIONS
from faultnote.ai.llm import Message, Reply, ToolCall
from faultnote.api.app import create_app
from faultnote.config import Settings
from faultnote.models import RunUpload
from faultnote.services import Services, open_services
from faultnote.store import projects

LAB = Path(__file__).resolve().parents[2] / "lab" / "data"
TEST_DATABASE = os.environ.get(
    "FAULTNOTE_TEST_DATABASE_URL", "postgresql://faultnote:faultnote@localhost:5432/faultnote_test"
)
KEY = "key-of-team-one"
OTHER_KEY = "key-of-team-two"


class WordEmbedder:
    """A stand-in: every word has its own direction, so texts with the same words are close."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(text) for text in texts]

    def _one(self, text: str) -> list[float]:
        vector = [0.0] * DIMENSIONS
        for word in text.lower().split() or ["empty"]:
            vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1
        length = math.sqrt(sum(number * number for number in vector))
        return [number / length for number in vector]


class ScriptedModel:
    """Gives the prepared answers one after another and remembers what it was asked."""

    name = "scripted"

    def __init__(self, *replies: Any) -> None:
        self.replies = list(replies)
        self.requests: list[dict[str, Any]] = []

    async def complete(self, messages: list[Message], **options: Any) -> Reply:
        self.requests.append({"messages": [dict(message) for message in messages], **options})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, list):  # tool calls as (name, arguments)
            calls = [ToolCall(f"call_{i}", name, _as_json(arguments)) for i, (name, arguments) in enumerate(reply)]
            return Reply("", self.name, calls, input_tokens=100, output_tokens=10)
        return Reply(_as_json(reply), self.name, input_tokens=100, output_tokens=10)

    async def stream(self, messages: list[Message]) -> AsyncIterator[str]:
        self.requests.append({"messages": messages})
        for piece in self.replies.pop(0):
            yield piece


def _as_json(value: Any) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def verdict(cause: str = "timing", source: str = "network", quote: str = "no answer yet") -> dict[str, Any]:
    return {
        "evidence": [{"source": source, "quote": quote}],
        "summary": "The request was still open.",
        "cause": cause,
        "next_step": "Wait for the answer.",
    }


def lab_upload(name: str) -> RunUpload:
    return RunUpload.model_validate_json((LAB / f"{name}.json").read_bytes())


@pytest.fixture(scope="session")
def database() -> str:
    try:
        psycopg.connect(TEST_DATABASE, connect_timeout=3).close()
    except psycopg.OperationalError as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"No test database: {error}")
    return TEST_DATABASE


@pytest.fixture
def settings(database: str, tmp_path: Path) -> Settings:
    with psycopg.connect(database) as conn:
        names = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
        tables = ", ".join(name for (name,) in names if name != "schema_migrations")
        if tables:
            conn.execute(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
    # The rules would answer most of the examples, and these tests want to see the model at work.
    return Settings(  # type: ignore[call-arg]
        _env_file=None, database_url=database, web_dir=tmp_path / "no-web", rules_first=False
    )


@pytest.fixture
def model() -> ScriptedModel:
    return ScriptedModel()


@pytest.fixture
async def services(settings: Settings, model: ScriptedModel) -> AsyncIterator[Services]:
    async with open_services(settings, embedder=WordEmbedder(), model=model) as opened:
        yield opened


@pytest.fixture
async def project(services: Services) -> int:
    async with services.pool.connection() as conn:
        return await projects.create_project(conn, "one", KEY)


def execute(settings: Settings, sql: str, *values: Any) -> None:
    """Changes the test database directly, for things the API does not offer."""
    with psycopg.connect(settings.database_url.get_secret_value()) as conn:
        conn.execute(sql, values)


@contextmanager
def running_server(settings: Settings, model: ScriptedModel) -> Iterator[TestClient]:
    """The whole server with its worker, the scripted model and two projects."""
    with TestClient(create_app(settings, embedder=WordEmbedder(), model=model)) as client:
        for name, key in (("one", KEY), ("two", OTHER_KEY)):
            execute(settings, "INSERT INTO projects (name, api_key_hash) VALUES (%s, %s)", name, projects.hash_key(key))
        client.headers["X-API-Key"] = KEY
        yield client


@pytest.fixture
def client(settings: Settings, model: ScriptedModel) -> Iterator[TestClient]:
    with running_server(settings, model) as client:
        yield client
