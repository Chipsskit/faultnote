"""The shapes that travel between parts. Pydantic checks every value that comes from outside."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

ShortText = Annotated[str, StringConstraints(max_length=500)]
LongText = Annotated[str, StringConstraints(max_length=200_000)]


class Cause(StrEnum):
    PRODUCT_BUG = "product_bug"
    TEST_BUG = "test_bug"
    TIMING = "timing"
    ENVIRONMENT = "environment"
    NEEDS_HUMAN = "needs_human"


ConfirmedCause = Literal["product_bug", "test_bug", "timing", "environment"]


# --- What the Playwright reporter uploads (see reporter/types.ts) -------------------------------


class PageRequest(BaseModel):
    method: Annotated[str, StringConstraints(max_length=10)]
    url: Annotated[str, StringConstraints(max_length=2_000)]
    status: int | None  # None: no answer had arrived when the test gave up
    duration_ms: int = Field(ge=0)
    error: ShortText | None = None
    body: Annotated[str, StringConstraints(max_length=2_000)] | None = None


class FailureUpload(BaseModel):
    message: LongText
    snippet: LongText = ""
    page_snapshot: LongText = ""
    console: list[Annotated[str, StringConstraints(max_length=5_000)]] = Field(default=[], max_length=100)
    requests: list[PageRequest] = Field(default=[], max_length=100)


class CaseUpload(BaseModel):
    key: ShortText
    file: ShortText
    title: ShortText
    status: Literal["passed", "failed", "flaky", "skipped"]
    duration_ms: int = Field(ge=0)
    retries: int = Field(default=0, ge=0)
    failure: FailureUpload | None = None


class RunInfo(BaseModel):
    ci_run_id: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    branch: ShortText = ""
    commit_sha: ShortText = ""
    commit_message: Annotated[str, StringConstraints(max_length=10_000)] = ""
    changed_files: list[ShortText] = Field(default=[], max_length=500)
    started_at: datetime


class RunUpload(BaseModel):
    run: RunInfo
    tests: list[CaseUpload] = Field(max_length=5_000)


# --- What the model has to return ----------------------------------------------------------------


class Quote(BaseModel):
    """A piece of evidence: where it is, and the exact words."""

    model_config = ConfigDict(extra="forbid")

    source: str = Field(description="The id of the evidence item, for example: page")
    quote: str = Field(description="Words copied exactly from that item, one line at most")


class Verdict(BaseModel):
    """The model's answer. Evidence comes before the cause, so the model collects facts first."""

    model_config = ConfigDict(extra="forbid")

    evidence: list[Quote] = Field(description="One to three quotes that decide the cause", max_length=5)
    summary: str = Field(description="What happened and why, in one or two short sentences")
    cause: Cause
    next_step: str = Field(description="What the team should do next, in one sentence")


class CheckedVerdict(BaseModel):
    """A verdict after our own code has checked it."""

    cause: Cause
    summary: str
    next_step: str
    evidence: list[Quote]
    notes: list[str] = []


# --- What people send ----------------------------------------------------------------------------


class Confirmation(BaseModel):
    cause: ConfirmedCause
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1_000)] = ""


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
