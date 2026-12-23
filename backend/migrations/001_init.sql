-- FaultNote's first schema. `faultnote migrate` runs each file once, in order.
CREATE EXTENSION IF NOT EXISTS vector;

-- One team. Everything a team uploads belongs to its project.
CREATE TABLE projects (
    id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name               text NOT NULL UNIQUE,
    api_key_hash       text NOT NULL UNIQUE,            -- never the key itself
    daily_model_limit  integer NOT NULL DEFAULT 50 CHECK (daily_model_limit >= 0),
    created_at         timestamptz NOT NULL DEFAULT now()
);

-- One CI run. CI retries uploads, so the pair (project, CI run) must be unique.
CREATE TABLE runs (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id      bigint NOT NULL REFERENCES projects ON DELETE CASCADE,
    ci_run_id       text NOT NULL,
    branch          text NOT NULL,
    commit_sha      text NOT NULL,
    commit_message  text NOT NULL,
    changed_files   text[] NOT NULL DEFAULT '{}',
    started_at      timestamptz NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (project_id, ci_run_id)
);
CREATE INDEX runs_newest ON runs (project_id, started_at DESC);

-- Every test of a run, passed ones too: "failed 2 of the last 8 runs" needs the 6 passes.
CREATE TABLE test_results (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id       bigint NOT NULL REFERENCES runs ON DELETE CASCADE,
    test_key     text NOT NULL,
    title        text NOT NULL,
    status       text NOT NULL CHECK (status IN ('passed', 'failed', 'flaky', 'skipped')),
    duration_ms  integer NOT NULL CHECK (duration_ms >= 0),
    retries      integer NOT NULL DEFAULT 0 CHECK (retries >= 0),
    UNIQUE (run_id, test_key)
);
CREATE INDEX test_results_history ON test_results (test_key, run_id);

-- Failures of one run that look the same. People and the model work on groups, not on single failures.
CREATE TABLE failure_groups (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id           bigint NOT NULL REFERENCES runs ON DELETE CASCADE,
    fingerprint      text NOT NULL,
    title            text NOT NULL,
    signature        text NOT NULL,                      -- the cleaned text we search and embed
    embedding        vector(384) NOT NULL,
    words            tsvector GENERATED ALWAYS AS (to_tsvector('english', signature)) STORED,
    -- Only a person fills these. A model's own guess never becomes memory for the next guess.
    confirmed_cause  text CHECK (confirmed_cause IN ('product_bug', 'test_bug', 'timing', 'environment')),
    confirmed_note   text NOT NULL DEFAULT '',
    confirmed_at     timestamptz,
    CHECK ((confirmed_cause IS NULL) = (confirmed_at IS NULL)),
    UNIQUE (run_id, fingerprint)
);
CREATE INDEX failure_groups_words ON failure_groups USING gin (words);

-- What we know about one failed or flaky test.
CREATE TABLE failures (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    test_result_id  bigint NOT NULL UNIQUE REFERENCES test_results ON DELETE CASCADE,
    group_id        bigint NOT NULL REFERENCES failure_groups ON DELETE CASCADE,
    message         text NOT NULL,
    snippet         text NOT NULL,
    page_snapshot   text NOT NULL,
    console         jsonb NOT NULL DEFAULT '[]',
    requests        jsonb NOT NULL DEFAULT '[]'
);
CREATE INDEX failures_group ON failures (group_id);

-- One attempt to explain one group. This table is also the job queue.
CREATE TABLE triages (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    group_id        bigint NOT NULL REFERENCES failure_groups ON DELETE CASCADE,
    state           text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued', 'running', 'done', 'failed')),
    attempts        integer NOT NULL DEFAULT 0,
    method          text CHECK (method IN ('rule', 'workflow', 'agent')),
    model           text,
    prompt_version  text,
    cause           text CHECK (cause IN ('product_bug', 'test_bug', 'timing', 'environment', 'needs_human')),
    summary         text,
    next_step       text,
    evidence        jsonb NOT NULL DEFAULT '[]',          -- quotes that were found word for word
    notes           jsonb NOT NULL DEFAULT '[]',          -- what the checks changed, and why
    error           text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    started_at      timestamptz,
    finished_at     timestamptz,
    CHECK (state <> 'done' OR (cause IS NOT NULL AND method IS NOT NULL AND finished_at IS NOT NULL))
);
CREATE INDEX triages_queue ON triages (created_at) WHERE state IN ('queued', 'running');
CREATE INDEX triages_group ON triages (group_id, id DESC);

-- The trace: one row for each model call, tool call or check inside a triage.
CREATE TABLE steps (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    triage_id      bigint NOT NULL REFERENCES triages ON DELETE CASCADE,
    kind           text NOT NULL CHECK (kind IN ('evidence', 'rule', 'model', 'tool', 'check')),
    name           text NOT NULL,
    detail         text NOT NULL DEFAULT '',
    input_tokens   integer,
    output_tokens  integer,
    cost_usd       numeric(12, 8),
    latency_ms     integer NOT NULL DEFAULT 0,
    error          text,
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX steps_triage ON steps (triage_id, id);

-- The knowledge base: Playwright's documentation in pieces. Shared by all projects.
CREATE TABLE doc_chunks (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    collection   text NOT NULL,                           -- lets an experiment sit beside the live set
    page         text NOT NULL,
    heading      text NOT NULL,
    url          text NOT NULL,
    content      text NOT NULL,
    search_text  text NOT NULL,                           -- content plus identifiers split into words
    embedding    vector(384) NOT NULL,
    words        tsvector GENERATED ALWAYS AS (to_tsvector('english', search_text)) STORED
);
CREATE INDEX doc_chunks_words ON doc_chunks USING gin (words);
CREATE INDEX doc_chunks_collection ON doc_chunks (collection);

-- Questions about the docs, kept for the daily limit and for review.
CREATE TABLE questions (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id  bigint NOT NULL REFERENCES projects ON DELETE CASCADE,
    question    text NOT NULL,
    answer      text NOT NULL DEFAULT '',
    chunk_ids   bigint[] NOT NULL DEFAULT '{}',
    latency_ms  integer,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX questions_today ON questions (project_id, created_at);
