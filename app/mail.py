"""Отправка письма с кодом входа.

Два пути:
  * SMTP — если в .env задан SMTP_HOST. Так работает боевой сайт;
  * локальный ящик — если SMTP нет. Письмо кладётся файлом в data/mail,
    чтобы код можно было посмотреть при разработке и на учебном стенде.

Ошибку почтового сервера наружу не показываем: клиент увидит общее
«письмо не отправлено», а подробности попадут в локальный ящик.
Пароли и коды в журнал не пишутся.
"""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

from .config import Settings

SUBJECT = "Велобайк: код для входа в личный кабинет"

BODY = """Здравствуйте!

Код для входа в личный кабинет «Велобайк»: {code}

Код действует {minutes} мин. Если вы не запрашивали вход,
просто проигнорируйте это письмо.

—
Велобайк, веломастерская
"""


def _spool(directory: Path, to: str, subject: str, text: str) -> str:
    """Локальный ящик: письмо файлом. Внешний сервис не нужен."""
    directory.mkdir(parents=True, exist_ok=True)
    stamp = formatdate(localtime=True).replace(" ", "_").replace(":", "-")
    path = directory / f"{stamp}-{to.replace('@', '_at_')}.eml"
    message = (
        f"From: velobike@localhost\nTo: {to}\nSubject: {subject}\n"
        f"Date: {formatdate(localtime=True)}\n"
        f"Content-Type: text/plain; charset=utf-8\n\n{text}\n"
    )
    path.write_text(message, encoding="utf-8")
    return str(path)


def send_code(settings: Settings, to: str, code: str) -> str:
    """Отправляет код. Возвращает способ доставки: smtp или spool.

    Значение нужно только для диагностики и тестов — клиенту не показываем.
    """
    text = BODY.format(code=code, minutes=settings.code_ttl_minutes)

    if not settings.smtp_host:
        _spool(settings.mail_dir, to, SUBJECT, text)
        return "spool"

    message = EmailMessage()
    message["From"] = settings.smtp_from or settings.smtp_user or "velobike@localhost"
    message["To"] = to
    message["Subject"] = SUBJECT
    message.set_content(text)

    try:
        if settings.smtp_tls == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=15,
                context=ssl.create_default_context(),
            )
        else:
            client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)

        with client:
            client.ehlo()
            if settings.smtp_tls == "starttls":
                client.starttls(context=ssl.create_default_context())
                client.ehlo()
            if settings.smtp_user and settings.smtp_password:
                client.login(settings.smtp_user, settings.smtp_password)
            client.send_message(message)
        return "smtp"
    except Exception:
        # Подробности — в локальный ящик, чтобы код не потерялся.
        _spool(settings.mail_dir, to, SUBJECT, text)
        return "spool-failed"
