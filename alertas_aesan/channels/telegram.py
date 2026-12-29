"""Canal de Telegram: un bot publica cada alerta en un canal público."""

from __future__ import annotations

import html

import requests

from ..config import CATEGORY_LABELS, REPUBLISHED_NOTE
from ..models import Alert

API_URL = "https://api.telegram.org"


def format_message(alert: Alert) -> dict:
    kind = "ℹ️ Actualización de una alerta" if alert.is_update else "⚠️ Nueva alerta alimentaria"
    day, month, year = alert.date[8:10], alert.date[5:7], alert.date[0:4]
    category = CATEGORY_LABELS.get(alert.category, alert.category)
    note = f"{REPUBLISHED_NOTE}\n\n" if alert.republished else ""
    return {
        "text": f"<b>{kind}</b>\n\n{html.escape(alert.title)}\n\n{note}Fuente: AESAN, ficha del {day}/{month}/{year}\nCategoría: {html.escape(category)}",
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
        "reply_markup": {"inline_keyboard": [[{"text": "Ver la ficha en AESAN", "url": alert.url}]]},
    }


class TelegramChannel:
    name = "telegram"

    def __init__(self, token: str, channel: str, session: requests.Session | None = None, timeout: int = 20):
        self.token = token
        self.channel = channel  # nombre público, sin @
        self.http = session or requests.Session()
        self.timeout = timeout

    def publish(self, payload: dict) -> None:
        # La URL lleva el token, y los errores de requests incluyen la URL: nunca se propagan tal cual,
        # porque acaban en los logs y en los avisos técnicos.
        try:
            response = self.http.post(
                f"{API_URL}/bot{self.token}/sendMessage",
                json={"chat_id": f"@{self.channel}", **payload}, timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise RuntimeError(f"Telegram no responde ({type(exc).__name__})") from None
        try:
            answer = response.json()
        except ValueError:
            answer = {}
        if not answer.get("ok"):
            detail = answer.get("description", "respuesta inesperada")
            raise RuntimeError(f"Telegram rechazó el mensaje (HTTP {response.status_code}): {detail}")

    def send(self, alert: Alert) -> None:
        self.publish(format_message(alert))
