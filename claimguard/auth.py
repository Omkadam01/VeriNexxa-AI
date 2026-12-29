"""Server-side authentication, signed sessions, CSRF, and brute-force defense for VeriNexxa.

Uses Python standard library only (PBKDF2-HMAC-SHA256 + HMAC-SHA256 signed cookies).
Three access levels when VERINEXXA_EVALUATOR_PASSWORD_HASH (or VERINEXXA_REQUIRE_AUTH) is set:
  1. unauthenticated — login screen only (/login + minimal /healthz)
  2. evaluator       — read-only synthetic demonstration workspace across all 4 modules
  3. admin           — authorized rule edits, AI operations, uploads, and audit updates

Never logs passwords, hashes, tokens, session secrets, or cookie values.
"""
import base64
from collections import deque
import hashlib
import hmac
from http.cookies import SimpleCookie
import json
import logging
import os
import secrets
from threading import Lock
import time

SESSION_COOKIE = "vn_session"
PBKDF2_ALGO = "pbkdf2_sha256"
DEFAULT_ITERATIONS = 260_000
DEFAULT_SESSION_TTL = 4 * 60 * 60  # 4 hours
MIN_SESSION_TTL = 60
MAX_SESSION_TTL = 24 * 60 * 60


def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def hash_password(password: str, iterations: int = DEFAULT_ITERATIONS) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    if not isinstance(password, str) or not password:
        raise ValueError("Password must be a non-empty string")
    if iterations < 100_000:
        raise ValueError("PBKDF2 iterations must be at least 100,000")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{PBKDF2_ALGO}${iterations}${_b64e(salt)}${_b64e(dk)}"


