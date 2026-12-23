# Setup and deployment

## On your computer

You need [uv](https://docs.astral.sh/uv/), Node 22 or newer, and Postgres with pgvector. Docker is the easiest way to get the last one.

```bash
make setup      # installs everything and creates .env
make db         # starts Postgres in Docker
make prepare    # tables, docs, demo project (about 30 seconds)
make build
make run        # http://localhost:8000
```

Click **Open the demo**. Without a model, FaultNote answers with its rules and says so.

**No Docker?** Two other ways to get the database:

- Homebrew: `brew install postgresql@17 pgvector && brew services start postgresql@17`, then create the user and the database from `docker-compose.yml`.
- [Neon](https://neon.com): create a free project and put its connection string into `.env`. pgvector is included.

## Add a model

Edit `.env`. Nothing else changes.

| | Ollama | Gemini |
| --- | --- | --- |
| Costs | Nothing | A free tier with daily limits |
| Your data | Stays on your computer | Google may use free-tier requests to improve its products |
| Steps | `ollama pull qwen3:4b`, then uncomment the Ollama lines | Create a key in [AI Studio](https://aistudio.google.com/apikey), then fill in the Gemini lines |

Never send logs or code of an employer to a free tier.

## Your own tests

1. Create a project: `cd backend && uv run faultnote project "My team"`. The key is shown once. Running the command again gives the project a new key.
2. Add the reporter to `playwright.config.ts`:

   ```ts
   reporter: [['list'], ['./reporter/index.ts', { url: process.env.FAULTNOTE_URL, apiKey: process.env.FAULTNOTE_KEY }]],
   ```

3. In your tests, import `test` from the fixture instead of from Playwright. It adds the console and the network calls.

   ```ts
   import { expect, test } from './reporter/fixture'
   ```

The reporter is not on npm yet, so copy the `reporter/` folder.

## Settings

| Variable (all start with `FAULTNOTE_`) | Default | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | the database from Docker | |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | empty | The model. Empty means rules only |
| `LLM_FALLBACK_MODEL` | empty | Used when the first model stays unavailable |
| `LLM_INPUT_PRICE`, `LLM_OUTPUT_PRICE` | empty | Dollars per million tokens, for the cost display |
| `LLM_EXTRA_BODY` | `{}` | JSON that is added to every request, for options of one provider |
| `LLM_MAX_OUTPUT_TOKENS` | 4000 | The upper limit for one answer, thinking included |
| `RULES_FIRST` | true | Clear signs are answered without the model |
| `TRIAGE_METHOD` | workflow | `workflow` or `agent` |
| `PROMPT_VERSION` | v2 | A folder in `backend/prompts/` |
| `EVIDENCE_BUDGET_CHARS` | 9000 | About 2,500 tokens |
| `WORKERS` | 1 | Explanations at the same time |
| `DEMO` | false | Shows the demo button |

## Tests

```bash
make check      # lint, types, Python tests, component tests
make e2e        # browser tests against the real server with a stand-in model
make gate       # replays recorded model answers, fails when a change made them worse
```

The database tests use `faultnote_test`, which Docker creates for you. With another database, set `FAULTNOTE_TEST_DATABASE_URL`. **The tests empty that database.**

## Put it online

One container at [Render](https://render.com), one database at [Neon](https://neon.com). Both have free plans.

1. **Database.** Create a Neon project in Singapore. Copy the connection string.
2. **Fill it from your computer.** The free server is too slow to embed the docs.

   ```bash
   cd backend
   FAULTNOTE_DATABASE_URL='<neon string>' FAULTNOTE_DEMO=true uv run faultnote prepare
   ```

3. **Server.** In Render choose **New > Blueprint** and your repository. It reads `render.yaml` and asks for the database and the model. Enter the key there and nowhere else.
4. **Check it yourself**, in a private window:
   - `/healthz` answers `{"status":"ok"}`
   - the demo opens, and one failure can be explained
   - a question to the docs is answered with sources
   - `git log -p | grep -iE 'api[_-]?key *= *[A-Za-z0-9]{20}'` finds nothing
5. Put the address into the README.

**Limits of the free plans.** The server needs about 160 MB of memory, which fits into the 512 MB of the free plan. Render puts a free server to sleep after 15 minutes without visitors, and the next visitor waits about a minute. Say so next to the link. The demo project allows 100 model uses a day, then answers "Try again tomorrow".

## When something is wrong

| You see | Reason |
| --- | --- |
| `pool initialization incomplete` | The database is not running, or `DATABASE_URL` is wrong |
| `extension "vector" is not available` | This Postgres has no pgvector |
| "Rules only, no model" at the top of the page | `LLM_BASE_URL` or `LLM_MODEL` is empty |
| `The model server answered 401` | The key is wrong |
| `The model server answered 429` | The free limit is used up. FaultNote has already tried three times |
| The page is empty | Run `make build` |
