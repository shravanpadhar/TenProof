CREATE ROLE tenproof_app LOGIN PASSWORD 'PUT-A-LONG-RANDOM-PASSWORD-HERE';
GRANT USAGE ON SCHEMA public TO tenproof_app;
GRANT SELECT ON filings, chunks, facts, meta, eval_runs TO tenproof_app;
GRANT SELECT, INSERT ON answers TO tenproof_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON usage_counters TO tenproof_app;
