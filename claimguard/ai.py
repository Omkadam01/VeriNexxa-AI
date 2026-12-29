"""Unified AI policy-authoring providers: Gemini, Groq, failover, and offline fallback.

Strict boundary: external AI providers only ever receive a short operator-entered
policy instruction or local draft metadata. Claim rows, identifiers, restricted
CMS tables, and PHI are never transmitted, and LLMs never adjudicate claims.
"""
import json
import os
import re
from threading import Lock
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
GEMINI_MODEL_RE = re.compile(r"^gemini-[a-z0-9.-]+$")
GROQ_MODEL_RE = re.compile(r"^[a-z0-9][a-z0-9./_-]{1,80}$")
MAX_PROVIDER_RESPONSE = 256 * 1024


class ProviderCircuitBreaker:
    """Thread-safe TTL circuit breaker preventing repeated slow failures against dead AI APIs."""

    def __init__(self, failure_threshold: int = 2, cooldown_seconds: float = 300.0, clock=time.monotonic):
        self.failure_threshold = max(1, failure_threshold)
        self.cooldown_seconds = max(1.0, float(cooldown_seconds))
        self._clock = clock
        self._lock = Lock()
        self._failures: dict[str, int] = {}
        self._opened_until: dict[str, float] = {}
        self._last_error: dict[str, str] = {}

    def allow(self, provider: str) -> bool:
        now = self._clock()
        with self._lock:
            until = self._opened_until.get(provider)
            if until is None:
                return True
            if now >= until:
                # Half-open: allow one probe call
                self._opened_until.pop(provider, None)
                return True
            return False

    def record_success(self, provider: str) -> None:
        with self._lock:
            self._failures.pop(provider, None)
            self._opened_until.pop(provider, None)
            self._last_error.pop(provider, None)

    def record_failure(self, provider: str, reason: str) -> bool:
        """Record a failure. Returns True if this failure tripped the circuit open."""
        now = self._clock()
        with self._lock:
            count = self._failures.get(provider, 0) + 1
            self._failures[provider] = count
            self._last_error[provider] = reason
            if count >= self.failure_threshold:
                self._opened_until[provider] = now + self.cooldown_seconds
                return True
            return False

    def status(self, provider: str) -> dict:
        now = self._clock()
        with self._lock:
            until = self._opened_until.get(provider)
            is_open = until is not None and now < until
            return {
                "state": "open" if is_open else "closed",
                "consecutive_failures": self._failures.get(provider, 0),
                "retry_in_seconds": round(max(0.0, until - now), 1) if is_open else 0.0,
                "last_error": self._last_error.get(provider),
            }

    def reset(self) -> None:
        with self._lock:
            self._failures.clear()
            self._opened_until.clear()
            self._last_error.clear()


CIRCUIT_BREAKER = ProviderCircuitBreaker(
    failure_threshold=int(os.getenv("VERINEXXA_AI_BREAKER_THRESHOLD", "2") or 2),
    cooldown_seconds=float(os.getenv("VERINEXXA_AI_BREAKER_COOLDOWN", "300") or 300),
)

SYSTEM_PROMPT = (
    "Translate only the provided local policy instruction into JSON matching the schema. "
    "Dates must be ISO YYYY-MM-DD; expires is exclusive (add one day to an inclusive 'through' date). "
    "For line_units use a strict greater-than comparison with integer limit and other_code=null. "
    "For same_day_pair flag code with distinct other_code as context and limit=null. "
    "Do not invent codes, limits or dates; return null if ambiguous or incomplete. "
    "The description should briefly explain the predicate. Never return executable code."
)

EXPLAIN_SYSTEM_PROMPT = (
    "Explain the given healthcare local policy rule in 2-3 clear sentences for a payment-integrity "
    "analyst. State what triggers a review lead, the effective window, and remind the reader that "
    "findings are review leads requiring human judgment. Never output code or claim-level data."
)


