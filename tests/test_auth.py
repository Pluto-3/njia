"""API key auth. Needs requirements.txt installed; DB access is faked.
The row-lock fix (FOR UPDATE) is asserted on the SQL sent; proving the race is
gone needs a live Postgres and concurrent requests (see PR)."""
import hashlib

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.core import auth
from tests.fakes import FakeDB, FakeResult, row


def _req(header):
    headers = [] if header is None else [(b"authorization", header.encode())]
    return Request({"type": "http", "headers": headers})


@pytest.mark.parametrize("header,expected", [
    ("Bearer abc123", "abc123"),
    ("bearer abc123", "abc123"),
    ("BEARER   abc123  ", "abc123"),
    ("Bearer\tabc123", "abc123"),
    ("abc123", "abc123"),
    ("Bearer", ""),
    ("", ""),
    ("Basic abc123", None),
])
def test_bearer_token_parsing(header, expected):
    assert auth._bearer_token(header) == expected


@pytest.mark.asyncio
async def test_lowercase_bearer_hashes_only_the_key():
    db = FakeDB([FakeResult(rows=[row(id=1, tier="free")]), FakeResult(scalar=0)])
    assert await auth.verify_api_key(_req("bearer abc123"), db) == "free"
    _, params = db.calls[0]
    assert params["hash"] == hashlib.sha256(b"abc123").hexdigest()


@pytest.mark.asyncio
async def test_key_row_is_locked_and_date_filter_is_index_friendly():
    db = FakeDB([FakeResult(rows=[row(id=1, tier="free")]), FakeResult(scalar=0)])
    await auth.verify_api_key(_req("Bearer k"), db)
    assert "FOR NO KEY UPDATE" in db.calls[0][0]
    count_sql = db.calls[1][0]
    assert "called_at::date" not in count_sql and "called_at >= CURRENT_DATE" in count_sql
    assert "INSERT INTO api_usage" in db.calls[2][0] and db.commits == 1


@pytest.mark.asyncio
async def test_over_limit_is_429_and_releases_lock():
    db = FakeDB([FakeResult(rows=[row(id=1, tier="free")]),
                 FakeResult(scalar=auth.TIER_LIMITS["free"])])
    with pytest.raises(HTTPException) as e:
        await auth.verify_api_key(_req("Bearer k"), db)
    assert e.value.status_code == 429 and db.rollbacks == 1
    assert len(db.calls) == 2  # no usage row inserted


@pytest.mark.asyncio
async def test_other_auth_scheme_gets_a_clear_401():
    with pytest.raises(HTTPException) as e:
        await auth.verify_api_key(_req("Basic abc123"), FakeDB())
    assert e.value.status_code == 401 and "Unsupported" in e.value.detail


@pytest.mark.asyncio
async def test_missing_and_unknown_keys_are_401():
    with pytest.raises(HTTPException) as e:
        await auth.verify_api_key(_req(None), FakeDB())
    assert e.value.status_code == 401
    with pytest.raises(HTTPException) as e:
        await auth.verify_api_key(_req("Bearer nope"), FakeDB([FakeResult(rows=[])]))
    assert e.value.status_code == 401
