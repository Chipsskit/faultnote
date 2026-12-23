# Codebase walkthrough

Read the code in the order of this page. It follows one failed test from the browser to the answer. Each part says what goes in, what comes out, and what to notice.

```
faultnote/
  reporter/            Playwright reporter and fixture (TypeScript)
  lab/                 two demo apps, their tests, 36 planted faults
  backend/
    migrations/        the database schema
    prompts/v1, v2/    prompts, one folder for each version
    knowledge/         Playwright docs, loaded into the search index
    models/            the embedding model
    src/faultnote/     the server
    evals/             the evaluation, its recordings and results
    tests/
  web/                 the React page
```

## 1. Collecting evidence: `reporter/`

| | |
| --- | --- |
| **In** | A running Playwright test |
| **Out** | One JSON file in the shape of [`types.ts`](../reporter/types.ts) |
| **Files** | [`fixture.ts`](../reporter/fixture.ts) listens to the page. [`index.ts`](../reporter/index.ts) writes and sends the run |

The fixture is `auto`, so it runs for every test without being named. It notes console errors and network calls, and attaches them **only when the test fails**. A call that never got an answer is kept with `status: null`. That one detail decides most timing cases.

`pageSnapshot()` takes only the page out of Playwright's `error-context` file. The rest of that file is a list of instructions for AI tools, and instructions do not belong in evidence.

`send()` catches every error. A reporting problem must never turn a green build red.

## 2. Receiving: `api/runs.py`, `models.py`

`upload_run()` reads the body with a size limit, checks its shape, and hands it to `services.ingest()`.

[`models.py`](../backend/src/faultnote/models.py) holds the Pydantic classes. `RunUpload.model_validate_json(body)` either returns an object with the right types or raises an error that lists what is wrong. TypeScript types disappear when the program runs. Pydantic checks are still there, which matters for data that comes from outside.

**Notice** `read_limited()`: it counts bytes while reading. A check of the `Content-Length` header would trust the sender.

## 3. Cleaning: `text.py`, `reports.py`

| Function | What it does |
| --- | --- |
| `redact()` | Replaces passwords, tokens, keys and email addresses |
| `normalize()` | Removes what changes from run to run: times, ports, retry counts |
| `fingerprint()` | A short hash of the normalized error. Equal errors get equal hashes |
| `compact_page()` | Drops element numbers and empty wrappers from the page snapshot |
| `signature()` | The text that similar-failure search compares: the error plus failed calls and console errors |
| `prepare()` | Runs all of this for a whole upload and forms the groups |

These are pure functions: text in, text out, no database. That is why [their tests](../backend/tests/test_text.py) need nothing and run in milliseconds.

## 4. Storing: `services.py`, `store/`, `db.py`

`Services.ingest()` first looks whether the run is known, then embeds, then opens **one transaction** for all rows. The slow part, embedding, happens before the transaction, so no lock waits for it.

[`store/`](../backend/src/faultnote/store) contains every SQL statement: `projects.py`, `runs.py`, `triages.py`, `questions.py`, `search.py`. Each function takes a connection as its first argument, so the caller decides what belongs to one transaction.

`migrate()` in [`db.py`](../backend/src/faultnote/db.py) runs new files from `migrations/` once, in order.

## 5. Vectors: `ai/onnx_model.py`, `ai/embedder.py`

`OnnxModel.run()` turns texts into token numbers, runs the model, and returns one vector for each token. `MiniLmEmbedder._embed_batch()` averages the token vectors (mean pooling, padding left out) and scales the result to length 1.

**Notice** `class Embedder(Protocol)`: it only says "has a method `embed`". The real model and the stand-in of the tests both fit without inheriting from anything.

## 6. The knowledge base: `ai/knowledge.py`

`clean_markdown()` keeps the JavaScript parts of docs written for four languages. `chunk_page()` cuts at headings, then at paragraphs, never inside a code example. Each piece starts with its page and heading, because "Use this option to …" means nothing alone.

## 7. Searching: `store/search.py`

