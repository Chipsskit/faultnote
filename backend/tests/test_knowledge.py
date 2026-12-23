from faultnote.ai.knowledge import chunk_page, clean_markdown, read_docs
from faultnote.config import BACKEND_DIR

PAGE = """---
id: network
title: "Network"
---
import Tabs from '@theme/Tabs';

## Wait for a response
* langs: js

Call [`method: Page.waitForResponse`] before the click. See [the guide](./events.md) for more about it.

```js
// # not a heading
await page.waitForResponse('/api')
```

```python async
await page.expect_response("/api")
```

## Only for Java
* langs: java

This part is about another language, so it must not be found.

### Also Java

Nor should this part be found, because it belongs to the part above.

## Last part

This one is for everybody again, in all of the languages.
"""


def test_only_javascript_stays() -> None:
    text = clean_markdown(PAGE)
    assert "waitForResponse('/api')" in text
    assert "expect_response" not in text
    assert "Java" not in text
    assert "import Tabs" not in text
    assert "`Page.waitForResponse`" in text
    assert "See the guide for more" in text


def test_a_chunk_knows_where_it_comes_from() -> None:
    first, last = chunk_page("network", PAGE, 1_200, 0)
    assert first.content.startswith("Network > Wait for a response\n\n")
    assert first.url == "https://playwright.dev/docs/network#wait-for-a-response"
    assert last.heading == "Last part"


def test_long_sections_are_split_with_overlap_and_whole_examples() -> None:
    code = "\n\n".join(f"await step({i})" for i in range(20))
    section = (
        "## Long\n\n" + "\n\n".join(f"Paragraph {i} " + "word " * 30 for i in range(10)) + f"\n\n```js\n{code}\n```"
    )
    chunks = chunk_page("long", section, 600, 100)
    assert len(chunks) > 3
    assert all(chunk.content.startswith("long > Long") for chunk in chunks)
    assert sum(code in chunk.content for chunk in chunks) == 1
    assert "word" in chunks[1].content.split("Paragraph")[0]  # the end of the chunk before


def test_the_real_docs_can_be_read() -> None:
    chunks = read_docs(BACKEND_DIR / "knowledge" / "playwright")
    urls = {chunk.url for chunk in chunks}
    assert len(chunks) > 400
    assert "https://playwright.dev/docs/test-assertions#expectpoll" in urls
    assert not any("```java" in chunk.content or "* langs" in chunk.content for chunk in chunks)
