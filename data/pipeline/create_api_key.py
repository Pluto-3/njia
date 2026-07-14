"""Issue a new Njia API key. Run manually by an operator — no admin endpoint yet.

Usage:
    DATABASE_URL=postgresql://njia:njia@localhost:5433/njia python3 create_api_key.py [free|paid]

Prints the plaintext key once. Only the SHA-256 hash is stored — if it's lost, issue a new one.
"""
import asyncio
import hashlib
import os
import secrets
import sys

import asyncpg


async def main():
    tier = sys.argv[1] if len(sys.argv) > 1 else "free"
    if tier not in ("free", "paid"):
        sys.exit(f"tier must be 'free' or 'paid', got: {tier!r}")

    db_url = os.environ.get(
        "DATABASE_URL", "postgresql://njia:njia@localhost:5433/njia"
    )
    # accept the app's SQLAlchemy-style DSN too (postgresql+asyncpg://...)
    db_url = db_url.replace("postgresql+asyncpg://", "postgresql://")

    raw_key = secrets.token_urlsafe(32)
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()

    conn = await asyncpg.connect(db_url)
    try:
        key_id = await conn.fetchval(
            "INSERT INTO api_keys (key_hash, tier) VALUES ($1, $2) RETURNING id",
            key_hash,
            tier,
        )
    finally:
        await conn.close()

    print(f"Created {tier} key id={key_id}")
    print(f"Key (save now, shown once): {raw_key}")


if __name__ == "__main__":
    asyncio.run(main())
