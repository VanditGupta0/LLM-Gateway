# Decisions

## 1A: Where `/health` lives

- What I chose: i chose app/main.py
- What I rejected: i rejected app/routes/health.py
- Why: This was choosen because 1. app/main.py is one file and easier to explain and changes happen in this file only but will shift to app/routes/health.py when i add a second group of endpoints

## 2A: What goes in `requirements.txt`

- What I chose: only the 5 packages I use directly
- What I rejected: full pip freeze
- Why: I listed only fastapi, uvicorn, httpx2, pytest and python-dotenv because these are the packages I use directly, and I can explain each one.
The downside is that the packages they depend on are not pinned, so a fresh
install later could get different versions and break. I accept that for now
because the project is small and a short file is easier to understand.
Would change if: I deploy it, because the server should get the same versions
I tested with.

## 3A: httpx2 instead of httpx

- Chose: httpx2
- Rejected: httpx
- Why: FastAPI's TestClient now prefers httpx2 and gives a deprecation
  warning with httpx. httpx2 is also actively maintained by Pydantic, while
  httpx has slowed down.
- Downside: a library written for httpx may reject httpx2 objects. For
  example, it may expect an httpx.Response and get an httpx2.Response.
- Would change if: a library I must use only supports httpx, or httpx2 stops
  being maintained.

## 4A: Which Gemini model

- Chose: gemini-3.5-flash-lite
- Rejected: gemini-3.1-flash-lite
- Why:
- Downside:
- Would change if:

## 5A: generateContent instead of the Interactions API

- Chose: generateContent
- Rejected: the Interactions API
- Why:
- Downside:
- Would change if:

## 6A: A new HTTP client for each request

- Chose: create an httpx2.AsyncClient inside each Gemini call
- Rejected: one shared client for the whole app
- Why:
- Downside:
- Would change if:

## 7A: `LLM_PROVIDER=fake` works on the real server

- Chose: let the config select the fake provider, with no API key
- Rejected: keep the fake for tests only and change the README to match
- Why: anyone can run the gateway without an API key, and I can trigger
  timeouts, 429s and server errors on purpose. It also matches the README,
  which says one config value switches between all three providers.
- Downside: a deployed server set to fake by mistake would return made-up
  answers with status 200. To make that easy to notice, gemini stays the
  default, startup logs a warning, and each reply says provider "fake".
- Would change if: a warning is not enough once it is deployed. Then I would
  block fake in production.

## Questions: provider classes (2026-12-26)

1. `Provider` is an abstract class. If `GroqProvider` had no `generate()`,
   exactly when would Python complain: when importing the file, creating the
   object or handling the first request?
   - My answer:

2. The `test_chat.py` tests pass even with no API key set, although a missing
   key stops the real server. Why?
   - My answer:

3. If `await asyncio.sleep(...)` in the fake became `time.sleep(...)`, which
   test would fail, and why would the others still pass?
   - My answer:
