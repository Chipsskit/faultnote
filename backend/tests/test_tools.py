import json

from faultnote.ai.tools import SUBMIT, TOOLS


def test_no_tool_lets_the_model_choose_a_project_or_a_test() -> None:
    """The model reads text from logs, so it must not be able to point a tool at other data."""
    for tool in TOOLS:
        names = set(tool.spec()["function"]["parameters"].get("properties", {}))
        assert names <= {"query"}, tool.name


def test_tool_descriptions_are_plain_json() -> None:
    for tool in [*TOOLS, SUBMIT]:
        assert json.loads(json.dumps(tool.spec()))["type"] == "function"
