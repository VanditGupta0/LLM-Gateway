import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from urllib.parse import urlsplit

import asyncpg

logger = logging.getLogger(__name__)

# Limit for one whole visit to the database: connect, check and query.
# Long enough for Neon to wake from idle, short enough for a quick 503.
DATABASE_TIMEOUT_SECONDS = 5
# Limit for the small steps around a query: the alive check and the release.
SHORT_TIMEOUT_SECONDS = 1

# What can go wrong while using the database. OSError includes TimeoutError.
DATABASE_ERRORS = (OSError, asyncpg.PostgresError, asyncpg.InterfaceError)


def check_database_url(url: str) -> None:
    """Stop with a clear message if the URL is unusable. Never show the URL."""
    if not url:
        raise RuntimeError("DATABASE_URL is not set")

    try:
        parts = urlsplit(url)
        parts.port  # reading it raises ValueError if the port is not a number
        valid = parts.scheme in ("postgres", "postgresql") and bool(parts.hostname)
    except ValueError:
        valid = False
    if not valid:
        raise RuntimeError(
            "DATABASE_URL is malformed: use postgresql://user:password@host/database"
        )


async def open_pool(url: str) -> asyncpg.Pool:
    """Create the pool. An outage only logs a warning; a bad URL stops startup."""
    check_database_url(url)
    # min_size=0 means the pool can be created while the database is down.
    pool = await asyncpg.create_pool(url, min_size=0, max_size=5)

    try:
        async with borrow_connection(pool):
            pass
    # "from None" hides the original error, which could contain parts of the URL.
    except asyncpg.ClientConfigurationError:
        raise RuntimeError("DATABASE_URL has an invalid setting") from None
    except asyncpg.InvalidAuthorizationSpecificationError:
        raise RuntimeError("The database rejected the login in DATABASE_URL") from None
    except DATABASE_ERRORS as error:
        logger.warning(
            "Database is unavailable (%s): starting anyway, will retry on each request",
            type(error).__name__,
        )
    return pool


async def is_alive(connection) -> bool:
    try:
        await connection.execute("SELECT 1", timeout=SHORT_TIMEOUT_SECONDS)
        return True
    except DATABASE_ERRORS:
        return False


@asynccontextmanager
async def borrow_connection(pool: asyncpg.Pool):
    """Lend a working connection, and return it to the pool after the "with" block."""
    async with asyncio.timeout(DATABASE_TIMEOUT_SECONDS):
        connection = await pool.acquire()
        try:
            if not await is_alive(connection):
                # The server closed it while idle. Drop it and connect again.
                with suppress(asyncpg.InterfaceError):  # already closed
                    connection.terminate()
                connection = await pool.acquire()
            yield connection
        finally:
            await pool.release(connection, timeout=SHORT_TIMEOUT_SECONDS)
