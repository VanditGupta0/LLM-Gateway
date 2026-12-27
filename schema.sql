-- Run this once on a new database.
CREATE TABLE api_keys (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name                TEXT NOT NULL,
    -- SHA-256 of the key, in hex. UNIQUE also creates the index used for lookups.
    key_hash            TEXT NOT NULL UNIQUE,
    requests_per_minute INTEGER NOT NULL CHECK (requests_per_minute > 0),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- NULL means the key is active.
    revoked_at          TIMESTAMPTZ
);
