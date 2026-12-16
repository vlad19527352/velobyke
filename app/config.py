"""Настройки сервиса «Велобайк».

Читаются из .env в корне проекта. Внешних зависимостей нет — свой
минимальный разбор формата KEY=VALUE, чтобы сервис запускался
на чистом Python.

Ключ модели живёт только здесь, на сервере. В браузер, ответы API
и логи он не попадает.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"


def load_env(path: Path = ENV_PATH) -> None:
    """Заполняет os.environ значениями из .env, не перетирая уже заданные.

    Уже заданные переменные окружения имеют приоритет: так удобно
    запускать с другими настройками, не правя файл.
    """
    if not path.exists():
        return

    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    return raw in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    """Все настройки сервиса в одном месте."""

    admin_password: str
    session_secret: str
    session_hours: int
    cookie_secure: bool
    force_https: bool

    llm_base_url: str
    llm_model: str
    llm_api_key: str
    llm_timeout: float
    llm_max_tokens: int
    llm_temperature: float
    llm_mode: str
    demo_scenario: str

    daily_limit: int
    db_path: Path

    # Вход клиента по коду из письма.
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    smtp_tls: str
    mail_dir: Path
    code_ttl_minutes: int
    code_attempts: int

    @property
    def llm_enabled(self) -> bool:
        return self.llm_mode == "live"

    @property
    def is_local_provider(self) -> bool:
        """Локальным провайдерам (Ollama, LM Studio) ключ не нужен."""
        host = self.llm_base_url.lower()
        return "localhost" in host or "127.0.0.1" in host or "0.0.0.0" in host

    @property
    def admin_ready(self) -> bool:
        return bool(self.admin_password) and bool(self.session_secret)

    @property
    def mail_ready(self) -> bool:
        """Почта настроена: можно отправлять код настоящим письмом.

        Без SMTP код не теряется — он попадает в локальный ящик
        (data/mail), но клиент его не получит. Для боевого сайта
        нужен SMTP.
        """
        return bool(self.smtp_host)


def load_settings() -> Settings:
    load_env()

    db_raw = _env("DB_PATH", "data/app.db")
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    mail_raw = _env("MAIL_DIR", "data/mail")
    mail_dir = Path(mail_raw)
    if not mail_dir.is_absolute():
        mail_dir = BASE_DIR / mail_dir

    return Settings(
        admin_password=_env("ADMIN_PASSWORD"),
        session_secret=_env("SESSION_SECRET"),
        session_hours=_env_int("SESSION_HOURS", 12),
        cookie_secure=_env_bool("COOKIE_SECURE", False),
        force_https=_env_bool("FORCE_HTTPS", False),
        llm_base_url=_env("LLM_BASE_URL", "http://127.0.0.1:11434/v1"),
        llm_model=_env("LLM_MODEL", "yandexgpt5-lite:latest"),
        llm_api_key=_env("LLM_API_KEY"),
        llm_timeout=_env_float("LLM_TIMEOUT", 60.0),
        llm_max_tokens=_env_int("LLM_MAX_TOKENS", 300),
        llm_temperature=_env_float("LLM_TEMPERATURE", 0.2),
        llm_mode=_env("LLM_MODE", "live").lower(),
        demo_scenario=_env("DEMO_SCENARIO", "ok").lower(),
        daily_limit=_env_int("DAILY_LIMIT", 5),
        db_path=db_path,
        smtp_host=_env("SMTP_HOST"),
        smtp_port=_env_int("SMTP_PORT", 587),
        smtp_user=_env("SMTP_USER"),
        smtp_password=_env("SMTP_PASSWORD"),
        smtp_from=_env("SMTP_FROM") or _env("SMTP_USER"),
        smtp_tls=_env("SMTP_TLS", "starttls").lower(),
        mail_dir=mail_dir,
        code_ttl_minutes=_env_int("CODE_TTL_MINUTES", 10),
        code_attempts=_env_int("CODE_ATTEMPTS", 5),
    )


settings = load_settings()
