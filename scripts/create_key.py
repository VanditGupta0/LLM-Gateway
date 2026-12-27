"""Create a gateway key: python -m scripts.create_key NAME REQUESTS_PER_MINUTE"""

import argparse
import asyncio
import sys

import asyncpg

from app import config
from app.api_keys import generate_key, insert_key
from app.database import DATABASE_ERRORS, DATABASE_TIMEOUT_SECONDS, check_database_url


async def create_key(name: str, requests_per_minute: int) -> str:
    check_database_url(config.DATABASE_URL)
    key = generate_key()
    # One short job needs one connection, not a pool.
    connection = await asyncpg.connect(
        config.DATABASE_URL, timeout=DATABASE_TIMEOUT_SECONDS
    )
    try:
        await insert_key(connection, name, key, requests_per_minute)
    finally:
        await connection.close()
    return key


def main():
    parser = argparse.ArgumentParser(description="Create a gateway API key.")
    parser.add_argument("name", help="who or what will use the key")
    parser.add_argument("requests_per_minute", type=int)
    args = parser.parse_args()
    if args.requests_per_minute <= 0:
        parser.error("requests_per_minute must be more than 0")

    try:
        key = asyncio.run(create_key(args.name, args.requests_per_minute))
    except asyncpg.UndefinedTableError:
        sys.exit("The api_keys table does not exist: run schema.sql first")
    except DATABASE_ERRORS as error:
        sys.exit(f"Could not save the key: {type(error).__name__}")

    print("Save this key now. It cannot be shown again:")
    print(key)


if __name__ == "__main__":
    main()