def provider_status() -> dict:
    """Return non-secret availability & circuit-breaker status for UI display (never exposes API keys)."""
    gemini_model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    groq_model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    return {
        "gemini": {
            "configured": bool(os.getenv("GEMINI_API_KEY")),
            "model": gemini_model if GEMINI_MODEL_RE.fullmatch(gemini_model) else "invalid",
            "circuit": CIRCUIT_BREAKER.status("gemini"),
        },
        "groq": {
            "configured": bool(os.getenv("GROQ_API_KEY")),
            "model": groq_model if GROQ_MODEL_RE.fullmatch(groq_model) else "invalid",
            "circuit": CIRCUIT_BREAKER.status("groq"),
        },
        "offline": {"configured": True, "model": "deterministic-templates", "circuit": {"state": "closed"}},
    }


def _strip_code_fence(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return cleaned


def _read_response(response):
    content = response.read(MAX_PROVIDER_RESPONSE + 1)
    if len(content) > MAX_PROVIDER_RESPONSE:
        raise ValueError("Provider response exceeds limit")
    return json.loads(content)


def _call_gemini_raw(prompt: str, system: str, schema: dict | None, opener) -> tuple[str, str]:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("no Gemini key")
    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    if not GEMINI_MODEL_RE.fullmatch(model):
        raise ValueError("Invalid GEMINI_MODEL")
    gen_config: dict = {"temperature": 0, "maxOutputTokens": 2048}
    if schema is not None:
        gen_config["responseMimeType"] = "application/json"
        gen_config["responseJsonSchema"] = {"anyOf": [schema, {"type": "null"}]}
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": gen_config,
    }
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    with opener(request, timeout=20) as response:
        payload = _read_response(response)
    if not isinstance(payload, dict):
        raise ValueError("Gemini response must be an object")
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates or not isinstance(candidates[0], dict):
        raise ValueError("Gemini returned no candidates")
    content = candidates[0].get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list) or not all(isinstance(p, dict) for p in parts):
        raise ValueError("Gemini response parts must be objects")
    text = "".join(p["text"] for p in parts if isinstance(p.get("text"), str) and not p.get("thought")).strip()
    return text, model


def _groq_strict_schema(draft_schema: dict) -> dict:
    """Adapt Pydantic schema to a Groq-friendly json_schema (best-effort; Pydantic enforces strictly locally)."""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "policy_draft",
            "strict": False,
            "schema": draft_schema,
        },
    }


def _call_groq_raw(prompt: str, system: str, schema: dict | None, opener) -> tuple[str, str]:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise RuntimeError("no Groq key")
    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    if not GROQ_MODEL_RE.fullmatch(model):
        raise ValueError("Invalid GROQ_MODEL")
    body: dict = {
        "model": model,
        "temperature": 0,
        "max_tokens": 1024,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }
    if schema is not None:
        # Use json_schema (strict=False) so nullable fields work across Groq model families;
        # Pydantic validates strictly on receipt.
        body["response_format"] = _groq_strict_schema(schema)
    request = Request(
        "https://api.groq.com/openai/v1/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
            "User-Agent": "ClaimGuardAI/1.0",
        },
    )
    with opener(request, timeout=20) as response:
        payload = _read_response(response)
    if not isinstance(payload, dict):
        raise ValueError("Groq response must be an object")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise ValueError("Groq returned no choices")
    message = choices[0].get("message")
    if not isinstance(message, dict) or not isinstance(message.get("content"), str):
        raise ValueError("Groq message content missing")
    return _strip_code_fence(message["content"]), model


def _error_label(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        return f"HTTP {exc.code}"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, URLError):
        return "network error"
    return "validation error"


