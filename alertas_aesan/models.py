"""Contrato entre el extractor y el distribuidor: la alerta normalizada."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

# Sin exigir "Ref." delante: AESAN escribe "Ref. ES…", "Ref ES…", "Ref: ES…" o "Ref:ES…".
_REF_RE = re.compile(r"\bES\s*(\d{4})\s*/\s*(\d+)", re.IGNORECASE)
_UPDATE_ID_RE = re.compile(r"ampliacion|correc|[_-](?:amp|rev)(?:[_-]|\d|$)", re.IGNORECASE)
_UPDATE_TITLE_RE = re.compile(r"^\s*(?:ampliaci[oó]n|correcci[oó]n)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Alert:
    id: str  # slug estable del enlace de detalle, p. ej. "2026_94" o "2026_55_ampliacion_1"
    category: str  # clave de categoría de config.CATEGORIES
    title: str
    date: str  # ISO 8601 (AAAA-MM-DD)
    url: str
    republished: bool = False  # AESAN ha cambiado la fecha de una ficha que ya se conocía

    @property
    def is_update(self) -> bool:
        """Las ampliaciones, correcciones y fichas actualizadas: nada de esto es una alerta nueva.

        AESAN no siempre usa "ampliacion" en el slug: también publica ampliaciones
        con "_amp" (p. ej. "2026_94_amp") o sin marca en el id (p. ej. "2026_86").
        """
        return self.republished or bool(_UPDATE_ID_RE.search(self.id) or _UPDATE_TITLE_RE.search(self.title))

    @property
    def reference(self) -> str | None:
        """Referencia oficial del caso (p. ej. "ES2026/087"), o None si el título no la lleva.

        Es lo único que relaciona de forma fiable una ampliación con su alerta: el número
        del id no sirve ("2026_46_Ampliacion" amplía la "2026_45").
        """
        match = _REF_RE.search(self.title)
        return f"ES{match.group(1)}/{int(match.group(2)):03d}" if match else None

    def to_dict(self) -> dict:
        """Los datos de la ficha. `republished` no va: el estado guarda cuándo pasó, no un sí o no."""
        data = asdict(self)
        del data["republished"]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Alert":
        return cls(**{k: data[k] for k in ("id", "category", "title", "date", "url")}, republished="republished" in data)
