"""Canal ntfy: publica cada alerta en un tema; cualquiera suscrito al tema la recibe."""

from __future__ import annotations

import requests

from ..config import CATEGORY_LABELS, REPUBLISHED_NOTE
from ..models import Alert


def format_message(alert: Alert) -> dict:
    kind = "Actualización de alerta" if alert.is_update else "Nueva alerta"
    day, month, year = alert.date[8:10], alert.date[5:7], alert.date[0:4]
    category = CATEGORY_LABELS.get(alert.category, alert.category)
    note = f"{REPUBLISHED_NOTE}\n\n" if alert.republished else ""
    return {
        "title": f"AESAN · {kind}",
        "message": f"{alert.title}\n\n{note}Fuente: AESAN, ficha del {day}/{month}/{year}\nCategoría: {category}",
        "click": alert.url,
        "tags": ["information_source"] if alert.is_update else ["warning"],
        "priority": 3,  # normal: sin sonido de alarma
        "actions": [{"action": "view", "label": "Ver en AESAN", "url": alert.url}],
    }


class NtfyChannel:
    name = "ntfy"

    def __init__(self, server: str, topic: str, session: requests.Session | None = None, timeout: int = 20):
        self.server = server.rstrip("/")
        self.topic = topic
        self.http = session or requests.Session()
        self.timeout = timeout

    def publish(self, payload: dict) -> None:
        response = self.http.post(self.server, json={"topic": self.topic, **payload}, timeout=self.timeout)
        response.raise_for_status()

    def send(self, alert: Alert) -> None:
        self.publish(format_message(alert))