def generate_draft(prompt: str, mode: str, draft_cls, offline_fn, opener=urlopen):
    """Generate a validated Draft using offline, Gemini, Groq, or auto failover."""
    if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 400:
        raise ValueError("Enter a policy instruction of 1 to 400 characters")
    if mode not in {"offline", "gemini", "groq", "auto"}:
        raise ValueError("Choose offline, Gemini, Groq, or auto authoring")
    if mode == "offline":
        return offline_fn(prompt), "offline"

    if mode == "auto":
        order = [p for p in ("gemini", "groq") if os.getenv(f"{p.upper()}_API_KEY")]
        if not order:
            return offline_fn(prompt), "offline (no AI API keys configured)"
    else:
        if not os.getenv(f"{mode.upper()}_API_KEY"):
            label = "Gemini" if mode == "gemini" else "Groq"
            return offline_fn(prompt), f"offline (no {label} key)"
        order = [mode]

    schema = draft_cls.model_json_schema()
    errors: list[str] = []
    for provider in order:
        label = "Gemini" if provider == "gemini" else "Groq"
        if not CIRCUIT_BREAKER.allow(provider):
            errors.append(f"{label} circuit open")
            continue
        try:
            if provider == "gemini":
                text, model = _call_gemini_raw(prompt, SYSTEM_PROMPT, schema, opener)
            else:
                text, model = _call_groq_raw(prompt, SYSTEM_PROMPT, schema, opener)
            if not text or text == "null":
                raise ValueError("ambiguous or empty draft")
            result = draft_cls.model_validate_json(text)
            CIRCUIT_BREAKER.record_success(provider)
            return result, f"{label} {model}"
        except ValueError as exc:
            # Propagate invalid model env var explicitly when not failing over
            if str(exc) in {"Invalid GEMINI_MODEL", "Invalid GROQ_MODEL"} and mode != "auto":
                raise
            err = _error_label(exc)
            CIRCUIT_BREAKER.record_failure(provider, err)
            errors.append(f"{label} {err}")
        except (HTTPError, URLError, KeyError, IndexError, TimeoutError, TypeError, RuntimeError) as exc:
            err = _error_label(exc)
            CIRCUIT_BREAKER.record_failure(provider, err)
            errors.append(f"{label} {err}")

    summary = "; ".join(errors) if errors else "AI unavailable"
    try:
        return offline_fn(prompt), f"offline ({summary})"
    except ValueError as exc:
        raise ValueError(
            f"AI drafting failed ({summary}). Use an offline template or structured draft."
        ) from exc


def deterministic_explanation(rule: dict) -> str:
    """Plain-English explanation constructed strictly from validated rule fields."""
    if rule["kind"] == "line_units":
        return (
            f"Flags claim lines billed with code {rule['code']} when reported units exceed "
            f"{rule['limit']} (strictly greater than {rule['limit']}). Active for service dates "
            f"from {rule['effective']} through the day before {rule['expires']}. "
            "Findings are local review leads requiring human verification."
        )
    return (
        f"Flags claim lines billed with code {rule['code']} when code {rule['other_code']} "
        f"appears on the same service date for the same provider and beneficiary. Active from "
        f"{rule['effective']} through the day before {rule['expires']}. "
        "Findings are local review leads requiring human verification."
    )


def explain_rule(rule: dict, mode: str = "auto", opener=urlopen) -> tuple[str, str]:
    """Generate a concise human-readable explanation of a validated local rule draft."""
    if mode not in {"offline", "gemini", "groq", "auto"}:
        raise ValueError("Choose offline, Gemini, Groq, or auto")
    if mode == "offline":
        return deterministic_explanation(rule), "offline"
    summary_payload = json.dumps({
        "kind": rule["kind"],
        "code": rule["code"],
        "other_code": rule.get("other_code"),
        "limit": rule.get("limit"),
        "effective": str(rule["effective"]),
        "expires_exclusive": str(rule["expires"]),
    })
    order = (
        [p for p in ("gemini", "groq") if os.getenv(f"{p.upper()}_API_KEY")]
        if mode == "auto"
        else ([mode] if os.getenv(f"{mode.upper()}_API_KEY") else [])
    )
    if not order:
        return deterministic_explanation(rule), "offline (no AI API key configured)"
    errors: list[str] = []
    for provider in order:
        label = "Gemini" if provider == "gemini" else "Groq"
        if not CIRCUIT_BREAKER.allow(provider):
            errors.append(f"{label} circuit open")
            continue
        try:
            if provider == "gemini":
                text, model = _call_gemini_raw(summary_payload, EXPLAIN_SYSTEM_PROMPT, None, opener)
            else:
                text, model = _call_groq_raw(summary_payload, EXPLAIN_SYSTEM_PROMPT, None, opener)
            text = text.strip()
            if len(text) < 20:
                raise ValueError("explanation too short")
            CIRCUIT_BREAKER.record_success(provider)
            return text[:1200], f"{label} {model}"
        except (HTTPError, URLError, ValueError, KeyError, IndexError, TimeoutError, TypeError, RuntimeError) as exc:
            err = _error_label(exc)
            CIRCUIT_BREAKER.record_failure(provider, err)
            errors.append(f"{label} {err}")
    return deterministic_explanation(rule), f"offline ({'; '.join(errors)})"
