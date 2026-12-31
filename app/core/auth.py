import hashlib

from fastapi import Depends, Request, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_db

TIER_LIMITS = {
    "free": settings.FREE_TIER_DAILY_LIMIT,
    "paid": settings.PAID_TIER_DAILY_LIMIT,
}


def _bearer_token(header: str) -> str | None:
    """Extract the key from an Authorization header. The scheme name is
    case-insensitive (RFC 7235), so "bearer <key>" must work like "Bearer <key>"
    instead of hashing the scheme into the key. Returns "" when there is no key
    and None for a scheme other than Bearer."""
    parts = header.split(None, 1)
    if not parts:
        return ""
    if len(parts) == 1:
        # Bare key with no scheme, or "Bearer" with nothing after it.
        return "" if parts[0].lower() == "bearer" else parts[0]
    if parts[0].lower() != "bearer":
        return None
    return parts[1].strip()


async def verify_api_key(
    request: Request, db: AsyncSession = Depends(get_db)
) -> str:
    raw_key = _bearer_token(request.headers.get("Authorization", ""))
    if raw_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unsupported Authorization scheme, use: Bearer <api-key>",
        )
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key",
        )

    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    # The row lock holds until the commit (or the rollback on 429) below, so
    # concurrent requests on the same key count-and-insert one at a time.
    # Without it, N parallel requests can all read count = limit-1 and all get
    # through. Relies on READ COMMITTED (Postgres's default): the COUNT runs
    # after the lock is granted, so it sees rows the previous holder committed.
    # NO KEY UPDATE is enough, and doesn't block the KEY SHARE lock that the
    # api_usage foreign key takes on insert.
    row = (
        await db.execute(
            text(
                "SELECT id, tier FROM api_keys WHERE key_hash = :hash AND active "
                "FOR NO KEY UPDATE"
            ),
            {"hash": key_hash},
        )
    ).fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive API key",
        )
    key_id, tier = row.id, row.tier

    usage_count = (
        await db.execute(
            text(
                """
                SELECT COUNT(*) FROM api_usage
                WHERE api_key_id = :key_id
                  AND called_at >= CURRENT_DATE
                  AND called_at < CURRENT_DATE + 1
                """
            ),
            {"key_id": key_id},
        )
    ).scalar_one()
    if usage_count >= TIER_LIMITS.get(tier, 0):
        await db.rollback()  # release the row lock
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily request limit reached for {tier} tier",
        )

    await db.execute(
        text("INSERT INTO api_usage (api_key_id) VALUES (:key_id)"),
        {"key_id": key_id},
    )
    await db.commit()

    return tier
