"""The knowledge base: reads Playwright's Markdown docs, cuts them into pieces, stores them with vectors."""

import re
from dataclasses import dataclass
from pathlib import Path

from faultnote.ai.embedder import Embedder
from faultnote.db import Pool, to_vector
from faultnote.text import split_identifiers

CHUNK_CHARS = 1_200
OVERLAP_CHARS = 200
_OTHER_LANGUAGES = (
    "java",
    "python",
    "py",
    "csharp",
    "bash python",
    "bash java",
    "bash csharp",
    "xml",
    "groovy",
)


@dataclass(frozen=True)
class Chunk:
    page: str
    heading: str
    url: str
    content: str


def read_docs(directory: Path, chunk_chars: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[Chunk]:
    chunks: list[Chunk] = []
    for file in sorted(directory.glob("*.md")):
        if file.name != "NOTICE.md":
            chunks += chunk_page(file.stem, file.read_text(encoding="utf-8"), chunk_chars, overlap)
    return chunks


def chunk_page(name: str, markdown: str, chunk_chars: int, overlap: int) -> list[Chunk]:
    """Cuts at headings first, and inside a long section at paragraphs."""
    title_match = re.search(r'^title: "?(.+?)"?$', markdown, re.M)
    title = title_match.group(1) if title_match else name
    page = name.removesuffix("-js")
    chunks: list[Chunk] = []
    for heading, body in _sections(clean_markdown(markdown)):
        url = f"https://playwright.dev/docs/{page}" + (f"#{_slug(heading)}" if heading else "")
        # Each piece starts with its page and heading. Without them, "Use this option to …" means nothing.
        label = f"{title} > {heading}" if heading else title
        for part in _split(body, chunk_chars, overlap):
            chunks.append(Chunk(page, heading or title, url, f"{label}\n\n{part}"))
    return chunks


def clean_markdown(text: str) -> str:
    """The docs are written for four languages. This keeps JavaScript and TypeScript."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    kept: list[str] = []
    fence: str | None = None
    skipping = False
    section_level = 0  # above 0: inside a section that is not for JavaScript
    lines = text.splitlines()
    for index, line in enumerate(lines):
        opening = re.match(r"\s*```(.*)$", line)
        if opening:
            if fence is None:
                fence = opening.group(1).strip()
                skipping = fence.startswith(_OTHER_LANGUAGES)
                line = "```"
            else:
                fence = None
                if skipping:
                    skipping = False
                    continue
                line = "```"
        elif fence is None and (heading := re.match(r"(#+) ", line)):
            level = len(heading.group(1))
            if section_level and level <= section_level:
                section_level = 0
            following = lines[index + 1] if index + 1 < len(lines) else ""
            if not section_level and "langs:" in following and "js" not in following:
                section_level = level
        if skipping or section_level or (fence is None and _is_markup(line)):
            continue
        kept.append(_plain_links(line) if fence is None else line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def _is_markup(line: str) -> bool:
    return bool(re.match(r"\s*(\* langs:|:::|<|%%|import |!\[)", line))


def _plain_links(line: str) -> str:
    line = re.sub(r"\[`(?:method|property|event|param|option): ?([^`]+)`\]", r"`\1`", line)
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)


def _sections(text: str) -> list[tuple[str, str]]:
    """Pairs of heading and text. A heading inside a code block does not count."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    in_code = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        heading = None if in_code else re.match(r"#{1,4} (.+)", line)
        if heading:
            sections.append((heading.group(1).strip().replace("`", ""), []))
        else:
            sections[-1][1].append(line)
    return [(heading, body) for heading, lines in sections if len(body := "\n".join(lines).strip()) > 40]


def _split(body: str, chunk_chars: int, overlap: int) -> list[str]:
    if len(body) <= chunk_chars:
        return [body]
    parts: list[str] = []
    current = ""
    for block in _blocks(body):
        if current and len(current) + len(block) > chunk_chars:
            parts.append(current.strip())
            tail = current[-overlap:] if overlap else ""
            current = tail[tail.find(" ") + 1 :] + "\n\n" if tail else ""
        current += block + "\n\n"
    if current.strip():
        parts.append(current.strip())
    return parts


def _blocks(body: str) -> list[str]:
    """Paragraphs and whole code examples. An example cut in half helps nobody."""
    blocks: list[str] = []
    in_code = False
    for paragraph in body.split("\n\n"):
        if in_code:
            blocks[-1] += "\n\n" + paragraph
        else:
            blocks.append(paragraph)
        if paragraph.count("```") % 2:
            in_code = not in_code
    return blocks


def _slug(heading: str) -> str:
    """The same anchor that the Playwright website uses: `expect.poll` becomes `expectpoll`."""
    return re.sub(r"\s+", "-", re.sub(r"[^\w\s-]", "", heading.lower()).strip())


async def store_docs(pool: Pool, embedder: Embedder, chunks: list[Chunk], collection: str = "playwright") -> int:
    """Replaces the collection in one transaction, so a search never sees half of it."""
    vectors = await embedder.embed([chunk.content for chunk in chunks])
    async with pool.connection() as conn:
        await conn.execute("DELETE FROM doc_chunks WHERE collection = %s", (collection,))
        async with conn.cursor() as cursor:
            await cursor.executemany(
                """
                INSERT INTO doc_chunks (collection, page, heading, url, content, search_text, embedding)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        collection,
                        chunk.page,
                        chunk.heading,
                        chunk.url,
                        chunk.content,
                        f"{chunk.content}\n{split_identifiers(chunk.content)}",
                        to_vector(vector),
                    )
                    for chunk, vector in zip(chunks, vectors, strict=True)
                ],
            )
    return len(chunks)
