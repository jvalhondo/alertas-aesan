import pytest

from alertas_aesan.extractor import ExtractionError, parse_date, parse_listing


def test_parse_date_spanish_months():
    assert parse_date("18 Diciembre 2026") == "2026-12-18"
    assert parse_date(" 04 Agosto 2026 ") == "2026-08-04"
    with pytest.raises(ExtractionError):
        parse_date("sin fecha")


def test_parse_listing_real_html(listing_html):
    alerts = parse_listing(listing_html, "toda-la-poblacion")
    ids = [a.id for a in alerts]
    assert len(ids) == len(set(ids)), "los duplicados del listado se eliminan"
    assert 10 <= len(alerts) <= 20
    first = alerts[0]
    assert first.id == "2026_94"
    assert first.date == "2026-12-18"
    assert first.url == "https://www.aesan.gob.es/alertas/2026_94"
    assert first.reference == "ES2026/747"
    assert first.title.startswith("Alerta por presencia de semillas de Abrus precatorius")
    assert any(a.is_update for a in alerts)


def test_parse_listing_without_cards_returns_empty():
    assert parse_listing("<html><body>Mantenimiento</body></html>", "toda-la-poblacion") == []
