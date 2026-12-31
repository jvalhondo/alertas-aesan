import json

import pytest
import requests

from alertas_aesan.__main__ import run
from alertas_aesan.channels.ntfy import format_message
from alertas_aesan.config import REPUBLISHED_NOTE, Settings
from alertas_aesan.models import Alert


class FakeResponse:
    def __init__(self, text="", status=200):
        self.text = text
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, html):
        self.html = html

    def get(self, *args, **kwargs):
        return FakeResponse(self.html)


def settings(tmp_path, **kw):
    return Settings(state_path=str(tmp_path / "state.json"), ntfy_topic="test-topic", **kw)


def test_first_run_does_not_flood(tmp_path, listing_html, monkeypatch):
    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    assert run(settings(tmp_path), FakeSession(listing_html)) == 0
    assert sent == []
    state = json.loads((tmp_path / "state.json").read_text())
    assert "2026_94" in state["alerts"]


def test_new_alert_is_sent_once(tmp_path, listing_html, monkeypatch):
    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    s = settings(tmp_path)
    run(s, FakeSession(listing_html))
    # Simula que la alerta más reciente aún no se había visto.
    state = json.loads((tmp_path / "state.json").read_text())
    del state["alerts"]["2026_94"]
    (tmp_path / "state.json").write_text(json.dumps(state))

    assert run(s, FakeSession(listing_html)) == 0
    assert len(sent) == 1 and sent[0]["click"].endswith("/alertas/2026_94")
    assert run(s, FakeSession(listing_html)) == 0
    assert len(sent) == 1, "una alerta ya enviada no se repite"


def test_failed_send_is_retried(tmp_path, listing_html, monkeypatch):
    s = settings(tmp_path)
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: None)
    run(s, FakeSession(listing_html))
    state = json.loads((tmp_path / "state.json").read_text())
    del state["alerts"]["2026_94"]
    (tmp_path / "state.json").write_text(json.dumps(state))

    def boom(self, p):
        raise RuntimeError("ntfy caído")

    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", boom)
    assert run(s, FakeSession(listing_html)) == 1

    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    assert run(s, FakeSession(listing_html)) == 0
    assert len(sent) == 1


def test_empty_listing_is_reported(tmp_path, monkeypatch):
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: None)
    assert run(settings(tmp_path), FakeSession("<html></html>")) == 1


def test_format_message_update():
    alert = Alert(id="2026_55_ampliacion_1", category="toda-la-poblacion", title="Ampliación de información (Ref. ES2026/469)",
                  date="2026-07-31", url="https://www.aesan.gob.es/alertas/2026_55_ampliacion_1")
    msg = format_message(alert)
    assert msg["title"] == "AESAN · Actualización de alerta"
    assert "31/07/2026" in msg["message"]
    assert msg["priority"] == 3


def test_bootstrap_without_channels_does_not_flood_later(tmp_path, listing_html, monkeypatch):
    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    s = settings(tmp_path)
    s.ntfy_topic = None
    run(s, FakeSession(listing_html))
    s.ntfy_topic = "test-topic"
    assert run(s, FakeSession(listing_html)) == 0
    assert sent == []


def test_state_unchanged_when_nothing_new(tmp_path, listing_html, monkeypatch):
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: None)
    s = settings(tmp_path)
    run(s, FakeSession(listing_html))
    before = (tmp_path / "state.json").read_bytes()
    run(s, FakeSession(listing_html))
    assert (tmp_path / "state.json").read_bytes() == before, "sin alertas nuevas no debe haber commit"


def test_buscar_and_enviar_separately(tmp_path, listing_html, monkeypatch):
    from alertas_aesan.__main__ import extract, send

    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    s = settings(tmp_path)
    run(s, FakeSession(listing_html))
    state = json.loads((tmp_path / "state.json").read_text())
    del state["alerts"]["2026_94"]
    (tmp_path / "state.json").write_text(json.dumps(state))

    assert extract(s, FakeSession(listing_html)) == ([], [])
    assert sent == [], "buscar no envía nada"
    assert send(s) == []
    assert len(sent) == 1 and sent[0]["click"].endswith("/alertas/2026_94")
    assert send(s) == [] and len(sent) == 1, "lo ya enviado queda marcado y no se repite"