One SQL statement does four things: rank by meaning (`by_vector`), rank by words (`bm25`), merge both by position (`score`), return the best. Read the comments in `_RANKINGS`, then compare with the formula in [the deep dive](03-ai-deep-dive.md#hybrid-search).

`similar_failures()` uses the same ranking on another set of rows: confirmed failures of the same project.

## 8. Explaining: `ai/`

| File | Job |
| --- | --- |
| [`evidence.py`](../backend/src/faultnote/ai/evidence.py) | `load_case()` reads everything about a failure. `describe()` writes it as short facts. `fit_budget()` cuts the longest item until all fits. `as_prompt()` puts each item into a labelled box |
| [`rules.py`](../backend/src/faultnote/ai/rules.py) | Clear signs without a model: a dead server, status 500, a request still open |
| [`prompts.py`](../backend/src/faultnote/ai/prompts.py) | Loads a prompt file by version |
| [`llm.py`](../backend/src/faultnote/ai/llm.py) | The model client: retries, fallback, tokens, cost, streaming |
| [`tools.py`](../backend/src/faultnote/ai/tools.py) | The agent's eight read-only tools and `submit_verdict` |
| [`triage.py`](../backend/src/faultnote/ai/triage.py) | Puts it together: rules, then workflow or agent, then checks |
| [`checks.py`](../backend/src/faultnote/ai/checks.py) | Removes quotes that do not exist. Turns answers without proof into questions |
| [`ask.py`](../backend/src/faultnote/ai/ask.py) | Questions about the docs: search, stream, check the source numbers |

Start with `Triage.explain()`. It is the shortest summary of the product.

## 9. Working in the background: `worker.py`

`run_forever()` takes one job after another and sleeps when there is none. `wake()` ends the sleep early. `run_one()` handles three endings: an answer, a model that stays away (the job fails with a reason), and a crash (the job is tried again, three times at most).

Each step is saved the moment it happens. That is what the page shows live.

## 10. Showing: `api/triages.py`, `web/`

`follow_triage()` is a generator: it yields each new step as an event and ends after the result. The browser reads it in [`sse.ts`](../web/src/lib/sse.ts), which has one hard part: a piece from the network can end in the middle of an event.

| File in `web/src` | Job |
| --- | --- |
| `App.tsx` | Key, routes, page frame |
| `lib/api.ts`, `lib/types.ts` | Typed API client |
| `lib/useTriage.ts` | Starts an explanation, follows it, reconnects after a break |
| `lib/quotes.ts` | Finds quotes in the evidence, with the same rules as the server |
| `components/EvidenceList.tsx` | Evidence with yellow marks, the deciding items first |
| `pages/FailurePage.tsx` | The main screen |

There is no Redux here. Nearly everything on the page is server data, and TanStack Query already caches and refreshes it.

## 11. Measuring: `evals/`

| File | Job |
| --- | --- |
| `dataset.py` | Loads the planted faults the way a team's runs would arrive |
| `recorder.py` | Saves every model answer under a hash of the request, so a repeat is free |
| `triage_eval.py`, `retrieval_eval.py`, `ask_eval.py`, `injection_eval.py` | The four measurements |
| `scoring.py` | Right, wrong, asked, recall, MRR, intervals |
| `run.py` | The commands, and `gate`, the prompt regression test for CI |

## 12. The lab: `lab/`

[`faults.mjs`](../lab/faults.mjs) is the answer key. Each fault has a switch in one of the two apps, a commit message, and its true cause. `generate.mjs` plants one fault at a time, runs the real tests in a real browser, and saves the upload. The switch, the cause and the reason never leave that file.

## Where to change what

| You want to | Change |
| --- | --- |
| Add a kind of evidence | `types.ts`, `fixture.ts`, `models.py`, a migration, one writer in `evidence.py` |
| Try a new prompt | A folder `prompts/v3`, `FAULTNOTE_PROMPT_VERSION=v3`, then `make eval` |
| Use another model | Three lines in `.env` |
| Add a tool for the agent | One entry in `TOOLS` in `tools.py` |
| Add a table column | A new file in `migrations/`. Never edit an old one |
