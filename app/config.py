from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # OpenAI
    openai_api_key: str
    openai_model: str = "gpt-4o-mini"
    max_history: int = 8
    max_output_tokens: int = 400
    max_message_chars: int = 1000

    # reCAPTCHA v3
    recaptcha_secret: str
    recaptcha_min_score: float = 0.5
    recaptcha_action: str = "chat"
    recaptcha_contact_action: str = "contact"  # website contact form
    allowed_hostnames: list[str] = ["localhost"]  # hostnames reCAPTCHA reports back

    # our own session tokens
    session_secret: str                      # long random string, e.g. secrets.token_urlsafe(32)
    session_ttl_seconds: int = 600           # 10 minutes
    max_questions_per_session: int = 15
    max_sessions_per_ip_per_hour: int = 5
    company_name: str = "Tathwamayi Solutions"
    company_emails: list[str] = ["tathwamayi@gmail.com", "hello@tathwamayi.com"]
    company_phones: list[str] = ["+91-9061188095"]
    redact_terms: list[str] = []

    # Google Sheet (Apps Script web app)
    sheets_webhook_url: str = ""
    sheets_secret: str = ""

    # CORS
    allowed_origins: list[str] = ["http://localhost:5173"]

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
