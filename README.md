# LLM Gateway

An API that apps call instead of calling an LLM provider directly. It puts API keys, rate limiting, caching, provider fallback and usage logs in one place.

> **Status: in development** (23 Dec 2026 to 3 Jan 2027). This file describes the version 1 target, not what is already built. **Claude Code: check the code, tests and `DECISIONS.md` to see what exists before planning any work.** If they disagree with this file, tell me; don't silently change either.

## Scope

**Version 1:** one chat endpoint, two LLM providers plus a fake one for tests, hashed API keys, per-key rate limiting, exact-match caching, retry and fallback, usage logs, a stats endpoint, and a live deployment.

**Not in version 1:** streaming, a circuit breaker, similarity-based (embedding) caching, a dashboard. A one-page Next.js dashboard reading `/v1/stats` may come later. Don't build these unless I ask.

## Request flow

```mermaid
flowchart TD
    A[POST /v1/chat] --> B{Valid API key?}
    B -- No --> B1[401]
    B -- Yes --> C{Within rate limit?}
    C -- No --> C1[429 + Retry-After]
    C -- Yes --> D{In cache?}
    D -- Hit --> D1[Return saved answer]
    D -- Miss --> E{First provider succeeds?}
    E -- Yes --> F[Save to cache and return]
    E -- No --> G{Second provider succeeds?}
    G -- Yes --> F
    G -- No --> G1[503]
    C1 --> L[(Usage log)]
    D1 --> L
    F --> L
    G1 --> L
```

Every request that passes the key check is logged, whatever its result.

## Stack

| Part | Choice |
|---|---|
| Language and API | Python, FastAPI, Pydantic |
| Provider calls | httpx (async), no provider SDKs |
| LLM providers | Gemini and Groq, plus `FakeProvider` |
| Database | Postgres on Neon: API keys and request logs |
| Rate limits and cache | Redis on Upstash |
| Tests and CI | pytest, GitHub Actions |
| Hosting | Render free web service |

I develop on Windows, so give terminal commands that work there.

## Try it without an LLM key

`LLM_PROVIDER=fake` starts the server with a built-in fake provider. It calls no LLM, so every answer is the same fixed text. You still need a Postgres database and a gateway key. Any Postgres works, not just Neon.

1. Copy `.env.example` to `.env` and set `DATABASE_URL`, for example `postgresql://user:password@host/database`.
2. Run `schema.sql` once on that database, with `psql` or your host's SQL editor.
3. Create a gateway key and start the server.

