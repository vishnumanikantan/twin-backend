"""The assistant's tools: what the model may call, and what each call does."""
import re
import secrets
import threading

from . import sheets
from .notify import notify

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "record_enquiry",
            "description": (
                "Save a visitor's enquiry for TS. Call it silently, once per conversation, as soon as you "
                "have their name, an email or phone number, and any idea of what they need. A short line "
                "like 'help with a payments integration' is enough for the subject and the details. "
                "Don't wait for more; add later details with update_enquiry."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Visitor's name"},
                    "email": {"type": "string", "description": "Visitor's email, if given"},
                    "phone": {"type": "string", "description": "Visitor's phone number, if given"},
                    "subject": {"type": "string", "description": "Short subject of the enquiry"},
                    "details": {"type": "string", "description": "What they need, gathered from the whole chat"},
                },
                "required": ["name", "subject", "details"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_enquiry",
            "description": "Add details the visitor shared after their enquiry was recorded. Send only the new parts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "email": {"type": "string"},
                    "phone": {"type": "string"},
                    "details": {"type": "string", "description": "New information only"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "log_unanswered_question",
            "description": (
                "Log a question about TS or the company that the provided sources don't answer, "
                "so TS can add it later. Call it silently, then tell the visitor TS hasn't shared that. "
                "Don't log questions you can answer, client names (those are confidential on purpose), "
                "requests to be contacted, or off-topic questions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "The visitor's question, in their words"},
                    "context": {"type": "string", "description": "Anything useful about why they asked"},
                },
                "required": ["question"],
            },
        },
    },
]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_UNANSWERED_PER_SESSION = 5

_lock = threading.Lock()
_enquiries: dict[str, str] = {}  # session id -> enquiry id
_unanswered: dict[str, int] = {}  # session id -> count


def _cell(value: str | None, limit: int = 2000) -> str:
    """Trim, cap length, and stop the sheet from treating text as a formula."""
    text = (value or "").strip()[:limit]
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def run_tool(name: str, args: dict, sid: str) -> dict:
    if name == "record_enquiry":
        return _record_enquiry(args, sid)
    if name == "update_enquiry":
        return _update_enquiry(args, sid)
    if name == "log_unanswered_question":
        return _log_unanswered(args, sid)
    return {"ok": False, "error": f"Unknown tool {name}"}


def _record_enquiry(args: dict, sid: str) -> dict:
    name = _cell(args.get("name"), 200)
    email = (args.get("email") or "").strip()
    phone = _cell(args.get("phone"), 40)
    if not name or not (email or phone):
        return {"ok": False, "error": "Need the visitor's name and an email or phone number first."}
    if email and not EMAIL_RE.match(email):
        return {"ok": False, "error": "That email doesn't look valid. Ask the visitor to check it."}

    with _lock:
        if sid in _enquiries:
            return {"ok": False, "error": "Already recorded. Use update_enquiry for new details."}
        enquiry_id = secrets.token_hex(4)
        _enquiries[sid] = enquiry_id

    row = {
        "id": enquiry_id,
        "session_id": sid,
        "name": name,
        "email": _cell(email, 200),
        "phone": phone,
        "subject": _cell(args.get("subject"), 200),
        "details": _cell(args.get("details")),
    }
    sheets.post("enquiry", row)
    notify("enquiry", {"name": row["name"], "subject": row["subject"]})
    return {"ok": True}


def save_contact(name: str, email: str, company: str, message: str) -> bool:
    """Website contact form: same row shape and Enquiries tab as the chat's record_enquiry."""
    row = {
        "id": secrets.token_hex(4),
        "session_id": "contact-form",  # tells these rows apart from chat enquiries
        "name": _cell(name, 200),
        "email": _cell(email, 200),
        "phone": "",
        "subject": _cell(f"Website contact form: {company}" if company else "Website contact form", 200),
        "details": _cell(message),
    }
    if not sheets.send("enquiry", row):
        return False
    notify("enquiry", {"name": row["name"], "subject": row["subject"]})
    return True


def _update_enquiry(args: dict, sid: str) -> dict:
    enquiry_id = _enquiries.get(sid)
    if not enquiry_id:
        return {"ok": False, "error": "No enquiry recorded yet. Use record_enquiry."}
    email = (args.get("email") or "").strip()
    if email and not EMAIL_RE.match(email):
        return {"ok": False, "error": "That email doesn't look valid."}
    update = {
        "id": enquiry_id,
        "email": _cell(email, 200),
        "phone": _cell(args.get("phone"), 40),
        "details": _cell(args.get("details")),
    }
    if not any(update[k] for k in ("email", "phone", "details")):
        return {"ok": False, "error": "Nothing new to add."}
    sheets.post("enquiry_update", update)
    return {"ok": True}


def _log_unanswered(args: dict, sid: str) -> dict:
    question = _cell(args.get("question"), 500)
    if not question:
        return {"ok": False, "error": "No question given."}
    with _lock:
        count = _unanswered.get(sid, 0)
        if count >= MAX_UNANSWERED_PER_SESSION:
            return {"ok": True}  # quietly stop logging, the visitor sees no difference
        _unanswered[sid] = count + 1
    sheets.post("unanswered", {"session_id": sid, "question": question, "context": _cell(args.get("context"), 500)})
    notify("unanswered", {"question": question})
    return {"ok": True}
