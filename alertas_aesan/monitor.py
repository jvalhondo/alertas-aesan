"""Monitor: latido externo y aviso técnico cuando algo falla."""

from __future__ import annotations

import logging

import requests

log = logging.getLogger(__name__)


def heartbeat(url: str | None, ok: bool, detail: str = "") -> None:
    """Avisa a un servicio tipo healthchecks.io. Si deja de llegar, ese servicio avisa a la persona."""
    if not url:
        return
    target = url.rstrip("/") + ("" if ok else "/fail")
    try:
        requests.post(target, data=detail.encode("utf-8")[:10000], timeout=10)
    except requests.RequestException as exc:
        log.warning("No se pudo enviar el latido: %s", exc)


def ops_alert(server: str, topic: str | None, message: str) -> None:
    if not topic:
        return
    try:
        requests.post(
            server.rstrip("/"),
            json={"topic": topic, "title": "alertas-aesan: fallo", "message": message[:3000],
                  "tags": ["rotating_light"], "priority": 4},
            timeout=10,
        ).raise_for_status()
    except requests.RequestException as exc:
        log.warning("No se pudo enviar el aviso técnico: %s", exc)
