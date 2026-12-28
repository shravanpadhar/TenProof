CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS filings (
  accession     TEXT PRIMARY KEY,
  ticker        TEXT NOT NULL,
  form          TEXT NOT NULL CHECK (form IN ('10-K','10-Q')),
  fiscal_year   INT  NOT NULL,
  fiscal_period TEXT NOT NULL CHECK (fiscal_period IN ('FY','Q1','Q2','Q3')),
  report_date   DATE NOT NULL,
  filed_date    DATE NOT NULL,
  url           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
  id        TEXT PRIMARY KEY,               -- sha256(accession|section|position|content), first 24 chars
  accession TEXT NOT NULL REFERENCES filings(accession) ON DELETE CASCADE,
  section   TEXT NOT NULL,                  -- e.g. 'Item 7' or 'Part II Item 1A'
  position  INT  NOT NULL,
  content   TEXT NOT NULL,
  embedding vector(768),                    -- NULL until embedded, so ingestion can resume
  tsv       tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_accession_idx ON chunks (accession);
-- No HNSW index on purpose: about 1,000 rows are faster and exact with a plain scan.

CREATE TABLE IF NOT EXISTS facts (
  ticker        TEXT NOT NULL,
  metric        TEXT NOT NULL,              -- 'revenue', 'net_income', ...
  fiscal_year   INT  NOT NULL,
  fiscal_period TEXT NOT NULL CHECK (fiscal_period IN ('FY','Q1','Q2','Q3')),
  span          TEXT NOT NULL CHECK (span IN ('FY','Q','YTD','INSTANT')),
  value         NUMERIC NOT NULL,
  unit          TEXT NOT NULL CHECK (unit IN ('USD','USD/shares','shares')),
  start_date    DATE,
  end_date      DATE NOT NULL,
  concept       TEXT NOT NULL,              -- the us-gaap tag, shown in the UI
  accession     TEXT NOT NULL,              -- filing the value was taken from
  filed_date    DATE NOT NULL,
  PRIMARY KEY (ticker, metric, fiscal_year, fiscal_period, span)
);

CREATE TABLE IF NOT EXISTS answers (
  id           TEXT PRIMARY KEY,            -- public random id used in /a/{id}
  question_key TEXT NOT NULL,               -- sha256(normalised question + corpus version + prompt version)
  question     TEXT NOT NULL,
  status       TEXT NOT NULL CHECK (status IN ('verified','partial','refused')),
  payload      JSONB NOT NULL,              -- claims, evidence, verdicts
  trace        JSONB NOT NULL,              -- spans with timings, model used, token counts
  is_example   BOOLEAN NOT NULL DEFAULT false,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS answers_key_idx ON answers (question_key, created_at DESC);

CREATE TABLE IF NOT EXISTS usage_counters (
  bucket TEXT PRIMARY KEY,                  -- 'ip:<hmac>:2026-12-28' or 'llm:gemini:2026-12-28'
  count  INT NOT NULL DEFAULT 0,
  day    DATE NOT NULL DEFAULT CURRENT_DATE
);

CREATE TABLE IF NOT EXISTS eval_runs (
  id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind       TEXT NOT NULL CHECK (kind IN ('golden','mutation')),
  git_sha    TEXT NOT NULL,
  model      TEXT NOT NULL,
  metrics    JSONB NOT NULL,
  cases      JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
