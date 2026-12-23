"""Are the answers about the docs grounded, and does it refuse what the docs do not answer?

A good answer names a section that really answers the question. For a question from somewhere else, the
only good answer is the refusal that the prompt asks for.
"""

import re
from typing import Any

from evals.recorder import RecordedModel
from evals.retrieval_eval import load_questions
from faultnote.ai.ask import DocsAssistant
from faultnote.services import Services

FROM_ELSEWHERE = [
    "How do I write a custom command in Cypress?",
    "What does WebDriverWait do in Selenium?",
    "How do I mock a module with Jest?",
    "Which subscription plans does BrowserStack offer?",
    "How do I center a div with CSS?",
    "What is the capital of Karnataka?",
    "How do I create an index in Postgres?",
    "Write a poem about flaky tests.",
]
REFUSAL = "do not answer this"


async def run_ask(services: Services, model: RecordedModel) -> dict[str, Any]:
    settings = services.settings
    assistant = DocsAssistant(services.pool, services.embedder, model, settings.prompts_dir, settings.prompt_version)
    known = [item for item in load_questions() if item["split"] == "test"][:12]
    rows = [await _ask(assistant, item["question"], item["answers"]) for item in known]
    rows += [await _ask(assistant, question, None) for question in FROM_ELSEWHERE]
    answerable = [row for row in rows if row["answerable"]]
    answered = [row for row in answerable if not row["refused"]]  # a refusal with a source is still a refusal
    foreign = [row for row in rows if not row["answerable"]]
    numbers = {
        "model": model.name,
        "answerable": len(answerable),
        "answered": len(answered),
        "with_citation": sum(bool(row["cited"]) for row in answered),
        "cites_right_section": sum(row["right_section"] for row in answered),
        "invalid_citations": sum(len(row["invalid"]) for row in rows),
        "from_elsewhere": len(foreign),
        "refused": sum(row["refused"] for row in foreign),
        "rows": rows,
    }
    print({key: value for key, value in numbers.items() if key != "rows"})
    return numbers


async def _ask(assistant: DocsAssistant, question: str, answers: list[str] | None) -> dict[str, Any]:
    sources: list[dict[str, Any]] = []
    done: dict[str, Any] = {}
    async for name, data in assistant.answer(question):
        if name == "sources":
            sources = data
        if name == "done":
            done = data
    cited = sorted({int(number) for number in re.findall(r"\[(\d{1,2})\]", done["answer"])})
    cited_urls = {source["url"].rsplit("/", 1)[-1] for source in sources if source["number"] in cited}
    return {
        "question": question,
        "answerable": answers is not None,
        "answer": done["answer"],
        "refused": REFUSAL in done["answer"],
        "cited": cited,
        "invalid": done["invalid_citations"],
        "right_section": bool(cited_urls & set(answers or [])),
    }
