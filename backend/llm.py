"""Single swappable Gemini call for the AP agent."""

import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_MODEL = "gemini-3.1-flash-lite"
FALLBACK_MODELS = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash")


def call_llm(prompt: str) -> str:
    """Send a text prompt to Gemini, failing fast across fallback models on transient errors."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing from the project .env")

    primary = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    candidates = [primary, *(m for m in FALLBACK_MODELS if m != primary)]
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=12000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    last_error = None
    try:
        for model in candidates:
            try:
                response = client.interactions.create(
                    model=model,
                    input=prompt,
                    timeout=12.0,
                )
                if not response.output_text:
                    raise ValueError(f"Gemini ({model}) returned an empty response")
                return response.output_text
            except Exception as exc:
                last_error = exc
        raise RuntimeError(f"Gemini request failed across models {candidates}: {last_error}") from last_error
    finally:
        client.close()