def page_html(*ids):
    cards = "".join(
        f'<a class="seeMoreCard" href="/alertas/{i}"><span class="seeMoreCard-heading__value">3 enero 2025</span>'
        f'<span class="seeMoreCard__text">Alerta {i}</span></a>' for i in ids
    )
    return f"<html>{cards}</html>"


class PagedSession:
    """Como AESAN: más allá de la última página repite la última."""

    def __init__(self, *pages):
        self.pages = pages

    def get(self, url, **kwargs):
        last = url.rsplit("/", 1)[1]
        page = int(last) if last.isdigit() else 1
        return FakeResponse(self.pages[min(page, len(self.pages)) - 1])


def test_history_is_loaded_without_sending(tmp_path, monkeypatch):
    from alertas_aesan.__main__ import extract, load_history, send

    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    monkeypatch.setattr("alertas_aesan.extractor.time.sleep", lambda s: None)
    s = settings(tmp_path)
    run(s, FakeSession(page_html("2025_9")))

    # Mientras tanto AESAN publica la 2025_10: es nueva y de ella sí hay que avisar.
    aesan = PagedSession(page_html("2025_10", "2025_9"), page_html("2025_8", "2025_7"), page_html("2025_6"))
    assert load_history(s, aesan) == []
    state = json.loads((tmp_path / "state.json").read_text())["alerts"]
    assert set(state) == {"2025_9", "2025_8", "2025_7", "2025_6"}
    assert list(state["2025_6"]["delivered"]) == ["historico"]
    assert send(s) == [] and sent == []

    before = (tmp_path / "state.json").read_bytes()
    load_history(s, aesan)
    assert (tmp_path / "state.json").read_bytes() == before, "repetir la carga no cambia nada"

    extract(s, aesan)
    send(s)
    assert [p["click"].rsplit("/", 1)[1] for p in sent] == ["2025_10"]


def test_history_of_a_new_category_includes_first_page(tmp_path, monkeypatch):
    from alertas_aesan.__main__ import load_history

    monkeypatch.setattr("alertas_aesan.extractor.time.sleep", lambda s: None)
    s = settings(tmp_path)
    run(s, FakeSession(page_html("2025_9")))
    s.categories = ["alergias"]
    load_history(s, PagedSession(page_html("2025_5"), page_html("2025_4")))
    state = json.loads((tmp_path / "state.json").read_text())["alerts"]
    assert set(state) == {"2025_9", "2025_5", "2025_4"}


