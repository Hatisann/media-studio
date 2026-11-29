from pathlib import Path
import os
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def resolve_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else BASE_DIR / path


class Settings:
    """Small environment-backed settings object; .env stays optional for the MVP."""

    app_name: str = os.getenv("APP_NAME", "AI Media Studio")
    database_path: Path = resolve_path(os.getenv("DATABASE_PATH", "data/ai_media_studio.db"))
    upload_dir: Path = resolve_path(os.getenv("UPLOAD_DIR", "data/uploads"))
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(500 * 1024 * 1024)))
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-6-luna")
    openai_timeout_seconds: int = int(os.getenv("OPENAI_TIMEOUT_SECONDS", "120"))
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen")
    gemini_pronunciation_model: str = (
        os.getenv("GEMINI_PRONUNCIATION_MODEL", "gemini-3.1-flash-lite").strip()
        or "gemini-3.1-flash-lite"
    )
    gemini_timeout_seconds: int = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "600"))
    pexels_api_key: str = os.getenv("PEXELS_API_KEY", "").strip()
    pexels_timeout_seconds: int = int(os.getenv("PEXELS_TIMEOUT_SECONDS", "30"))
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    anthropic_pronunciation_model: str = os.getenv(
        "ANTHROPIC_PRONUNCIATION_MODEL", "claude-haiku-5-5"
    )
    anthropic_timeout_seconds: int = int(os.getenv("ANTHROPIC_TIMEOUT_SECONDS", "120"))
    voicevox_base_url: str = os.getenv("VOICEVOX_BASE_URL", "http://127.0.0.1:50021").rstrip("/")
    voicevox_timeout_seconds: int = int(os.getenv("VOICEVOX_TIMEOUT_SECONDS", "600"))
    youtube_client_secrets_file: str = os.getenv(
        "YOUTUBE_CLIENT_SECRETS_FILE",
        "data/google-client-secret.json",
    )
    youtube_oauth_token_file: str = os.getenv(
        "YOUTUBE_OAUTH_TOKEN_FILE",
        "data/youtube-oauth-token.json",
    )
    youtube_channel_id: str = os.getenv(
        "YOUTUBE_CHANNEL_ID",
        "UCYrhO2rr4HClqAUhhS1R3_A",
    )


settings = Settings()
