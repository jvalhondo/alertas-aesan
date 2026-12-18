"""Contrato entre el extractor y el distribuidor: la alerta normalizada."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

_REF_RE = re.compile(r"Ref\.\s*(ES\d{4}/\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class Alert:
    id: str  # slug estable del enlace de detalle, p. ej. "2026_94" o "2026_55_ampliacion_1"
    category: str  # clave de categoría de config.CATEGORIES
    title: str
    date: str  # ISO 8601 (AAAA-MM-DD)
    url: str

    @property
    def is_update(self) -> bool:
        """Las ampliaciones de información sobre una alerta previa."""
        return "ampliacion" in self.id

    @property
    def reference(self) -> str | None:
        match = _REF_RE.search(self.title)
        return match.group(1) if match else None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Alert":
        return cls(**{k: data[k] for k in ("id", "category", "title", "date", "url")})
