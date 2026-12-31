"""Recording stand-in for an AsyncSession: returns queued results and keeps
every (sql, params) pair so tests can assert on what was sent."""
from types import SimpleNamespace


class FakeResult:
    def __init__(self, rows=None, scalar=None):
        self._rows = rows or []
        self._scalar = scalar

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def scalar_one(self):
        return self._scalar


class FakeDB:
    def __init__(self, results=()):
        self._results = list(results)
        self.calls: list[tuple[str, dict]] = []
        self.commits = 0
        self.rollbacks = 0

    async def execute(self, stmt, params=None):
        self.calls.append((str(stmt), dict(params or {})))
        return self._results.pop(0) if self._results else FakeResult()

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def row(**kw):
    return SimpleNamespace(**kw)
