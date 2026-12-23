# References

Read these in order of the first column when you want to go deeper.

## Papers

| Topic | Paper | What to take from it |
| --- | --- | --- |
| RAG | [Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks](https://arxiv.org/abs/2005.11401) (Lewis et al., 2020) | Where the idea and the name come from |
| Transformers | [Attention Is All You Need](https://arxiv.org/abs/1706.03762) (Vaswani et al., 2017) | Read sections 1 to 3 |
| Sentence embeddings | [Sentence-BERT](https://arxiv.org/abs/1908.10084) (Reimers and Gurevych, 2019) | Why pooled vectors can be compared, and why that is fast |
| Rank fusion | [Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf) (Cormack et al., 2009) | Two pages. The formula in `store/search.py` |
| Keyword ranking | [The Probabilistic Relevance Framework: BM25 and Beyond](https://www.staff.city.ac.uk/~sbrp622/papers/foundations_bm25_review.pdf) (Robertson and Zaragoza, 2009) | Where 1.2 and 0.75 come from |
| Long contexts | [Lost in the Middle](https://arxiv.org/abs/2307.03172) (Liu et al., 2023) | Why more context is not always better |
| Agents | [ReAct](https://arxiv.org/abs/2210.03629) (Yao et al., 2022) | The loop of thinking, acting and reading the result |
| Prompt injection | [Not what you've signed up for](https://arxiv.org/abs/2302.12173) (Greshake et al., 2023) | Orders hidden in data, the attack that `injection_eval.py` tries |
| Judging with models | [Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685) (Zheng et al., 2023) | The biases to know before you let a model grade |
| Vector index | [HNSW](https://arxiv.org/abs/1603.09320) (Malkov and Yashunin, 2016) | The index pgvector uses, and why it is approximate |

## Official documentation

- **Python:** [Tutorial](https://docs.python.org/3/tutorial/), [typing](https://docs.python.org/3/library/typing.html), [asyncio](https://docs.python.org/3/library/asyncio.html)
- **FastAPI:** [Tutorial](https://fastapi.tiangolo.com/tutorial/), [dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/), [lifespan](https://fastapi.tiangolo.com/advanced/events/)
- **Pydantic:** [Models](https://docs.pydantic.dev/latest/concepts/models/)
- **pytest:** [Fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html)
- **Postgres:** [Full-text search](https://www.postgresql.org/docs/current/textsearch.html), [SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE)
- **pgvector:** [README](https://github.com/pgvector/pgvector)
- **psycopg 3:** [Documentation](https://www.psycopg.org/psycopg3/docs/)
- **Playwright:** [Reporters](https://playwright.dev/docs/test-reporters), [fixtures](https://playwright.dev/docs/test-fixtures), [actionability](https://playwright.dev/docs/actionability)
- **Gemini:** [OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai), [pricing](https://ai.google.dev/gemini-api/docs/pricing)
- **Ollama:** [OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility)
- **Server-sent events:** [MDN](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events)

## Engineering guides

- Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents). Workflows and agents, and when the simpler one wins. The comparison in this project follows its terms.
- OWASP, [Top 10 for LLM applications](https://genai.owasp.org/llm-top-10/). A checklist for the security table in the architecture.
- trivago, [My 2 cents: stop staring at test logs](https://tech.trivago.com/post/2026-04-15-my-2-cents-ill-gladly-spend-them-to-stop-staring-at-test-logs). A team that uses a model for the same problem.

## The problem itself

- [Cost of Flaky Tests in Continuous Integration: An Industrial Case Study](https://portal.fis.tum.de/en/publications/cost-of-flaky-tests-in-continuous-integration-an-industrial-case-/) (2024)
