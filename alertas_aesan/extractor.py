"""Extractor: lee el buscador de AESAN y devuelve alertas normalizadas."""

from __future__ import annotations

import re
import time
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .config import BASE_URL, CATEGORIES, SEARCH_PATH, USER_AGENT
from .models import Alert

MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

MAX_HISTORY_PAGES = 100  # tope de seguridad: hoy el histórico son unas pocas páginas

_ID_RE = re.compile(r"^/alertas/(\d{4}_[\w-]+)$")
_DATE_RE = re.compile(r"(\d{1,2})\s+([A-Za-zÁÉÍÓÚáéíóú]+)\s+(\d{4})")


class ExtractionError(RuntimeError):
    """La web no respondió o su HTML ya no tiene el formato esperado."""


def parse_date(text: str) -> str:
    match = _DATE_RE.search(text or "")
    if not match:
        raise ExtractionError(f"Fecha no reconocida: {text!r}")
    day, month_name, year = match.groups()
    month = MONTHS.get(month_name.lower())
    if not month:
        raise ExtractionError(f"Mes no reconocido: {month_name!r}")
    return f"{int(year):04d}-{month:02d}-{int(day):02d}"


def parse_listing(html: str, category: str) -> list[Alert]:
    """Devuelve las alertas del listado, de la más reciente a la más antigua, sin duplicados."""
    soup = BeautifulSoup(html, "html.parser")
    alerts: list[Alert] = []
    seen: set[str] = set()
    for card in soup.select("a.seeMoreCard[href]"):
        href = card["href"].strip()
        path = href.replace(BASE_URL, "")
        match = _ID_RE.match(path)
        if not match:
            continue
        alert_id = match.group(1)
        if alert_id in seen:
            continue
        seen.add(alert_id)
        text_el = card.select_one(".seeMoreCard__text")
        date_el = card.select_one(".seeMoreCard-heading__value")
        title = " ".join((text_el.get_text() if text_el else card.get("title", "")).split())
        if not title or date_el is None:
            raise ExtractionError(f"Tarjeta de alerta incompleta: {alert_id}")
        alerts.append(
            Alert(
                id=alert_id,
                category=category,
                title=title,
                date=parse_date(date_el.get_text()),
                url=urljoin(BASE_URL, path),
            )
        )
    return alerts


def fetch_category(
    category: str,
    session: requests.Session | None = None,
    timeout: int = 30,
    retry_pause: float = 60,
    page: int = 1,
) -> list[Alert]:
    """Descarga una página de la categoría; por defecto la primera, la única que se vigila.

    Si AESAN no responde, se reintenta una sola vez tras `retry_pause` segundos:
    un corte puntual de su web no debe dar una ejecución fallida. Si el segundo
    intento también falla, se lanza ExtractionError como siempre.
    """
    http = session or requests.Session()
    for attempt in (1, 2):
        try:
            response = http.get(
                BASE_URL + SEARCH_PATH + (f"/{page}" if page > 1 else ""),
                params={"type": CATEGORIES[category]},
                headers={"User-Agent": USER_AGENT, "Accept-Language": "es-ES,es;q=0.9"},
                timeout=timeout,
            )
            response.raise_for_status()
            break
        except requests.RequestException as exc:
            if attempt == 2:
                raise ExtractionError(f"No se pudo leer AESAN ({category}): {exc}") from exc
            time.sleep(retry_pause)
    alerts = parse_listing(response.text, category)
    if not alerts:
        raise ExtractionError(
            f"El listado de '{category}' no tiene alertas: probablemente AESAN ha cambiado su web."
        )
    return alerts


def fetch_history(
    category: str, session: requests.Session | None = None, pause: float = 2
) -> tuple[list[Alert], list[Alert]]:
    """Recorre todas las páginas de la categoría. Devuelve (primera página, resto).

    Solo para la carga puntual del histórico, nunca en la vigilancia periódica. Más allá de la
    última página AESAN repite la última, así que se para al no encontrar nada nuevo.
    """
    http = session or requests.Session()
    first = fetch_category(category, http)
    seen = {a.id for a in first}
    rest: list[Alert] = []
    for page in range(2, MAX_HISTORY_PAGES + 1):
        time.sleep(pause)
        new = [a for a in fetch_category(category, http, page=page) if a.id not in seen]
        if not new:
            return first, rest
        seen.update(a.id for a in new)
        rest.extend(new)
    raise ExtractionError(f"El histórico de '{category}' no se acaba tras {MAX_HISTORY_PAGES} páginas.")