In PowerShell, from the project folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m scripts.create_key "my app" 60
$env:LLM_PROVIDER = "fake"
.venv\Scripts\python -m uvicorn app.main:app
```

The script prints the key once and stores only its hash, so save it. In a second PowerShell window:

```powershell
$key = "paste your gateway key"
Invoke-RestMethod http://127.0.0.1:8000/v1/chat -Method Post -Headers @{ Authorization = "Bearer $key" } -ContentType "application/json" -Body '{"messages": [{"role": "user", "content": "Hi"}]}'
```

To see an error, stop the server, set `$env:FAKE_MODE` to `timeout`, `rate_limited` or `server_error`, and start it again. For a slow answer, use `slow` and set `$env:FAKE_DELAY_SECONDS`. These settings last until you close that window.

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | Returns OK when the server is running |
| `POST /v1/chat` | Sends messages to an LLM; needs a gateway key |
| `GET /v1/stats` | The calling key's last 24 hours: request count, cache hit rate, error rate, p95 latency |

`POST /v1/chat` takes a list of messages and an optional temperature. It returns the answer text, provider name, latency in ms and token counts, with an `X-Cache: HIT` or `MISS` header. Callers can skip the cache.

| Status | Meaning |
|---|---|
| 401 | Missing, unknown or revoked gateway key |
| 422 | Invalid input |
| 429 | Over the key's rate limit; includes `Retry-After` |
| 503 | Both providers failed, or the database is unavailable |

## How each part must behave

**Providers**
- Each provider is a class with the same `generate()` method. One config value picks the provider.
- `FakeProvider` can succeed, respond slowly, time out, or return a 429 or 500.
- Model names live in config. Check the provider's current docs for them.

**API keys**
- `api_keys` table: `id`, `name`, `key_hash`, `requests_per_minute`, `created_at`, `revoked_at`. Index `key_hash`.
- A script creates a key, prints it once and stores only its SHA-256 hash.
- `/v1/chat` is protected by a FastAPI dependency. Database access uses a connection pool.

**Rate limiter**
- Token bucket, one per key, with the limit read from `api_keys`.
- I write the in-memory `TokenBucket` class myself. It is then moved to Redis as a Lua script that keeps my algorithm and runs atomically.
- Use Redis time, not server time. Expire idle buckets.
- 50 simultaneous requests must never exceed the limit.

**Cache**
- Exact match only, in Redis, with a TTL. The key is a SHA-256 of everything that affects the answer.
- Cache only successful answers.

**Retry and fallback**
- Each call has a timeout, and the whole request has an overall time limit.
- At most one retry, with exponential backoff and jitter, then the second provider.
- Retry only timeouts, 429 and 5xx. Never retry 400 or 401.
- If a provider's 429 has a long `Retry-After`, go straight to the second provider.

**Usage logs**
- `request_logs` table: key id, provider, status, latency, tokens, cache hit, fallback used, time.
- Log cache hits, 429s and failures too. Never store prompts or answers.
- A logging failure must not break the request.

## Decisions I still make myself

Unless `DECISIONS.md` already records an answer, ask me and don't choose for me:

- What happens when Redis is down
- What goes into the cache key: ask me first, before telling me your answer
- Any other real design choice: give 2 options with trade-offs

## Rules for Claude Code

This is a learning project. I must be able to explain every line in an interview. I know C++ and basic Python, and I am new to FastAPI, async, Redis and Postgres.

- Show a short plan first. Wait for my approval before writing code.
- Build only what I asked for today. No extra features or files.
- Prefer simple, readable code over clever code.
- After coding, explain the request flow file by file, then ask me 3 questions about it. Do not give the answers until I try.
- Do not write or show the `TokenBucket` implementation on Day 5. Write its tests, give one small hint when I am stuck, and review it when I finish.
- Never print or commit secrets. Use `.env` and keep `.env.example` updated.
- Tests must use `FakeProvider`, never real LLM APIs.
- Remind me to record each day's decision in `DECISIONS.md`.

If this repo also has a `CLAUDE.md`, follow both.

## Build plan

I will paste a detailed prompt for each day. Don't work ahead.

| Day | Date | Work | Done when |
|---|---|---|---|
| 1 | 23 Dec | Repo and first endpoint | `/health` returns OK, one test passes, repo is on GitHub |
| 2 | 24 Dec | First real LLM call | `/v1/chat` returns a real Gemini answer; bad input returns 422 |
| 3 | 25 Dec | Groq and fake provider | One config value switches between all three |
| 4 | 26 Dec | Postgres and API keys | No valid key returns 401; only hashed keys are stored |
| 5 | 27 Dec | Token bucket, written by me | My class passes the tests |
| 6 | 28 Dec | Rate limiter on Redis | 429 with `Retry-After`; 50 simultaneous requests stay within the limit |
| 7 | 29 Dec | Cache | A repeated request returns the cached answer and says it was a hit |
| 8 | 30 Dec | Retries and fallback | First provider fails and the user still gets an answer |
| 9 | 31 Dec | Usage logs and stats | `/v1/stats` shows all four numbers |
| 10 | 1 Jan | Deploy | Live URL answers a real request; tests run on every push |
| 11 | 2 Jan | Load test and public README | README has setup steps, a live link and measured numbers |
| 12 | 3 Jan | Mock interview | I can explain the project for 5 minutes without the code |

If I fall behind, cut in this order: the stats endpoint (keep the logs table), the retry (keep the fallback), the load test. Never cut Day 5, Day 6 or the deployment.

On Day 11, rewrite this file as the public README: remove the Claude Code rules and build plan, and add setup steps, the live link, results, how they were measured, and known limitations. Use only numbers from a real run.
