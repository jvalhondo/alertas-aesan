"""Configuración, leída de variables de entorno."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

BASE_URL = "https://www.aesan.gob.es"
SEARCH_PATH = "/alertas/buscador-alertas"

# Identificadores del filtro "type" del buscador de AESAN.
CATEGORIES = {
    "toda-la-poblacion": "b5c27f12-7f21-4d2e-bc5c-d5186b4d6259",
    "alergias": "8c7503b4-b714-4c08-9d8e-0039a2d03624",
    "complementos": "649ce619-367b-4ad2-96cd-27b905fb6020",
}

CATEGORY_LABELS = {
    "toda-la-poblacion": "Toda la población",
    "alergias": "Alergias e intolerancias",
    "complementos": "Complementos alimenticios",
}

USER_AGENT = "alertas-aesan-bot/0.1 (+aviso de alertas alimentarias)"


def _list(value: str | None, default: list[str]) -> list[str]:
    if not value:
        return default
    return [item.strip() for item in value.split(",") if item.strip()]


@dataclass
class Settings:
    categories: list[str] = field(default_factory=lambda: ["toda-la-poblacion"])
    state_path: str = "data/state.json"
    ntfy_server: str = "https://ntfy.sh"
    ntfy_topic: str | None = None
    ntfy_ops_topic: str | None = None
    healthcheck_url: str | None = None
    retry_days: int = 7  # durante cuántos días se reintenta un envío fallido
    max_alerts_kept: int = 500

    @classmethod
    def from_env(cls) -> "Settings":
        settings = cls(
            categories=_list(os.getenv("CATEGORIES"), ["toda-la-poblacion"]),
            state_path=os.getenv("STATE_PATH") or "data/state.json",
            ntfy_server=(os.getenv("NTFY_SERVER") or "https://ntfy.sh").rstrip("/"),
            ntfy_topic=os.getenv("NTFY_TOPIC") or None,
            ntfy_ops_topic=os.getenv("NTFY_OPS_TOPIC") or None,
            healthcheck_url=os.getenv("HEALTHCHECK_URL") or None,
        )
        unknown = [c for c in settings.categories if c not in CATEGORIES]
        if unknown:
            raise ValueError(f"Categorías desconocidas: {unknown}. Válidas: {list(CATEGORIES)}")
        return settings
