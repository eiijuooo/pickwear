"""Reusable measured stage runner. Errors retain the stages actually attempted."""
from time import perf_counter

MILLISECONDS = 1000


class Pipeline:
    def __init__(self):
        self.trace = []

    def step(self, stage, name, count, source, operation, output_count=lambda value: 1, **details):
        start = perf_counter()
        record = {"stage": stage, "name": name, "in": count, "out": 0,
                  "source": source, "status": "executed", **details}
        try:
            result = operation()
            record["out"] = output_count(result)
            return result
        except Exception:
            record["status"] = "failed"
            raise
        finally:
            record["ms"] = (perf_counter() - start) * MILLISECONDS
            self.trace.append(record)

    def skip(self, stage, name, count, reason):
        self.step(stage, name, count, "skipped", lambda: None, lambda _: count,
                  status="skipped", note=reason)
