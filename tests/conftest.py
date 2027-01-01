import os
import sys
from pathlib import Path

# app.core.config requires DATABASE_URL at import time. Tests never connect —
# DB access goes through fakes — so any syntactically valid URL will do.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://njia:njia@localhost:1/njia_test")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from app.services import places  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_lookups(monkeypatch):
    monkeypatch.setattr(places, "LOOKUP_GAP_S", 0.0)
    monkeypatch.setattr(places, "_next_lookup_at", 0.0)
    places._lookups.clear()
