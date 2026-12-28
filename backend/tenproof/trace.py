"""Collects one row per step: time, model, tokens, notes. Shown in the trace panel."""
import time
from contextlib import contextmanager


class Trace:
    def __init__(self):
        self.spans = []

    @contextmanager
    def span(self, name):
        row, start = {"name": name}, time.monotonic()
        try:
            yield row
        except Exception as e:
            row["note"] = f"failed: {getattr(e, 'code', type(e).__name__)}"
            raise
        finally:
            row["ms"] = round((time.monotonic() - start) * 1000)
            self.spans.append(row)
