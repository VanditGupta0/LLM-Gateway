import os

from dotenv import load_dotenv

# Copies the values in .env into environment variables.
load_dotenv()

# Which provider answers /v1/chat: "gemini", "groq" or "fake".
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_TIMEOUT_SECONDS = float(os.getenv("GEMINI_TIMEOUT_SECONDS", "30"))

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
GROQ_TIMEOUT_SECONDS = float(os.getenv("GROQ_TIMEOUT_SECONDS", "30"))

# Only used when LLM_PROVIDER is "fake". create_provider() checks both values.
FAKE_MODE = os.getenv("FAKE_MODE", "success")
FAKE_DELAY_SECONDS = os.getenv("FAKE_DELAY_SECONDS", "0")

# Postgres connection string. It contains a password, so never log it.
DATABASE_URL = os.getenv("DATABASE_URL", "")

# Google's docs say these model families accept temperature but ignore it.
MODELS_IGNORING_TEMPERATURE = (
    "gemini-3.5-flash",  # also matches gemini-3.5-flash-lite
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "gemini-4",
)