def test_broken_card_fails_but_the_others_are_sent(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    s = settings(tmp_path)
    run(s, FakeSession(page_html("2025_1")))
    broken = page_html("2025_3").replace("3 enero 2025", "pronto")
    assert run(s, FakeSession(broken + page_html("2025_2", "2025_1"))) == 1
    assert [p["click"].rsplit("/", 1)[1] for p in sent] == ["2025_2"]


def test_new_category_does_not_flood(tmp_path, monkeypatch):
    from alertas_aesan.feed import feed_entries
    from alertas_aesan.state import State

    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    s = settings(tmp_path)
    run(s, FakeSession(page_html("2025_1")))
    s.categories = ["alergias"]
    assert run(s, FakeSession(page_html("2025_3", "2025_2"))) == 0
    assert sent == []
    assert [e["id"] for e in feed_entries(State.load(s.state_path))] == ["2025_1"]
    # A partir de ahí, lo nuevo de esa categoría sí se envía.
    run(s, FakeSession(page_html("2025_4", "2025_3", "2025_2")))
    assert [p["click"].rsplit("/", 1)[1] for p in sent] == ["2025_4"]


def test_heartbeat_error_does_not_log_the_url(monkeypatch, caplog):
    import requests

    from alertas_aesan.monitor import heartbeat

    def boom(url, **kwargs):
        raise requests.ConnectionError(f"Max retries exceeded with url: {url}")

    monkeypatch.setattr("alertas_aesan.monitor.requests.post", boom)
    heartbeat("https://hc-ping.com/uuid-secreto", ok=True)
    assert "ConnectionError" in caplog.text and "secreto" not in caplog.text


def test_blank_categories_use_the_default(monkeypatch):
    monkeypatch.setenv("CATEGORIES", " , ")
    assert Settings.from_env().categories == ["toda-la-poblacion"]


def test_alert_in_two_categories_is_sent_once(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    monkeypatch.setattr("alertas_aesan.__main__.time.sleep", lambda s: None)
    s = settings(tmp_path)
    run(s, FakeSession(page_html("2025_1")))
    s.categories = ["toda-la-poblacion", "alergias"]  # la segunda, recién añadida, no debe tapar el aviso
    run(s, FakeSession(page_html("2025_2", "2025_1")))
    assert [p["click"].rsplit("/", 1)[1] for p in sent] == ["2025_2"]


class DownSession:
    """AESAN responde con un error HTTP o, sin `status`, no responde."""

    def __init__(self, status=None):
        self.status = status

    def get(self, *args, **kwargs):
        if self.status is None:
            raise requests.ReadTimeout("Read timed out")
        response = requests.Response()
        response.status_code = self.status
        return response


@pytest.fixture
def pings(monkeypatch):
    """Latidos enviados: True si es de éxito, False si es de fallo."""
    sent = []
    monkeypatch.setattr("alertas_aesan.__main__.heartbeat", lambda url, ok, detail="": sent.append(ok))
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: None)
    monkeypatch.setattr("alertas_aesan.extractor.time.sleep", lambda s: None)
    return sent


@pytest.mark.parametrize("status", [None, 503])
def test_outage_neither_fails_nor_sends_a_heartbeat(tmp_path, pings, caplog, status):
    s = settings(tmp_path, healthcheck_url="https://hc.example/x")
    assert run(s, DownSession(status)) == 0
    assert pings == [], "ni éxito ni fallo: si la caída dura, avisa healthchecks.io"
    assert "No se pudo leer AESAN" in caplog.text


def test_outage_fails_if_nobody_watches_the_heartbeat(tmp_path, pings):
    assert run(settings(tmp_path), DownSession()) == 1


def test_client_error_is_not_an_outage(tmp_path, pings):
    s = settings(tmp_path, healthcheck_url="https://hc.example/x")
    assert run(s, DownSession(404)) == 1
    assert pings == [False]


def test_outage_does_not_hide_a_failed_send(tmp_path, pings, monkeypatch):
    s = settings(tmp_path, healthcheck_url="https://hc.example/x")
    monkeypatch.setattr("alertas_aesan.__main__.send", lambda s: ["ntfy caído"])
    assert run(s, DownSession()) == 1
    assert pings == [False]


def test_send_alone_never_reports_success(tmp_path, pings):
    from alertas_aesan.__main__ import COMMANDS

    s = settings(tmp_path, healthcheck_url="https://hc.example/x")
    assert COMMANDS["enviar"](s) == 0
    assert pings == [], "taparía una caída de AESAN detectada por buscar"


def test_republished_page_is_sent_again_once(tmp_path, listing_html, monkeypatch):
    """AESAN a veces amplía una alerta en su misma ficha, solo con una fecha más reciente."""
    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    s = settings(tmp_path)
    run(s, FakeSession(listing_html))
    path = tmp_path / "state.json"
    state = json.loads(path.read_text())
    current = state["alerts"]["2026_94"]["date"]
    state["alerts"]["2026_94"].update(date="2026-12-01", first_seen="2026-12-01T10:00:00+00:00")
    path.write_text(json.dumps(state))

    assert run(s, FakeSession(listing_html)) == 0
    assert [p["click"].rsplit("/", 1)[1] for p in sent] == ["2026_94"]
    assert sent[0]["title"] == "AESAN · Actualización de alerta"
    assert REPUBLISHED_NOTE in sent[0]["message"]
    entry = json.loads(path.read_text())["alerts"]["2026_94"]
    assert entry["date"] == current
    assert entry["first_seen"] == "2026-12-01T10:00:00+00:00"

    before = path.read_bytes()
    assert run(s, FakeSession(listing_html)) == 0
    assert len(sent) == 1 and path.read_bytes() == before


def test_older_date_does_not_resend(tmp_path, listing_html, monkeypatch):
    sent = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: sent.append(p))
    s = settings(tmp_path)
    run(s, FakeSession(listing_html))
    path = tmp_path / "state.json"
    state = json.loads(path.read_text())
    state["alerts"]["2026_94"]["date"] = "2099-01-01"
    path.write_text(json.dumps(state))
    assert run(s, FakeSession(listing_html)) == 0
    assert sent == []
