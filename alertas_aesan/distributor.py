"""Distribuidor: entrega cada alerta pendiente a cada canal, con reintentos entre ejecuciones."""

from __future__ import annotations

import logging

from .channels import Channel
from .state import State

log = logging.getLogger(__name__)


def distribute(state: State, channels: list[Channel], retry_days: int) -> list[str]:
    """Devuelve la lista de errores; un canal que falla no bloquea a los demás."""
    errors: list[str] = []
    for channel in channels:
        state.start_channel(channel.name, retry_days)
        for alert in state.pending(channel.name, retry_days):
            try:
                channel.send(alert)
            except Exception as exc:  # noqa: BLE001 - se reintenta en la siguiente ejecución
                errors.append(f"{channel.name}: {alert.id}: {exc}")
                log.warning("Fallo enviando %s a %s: %s", alert.id, channel.name, exc)
                break  # conserva el orden: lo pendiente se reintenta en la próxima ejecución
            state.mark_delivered(alert.id, channel.name)
            state.save()
            log.info("Enviada %s a %s", alert.id, channel.name)
    return errors