def verify_password(password: str, encoded: str) -> bool:
    """Verify a password against a stored PBKDF2-HMAC-SHA256 hash using timing-safe compare."""
    if not isinstance(password, str) or not password or not isinstance(encoded, str):
        return False
    parts = encoded.strip().split("$")
    if len(parts) != 4 or parts[0] != PBKDF2_ALGO:
        return False
    try:
        iterations = int(parts[1])
        if not (10_000 <= iterations <= 2_000_000):
            return False
        salt = _b64d(parts[2])
        expected = _b64d(parts[3])
    except Exception:
        return False
    if not salt or not expected:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def generate_evaluator_password() -> str:
    """Generate a high-entropy, human-typeable evaluator password."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    groups = ["".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(4)]
    return "VNX-" + "-".join(groups)


class LoginLimiter:
    """Thread-safe brute-force defense with per-IP and global failure windows."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 900, global_max: int = 60):
        self.max_failures = max(1, max_failures)
        self.window_seconds = max(30, window_seconds)
        self.global_max = max(5, global_max)
        self._lock = Lock()
        self._by_ip: dict[str, deque[float]] = {}
        self._global: deque[float] = deque()

    def _prune(self, bucket: deque[float], cutoff: float) -> None:
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

    def check(self, client_ip: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            self._prune(self._global, cutoff)
            if len(self._global) >= self.global_max:
                retry = max(1, int(self.window_seconds - (now - self._global[0])))
                return False, retry
            bucket = self._by_ip.get(client_ip)
            if bucket is None:
                return True, 0
            self._prune(bucket, cutoff)
            if len(bucket) >= self.max_failures:
                retry = max(1, int(self.window_seconds - (now - bucket[0])))
                return False, retry
            if not bucket:
                self._by_ip.pop(client_ip, None)
            return True, 0

    def record_failure(self, client_ip: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            self._prune(self._global, cutoff)
            self._global.append(now)
            if len(self._by_ip) > 4096:
                stale = [ip for ip, b in self._by_ip.items() if not b or b[-1] < cutoff]
                for ip in stale:
                    self._by_ip.pop(ip, None)
            bucket = self._by_ip.setdefault(client_ip, deque())
            self._prune(bucket, cutoff)
            bucket.append(now)

    def record_success(self, client_ip: str) -> None:
        with self._lock:
            self._by_ip.pop(client_ip, None)


class AuthManager:
    """Manages evaluator/admin verification, signed session cookies, revocation, and CSRF."""

    def __init__(
        self,
        evaluator_hash: str | None = None,
        session_secret: str | None = None,
        session_ttl: int | None = None,
        require_auth: bool | None = None,
        max_login_failures: int | None = None,
        login_window_seconds: int | None = None,
    ):
        self.evaluator_hash = (
            os.getenv("VERINEXXA_EVALUATOR_PASSWORD_HASH", "").strip()
            if evaluator_hash is None
            else evaluator_hash.strip()
        )
        raw_secret = (
            os.getenv("VERINEXXA_SESSION_SECRET", "").strip()
            if session_secret is None
            else session_secret.strip()
        )
        if raw_secret:
            self._secret = raw_secret.encode("utf-8")
        else:
            self._secret = secrets.token_bytes(32)
            if self.evaluator_hash:
                logging.warning("VERINEXXA_SESSION_SECRET not set; using ephemeral session key.")

        if session_ttl is None:
            raw_ttl = os.getenv("VERINEXXA_SESSION_TTL_SECONDS", "").strip()
            try:
                ttl = int(raw_ttl) if raw_ttl else DEFAULT_SESSION_TTL
            except ValueError:
                ttl = DEFAULT_SESSION_TTL
        else:
            ttl = session_ttl
        self.session_ttl = max(MIN_SESSION_TTL, min(MAX_SESSION_TTL, ttl))

        if require_auth is None:
            flag = os.getenv("VERINEXXA_REQUIRE_AUTH", "").strip().lower()
            self.auth_required = bool(self.evaluator_hash) or flag in {"1", "true", "yes"}
        else:
            self.auth_required = bool(require_auth)

        max_fail = max_login_failures if max_login_failures is not None else _env_int("VERINEXXA_LOGIN_MAX_FAILURES", 5)
        win_sec = login_window_seconds if login_window_seconds is not None else _env_int("VERINEXXA_LOGIN_WINDOW_SECONDS", 900)
        self.login_limiter = LoginLimiter(max_failures=max_fail, window_seconds=win_sec)
        self._revoked_lock = Lock()
        self._revoked: dict[str, int] = {}

    def verify_evaluator(self, password: str) -> bool:
        if not self.evaluator_hash:
            return False
        return verify_password(password, self.evaluator_hash)

    def create_session(self, role: str) -> tuple[str, dict]:
        if role not in {"evaluator", "admin"}:
            raise ValueError("Invalid session role")
        now = int(time.time())
        payload = {
            "role": role,
            "iat": now,
            "exp": now + self.session_ttl,
            "sid": secrets.token_hex(16),
            "csrf": secrets.token_urlsafe(24),
        }
        encoded = _b64e(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        sig = hmac.new(self._secret, encoded.encode("ascii"), hashlib.sha256).digest()
        return f"{encoded}.{_b64e(sig)}", payload

    def verify_session(self, token: str | None) -> dict | None:
        if not token or not isinstance(token, str) or "." not in token:
            return None
        parts = token.split(".")
        if len(parts) != 2:
            return None
        encoded, sig_b64 = parts
        expected_sig = _b64e(hmac.new(self._secret, encoded.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig_b64, expected_sig):
            return None
        try:
            payload = json.loads(_b64d(encoded).decode("utf-8"))
        except Exception:
            return None
        if not isinstance(payload, dict):
            return None
        role = payload.get("role")
        exp = payload.get("exp")
        sid = payload.get("sid")
        csrf = payload.get("csrf")
        if (
            role not in {"evaluator", "admin"}
            or not isinstance(exp, int)
            or not isinstance(sid, str)
            or not isinstance(csrf, str)
        ):
            return None
        now = int(time.time())
        if exp <= now:
            return None
        with self._revoked_lock:
            self._prune_revoked(now)
            if sid in self._revoked:
                return None
        return payload

    def _prune_revoked(self, now: int) -> None:
        if len(self._revoked) > 4096 or (self._revoked and min(self._revoked.values()) <= now):
            expired = [k for k, v in self._revoked.items() if v <= now]
            for k in expired:
                self._revoked.pop(k, None)

    def revoke_session(self, payload: dict | None) -> None:
        if not payload:
            return
        sid = payload.get("sid")
        exp = payload.get("exp")
        if isinstance(sid, str) and isinstance(exp, int):
            with self._revoked_lock:
                self._prune_revoked(int(time.time()))
                self._revoked[sid] = exp

    def parse_cookie(self, cookie_header: str | None) -> str | None:
        if not cookie_header:
            return None
        jar = SimpleCookie()
        try:
            jar.load(cookie_header)
        except Exception:
            return None
        morsel = jar.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def format_cookie(self, token: str, secure: bool = False) -> str:
        attrs = [
            f"{SESSION_COOKIE}={token}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            f"Max-Age={self.session_ttl}",
        ]
        if secure:
            attrs.append("Secure")
        return "; ".join(attrs)

    def clear_cookie(self, secure: bool = False) -> str:
        attrs = [
            f"{SESSION_COOKIE}=",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            "Max-Age=0",
        ]
        if secure:
            attrs.append("Secure")
        return "; ".join(attrs)

    def verify_csrf(self, session: dict, supplied_csrf: str | None) -> bool:
        expected = session.get("csrf", "")
        if not expected or not supplied_csrf or not isinstance(supplied_csrf, str):
            return False
        return hmac.compare_digest(expected.encode("utf-8"), supplied_csrf.strip().encode("utf-8"))


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return max(1, int(raw))
    except ValueError:
        return default
