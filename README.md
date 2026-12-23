# FaultNote

**A Playwright test failed. Is it a bug, an outdated test, a slow page or a broken environment?** FaultNote collects the evidence, names the cause, and quotes the words it is based on. When the evidence is thin, it asks a person.

![A failure explained by FaultNote. The quoted evidence is marked in the network calls.](docs/screenshots/failure.png)

**[Try the live demo](https://faultnote.onrender.com)**. It runs on a free server that sleeps when nobody visits, so the first page can take about a minute.

## Why

`Timeout 1500ms exceeded` can mean any of the four. In this repository's test lab, 10 of 31 different error texts came from more than one cause. So somebody opens the trace, the network calls and the commit, for every failure, every morning.

I built Playwright automation for a bank's internal apps. Slow environments made tests fail for reasons that had nothing to do with the code, and the error did not say so. FaultNote takes that first look.

## How it works

```mermaid
flowchart LR
    PW["Playwright<br/>+ reporter"] -->|"page, console, network"| API["FastAPI"]
    API --> DB[("Postgres<br/>+ pgvector")]
    DB --> W["Worker"]
    W --> R{"Clear signs?"}
    R -->|yes| V["Cause + quotes"]
    R -->|no| M["Model"] --> C["Check every quote"] --> V
    V -->|live| UI["React page"]
    UI -->|"a person confirms"| DB
```

1. A reporter records the page, the console and the network when a test fails.
2. The server removes secrets, groups equal failures, and finds similar ones whose cause a person has confirmed.
3. Clear signs, such as a server that answers 500, are explained by rules. The rest goes to a language model.
4. Every quote of the model is searched in the evidence, word for word. Without a real quote, the answer becomes "needs a person".
5. A person confirms or corrects the cause. That becomes memory for the next failure.

## How good is it?

I broke two small apps on purpose, 36 times, so the true causes are known. Rules and prompts were built on one app and tested on the other.

<!-- evaluation: written by `make eval` -->

20 faults in the app that nothing was tuned on, measured on 23 December 2026:

| Method | Right | Asked a person | Wrong |
| --- | --- | --- | --- |
| Rules on the error text | 50% | 0% | 50% |
| Rules on all evidence | 80% | 0% | 20% |
| Rules on clear signs, else ask | 55% | 45% | 0% |
| Model, error text only (qwen3-0.6b) | 10% | 90% | 0% |
| Model, all evidence, second prompt (qwen3-0.6b) | 15% | 70% | 15% |
| Agent that picks its evidence (qwen3-0.6b) | 45% | 45% | 10% |
| Rules first, then the model (qwen3-0.6b) | 55% | 30% | 15% |
| Rules first, then the agent (qwen3-0.6b) | 60% | 30% | 10% |

Qwen3 0.6B is one of the smallest models that can use tools. Its numbers show what the rules and checks do for a weak model, not what a good model can do.

<!-- end of evaluation -->

**What the numbers show.**

- Collecting evidence matters most. The same kind of rules got from 50% to 80% with it.
- Rules that answer only on clear signs were never wrong on any of the 36 faults.
- A model has to earn its place behind such rules. The tiny one hardly does: of the 9 hard cases they left, it solved none in one call, and one as an agent. `make eval` shows how yours does.

The faults and the rules come from the same author, so faults from somebody else would be a harder test.

![The results page: one bar for each method, split into right, asked a person, and wrong.](docs/screenshots/quality.png)

More: [how it was measured and where it fails](docs/05-evaluation.md).

## Try it

You need [uv](https://docs.astral.sh/uv/), Node 22 or newer, and Docker.

```bash
make setup      # installs everything and creates .env
make db         # starts Postgres
make prepare    # tables, docs, demo project
make build
make run        # http://localhost:8000
```

Click **Open the demo**. It works without a key: rules answer, and the page says so. To add a model, put Ollama (free, local) or Gemini into `.env`. [Setup and deployment](docs/06-setup-and-deployment.md) explains both, and every setting.

## Built with

| Part | Tools |
| --- | --- |
| Backend | Python, FastAPI, Pydantic, psycopg |
| Data | Postgres, pgvector, BM25 written in SQL |
| AI | Any server with the OpenAI format, MiniLM embeddings inside the server, own agent loop with eight read-only tools |
| Page | React, TypeScript, TanStack Query, plain CSS |
| Tests | pytest, Vitest, Playwright, axe |
| Delivery | Docker, GitHub Actions |

## Tests

```bash
make check      # lint, types, backend and component tests
make e2e        # browser tests with accessibility checks
make gate       # replays recorded model answers and fails when a change made them worse
make eval       # measures everything again with your own model
```

160 backend, 26 component and 41 browser tests. To see whether they notice anything, 16 bugs were planted in the backend, and each made a test fail. The [quality report](docs/07-quality-report.md) lists what was checked and what was not.

## Read more

| | |
| --- | --- |
| [Product](docs/01-product.md) | The problem, the users, what is left out on purpose |
| [Architecture](docs/02-architecture.md) | Diagrams, database, API, security, failures |
| [AI deep dive](docs/03-ai-deep-dive.md) | Each AI part, why it is built this way, and what else was tried |
| [Codebase walkthrough](docs/04-codebase-walkthrough.md) | One failure, followed through every file |
| [Evaluation](docs/05-evaluation.md) | Data, method, results, weak points |
| [Setup and deployment](docs/06-setup-and-deployment.md) | Local, models, Render and Neon |
| [Quality report](docs/07-quality-report.md) | What was checked, what was not, known limits |
| [References](docs/08-references.md) | Papers and official docs |

## About the numbers

Every score comes from a real run in this repository, and `make gate` repeats them. It is a portfolio project. No team uses it in production.

MIT License. The Playwright docs in `backend/knowledge/` belong to Microsoft (Apache 2.0), see the [notice](backend/knowledge/playwright/NOTICE.md).
