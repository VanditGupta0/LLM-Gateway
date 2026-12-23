This is a learning project. I must be able to explain every line in an interview.
I know C++ and basic Python. I am new to FastAPI, async, Redis and Postgres.

Rules:
- Show a short plan first. Wait for my approval before writing code.
- Build only what I asked for today. No extra features or files.
- Prefer simple, readable code over clever code.
- After coding, explain the request flow file by file, then ask me 3 questions
  about it. Do not give the answers until I try.
- When there is a real design choice, give 2 options with trade-offs.
  Let me choose.
- Do not write rate limiter logic on Day 5. I am writing that myself.
- Never print or commit secrets. Use .env and keep .env.example updated.
- Tests must use the fake provider, never real LLM APIs.

Stack: Python, FastAPI, httpx2, Postgres (Neon), Redis (Upstash), pytest.