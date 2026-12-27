"""Posts rows to the Google Sheet through an Apps Script web app.
Runs in a background thread so the visitor never waits on the sheet."""
import logging
import threading

import httpx

from .config import settings

log = logging.getLogger(__name__)


def post(kind: str, data: dict) -> None:
    if not settings.sheets_webhook_url:
        log.warning("SHEETS_WEBHOOK_URL not set, skipping %s: %s", kind, data)
        return
    threading.Thread(target=_send, args=(kind, data), daemon=True).start()


def _send(kind: str, data: dict) -> None:
    body = {"secret": settings.sheets_secret, "type": kind, **data}
    try:
        # Apps Script answers a POST with a 302 to the result page, so follow it
        resp = httpx.post(settings.sheets_webhook_url, json=body, timeout=20, follow_redirects=True)
    except Exception:
        log.exception("Sheet post failed for %s", kind)
        return

    try:
        result = resp.json()
    except ValueError:
        # Not JSON: usually a Google sign-in or error page, or an empty body
        log.error(
            "Sheet gave no JSON for %s: status=%s url=%s body=%r",
            kind, resp.status_code, resp.url, resp.text[:300],
        )
        return

    if not result.get("ok"):
        log.error("Sheet rejected %s: %s", kind, result)
