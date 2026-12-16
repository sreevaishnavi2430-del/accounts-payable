"""Single swappable Gemini call for the AP agent."""

import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def call_llm(prompt: str) -> str:
    """Send a text prompt to Gemini, retrying one time after provider errors."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing from the project .env")

    model = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    client = genai.Client(api_key=api_key)
    last_error = None
    try:
        for attempt in range(2):
            try:
                response = client.interactions.create(model=model, input=prompt)
                if not response.output_text:
                    raise ValueError("Gemini returned an empty response")
                return response.output_text
            except Exception as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(1)
        raise RuntimeError(f"Gemini request failed after one retry: {last_error}") from last_error
    finally:
        client.close()
