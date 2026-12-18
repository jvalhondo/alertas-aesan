import xml.etree.ElementTree as ET

import json
import re

from alertas_aesan.feed import ATOM_NS, build_atom, build_index, build_llms_txt, build_sitemap, fingerprint, write_site
from alertas_aesan.models import Alert
from alertas_aesan.state import State

NS = {"a": ATOM_NS}
BASE = "https://usuario.github.io/alertas-aesan/"


def make_state(tmp_path):
    state = State(str(tmp_path / "state.json"))
    state.add(Alert("2026_90", "toda-la-poblacion", "Alerta por Listeria en paté & queso <España>", "2026-12-16",
                    "https://www.aesan.gob.es/alertas/2026_90"))
    state.add(Alert("2026_55_ampliacion_1", "toda-la-poblacion", "Ampliación de información (Ref. ES2026/469)",
                    "2026-07-31", "https://www.aesan.gob.es/alertas/2026_55_ampliacion_1"))
    state.add(Alert("2026_94", "toda-la-poblacion", "Alerta por Abrus precatorius en pimienta", "2026-12-18",
                    "https://www.aesan.gob.es/alertas/2026_94"))
    return state


def test_atom_is_valid_and_ordered(tmp_path):
    root = ET.fromstring(build_atom(make_state(tmp_path), BASE))
    assert root.tag == f"{{{ATOM_NS}}}feed"
    assert root.find("a:link[@rel='self']", NS).get("href") == BASE + "feed.xml"
    ids = [e.find("a:id", NS).text for e in root.findall("a:entry", NS)]
    assert ids == [
        "https://www.aesan.gob.es/alertas/2026_94",
        "https://www.aesan.gob.es/alertas/2026_90",
        "https://www.aesan.gob.es/alertas/2026_55_ampliacion_1",
    ]
    titles = [e.find("a:title", NS).text for e in root.findall("a:entry", NS)]
    assert titles[1] == "Alerta por Listeria en paté & queso <España>", "el texto se escapa y se recupera intacto"
    summary = root.findall("a:entry", NS)[2].find("a:summary", NS).text
    assert summary.startswith("Actualización de alerta · 31/07/2026")


def test_fingerprint_ignores_runs_and_deliveries(tmp_path):
    state = make_state(tmp_path)
    before = fingerprint(state)
    state.data["last_run"] = "2030-01-01T00:00:00+00:00"
    state.mark_delivered("2026_94", "ntfy")
    assert fingerprint(state) == before
    state.add(Alert("2026_95", "toda-la-poblacion", "Otra alerta", "2026-12-19", "https://www.aesan.gob.es/alertas/2026_95"))
    assert fingerprint(state) != before


def test_index_escapes_and_links_feed(tmp_path):
    page = build_index(make_state(tmp_path), BASE)
    assert "paté &amp; queso &lt;España&gt;" in page
    assert f'href="{BASE}feed.xml"' in page
    assert "Actualización</span>" in page


def test_empty_state_builds(tmp_path):
    write_site(State(str(tmp_path / "state.json")), str(tmp_path / "site"), BASE)
    root = ET.parse(tmp_path / "site" / "feed.xml").getroot()
    assert root.findall("a:entry", NS) == []
    for name in ("index.html", "llms.txt", "sitemap.xml"):
        assert (tmp_path / "site" / name).exists()


def test_index_has_discovery_metadata(tmp_path):
    page = build_index(make_state(tmp_path), BASE)
    assert f'<link rel="alternate" type="application/atom+xml" title="Alertas alimentarias AESAN" href="{BASE}feed.xml">' in page
    assert '<meta name="description"' in page
    assert f'<meta property="og:url" content="{BASE}">' in page
    data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
    assert data["@type"] == "Dataset"
    assert data["distribution"][0]["contentUrl"] == BASE + "feed.xml"
    assert data["dateModified"] == _feed_updated(tmp_path)


def _feed_updated(tmp_path):
    root = ET.fromstring(build_atom(make_state(tmp_path), BASE))
    return root.find("a:updated", NS).text


def test_llms_txt_and_sitemap(tmp_path):
    state = make_state(tmp_path)
    llms = build_llms_txt(state, BASE)
    assert llms.startswith("# Alertas alimentarias AESAN\n\n> ")
    assert f"]({BASE}feed.xml)" in llms
    assert "[Alerta por Abrus precatorius en pimienta](https://www.aesan.gob.es/alertas/2026_94)" in llms
    root = ET.fromstring(build_sitemap(state, BASE))
    locs = [e.text for e in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert locs == [BASE, BASE + "feed.xml", BASE + "llms.txt"]


def test_site_is_stable_between_runs(tmp_path):
    """Sin alertas nuevas, la web generada no cambia (no hay fechas de ejecución)."""
    state = make_state(tmp_path)
    write_site(state, str(tmp_path / "a"), BASE)
    write_site(state, str(tmp_path / "b"), BASE)
    for name in ("index.html", "feed.xml", "llms.txt", "sitemap.xml"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
