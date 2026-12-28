"""Checks a reCAPTCHA v3 token with Google. A token can be checked only once,
so we do it once when a session starts and then rely on our own session token."""
import httpx

from .config import settings

VERIFY_URL = "https://www.google.com/recaptcha/api/siteverify"


def verify(token: str, remote_ip: str | None, action: str = settings.recaptcha_action) -> tuple[bool, str]:
    try:
        resp = httpx.post(
            VERIFY_URL,
            data={"secret": settings.recaptcha_secret, "response": token, "remoteip": remote_ip or ""},
            timeout=5,
        )
        data = resp.json()
    except (httpx.HTTPError, ValueError):
        return False, "unreachable"

    if not data.get("success"):
        return False, ",".join(data.get("error-codes", [])) or "failed"
    if data.get("action") != action:
        return False, "wrong_action"
    if data.get("score", 0.0) < settings.recaptcha_min_score:
        return False, "low_score"
    if data.get("hostname") not in settings.allowed_hostnames:
        return False, "wrong_hostname"
    return True, "ok"
