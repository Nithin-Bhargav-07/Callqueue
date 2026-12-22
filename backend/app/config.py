import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    pin: str
    session_secret: str
    origin: str = ""
    secure_cookie: bool = False
    ai_mode: str = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    static_dir: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"

    @classmethod
    def from_env(cls):
        return cls(
            database_url=os.getenv("DATABASE_URL", "sqlite:///./callqueue.db"),
            pin=os.getenv("APP_PIN", ""),
            session_secret=os.getenv("SESSION_SECRET", ""),
            origin=os.getenv("APP_ORIGIN", "").rstrip("/"),
            secure_cookie=os.getenv("SECURE_COOKIE", "false").lower() == "true",
            ai_mode=os.getenv("AI_MODE", "mock"),
            gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        )

    def validate(self):
        if len(self.pin) < 6 or not self.pin.isdigit():
            raise ValueError("APP_PIN must contain at least six digits")
        if len(self.session_secret) < 32:
            raise ValueError("SESSION_SECRET must have at least 32 characters")
        if self.ai_mode not in {"mock", "gemini"}:
            raise ValueError("AI_MODE must be mock or gemini")
        if self.secure_cookie and not self.origin.startswith("https://"):
            raise ValueError("Set the HTTPS APP_ORIGIN for secure deployment")
