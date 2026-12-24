# Decisions

## 1A: Where `/health` lives

- What I chose: i chose app/main.py
- What I rejected: i rejected app/routes/health.py
- Why: This was choosen because 1. app/main.py is one file and easier to explain and changes happen in this file only but will shift to app/routes/health.py when i add a second group of endpoints

## 2A: What goes in `requirements.txt`

- What I chose: only 4 packages we chose
- What I rejected: full pip freeze
- Why: I listed only fastapi, uvicorn, httpx2 and pytest because these are the packages I use directly, and I can explain each one.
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
  httpx has slowed down. Claude Code suggested it.
- Downside: a library written for httpx may reject httpx2 objects. For
  example, it may expect an httpx.Response and get an httpx2.Response.
- Would change if: a library I must use only supports httpx, or httpx2 stops
  being maintained.
