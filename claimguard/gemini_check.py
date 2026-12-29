
"""Verify the configured Gemini model and one live synthetic structured draft."""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .app import load_env
from .studio import author, offline

PROMPT = "Flag A1002 above 3 units per line from 2026-10-01 through 2026-12-31"


def verify():
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise ValueError("Set GEMINI_API_KEY locally to run the live check.")
    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
    if not re.fullmatch(r"gemini-[a-z0-9.-]+", model):
        raise ValueError("Invalid GEMINI_MODEL")
    resource = f"models/{model}"
    url = f"https://generativelanguage.googleapis.com/v1beta/{resource}"
    request = Request(url, headers={"x-goog-api-key": key})
    try:
        with urlopen(request, timeout=20) as response:
            details = json.load(response)
    except HTTPError as exc:
        raise ValueError(f"Gemini model lookup returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError, ValueError):
        raise ValueError("Gemini model lookup did not return usable metadata.") from None
    if (not isinstance(details, dict) or details.get("name") != resource or
            not isinstance(details.get("supportedGenerationMethods"), list) or
            "generateContent" not in details["supportedGenerationMethods"]):
        raise ValueError("The configured model did not confirm generateContent access.")
    draft, origin = author(PROMPT, "gemini")
    if origin != f"Gemini {model}":
        raise ValueError("Live generation did not succeed. The offline fallback remains available.")
    if draft.model_dump(exclude={"description"}) != offline(PROMPT).model_dump(exclude={"description"}):
        raise ValueError("The live response passed the schema but changed the synthetic test policy.")
    return {"model": model, "method": "generateContent", "live_schema_and_semantics_verified": True}


def main():
    load_env()
    try:
        print(json.dumps(verify(), indent=2))
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
