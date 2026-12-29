"""Verify live Gemini and/or Groq API keys, model metadata, and structured output."""
import argparse
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .ai import DEFAULT_GEMINI_MODEL, DEFAULT_GROQ_MODEL, GEMINI_MODEL_RE, GROQ_MODEL_RE, explain_rule, generate_draft
from .app import load_env
from .studio import Draft, offline

PROMPT = "Flag A1002 above 3 units per line from 2026-10-01 through 2026-12-31"


def check_gemini(opener=urlopen) -> dict:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return {"provider": "gemini", "configured": False, "status": "skipped"}
    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    if not GEMINI_MODEL_RE.fullmatch(model):
        return {"provider": "gemini", "configured": True, "status": "failed", "error": "Invalid GEMINI_MODEL"}
    resource = f"models/{model}"
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/{resource}",
        headers={"x-goog-api-key": key},
    )
    try:
        with opener(request, timeout=20) as response:
            details = json.load(response)
    except HTTPError as exc:
        return {"provider": "gemini", "configured": True, "model": model, "status": "failed", "error": f"HTTP {exc.code}"}
    except (URLError, TimeoutError, ValueError):
        return {"provider": "gemini", "configured": True, "model": model, "status": "failed", "error": "Metadata lookup failed"}
    if (not isinstance(details, dict) or details.get("name") != resource or
            "generateContent" not in (details.get("supportedGenerationMethods") or [])):
        return {"provider": "gemini", "configured": True, "model": model, "status": "failed", "error": "generateContent not supported"}
    draft, origin = generate_draft(PROMPT, "gemini", Draft, offline, opener)
    if origin != f"Gemini {model}":
        return {"provider": "gemini", "configured": True, "model": model, "status": "failed", "error": origin}
    expected = offline(PROMPT).model_dump(exclude={"description"})
    if draft.model_dump(exclude={"description"}) != expected:
        return {"provider": "gemini", "configured": True, "model": model, "status": "failed", "error": "Semantic mismatch"}
    _, exp_origin = explain_rule(draft.model_dump(mode="json"), "gemini", opener=opener)
    return {
        "provider": "gemini",
        "configured": True,
        "model": model,
        "status": "verified",
        "structured_draft": True,
        "policy_explanation": exp_origin == f"Gemini {model}",
    }


def check_groq(opener=urlopen) -> dict:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return {"provider": "groq", "configured": False, "status": "skipped"}
    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    if not GROQ_MODEL_RE.fullmatch(model):
        return {"provider": "groq", "configured": True, "status": "failed", "error": "Invalid GROQ_MODEL"}
    request = Request(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {key}", "User-Agent": "ClaimGuardAI/1.0"},
    )
    try:
        with opener(request, timeout=20) as response:
            payload = json.load(response)
    except HTTPError as exc:
        return {"provider": "groq", "configured": True, "model": model, "status": "failed", "error": f"HTTP {exc.code}"}
    except (URLError, TimeoutError, ValueError):
        return {"provider": "groq", "configured": True, "model": model, "status": "failed", "error": "Model lookup failed"}
    rows = payload.get("data") if isinstance(payload, dict) else None
    ids = {item.get("id") for item in rows if isinstance(item, dict) and isinstance(item.get("id"), str)} if isinstance(rows, list) else set()
    if model not in ids:
        return {"provider": "groq", "configured": True, "model": model, "status": "failed",
                "error": f"Model {model!r} not in active Groq catalog"}
    draft, origin = generate_draft(PROMPT, "groq", Draft, offline, opener)
    if origin != f"Groq {model}":
        return {"provider": "groq", "configured": True, "model": model, "status": "failed", "error": origin}
    expected = offline(PROMPT).model_dump(exclude={"description"})
    if draft.model_dump(exclude={"description"}) != expected:
        return {"provider": "groq", "configured": True, "model": model, "status": "failed", "error": "Semantic mismatch"}
    _, exp_origin = explain_rule(draft.model_dump(mode="json"), "groq", opener=opener)
    return {
        "provider": "groq",
        "configured": True,
        "model": model,
        "status": "verified",
        "structured_draft": True,
        "policy_explanation": exp_origin == f"Groq {model}",
    }


def main():
    load_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["all", "gemini", "groq"], default="all")
    args = parser.parse_args()
    results = {}
    if args.provider in {"all", "gemini"}:
        results["gemini"] = check_gemini()
    if args.provider in {"all", "groq"}:
        results["groq"] = check_groq()
    print(json.dumps(results, indent=2))
    failed = [k for k, v in results.items() if v.get("status") == "failed"]
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
