# AI deep dive

How each AI part works, why it is built this way, and what else was considered. Every number here was measured in this repository. [Evaluation](05-evaluation.md) has the full tables.

1. [Why the error text is not enough](#why-the-error-text-is-not-enough)
2. [Rules first](#rules-first)
3. [Evidence: building the context](#evidence-building-the-context)
4. [Prompts](#prompts)
5. [Structured output](#structured-output)
6. [Checked quotes](#checked-quotes)
7. [Workflow or agent](#workflow-or-agent)
8. [Embeddings](#embeddings)
9. [Cutting the docs into pieces](#cutting-the-docs-into-pieces)
10. [Hybrid search](#hybrid-search)
11. [Memory](#memory)
12. [Answers with sources](#answers-with-sources)
13. [The model client](#the-model-client)
14. [Choosing a model](#choosing-a-model)
15. [Cost and speed](#cost-and-speed)

## Why the error text is not enough

The lab's 36 faults gave 83 failed or flaky tests with 31 different error texts. **10 of those texts came from more than one cause.** So a system that reads only the error has a ceiling, however good its model is. It needs evidence: what the page showed, which calls were still open, what the commit changed.

This is the reason for the whole design. FaultNote is mostly a system that fetches the right evidence. The model is one step in it.

## Rules first

[`rules.py`](../backend/src/faultnote/ai/rules.py)

Some answers need no reading. The browser could not connect. The server answered 500. A request was still open when the test gave up. `verdict_from_signals()` checks these signs in a fixed order and answers at once, for free, and the same way every time.

Only the rest goes to the model: "the page says ₹550 and the test expects ₹500, is that a bug or a new price?" That question needs somebody to read a commit message and a page. Rules cannot do that. Language models can.

The order matters. A database that is down also causes slow pages and crashes, so "a service answered 503" is checked before "a request is still open".

The rules have two more jobs. They answer when no model is set up, and they are the **baseline** in the evaluation. A model that cannot beat twenty lines of `if` is not worth its cost.

## Evidence: building the context

[`evidence.py`](../backend/src/faultnote/ai/evidence.py)

The model gets nine kinds of evidence: error, test code, page, network, console, commit, the rest of the run, the history of the test, and similar confirmed failures. Four ideas shape them.

**Facts instead of raw data.** The database holds `{"status": null, "duration_ms": 1522}`. The model reads `POST /api/orders -> no answer yet after 1522 ms, when the test stopped`. That is shorter, and it says what the null means.

**Labels.** Each item stands in a box with an id: `<evidence id="network"> … </evidence>`. The model must name the id when it quotes. Text inside a box cannot close it, because `as_prompt()` breaks closing tags.

**A budget.** A context window is a limit, and long contexts also cost money, take time, and [hide facts in the middle](https://arxiv.org/abs/2307.03172). `fit_budget()` cuts the longest item, usually the page, until the total fits into 9,000 characters. Short facts stay whole. The cut is made in the middle, since the start and the end of a log say the most.

**Order.** The error comes first and hints come last.

A token is a piece of a word, about four characters of English on average. Budgets here count characters, because that works for every model without its tokenizer. The real token count comes back with each answer and is stored.

## Prompts

[`prompts/`](../backend/prompts)

Prompts are files, in one folder for each version. Every explanation stores the version it used, so an answer from last month can still be understood.

- **v1** is what most people write first: a role, a list of causes, "support your answer with quotes".
- **v2** defines each cause with typical signs, gives an order for thinking, says that commit messages are hints and not proof, and limits quotes to one line.

The definitions use only signs that also occur in the development app. Signs seen only in the held-out app would leak its answers into the prompt.

The system message holds the rules. The user message holds the evidence. Models are trained to give the system message more weight, which helps a little against orders hidden in the evidence. It is no guarantee.

`temperature` is 0. For each token, the model then takes the most likely choice, so the same evidence usually gives the same answer. Writing a poem needs variety. Naming a cause does not.

## Structured output

[`Verdict` in `models.py`](../backend/src/faultnote/models.py)

One Pydantic class does three jobs: its JSON schema tells the model what to write, the server of the model uses it to allow only fitting tokens, and Pydantic checks what comes back.

```python
class Verdict(BaseModel):
    evidence: list[Quote]
    summary: str
    cause: Cause
    next_step: str
```

**The order of the fields matters.** A model writes from left to right and cannot go back. With `cause` first, it would name a cause and then look for reasons. With `evidence` first, it collects facts and then decides.

When the answer still does not fit, `parse_verdict()` raises an error with a readable reason. The workflow sends it back once: "That is not valid. The JSON is broken." After a second failure, the case goes to a person.

## Checked quotes

[`checks.py`](../backend/src/faultnote/ai/checks.py)

A model can invent evidence and sound sure. So each quote is searched in the evidence, word for word. Spacing, letter case and the kind of quote marks do not matter. Every word and every number does.

1. A quote that is not there is removed.
2. A quote with the wrong source gets the right one.
3. If no quote is left, the cause becomes "needs a person".
4. If the remaining quotes only repeat the error, a similar failure or the docs, the same happens. None of those show what happened in **this** run.

Rule 4 came from watching the small model. It named causes with great confidence and quoted `element(s) not found` as proof.

**What this proves and what it does not.** A checked quote exists. Whether it supports the conclusion is a second question, and code cannot answer it. That is why the quote is marked in yellow next to the answer: a person can judge it in seconds.

**Why no confidence score.** Models are poor at judging their own confidence, and a number like 0.87 looks measured when it is not. "Three real quotes" is something you can check.

## Workflow or agent

[`triage.py`](../backend/src/faultnote/ai/triage.py)

| | Workflow | Agent |
| --- | --- | --- |
| Who chooses the evidence | Our code: all of it | The model, step by step |
| Model calls | 1, or 2 after a format error | Up to 6 |
| Strong when | The needed facts are known in advance | The next question depends on the last answer |
| Weak when | There is too much evidence for one prompt | The model is small, or every second counts |

The agent is a loop:

```
messages = [rules, error and test code]
repeat at most 6 times:
    reply = model(messages, tools)
    for each tool the model asked for:
        run it, or explain what was wrong
        append the result to messages
    if it called submit_verdict: check the quotes and stop
```

**Tools.** Eight tools that only read, plus `submit_verdict`. Seven take no arguments. None takes a project or a test id: our code knows both, so an order hidden in a log cannot make a tool read another team's data.

**Four lessons from running it with a real model**, each with its own test:

- It asked for evidence **and** answered in the same turn, so it had not read anything. Such an answer is now refused: read first.
- It stopped using tools and talked instead, up to the last step. Now, after one turn without a tool, only `submit_verdict` is offered, and it must be called.
- It called tools that do not exist. The error text lists the real ones, and the model goes on.
- It wrote broken JSON into a tool call. The loop explained the mistake, but sent the broken text back as part of the conversation, and the server refused everything with status 500. Now `_readable()` replaces it first.

**Which one is better?** The workflow looked like the obvious choice: every failure has the same nine kinds of evidence, all of them fit into one prompt, and there is nothing to plan. With the tiny model, the agent won. It got 45% of the unseen faults right, the single call 15%. It seems to help a weak model to read one thing at a time.

Behind the rules, the difference shrinks to one fault in 20 (60% against 55%), and the agent reads eight times as many tokens. So the workflow stays the default until a stronger model has been measured, and the agent is one line in `.env`: `FAULTNOTE_TRIAGE_METHOD=agent`. The agent should also pay off with evidence that is too large to send at once, such as server logs or source code.

**Why not several agents.** They would talk about the same nine facts, with more calls and more ways to fail.

## Embeddings

[`embedder.py`](../backend/src/faultnote/ai/embedder.py), [`onnx_model.py`](../backend/src/faultnote/ai/onnx_model.py)

An embedding turns a text into a list of numbers, here 384, so that texts with similar meaning point in similar directions. "The button is missing" lands close to "element could not be found", although they share no important word.

The steps:

1. **Tokenize.** Text becomes token numbers. At most 256, as the authors of the model recommend.
2. **Run the model.** It returns one vector for every token.
3. **Mean pooling.** The average of the token vectors stands for the whole text. Padding is left out.
4. **Scale to length 1.** Then the dot product of two vectors is their cosine similarity.

The model is all-MiniLM-L6-v2 with 8-bit weights: 23 MB, a few milliseconds for a question, no key. A larger model would search better. This one is free, works offline, and never sends a failure log to anybody.

Two details that cost time:

- The tokenizer file carries its own limits: 128 tokens, always padded to 128. Used as it is, it silently ignores the second half of a long text.
- With 8-bit weights, a vector depends a little on what else is in the batch. The difference is small (similarity above 0.98 in [the test](../backend/tests/test_embedder.py)), but exact comparisons of vectors would fail.

## Cutting the docs into pieces

[`knowledge.py`](../backend/src/faultnote/ai/knowledge.py)

The docs are 36 pages, written for four programming languages. The cleaner keeps the JavaScript parts. Then the text is cut at headings, and long sections at paragraphs, into 563 pieces of at most about 1,200 characters. A piece repeats the last 200 characters of the one before, so a sentence at the border is not lost.

Each piece starts with its page and heading: `Timeouts > Set expect timeout in the config`. Many pieces are a bare code example. Without that line, nothing in them says what they are about.

| Piece size | In the top 5 | MRR |
| --- | --- | --- |
| 400 characters, 80 overlap | 93% | 0.78 |
| 1,200 characters, no overlap | 93% | 0.69 |
| **1,200 characters, 200 overlap** | **95%** | **0.76** |
| 2,400 characters, 200 overlap | 93% | 0.70 |

With 40 questions, one question is 2.5 points. So the sizes are close, and the middle one stays because its pieces hold enough text to answer from.

## Hybrid search

[`search.py`](../backend/src/faultnote/store/search.py)

Vectors find meaning. Keywords find exact names, such as `expect.poll`. Both together should be best. The first version was not:

| Search | First result | In the top 5 | MRR |
| --- | --- | --- | --- |
| Keywords, ranked by Postgres | 15% | 53% | 0.30 |
| Keywords, BM25 | 60% | 73% | 0.66 |
| Vectors | 65% | 93% | 0.76 |
| Both, equal weights | 60% | 88% | 0.72 |
| **Both, keywords count 0.2** | **65%** | **95%** | **0.76** |
| The same, then a reranker | 68% | 88% | 0.76 |

**Finding 1: Postgres does not know which words are rare.** `ts_rank_cd` counts how often the words of the question appear. In docs about tests, the word "test" is everywhere, so pages full of "test" won. BM25 weighs each word by how rare it is:

```
score = Σ rarity(word) · uses · 2.2 / (uses + 1.2 · (0.25 + 0.75 · length / average length))
rarity(word) = ln(1 + (texts − texts with the word + 0.5) / (texts with the word + 0.5))
```

It is written as SQL in `_RANKINGS`. Hits in the top 5 went from 53% to 73%.

**Finding 2: a weak list pulls a strong one down.** The two scores cannot be added, because they are on different scales. Reciprocal rank fusion uses only positions: each list gives a result `weight / (60 + position)`. With equal weights, hybrid search was worse than vectors alone, since keyword hits that share only common words rose to the top. With weight 0.2, chosen on one half of the questions, exact names still win and plain questions are left alone.

**Finding 3: the reranker did not pay.** A cross-encoder reads the question and each text together. It took about 1.9 seconds on two CPU cores instead of 44 milliseconds, moved the first place up a little and lost hits in the top 5. It stays in `evals/` as an experiment and out of the product.

**Is hybrid really better than vectors here?** 95% against 93% is one question of 40. That is noise. It stays because it costs almost nothing and protects against the case where someone searches for an exact name.

There is no vector index yet. Comparing a question with 563 vectors is exact and fast. An HNSW index is approximate and pays off with tens of thousands.

## Memory

FaultNote has one kind of memory: failures whose cause **a person** confirmed. When a new failure arrives, `similar_failures()` finds the three closest in the same project and shows them to the model, with cause and note.

The model's own answers are never memory. Otherwise one wrong answer would become the reason for the next.

Similarity is a hint, not proof, and the prompt says so. The check enforces it: an answer that quotes only a similar failure goes to a person.

What gets compared is not the bare error but its `signature()`: the cleaned error, console errors, and calls that failed or stayed open. Two timeouts look the same. A timeout with a 503 and a timeout with an open request do not.

## Answers with sources

[`ask.py`](../backend/src/faultnote/ai/ask.py)

This is the classic RAG path: embed the question, search, put the five best sections into the prompt, let the model answer with source numbers.

- The sources are sent to the browser first, before the model starts. The page is useful after 50 milliseconds.
- The answer is streamed. The total time is the same, but reading can start at once.
- Numbers that point to no source are reported, and the page warns about them.
- The prompt names one fixed sentence for "the docs do not answer this". A fixed sentence can be counted in the evaluation.

## The model client

[`llm.py`](../backend/src/faultnote/ai/llm.py)

One class, about 200 lines, for every server that speaks the OpenAI chat format.

| Situation | What happens |
| --- | --- |
| 429 or 5xx | Up to three tries with growing, slightly random pauses. `Retry-After` is respected |
| 401 or 400 | Fails at once. A wrong key will not get better |
| The main model stays away | The fallback model answers, and its name is stored |
| No answer at all | `ModelError`. The page shows the reason and offers another try |

The random part of the pause matters with many clients. Without it, all of them come back at the same moment.

"The same format" is only almost true. Two differences are handled here, both from the documentation and bug reports of others, not from an own run with Gemini:

- **Signed tool calls.** Gemini 3 signs each tool call in the field `extra_content`, and answers 400 when the next request comes without it. A client that keeps only the name and the arguments breaks in the second step of the agent. So `ToolCall` keeps the field and sends it back.
- **Schemas without pointers.** Pydantic writes nested types as `$ref`. Not every server follows these pointers, so `inline_refs()` puts the types in place first.

## Choosing a model

There is no best model, only one that is good enough for this task at a price you accept. The order of the questions:

1. **May the data leave the company?** If not, only a model on your own machine is left, for example through Ollama.
2. **Can it use a schema and tools?** Without a schema, answers have to be repaired. Without tools, there is no agent.
3. **Does it beat the rules on the test set?** `make eval` answers that in one table. Look at "wrong" first, then at "right", then at "quotes real".
4. **What does it cost, and how long does a person wait?** Between two models with the same score, take the cheaper one.

Only Qwen3 0.6B has been measured here, and it fails question 3. The settings file prepares two sensible next candidates: `qwen3:4b` for your own computer and `gemini-3.5-flash-lite` as a cheap hosted model. Both are untested in this project.

A model name is a setting, not a decision for life. Providers retire models, so the same table has to be made again before each change.

## Cost and speed

Every model call stores its tokens, its time, and its cost when the price is known. A page shows the totals.

What keeps the cost down, most effective first:

1. **Rules first.** Clear cases cost nothing.
2. **Groups.** Six tests on one dead server are one explanation.
3. **One call instead of a loop.**
4. **The evidence budget.**
5. **A daily limit** for each project.

Not done yet: reusing an answer when the same fingerprint appears in the next run, and prompt caching, which some providers offer for a long system message that never changes.
