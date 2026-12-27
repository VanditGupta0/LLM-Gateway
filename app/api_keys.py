import hashlib
import secrets

import asyncpg

from app.database import borrow_connection


def generate_key() -> str:
    return secrets.token_urlsafe(32)  # 32 random bytes, so it cannot be guessed


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


async def insert_key(
    connection, name: str, key: str, requests_per_minute: int
) -> None:
    """Save a new key. Only its hash is sent to the database."""
    await connection.execute(
        "INSERT INTO api_keys (name, key_hash, requests_per_minute) VALUES ($1, $2, $3)",
        name,
        hash_key(key),
        requests_per_minute,
    )


async def is_active_key(pool: asyncpg.Pool, key: str) -> bool:
    """True if the key exists and is not revoked."""
    async with borrow_connection(pool) as connection:
        row = await connection.fetchrow(
            "SELECT revoked_at FROM api_keys WHERE key_hash = $1", hash_key(key)
        )
    return row is not None and row["revoked_at"] is None
