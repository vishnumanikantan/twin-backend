"""Posts rows to the Google Sheet through an Apps Script web app.
post() runs in a background thread so chat visitors never wait on the sheet.
send() waits and says whether the row was saved."""
import logging
import threading

import httpx

from .config import settings

log = logging.getLogger(__name__)


def post(kind: str, data: dict) -> None:
    if not settings.sheets_webhook_url:
        log.warning("SHEETS_WEBHOOK_URL not set, skipping %s: %s", kind, data)
        return
    threading.Thread(target=send, args=(kind, data), daemon=True).start()


def send(kind: str, data: dict) -> bool:
    if not settings.sheets_webhook_url:
        log.error("SHEETS_WEBHOOK_URL not set, %s not saved", kind)
        return False
    body = {"secret": settings.sheets_secret, "type": kind, **data}
    try:
        # Apps Script answers a POST with a 302 to the result page, so follow it
        resp = httpx.post(settings.sheets_webhook_url, json=body, timeout=20, follow_redirects=True)
    except Exception:
        log.exception("Sheet post failed for %s", kind)
        return False

    try:
        result = resp.json()
    except ValueError:
        # Not JSON: usually a Google sign-in or error page, or an empty body
        log.error(
            "Sheet gave no JSON for %s: status=%s url=%s body=%r",
            kind, resp.status_code, resp.url, resp.text[:300],
        )
        return False

    if not result.get("ok"):
        log.error("Sheet rejected %s: %s", kind, result)
        return False
    return True
