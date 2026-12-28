"""All SQL the website runs. Every query is fixed text with parameters."""
import json
import re
from contextlib import contextmanager
from pathlib import Path

# The file uses $1-style placeholders (for the SQL test tool); psycopg wants named ones.
HYBRID_SQL = re.sub(r"\$(\d)", r"%(p\1)s", "\n".join(
    line for line in (Path(__file__).parent / "hybrid_search.sql").read_text(encoding="utf-8").splitlines()
    if not line.lstrip().startswith("--")))


class Database:
    def __init__(self, conn):
        self.conn = conn

    def _all(self, sql, params=None):
        return self.conn.execute(sql, params).fetchall()

    def _one(self, sql, params=None):
        return self.conn.execute(sql, params).fetchone()

    def ping(self):
        return self._one("SELECT 1 AS ok")["ok"] == 1

    # ---------- corpus ----------
    def corpus_version(self):
        row = self._one("SELECT value FROM meta WHERE key = 'corpus_version'")
        return row["value"] if row else "none"

    def filings(self):
        return self._all("""SELECT accession, ticker, form, fiscal_year, fiscal_period, report_date::text,
                                   filed_date::text, url
                            FROM filings ORDER BY ticker, report_date DESC""")

    def fact_periods(self):
        return self._all("""SELECT ticker, fiscal_year, fiscal_period, max(end_date)::text AS end_date
                            FROM facts GROUP BY 1, 2, 3 ORDER BY 1, 4""")

    def facts(self, tickers, metrics):
        return self._all("""SELECT ticker, metric, fiscal_year, fiscal_period, span, value, unit, start_date::text,
                                   end_date::text, concept, accession, filed_date::text
                            FROM facts WHERE ticker = ANY(%s) AND metric = ANY(%s)""",
                         (list(tickers), list(metrics)))

    def hybrid_search(self, vector, text, tickers, years, limit):
        return self._all(HYBRID_SQL, {"p1": str(vector) if vector else None, "p2": text, "p3": list(tickers),
                                      "p4": list(years) if years else None, "p5": limit})

    # ---------- answers ----------
    def cached_answer(self, key):
        return self._one("""SELECT id, question, status, payload, trace, created_at::text FROM answers
                            WHERE question_key = %s ORDER BY created_at DESC LIMIT 1""", (key,))

    def answer(self, answer_id):
        return self._one("""SELECT id, question, status, payload, trace, created_at::text FROM answers
                            WHERE id = %s""", (answer_id,))

    def save_answer(self, answer_id, key, question, status, payload, trace, is_example=False):
        self.conn.execute("""INSERT INTO answers (id, question_key, question, status, payload, trace, is_example)
                             VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)""",
                          (answer_id, key, question, status, json.dumps(payload), json.dumps(trace), is_example))

    def examples(self):
        return self._all("""SELECT id, question, status FROM answers WHERE is_example
                            ORDER BY created_at DESC, id LIMIT 8""")

    # ---------- evaluation ----------
    def latest_eval(self, kind):
        return self._one("""SELECT kind, git_sha, model, metrics, cases, created_at::text FROM eval_runs
                            WHERE kind = %s ORDER BY id DESC LIMIT 1""", (kind,))

    # ---------- limits ----------
    def bump(self, bucket):
        return self._one("""INSERT INTO usage_counters (bucket, count) VALUES (%s, 1)
                            ON CONFLICT (bucket) DO UPDATE SET count = usage_counters.count + 1
                            RETURNING count""", (bucket,))["count"]

    def purge_counters(self):
        self.conn.execute("DELETE FROM usage_counters WHERE day < CURRENT_DATE - 2")


@contextmanager
def connect(url):
    """One short connection per request. Neon's pooled address needs prepare_threshold=None."""
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(url, autocommit=True, prepare_threshold=None, connect_timeout=15,
                         row_factory=dict_row) as conn:
        yield Database(conn)
