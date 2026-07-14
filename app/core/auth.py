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


async def verify_api_key(
    request: Request, db: AsyncSession = Depends(get_db)
) -> str:
    raw_key = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not raw_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key",
        )

    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    row = (
        await db.execute(
            text("SELECT id, tier FROM api_keys WHERE key_hash = :hash AND active"),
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
                WHERE api_key_id = :key_id AND called_at::date = CURRENT_DATE
                """
            ),
            {"key_id": key_id},
        )
    ).scalar_one()
    if usage_count >= TIER_LIMITS.get(tier, 0):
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
