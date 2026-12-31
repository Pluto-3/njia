import os
import sys
from pathlib import Path

# app.core.config requires DATABASE_URL at import time. Tests never connect —
# DB access goes through fakes — so any syntactically valid URL will do.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://njia:njia@localhost:1/njia_test")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
