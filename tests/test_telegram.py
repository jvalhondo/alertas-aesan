import json

import pytest
import requests

from alertas_aesan.__main__ import send
from alertas_aesan.channels.telegram import TelegramChannel, format_message
from alertas_aesan.config import Settings, telegram_channel
from alertas_aesan.feed import build_index, build_llms_txt
from alertas_aesan.models import Alert
from alertas_aesan.state import State, now_iso

TOKEN = "123:secreto"
BASE = "https://example.test/alertas/"


def alert(number, title="Alerta por Listeria en queso <curado> & tierno (Ref. ES2026/001)"):
    return Alert(id=f"2026_{number}", category="toda-la-poblacion", title=title, date="2026-12-21",
                 url=f"https://www.aesan.gob.es/alertas/2026_{number}")


def body_bytes(body):
    return json.dumps(body).encode()


class FakeSession:
    def __init__(self, status=200, body=None, error=None):
        self.status, self.body, self.error, self.calls = status, body or {"ok": True}, error, []

    def post(self, url, json, timeout):
        self.calls.append((url, json))
        if self.error:
            raise self.error
        response = requests.Response()
        response.status_code = self.status
        response._content = body_bytes(self.body)
        return response


def test_message_is_escaped_and_links_to_aesan():
    http = FakeSession()
    TelegramChannel(TOKEN, "canal", http).send(alert(1))
    url, payload = http.calls[0]
    assert url == f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    assert payload["chat_id"] == "@canal"
    assert "queso &lt;curado&gt; &amp; tierno" in payload["text"]
    assert "Fuente: AESAN, ficha del 21/12/2026" in payload["text"]
    assert payload["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("/alertas/2026_1")


def test_updates_are_labelled():
    assert "Actualización" in format_message(alert("1_ampliacion"))["text"]


@pytest.mark.parametrize("http", [
    FakeSession(error=requests.ConnectionError(f"Max retries exceeded with url: /bot{TOKEN}/sendMessage")),
    FakeSession(status=403, body={"ok": False, "description": "Forbidden: bot is not a member of the channel chat"}),
])
def test_errors_never_show_the_token(http):
    with pytest.raises(RuntimeError) as error:
        TelegramChannel(TOKEN, "canal", http).send(alert(1))
    assert "secreto" not in str(error.value)
    assert error.value.__suppress_context__ or error.value.__context__ is None


@pytest.mark.parametrize("value", ["canal_1", "@canal_1", "https://t.me/canal_1", "t.me/canal_1/"])
def test_channel_name_formats(value):
    assert telegram_channel(value) == "canal_1"


def test_channel_name_invalid_or_empty():
    assert telegram_channel("") is None
    with pytest.raises(ValueError):
        telegram_channel("https://t.me/+enlacePrivado")


@pytest.fixture
def telegram(tmp_path, monkeypatch):
    """Estado en marcha con dos tandas ya enviadas a ntfy, y Telegram recién configurado."""
    state = State(str(tmp_path / "state.json"))
    today = now_iso()[:10]
    state.add(alert(1), {"ntfy": now_iso()}, first_seen=f"{today}T00:00:00+00:00")
    state.add(alert(2), {"ntfy": now_iso()}, first_seen=f"{today}T00:00:01+00:00")
    state.save()
    sent = []
    monkeypatch.setattr(TelegramChannel, "publish", lambda self, p: sent.append(p))
    return Settings(state_path=state.path, telegram_token=TOKEN, telegram_channel="canal"), sent


def ids(sent):
    return [p["reply_markup"]["inline_keyboard"][0][0]["url"].rsplit("_", 1)[1] for p in sent]


def test_new_channel_starts_with_the_latest_alert_only(telegram):
    settings, sent = telegram
    assert send(settings) == [] and ids(sent) == ["2"]
    before = open(settings.state_path).read()
    assert send(settings) == [] and ids(sent) == ["2"]
    assert open(settings.state_path).read() == before, "sin alertas nuevas no debe haber commit"

    state = State.load(settings.state_path)
    state.add(alert(3))
    state.add(alert(4))
    state.save()
    send(settings)
    assert ids(sent) == ["2", "3", "4"]


def test_failed_first_send_is_retried_without_flood(telegram, monkeypatch):
    settings, sent = telegram

    def boom(self, payload):
        raise RuntimeError("bot sin permiso")

    with monkeypatch.context() as patch:
        patch.setattr(TelegramChannel, "publish", boom)
        assert len(send(settings)) == 1
    assert send(settings) == [] and ids(sent) == ["2"]


def test_channel_already_in_use_is_not_restarted(telegram, monkeypatch):
    settings, _ = telegram
    settings.telegram_token = settings.telegram_channel = None
    settings.ntfy_topic = "test-topic"
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: None)
    assert send(settings) == []
    assert "channels" not in json.load(open(settings.state_path))


def test_half_configuration_is_reported_and_does_not_block_ntfy(telegram, monkeypatch):
    settings, sent = telegram
    settings.telegram_token = None
    settings.ntfy_topic = "test-topic"
    ntfy = []
    monkeypatch.setattr("alertas_aesan.channels.ntfy.NtfyChannel.publish", lambda self, p: ntfy.append(p))
    state = State.load(settings.state_path)
    state.add(alert(3))
    state.save()
    assert len(send(settings)) == 1
    assert sent == [] and len(ntfy) == 1


def test_web_mentions_telegram_only_with_channel(tmp_path):
    state = State(str(tmp_path / "state.json"))
    state.add(alert(1))
    page = build_index(state, BASE)
    assert "telegram" not in page[page.index("<header"):].lower()  # antes van los estilos y los iconos
    assert "telegram" not in build_llms_txt(state, BASE).lower()
    page = build_index(state, BASE, "canal")
    assert 'href="https://t.me/canal"' in page and 'href="#telegram"' in page
    assert "https://t.me/canal" in build_llms_txt(state, BASE, "canal")
