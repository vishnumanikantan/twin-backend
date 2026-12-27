from fastapi import FastAPI, Header, HTTPException, Request
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Literal
from . import recaptcha, session
from .config import settings
from .llm import ask

app = FastAPI(title="TS Twin API", description="TS digital twin API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class SessionRequest(BaseModel):
    recaptcha_token: str = Field(max_length=4000)
    previous_token: str | None = Field(default=None, max_length=1000)  # keeps the conversation after a re-challenge

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=settings.max_message_chars)
    history: list[Turn] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    reply: str

def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for") 
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"

@app.get("/health")
def health():
    return {"status": "ok", "last-messages": settings.max_output_tokens}

@app.post("/session")
def start_session(body: SessionRequest, request: Request):
    ip = client_ip(request)
    if not session.allow_ip(ip):
        raise HTTPException(429, detail={"reason": "too_many_sessions"})

    ok, why = recaptcha.verify(body.recaptcha_token, ip)
    if not ok:
        raise HTTPException(403, detail={"reason": "recaptcha", "why": why})

    sid = None
    if body.previous_token:
        try:
            sid = session.verify(body.previous_token, allow_expired=True).sid
        except session.SessionError:
            sid = None  # bad old token: just start a fresh conversation

    token, s = session.issue(sid)
    return {
        "token": token,
        "session_id": s.sid,
        "expires_in": settings.session_ttl_seconds,
        "questions_left": settings.max_questions_per_session,
    }

@app.post("/chat")
def chat(body: ChatRequest, authorization: str = Header(default="")):
    token = authorization.removeprefix("Bearer ").strip()
    try:
        s = session.verify(token)
        left = session.take_question(s)
    except session.SessionError as e:
        # "invalid", "expired" or "limit": the widget re-runs reCAPTCHA and retries
        raise HTTPException(401, detail={"reason": e.reason})

    reply = ask(body.message, [t.model_dump() for t in body.history], s.sid)
    return {"reply": reply, "questions_left": left}