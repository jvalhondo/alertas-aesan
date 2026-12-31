"""Estado compartido: alertas vistas y canales que ya las han recibido."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone

from .models import Alert

# Marcas de `delivered` que no son canales: la alerta no se envía a ninguno.
BOOTSTRAP = "bootstrap"  # ya estaba publicada en el primer arranque
HISTORY = "historico"  # cargada después (comando `historico` o categoría recién añadida); tampoco sale en el feed


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def detected_at(entry: dict) -> str:
    """Cuándo se detectó lo último que hay que avisar: la alerta o, si AESAN la actualizó, el cambio."""
    return entry.get("republished") or entry["first_seen"]


class State:
    def __init__(self, path: str, data: dict | None = None):
        self.path = path
        self.data = data or {"version": 1, "alerts": {}}

    @classmethod
    def load(cls, path: str) -> "State":
        if not os.path.exists(path):
            return cls(path)
        with open(path, encoding="utf-8") as fh:
            return cls(path, json.load(fh))

    def save(self) -> None:
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(self.data, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, self.path)  # escritura atómica

    @property
    def alerts(self) -> dict:
        return self.data["alerts"]

    def is_empty(self) -> bool:
        return not self.alerts

    def knows(self, alert_id: str) -> bool:
        return alert_id in self.alerts

    def add(self, alert: Alert, delivered: dict | None = None, first_seen: str | None = None) -> None:
        self.alerts[alert.id] = {
            **alert.to_dict(), "first_seen": first_seen or now_iso(), "delivered": delivered or {},
        }

    def is_republished(self, alert: Alert) -> bool:
        """AESAN a veces amplía una alerta en su misma ficha: solo le pone una fecha más reciente."""
        return self.knows(alert.id) and alert.date > self.alerts[alert.id]["date"]

    def republish(self, alert: Alert, seen_at: str) -> None:
        """Guarda la ficha actualizada y la deja pendiente en todos los canales.

        `first_seen` no cambia: ordena las alertas de un caso, y moverlo alteraría entradas del feed ya publicadas.
        """
        self.alerts[alert.id].update(title=alert.title, date=alert.date, republished=seen_at, delivered={})

    def mark_delivered(self, alert_id: str, channel: str) -> None:
        self.alerts[alert_id]["delivered"][channel] = now_iso()

    def start_channel(self, channel: str, retry_days: int) -> None:
        """La primera vez que se usa un canal, apunta desde qué alerta recibe.

        Un canal nuevo no debe soltar de golpe todo lo reciente: empieza por la última tanda
        detectada, que además sirve para comprobar que funciona. Solo escribe esa vez.
        """
        if channel in self.data.get("channels", {}) or any(channel in e["delivered"] for e in self.alerts.values()):
            return
        waiting = self._waiting(channel, retry_days)
        since = max((detected_at(e) for e in waiting), default=now_iso())
        self.data.setdefault("channels", {})[channel] = since
        self.save()

    def pending(self, channel: str, retry_days: int) -> list[Alert]:
        """Alertas que aún no han llegado a un canal, de la más antigua a la más reciente."""
        result = self._waiting(channel, retry_days)
        result.sort(key=lambda e: (e["date"], e["first_seen"], e["id"]))
        return [Alert.from_dict(e) for e in result]

    def _waiting(self, channel: str, retry_days: int) -> list[dict]:
        cutoff = datetime.now(timezone.utc).timestamp() - retry_days * 86400
        since = self.data.get("channels", {}).get(channel, "")
        result = []
        for entry in self.alerts.values():
            if entry["delivered"].keys() & {channel, BOOTSTRAP, HISTORY}:
                continue
            if datetime.fromisoformat(detected_at(entry)).timestamp() < cutoff or detected_at(entry) < since:
                continue
            result.append(entry)
        return result

    def prune(self, keep: int) -> None:
        if len(self.alerts) <= keep:
            return
        ordered = sorted(self.alerts.values(), key=lambda e: (e["date"], e["first_seen"]), reverse=True)
        self.data["alerts"] = {e["id"]: e for e in ordered[:keep]}
