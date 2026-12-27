"""Our own signed session token, so no Redis is needed.

The token itself proves who the session is and when it expires (HMAC signed).
Question counts and the per-IP limit live in memory. If Render restarts,
they reset, which is fine for a small site."""
import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import asdict, dataclass

from .config import settings


@dataclass
class Session:
    sid: str  # conversation id, kept across re-challenges
    jti: str  # id of this token, new on every challenge
    exp: int  # unix time when the token expires


class SessionError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason  # "invalid", "expired" or "limit"


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(payload: str) -> str:
    mac = hmac.new(settings.session_secret.encode(), payload.encode(), hashlib.sha256).digest()
    return _b64e(mac)


def issue(sid: str | None = None) -> tuple[str, Session]:
    """New token. Pass the old sid to keep the same conversation after a re-challenge."""
    s = Session(
        sid=sid or secrets.token_urlsafe(12),
        jti=secrets.token_urlsafe(12),
        exp=int(time.time()) + settings.session_ttl_seconds,
    )
    payload = _b64e(json.dumps(asdict(s)).encode())
    return f"{payload}.{_sign(payload)}", s


def verify(token: str, allow_expired: bool = False) -> Session:
    try:
        payload, sig = token.split(".")
    except ValueError:
        raise SessionError("invalid")
    if not hmac.compare_digest(sig, _sign(payload)):
        raise SessionError("invalid")
    try:
        s = Session(**json.loads(_b64d(payload)))
    except (ValueError, TypeError):
        raise SessionError("invalid")
    if not allow_expired and s.exp < time.time():
        raise SessionError("expired")
    return s


# ---- question counter, per token ----
_lock = threading.Lock()
_questions: dict[str, tuple[int, int]] = {}  # jti -> (count, exp)


def take_question(s: Session) -> int:
    """Counts one question on this token and returns how many are left."""
    with _lock:
        now = time.time()
        for jti in [k for k, (_, exp) in _questions.items() if exp < now]:
            del _questions[jti]
        count, _ = _questions.get(s.jti, (0, s.exp))
        if count >= settings.max_questions_per_session:
            raise SessionError("limit")
        _questions[s.jti] = (count + 1, s.exp)
        return settings.max_questions_per_session - count - 1


# ---- new sessions per IP, sliding one-hour window ----
_ip_hits: dict[str, deque] = defaultdict(deque)


def allow_ip(ip: str) -> bool:
    with _lock:
        now = time.time()
        hits = _ip_hits[ip]
        while hits and hits[0] < now - 3600:
            hits.popleft()
        if len(hits) >= settings.max_sessions_per_ip_per_hour:
            return False
        hits.append(now)
        return True
