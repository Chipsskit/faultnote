# Architecture

## The whole picture

```mermaid
flowchart LR
  subgraph CI["Your CI"]
    PW["Playwright tests"] --> FX["Fixture: console, network"]
    FX --> RP["Reporter (TypeScript)"]
  end
  subgraph FN["FaultNote server (one Python process)"]
    API["FastAPI"]
    W["Worker"]
    AI["Triage: rules, model, checks"]
    EMB["Embedding model (local file)"]
  end
  WEB["React page"]
  DB[("Postgres + pgvector")]
  LLM["Any OpenAI-compatible model:<br/>Gemini, OpenAI, Ollama"]

  RP -- "POST /v1/runs" --> API
  WEB -- "JSON and event streams" --> API
  API --> DB
  API --> EMB
  W -- "takes jobs" --> DB
  W --> AI
  AI --> DB
  AI -- "HTTPS" --> LLM
```

It is one server and one database. That is a decision, not a shortcut: see [One process](#decisions-and-alternatives).

## The path of one failure

```mermaid
sequenceDiagram
  participant CI
  participant API
  participant DB as Postgres
  participant W as Worker
  participant M as Model
  participant P as Person (browser)

  CI->>API: POST /v1/runs
  API->>API: remove secrets, group, embed
  API->>DB: one transaction
  P->>API: POST /v1/groups/7/triages
  API->>DB: job "queued"
  API-->>P: 202, triage 11
  P->>API: GET /v1/triages/11/events (stays open)
  W->>DB: take the job (SKIP LOCKED)
  W->>DB: load the evidence, search similar failures
  W->>M: evidence and prompt
  M-->>W: cause and quotes
  W->>W: check every quote
  W->>DB: result and trace
  API-->>P: each step, then the result
  P->>API: PUT confirmed-cause
```

## Parts

| Part | Folder | Job |
| --- | --- | --- |
| Reporter | `reporter/` | Runs inside the tests. Sends one JSON file for each run |
| API | `backend/src/faultnote/api/` | Checks keys, sizes and shapes. Contains no SQL and no AI |
| Store | `backend/src/faultnote/store/` | Every SQL statement of the product |
| AI | `backend/src/faultnote/ai/` | Evidence, prompts, model client, tools, checks, search preparation |
| Worker | `backend/src/faultnote/worker.py` | Takes jobs from the database and explains them |
| Web | `web/` | The page for people |
| Lab | `lab/` | Two demo apps with planted faults |
| Evaluation | `backend/evals/` | Measures the search and the explanations |

The dependencies point in one direction: `api` and `worker` use `ai`, `ai` uses `store`, `store` uses `db`. Nothing in `store` knows that a model exists.

## API

Every `/v1` route except `/v1/config` and `/v1/evaluation` needs the header `X-API-Key`. The interactive description is at `/api-docs`.

| Route | What it does | Answers |
| --- | --- | --- |
| `POST /v1/runs` | Stores a run | 201 new, 200 already known, 413 too large, 422 not a run |
| `GET /v1/runs` | The newest runs with their counts | 200 |
| `GET /v1/runs/{id}` | One run with its failure groups | 200, 404 |
| `GET /v1/groups/{id}` | One failure with all evidence | 200, 404 |
| `POST /v1/groups/{id}/triages` | Starts an explanation | 202, 404, 429 daily limit |
| `GET /v1/triages/{id}` | State, result and trace | 200, 404 |
| `GET /v1/triages/{id}/events` | The same, live, as server-sent events | 200, 404 |
| `PUT /v1/groups/{id}/confirmed-cause` | A person confirms or corrects | 204, 404, 422 |
| `GET /v1/docs/search` | Search in the Playwright docs | 200, 422 |
| `POST /v1/docs/ask` | A streamed answer with sources | 200, 429 |
| `GET /v1/stats` | Agreement, time, tokens, cost | 200 |
| `GET /v1/evaluation` | The measured report | 200, 404 |
| `GET /healthz` | Is the server up, does the database answer | 200 |

Three choices worth knowing:

- **202 for starting.** A model needs seconds. A request that hangs that long will time out somewhere on the way. 202 means "accepted, not finished", and the event stream brings the rest.
- **404 for other teams' data.** 403 would confirm that the thing exists.
- **`fetch` instead of `EventSource` in the browser.** `EventSource` cannot send headers, and a key in the address ends up in logs.

## Database

```mermaid
erDiagram
  projects ||--o{ runs : has
  projects ||--o{ questions : asks
  runs ||--o{ test_results : contains
  runs ||--o{ failure_groups : "is grouped into"
  test_results ||--o| failures : "has details in"
  failure_groups ||--o{ failures : collects
  failure_groups ||--o{ triages : "is explained by"
  triages ||--o{ steps : "is traced by"

  projects { text api_key_hash "never the key" }
  runs { text ci_run_id "unique in a project" }
  test_results { text status "passed ones too" }
  failure_groups { vector embedding "384 numbers" text confirmed_cause "only from a person" }
  triages { text state "also the job queue" jsonb evidence }
  steps { int input_tokens numeric cost_usd }
  doc_chunks { text content vector embedding }
```

The full schema with a comment on every decision is [`001_init.sql`](../backend/migrations/001_init.sql). The decisions behind it:

1. **`UNIQUE (project_id, ci_run_id)`** makes uploads safe to repeat. A check in Python would leave a gap between looking and inserting. [A test](../backend/tests/test_store.py) sends the same run four times at once.
2. **Passed tests are stored too.** "Failed 2 of the last 8 runs" needs the 6 passes.
3. **`confirmed_cause` is separate from the model's `cause`.** If the model's own guesses became memory, one mistake would teach the next.
4. **`CHECK` rules refuse impossible rows**, for example a finished explanation without a cause.
5. **The keyword index is a generated column.** Postgres keeps it in step with the text, so our code cannot forget to.

Migrations are plain SQL files that run once, in order, at start-up. An advisory lock keeps two servers from running them at the same time.

## The job queue

The `triages` table is also the queue. A worker takes a job with one statement:

```sql
UPDATE triages SET state = 'running', attempts = attempts + 1, started_at = now()
WHERE id = (SELECT id FROM triages WHERE state = 'queued' ... FOR UPDATE SKIP LOCKED LIMIT 1)
RETURNING id, group_id, attempts
```

`FOR UPDATE` locks the row. `SKIP LOCKED` makes a second worker take the next row instead of waiting. If a server dies in the middle, the row stays `running`, and after five minutes another worker takes it over. After three crashes the job is marked as failed.

## Security

| What could go wrong | What FaultNote does |
| --- | --- |
| A password or token appears in a log | [`redact()`](../backend/src/faultnote/text.py) removes it before anything is stored or sent |
| Text on the page gives the model orders (prompt injection) | Tools only read. Our code, not the model, sets the project. The answer has a fixed shape, its quotes are checked, and a person confirms. [Measured, not solved](05-evaluation.md#orders-hidden-in-the-page) |
| One team reads another team's data | Every query filters by project. [One test](../backend/tests/test_api.py) tries every route with a foreign key |
| The model invents evidence | Only quotes that stand word for word in the evidence are kept |
| Text from a log runs as a script in the browser | React escapes it, and a content policy lets the browser run only our own scripts |
| Somebody runs up the bill of the public demo | A daily limit for each project, a size limit, a step limit, a limit on output tokens |
| Keys leak | `.env` is ignored by Git. The database holds only a hash of each API key |
| A provider trains on private data | The model is your choice. With Ollama nothing leaves your computer |

What is missing for a real company: single sign-on, rights within a project, deleting data after a set time, an audit log.

## Deployment

```mermaid
flowchart LR
  B["Browser"] --> R["Render: one Docker container<br/>API, worker and web page"]
  R --> N[("Neon: Postgres + pgvector")]
  R --> G["Model provider"]
  GH["GitHub Actions"] -. "tests every push" .-> R
```

The same container serves the API and the built React page, so there is one address, one certificate and no CORS setup. [Setup and deployment](06-setup-and-deployment.md) has the steps.

## Decisions and alternatives

| Question | Decision | Why | Instead of |
| --- | --- | --- | --- |
| Vector database | pgvector in the same Postgres | A few thousand vectors, and every search also filters by project and confirmed cause. One system, one transaction, one backup | Pinecone, Qdrant: worth it with many millions of vectors |
| Vector index | None yet | Comparing 563 vectors takes a few milliseconds, and exact search misses nothing | HNSW: add it when a collection reaches tens of thousands |
| Keyword ranking | BM25, written in SQL | Postgres' own ranking ignores how rare a word is. [Measured](05-evaluation.md#search) | An extension or Elasticsearch |
| Agent framework | An own loop of about 40 lines | Every message is visible and testable | LangGraph: right when runs must pause for days, branch, or resume |
| Default method | Rules, then one model call | [Behind the rules](05-evaluation.md#results-naming-the-cause), the agent solved one fault more of 20, and read eight times the tokens | The agent is built in, one setting away. To be decided again with a stronger model |
| Model client | One small client for the OpenAI format | Gemini, OpenAI, Groq, Ollama and llama.cpp all speak it | One SDK for each provider, or LiteLLM |
| Embeddings | A 23 MB model inside the server | No key, no cost, no failure logs sent to anyone | An embedding API: better quality, a second thing that can fail |
| Background work | A table as queue | Survives a restart and needs no new system | FastAPI's background tasks lose jobs on a restart. Celery and Redis fit several servers |
| Database access | Plain SQL with psycopg | The hard parts are SQL anyway: vectors, BM25, locks | An ORM |
| Live updates | Server-sent events | One direction is enough, over plain HTTP | WebSockets |
| Live events in the server | Looks into the database every 0.3 seconds | Works with any number of servers and with Neon's connection pooler | `LISTEN/NOTIFY`: quicker, needs a direct connection |
| State in React | TanStack Query | Nearly all state is server state | Redux |

### One process

The API and the worker run in one process, as two tasks. Both spend their time waiting, for the database or the model, and `async` code waits for many things at once. The embedding model does block a CPU core, so it runs in a thread.

**What breaks first when it grows:** embedding many uploads on one CPU. The next steps, in order: start the worker as its own process (it already talks to the API only through the database), add workers, then add an HNSW index.
