"""Una ejecución completa: extraer, guardar estado, distribuir y avisar al monitor."""

from __future__ import annotations

import logging
import sys
import time

import requests

from .channels import Channel, NtfyChannel
from .config import Settings
from .distributor import distribute
from .extractor import ExtractionError, fetch_category
from .monitor import heartbeat, ops_alert
from .state import BOOTSTRAP, State, now_iso

log = logging.getLogger("alertas_aesan")


def build_channels(settings: Settings) -> list[Channel]:
    channels: list[Channel] = []
    if settings.ntfy_topic:
        channels.append(NtfyChannel(settings.ntfy_server, settings.ntfy_topic))
    return channels


def run(settings: Settings, session: requests.Session | None = None) -> int:
    http = session or requests.Session()
    state = State.load(settings.state_path)
    channels = build_channels(settings)
    if not channels:
        log.warning("No hay canales configurados (falta NTFY_TOPIC): solo se actualizará el estado.")

    errors: list[str] = []
    found = []
    for i, category in enumerate(settings.categories):
        if i:
            time.sleep(2)  # pausa entre peticiones por respeto a la web
        try:
            found.extend(fetch_category(category, http))
        except ExtractionError as exc:
            errors.append(str(exc))

    bootstrap = state.is_empty()
    new = [a for a in found if not state.knows(a.id)]
    for alert in new:
        # En el primer arranque se marcan como ya enviadas para no mandar una avalancha.
        delivered = {BOOTSTRAP: now_iso()} if bootstrap else {}
        state.add(alert, delivered)
    state.data.pop("last_run", None)  # sin marca de tiempo: solo hay commit si cambian las alertas
    state.prune(settings.max_alerts_kept)
    state.save()
    log.info("Alertas leídas: %d, nuevas: %d%s", len(found), len(new), " (arranque inicial)" if bootstrap else "")

    errors.extend(distribute(state, channels, settings.retry_days))

    if errors:
        detail = "\n".join(errors)
        log.error(detail)
        ops_alert(settings.ntfy_server, settings.ntfy_ops_topic, detail)
        heartbeat(settings.healthcheck_url, ok=False, detail=detail)
        return 1
    heartbeat(settings.healthcheck_url, ok=True)
    return 0


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    sys.exit(run(Settings.from_env()))


if __name__ == "__main__":
    main()
