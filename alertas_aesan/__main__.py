"""Punto de entrada: buscar alertas, enviarlas y avisar al monitor.

    python -m alertas_aesan          # todo en uno (Docker, cron propio)
    python -m alertas_aesan buscar   # solo lee AESAN y guarda las nuevas en el estado
    python -m alertas_aesan enviar   # solo envía lo pendiente del estado a los canales
    python -m alertas_aesan historico  # carga puntual de las alertas antiguas, sin enviarlas
"""

from __future__ import annotations

import logging
import sys
import time
from collections.abc import Sequence

import requests

from .channels import Channel, NtfyChannel, TelegramChannel
from .config import Settings
from .distributor import distribute
from .extractor import ExtractionError, SourceDownError, fetch_category, fetch_history
from .monitor import heartbeat, ops_alert
from .state import BOOTSTRAP, HISTORY, State, now_iso

log = logging.getLogger("alertas_aesan")


def build_channels(settings: Settings) -> list[Channel]:
    channels: list[Channel] = []
    if settings.ntfy_topic:
        channels.append(NtfyChannel(settings.ntfy_server, settings.ntfy_topic))
    if settings.telegram_token and settings.telegram_channel:
        channels.append(TelegramChannel(settings.telegram_token, settings.telegram_channel))
    return channels


def extract(settings: Settings, session: requests.Session | None = None) -> tuple[list[str], list[str]]:
    """Lee AESAN y guarda en el estado las alertas nuevas. Devuelve los errores y, aparte, las caídas de AESAN."""
    http = session or requests.Session()
    state = State.load(settings.state_path)
    errors: list[str] = []
    outages: list[str] = []
    found = []
    for i, category in enumerate(settings.categories):
        if i:
            time.sleep(2)  # pausa entre peticiones por respeto a la web
        try:
            found.extend(fetch_category(category, http))
        except SourceDownError as exc:
            outages.append(str(exc))
        except ExtractionError as exc:
            errors.append(str(exc))
            found.extend(exc.alerts)

    seen_at = now_iso()  # la misma para toda la tanda: el feed la usa para saber qué alerta es anterior
    republished = 0
    for alert in found:
        if state.is_republished(alert):
            state.republish(alert, seen_at)
            republished += 1

    bootstrap = state.is_empty()
    watched = {e["category"] for e in state.alerts.values()}
    # Una por id: si sale en dos categorías, cuenta la primera.
    new = list({a.id: a for a in reversed(found) if not state.knows(a.id)}.values())[::-1]
    for alert in new:
        # En el primer arranque se marcan como ya enviadas para no mandar una avalancha. Si solo es nueva
        # la categoría, van como histórico: así tampoco entran de golpe en el feed, que ya tiene lectores.
        if bootstrap:
            delivered = {BOOTSTRAP: seen_at}
        elif alert.category not in watched:
            delivered = {HISTORY: seen_at}
        else:
            delivered = {}
        state.add(alert, delivered, first_seen=seen_at)
    state.data.pop("last_run", None)  # sin marca de tiempo: solo hay commit si cambian las alertas
    state.prune(settings.max_alerts_kept)
    state.save()
    log.info(
        "Alertas leídas: %d, nuevas: %d, actualizadas: %d%s",
        len(found), len(new), republished, " (arranque inicial)" if bootstrap else "",
    )
    return errors, outages


def load_history(settings: Settings, session: requests.Session | None = None) -> list[str]:
    """Añade al estado las alertas antiguas que aún ofrece AESAN, sin enviarlas. Devuelve los errores."""
    state = State.load(settings.state_path)
    watched = {e["category"] for e in state.alerts.values()}
    seen_at = now_iso()
    errors: list[str] = []
    for category in settings.categories:
        try:
            first, rest = fetch_history(category, session)
        except ExtractionError as exc:
            errors.append(str(exc))
            continue
        # Si la categoría ya se vigila, lo nuevo de la primera página es de `buscar`: hay que avisar de ello.
        candidates = rest if category in watched else first + rest
        old = [a for a in candidates if not state.knows(a.id)]
        for alert in old:
            state.add(alert, {HISTORY: seen_at}, first_seen=seen_at)
        log.info("Histórico de '%s': %d leídas, %d añadidas", category, len(first) + len(rest), len(old))
    state.prune(settings.max_alerts_kept)
    state.save()
    return errors


def send(settings: Settings) -> list[str]:
    """Envía a cada canal lo que tenga pendiente en el estado. Devuelve los errores."""
    errors: list[str] = []
    if bool(settings.telegram_token) != bool(settings.telegram_channel):
        # La web enlaza el canal con solo TELEGRAM_CHANNEL: sin token, nadie recibiría nada.
        errors.append("telegram: hacen falta TELEGRAM_BOT_TOKEN y TELEGRAM_CHANNEL, y solo está uno de los dos.")
    channels = build_channels(settings)
    if not channels:
        log.warning("No hay canales configurados (NTFY_TOPIC o TELEGRAM_*): no se envía nada.")
        return errors
    return errors + distribute(State.load(settings.state_path), channels, settings.retry_days)


def report(settings: Settings, errors: list[str], outages: Sequence[str] = ()) -> int:
    """Aviso técnico y latido. Devuelve el código de salida.

    Una caída de AESAN no es un fallo ni un éxito: no se manda latido, y si dura más que el margen
    configurado en healthchecks.io, avisa ese servicio. Sin latido nadie se enteraría, así que cuenta como error.
    """
    if outages and not settings.healthcheck_url:
        errors = [*errors, *outages]
        outages = ()
    for outage in outages:
        log.warning("%s. Se reintenta en la próxima ejecución.", outage)
    if errors:
        detail = "\n".join(errors)
        log.error(detail)
        ops_alert(settings.ntfy_server, settings.ntfy_ops_topic, detail)
        heartbeat(settings.healthcheck_url, ok=False, detail=detail)
        return 1
    if not outages:
        heartbeat(settings.healthcheck_url, ok=True)
    return 0


def report_send(settings: Settings, errors: list[str]) -> int:
    """Como `report`, pero sin latido de éxito: solo leer AESAN demuestra que la vigilancia funciona."""
    return report(settings, errors) if errors else 0


def run(settings: Settings, session: requests.Session | None = None) -> int:
    """Ejecución completa: buscar, enviar e informar."""
    errors, outages = extract(settings, session)
    errors.extend(send(settings))
    return report(settings, errors, outages)


COMMANDS = {
    "todo": run,
    "buscar": lambda s: report(s, *extract(s)),
    "enviar": lambda s: report_send(s, send(s)),
    "historico": lambda s: report(s, load_history(s)),
}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    command = sys.argv[1] if len(sys.argv) > 1 else "todo"
    if command not in COMMANDS:
        sys.exit(f"Uso: python -m alertas_aesan [{'|'.join(COMMANDS)}]")
    sys.exit(COMMANDS[command](Settings.from_env()))


if __name__ == "__main__":
    main()
