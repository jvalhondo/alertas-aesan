from __future__ import annotations

from typing import Protocol

from ..models import Alert


class Channel(Protocol):
    name: str

    def send(self, alert: Alert) -> None:
        """Envía la alerta. Debe lanzar una excepción si el envío falla."""
