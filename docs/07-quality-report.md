# Quality report

What was checked, how, and what was not. State of 23 December 2026.

## Checked by running it

| Area | Check | Result |
| --- | --- | --- |
| Backend | 160 tests with a real Postgres, 98% of the lines and branches covered | All pass |
| Page | 26 component tests, 90% of the statements covered | All pass |
| Browser | 41 browser tests against the real server, with a stand-in for the model | All pass |
| Accessibility | axe on five screens, light and dark, desktop and phone | No violations found. axe finds only a part of all problems |
| Do the tests notice bugs? | 16 bugs were planted in the backend, one after another | All 16 made a test fail. For three of them, the test was added after a first round had missed them |
| Types and style | mypy in strict mode, Ruff, TypeScript in strict mode, oxlint | Clean |
| Clean copy | A fresh clone was installed, filled, built, started and opened | Works. Docker was replaced by a local Postgres |
| Secrets | The history was searched for keys and passwords | Nothing found, apart from the local database password and planted fakes in tests |
| GitHub Actions | Every push to `main` runs the tests and builds the Docker image, which Render then runs | Passes |
| Live address | The [demo](https://faultnote.onrender.com) was opened and explained a planted failure with Gemini | Right cause, with quotes found in the evidence |
| AI quality | Five parts of the evaluation with a real model | [Results](05-evaluation.md) |

## Not checked

| What | Why | How you check it |
| --- | --- | --- |
| Quality with a strong model | The scores come from Qwen3 0.6B. The live demo uses Gemini, whose answers have not been measured yet | Fill in `.env`, then `make eval` |
| Ollama as a server | It documents the format this client uses, and the client was run against llama.cpp and Gemini, which speak it too | One explanation in the page is enough |
| Safari and Firefox | Only Chromium was available | Open the page in both |
| Many users at once | No load test was made | Start with `hey` or `k6` on `POST /v1/runs` |

## Known limits

- **One project key for a whole team.** There are no users, so the log cannot say who confirmed a cause.
- **Patterns remove secrets**, and patterns miss some.
- **A worker that is slow, not dead,** can lose its job to another one after five minutes. Both then do the same work. No data gets wrong, but it costs twice.
- **Playwright only**, and the console and network calls need the fixture. Without it, the evidence is much thinner.
- **The demo is shared.** Everyone who opens it sees the same project. It has a daily limit, and nothing private belongs in it.

## Decisions worth questioning

| Decision | What speaks against it | When to change it |
| --- | --- | --- |
| Queue in Postgres | Polls once a second, not made for thousands of jobs a second | When jobs wait although workers are free |
| Worker inside the API process | A crash takes both down | With the second server |
| Embeddings on the CPU of the server | Uploads get slow on a tiny machine | When uploads take longer than a second |
| No vector index | The search reads every vector | At some ten thousand |
| Plain CSS, no component library | More to write for each new part | When several people build the page |
| Rules come first | The rules were written by the author of the faults | When faults from others show that they misjudge |
