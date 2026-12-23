"""The tools of the agent. All of them only read, and only the case at hand.

The model never passes a project or a test id. Our code sets both, so an instruction hidden in a log
cannot make a tool read another team's data.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from faultnote.models import Verdict

DocSearch = Callable[[str], Awaitable[list[dict[str, Any]]]]


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="ignore")


class DocsArguments(BaseModel):
    model_config = ConfigDict(extra="ignore")

    query: str = Field(min_length=3, max_length=300, description="What to look up, in plain words")


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    arguments: type[BaseModel]
    evidence_id: str | None = None  # set when the tool simply returns one evidence item

    def spec(self) -> dict[str, Any]:
        """The description that is sent to the model."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.arguments.model_json_schema(),
            },
        }


TOOLS = [
    Tool("get_page", "What the page showed when the test failed.", NoArguments, "page"),
    Tool(
        "get_network",
        "Every request of the page: status, duration, error answers, and calls still open.",
        NoArguments,
        "network",
    ),
    Tool("get_console", "Errors and warnings from the browser console.", NoArguments, "console"),
    Tool("get_commit", "The commit message and the changed files of this run.", NoArguments, "commit"),
    Tool("get_run", "Which other tests failed in this run, and whether the retry passed.", NoArguments, "run"),
    Tool("get_test_history", "The earlier results of this test.", NoArguments, "history"),
    Tool(
        "find_similar_failures",
        "Earlier failures that look like this one, with the cause a person confirmed.",
        NoArguments,
        "similar",
    ),
    Tool("search_docs", "Searches the official Playwright documentation.", DocsArguments),
]
SUBMIT = Tool("submit_verdict", "Ends the investigation with your answer.", Verdict)
_BY_NAME = {tool.name: tool for tool in TOOLS}


async def run_tool(name: str, arguments: str, items: dict[str, str], search_docs: DocSearch) -> dict[str, str]:
    """Runs one tool and returns the evidence it found, by id. Raises ValueError with a hint for the model."""
    tool = _BY_NAME.get(name)
    if tool is None:
        raise ValueError(f"There is no tool called {name}. Use one of: {', '.join(_BY_NAME)}")
    try:
        parsed = tool.arguments.model_validate_json(arguments or "{}")
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in error.errors())
        raise ValueError(f"Wrong arguments: {problems}") from error
    if tool.evidence_id:
        return {tool.evidence_id: items.get(tool.evidence_id) or "Nothing was recorded."}
    assert isinstance(parsed, DocsArguments)
    found = await search_docs(parsed.query)
    return {f"doc:{row['url'].rsplit('/', 1)[-1]}": row["content"][:900] for row in found} or {
        "doc:none": "No page matches."
    }
