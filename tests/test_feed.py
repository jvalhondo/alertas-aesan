import xml.etree.ElementTree as ET

import json
import re
from dataclasses import replace
from pathlib import Path

from alertas_aesan.feed import ATOM_NS, MAX_ENTRIES, RECENT_ROWS, build_atom, build_index, build_llms_txt, build_sitemap, fingerprint, split_title, write_site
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


def test_fingerprint_changes_with_the_code(tmp_path, monkeypatch):
    import shutil

    from alertas_aesan import feed

    state = make_state(tmp_path)
    package = shutil.copytree(feed.pathlib.Path(feed.__file__).parent, tmp_path / "paquete")
    monkeypatch.setattr(feed, "__file__", str(package / "feed.py"))
    before = fingerprint(state)
    (package / "__pycache__").mkdir(exist_ok=True)
    (package / "__pycache__" / "feed.pyc").write_bytes(b"cache")
    assert fingerprint(state) == before
    with open(package / "web" / "estilo.css", "a") as fh:
        fh.write("/* cambio */")
    assert fingerprint(state) != before


def test_index_escapes_and_links_feed(tmp_path):
    page = build_index(make_state(tmp_path), BASE)
    assert "Paté &amp; queso &lt;España&gt;" in page
    assert f'href="{BASE}feed.xml"' in page
    assert "Actualización</span>" in page


def test_empty_state_builds(tmp_path):
    write_site(State(str(tmp_path / "state.json")), str(tmp_path / "site"), BASE)
    root = ET.parse(tmp_path / "site" / "feed.xml").getroot()
    assert root.findall("a:entry", NS) == []
    for name in ("index.html", "llms.txt", "sitemap.xml", "figtree.woff2", "icono.svg", "compartir.png"):
        assert (tmp_path / "site" / name).exists()
    assert (tmp_path / "site" / "huella.txt").read_text().strip() == fingerprint(State(str(tmp_path / "state.json")))


def test_index_has_discovery_metadata(tmp_path):
    page = build_index(make_state(tmp_path), BASE)
    assert f'<link rel="alternate" type="application/atom+xml" title="Alertas alimentarias AESAN" href="{BASE}feed.xml">' in page
    assert '<meta name="description"' in page
    assert '<meta name="google-site-verification"' in page.split("</head>")[0], "sin ella se pierde Search Console"
    assert f'<meta property="og:url" content="{BASE}">' in page
    data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
    assert data["@type"] == "Dataset"
    assert data["distribution"][0]["contentUrl"] == BASE + "feed.xml"
    assert data["dateModified"] == _feed_updated(tmp_path)
    assert data["license"] == "https://www.aesan.gob.es/aviso-legal"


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


def add_case(state, alert_id, title, date, first_seen, ref="ES2026/711"):
    state.add(Alert(alert_id, "toda-la-poblacion", f"{title} (Ref. {ref})", date,
                    f"https://www.aesan.gob.es/alertas/{alert_id}"), first_seen=first_seen)


def make_case_state(tmp_path):
    """Caso real ES2026/711: la 2026_86 amplía la 2026_87, publicadas el mismo día."""
    state = State(str(tmp_path / "state.json"))
    add_case(state, "2026_86", "Ampliación de información en huevos", "2026-11-20", "2026-11-20T10:00:00+00:00")
    add_case(state, "2026_87", "Alerta en <huevos>", "2026-11-20", "2026-11-20T10:00:00+00:00")
    add_case(state, "2026_88", "Alerta en frutos secos", "2026-11-25", "2026-11-25T10:00:00+00:00", "ES2026/712")
    return state


def atom_entries(state):
    root = ET.fromstring(build_atom(state, BASE))
    return {e.find("a:id", NS).text.rsplit("/", 1)[1]: e for e in root.findall("a:entry", NS)}


def related(entry):
    return [link.get("href").rsplit("/", 1)[1] for link in entry.findall("a:link[@rel='related']", NS)]


def test_atom_links_previous_alerts_of_the_case(tmp_path):
    state = make_case_state(tmp_path)
    add_case(state, "2026_87_ampliacion", "Ampliación de información en huevos", "2026-11-27", "2026-11-27T10:00:00+00:00")
    items = atom_entries(state)
    assert related(items["2026_87_ampliacion"]) == ["2026_87", "2026_86"]
    assert related(items["2026_86"]) == ["2026_87"]
    assert related(items["2026_87"]) == related(items["2026_88"]) == []
    content = items["2026_86"].find("a:content", NS)
    assert content.get("type") == "html"
    assert '<a href="https://www.aesan.gob.es/alertas/2026_87">Alerta en &lt;huevos&gt; (Ref. ES2026/711)</a>' in content.text
    assert items["2026_87"].find("a:content", NS) is None


def test_published_entries_do_not_change_when_an_update_arrives(tmp_path):
    state = make_case_state(tmp_path)
    before = {k: ET.tostring(e).strip() for k, e in atom_entries(state).items()}
    # Peor caso: AESAN la publica con fecha anterior a las ya vistas
    add_case(state, "2026_87_ampliacion", "Ampliación de información en huevos", "2026-11-19", "2026-11-27T10:00:00+00:00")
    after = {k: ET.tostring(e).strip() for k, e in atom_entries(state).items()}
    assert {k: after[k] for k in before} == before


def test_alerts_without_reference_are_not_linked(tmp_path):
    items = atom_entries(make_state(tmp_path))
    assert all(related(e) == [] for e in items.values())


def test_index_groups_by_case(tmp_path):
    state = make_case_state(tmp_path)
    add_case(state, "2026_87_ampliacion", "Ampliación de información en huevos", "2026-11-27", "2026-11-27T10:00:00+00:00")
    page = build_index(state, BASE)
    assert "Ver 2 alertas más de este caso" in page
    assert page.count('<details class="caso">') == 1, "una alerta suelta no lleva desplegable"
    order = re.findall(r'(?:<h3>|<div>)<a href="https://www.aesan.gob.es/alertas/(\d{4}_\w+)"', page)
    assert order == ["2026_87_ampliacion", "2026_86", "2026_87", "2026_88"]


def test_case_keeps_alerts_that_no_longer_fit_in_the_feed(tmp_path):
    state = make_case_state(tmp_path)
    for i in range(MAX_ENTRIES):
        add_case(state, f"2027_{i}", "Otra alerta", "2027-01-10", "2027-01-10T10:00:00+00:00", f"ES2027/{i}")
    before = fingerprint(state)
    add_case(state, "2027_99_amp", "Ampliación de información en huevos", "2027-01-11", "2027-01-11T10:00:00+00:00")
    assert related(atom_entries(state)["2027_99_amp"]) == ["2026_87", "2026_86"]
    assert "Ver 2 alertas más de este caso" in build_index(state, BASE)
    assert fingerprint(state) != before


def test_split_title():
    assert split_title("Alerta por posible presencia de Listeria en queso fresco, procedente de España. (Ref.ES2026/1)") == (
        "Queso fresco", "Posible presencia de Listeria", "España")
    assert split_title("Ampliación de información sobre la alerta por presencia de semillas, tóxicas, en paté (Ref. ES2026/2)") == (
        "Paté", "Presencia de semillas, tóxicas", None)
    # Si no se puede separar con seguridad, el título va entero
    for title in ("Advertencia para personas con alergia al huevo: presencia de huevo en surimi",
                  "Alerta por presencia de sulfitos en el etiquetado de gamba", "Otra alerta"):
        assert split_title(title) == (title, None, None)


def test_split_title_keeps_all_the_information_of_real_alerts():
    """Con los títulos reales de AESAN: lo que se separa vuelve a dar el título, sin perder nada."""
    alerts = json.loads((Path(__file__).parent / "fixtures" / "historico_aesan.json").read_text(encoding="utf-8"))
    split = 0
    for title in (a["title"] for a in alerts):
        product, reason, origin = split_title(title)
        assert product
        if reason is None:
            assert product in title
            continue
        split += 1
        joined = f"{reason} en {product}" + (f" de {origin}" if origin else "")
        plain = re.sub(r",? procedentes? de ", " de ", title).replace(", en ", " en ").lower()
        assert joined.lower() in plain
    assert split > 100


def test_index_says_which_categories_are_missing(tmp_path):
    state = make_state(tmp_path)
    page = build_index(state, BASE)
    assert "«Alergias e intolerancias» ni en «Complementos alimenticios»" in page
    for category in ("alergias", "complementos"):
        state.add(Alert(category, category, "Otra alerta", "2026-12-19", f"https://www.aesan.gob.es/alertas/{category}"))
    assert "No están las que" not in build_index(state, BASE)


def test_history_is_on_the_web_but_not_in_the_feed(tmp_path):
    state = make_case_state(tmp_path)
    before = build_atom(state, BASE)
    # La alerta original, más antigua, se carga después que sus ampliaciones
    state.add(Alert("2026_85", "toda-la-poblacion", "Alerta en huevos (Ref. ES2026/711)", "2026-01-10",
                    "https://www.aesan.gob.es/alertas/2026_85"),
              {"historico": "2026-12-22T10:00:00+00:00"}, first_seen="2026-12-22T10:00:00+00:00")
    assert build_atom(state, BASE) == before, "las entradas publicadas no cambian ni aparecen nuevas"
    page = build_index(state, BASE)
    order = re.findall(r'(?:<h3>|<div>)<a href="https://www.aesan.gob.es/alertas/(\d{4}_\w+)"', page)
    assert order == ["2026_88", "2026_86", "2026_87", "2026_85"]
    assert "4 alertas desde enero de 2026" in page
    # Una ampliación futura sí enlaza con ella
    add_case(state, "2026_99_amp", "Ampliación de información en huevos", "2026-12-23", "2026-12-23T10:00:00+00:00")
    assert "2026_85" in related(atom_entries(state)["2026_99_amp"])


def test_index_shows_everything_and_folds_the_old_ones(tmp_path):
    state = State(str(tmp_path / "state.json"))
    assert '<details class="anteriores"' not in build_index(state, BASE)
    for i in range(MAX_ENTRIES + 10):
        add_case(state, f"2027_{i}", "Otra alerta", "2027-01-10", "2027-01-10T10:00:00+00:00", f"ES2027/{i}")
    page = build_index(state, BASE)
    assert page.count('<article class="alerta">') == MAX_ENTRIES + 10
    recent, older = page.split('<details class="anteriores"')
    assert recent.count('<article class="alerta">') == RECENT_ROWS
    assert len(atom_entries(state)) == MAX_ENTRIES


def test_case_row_names_every_product_without_unfolding(tmp_path):
    state = State(str(tmp_path / "state.json"))
    for i, product in enumerate(["paté", "pollo <5 pimientas>", "Paté"]):
        add_case(state, f"2026_{i}", f"Alerta por presencia de semillas en {product}", f"2026-12-1{i}", f"2026-12-1{i}T10:00:00+00:00")
    page = build_index(state, BASE)
    visible, folded = page.split('<details class="caso">')
    assert "También en este caso: Pollo &lt;5 pimientas&gt;</p>" in visible
    assert folded.split("</details>")[0].count("<li>") == 2


def test_index_puts_the_subscription_before_the_alerts(tmp_path):
    state = make_state(tmp_path)
    page = build_index(state, BASE, "canal_prueba")
    cover = page[page.index("<h1>"):page.index("<main>")]
    assert 'class="boton" href="https://t.me/canal_prueba"' in cover, "el botón va directo al canal"
    assert "No incluye las alertas de «Alergias e intolerancias» ni de «Complementos alimenticios»." in cover
    order = [page.index(f'id="{name}"') for name in ("telegram", "rss", "automatizaciones", "alertas", "preguntas", "codigo")]
    assert order == sorted(order)
    assert "en Telegram y RSS" in re.search("<title>(.*?)</title>", page).group(1)


def test_telegram_example_is_the_real_message(tmp_path):
    state = make_state(tmp_path)
    state.add(Alert("2026_99", "toda-la-poblacion", "Alerta en <queso>", "2026-12-30", "https://www.aesan.gob.es/alertas/2026_99"))
    page = build_index(state, BASE, "canal_prueba")
    example = page.split('<figure class="ejemplo">')[1].split("</figure>")[0]
    assert "Alerta en &lt;queso&gt;" in example and 'href="https://www.aesan.gob.es/alertas/2026_99"' in example
    assert "<figure" not in build_index(State(str(tmp_path / "vacio.json")), BASE, "canal_prueba").split("<body>")[1]


def test_index_without_telegram_does_not_mention_it(tmp_path):
    page = build_index(make_state(tmp_path), BASE)
    assert "t.me" not in page and "Telegram" not in page.split("<body>")[1]
    assert "por RSS" in re.search("<title>(.*?)</title>", page).group(1)


def test_every_alert_cites_aesan_and_its_date(tmp_path):
    """Condiciones del aviso legal de AESAN: fuente, fecha y contenido sin alterar."""
    state = make_state(tmp_path)
    root = ET.fromstring(build_atom(state, BASE))
    for entry in root.findall("a:entry", NS):
        stored = next(e for e in state.alerts.values() if e["url"] == entry.find("a:id", NS).text)
        day = "/".join(reversed(stored["date"].split("-")))
        assert entry.find("a:title", NS).text == stored["title"]
        assert entry.find("a:author/a:name", NS).text == "AESAN"
        assert f"Fuente: AESAN, ficha del {day}" in entry.find("a:rights", NS).text
    page = build_index(state, BASE)
    footer = page[page.index("<footer>"):]
    assert "aviso-legal" in footer and "Última ficha recogida: " in footer


def test_corrections_are_not_called_updates(tmp_path):
    state = State(str(tmp_path / "state.json"))
    add_case(state, "2026_5_correccion", "Corrección de errores sobre la alerta por X en queso", "2026-12-18", "2026-12-18T10:00:00+00:00")
    assert 'class="upd">Corrección</span>' in build_index(state, BASE)


def test_republished_entry_is_updated_without_touching_its_case(tmp_path):
    state = State(str(tmp_path / "state.json"))
    old = Alert("2026_94_amp2", "toda-la-poblacion", "Ampliación (Ref. ES2026/747)", "2026-12-22",
                "https://www.aesan.gob.es/alertas/2026_94_amp2")
    state.add(old, first_seen="2026-12-22T14:00:00+00:00")
    state.add(Alert("2026_96", "toda-la-poblacion", "Alerta (Ref. ES2026/747)", "2026-12-23",
                    "https://www.aesan.gob.es/alertas/2026_96"), first_seen="2026-12-23T11:00:00+00:00")

    def by_id():
        root = ET.fromstring(build_atom(state, BASE))
        return {e.find("a:id", NS).text.rsplit("/", 1)[1]: e for e in root.findall("a:entry", NS)}

    def links(entry):
        return [link.get("href") for link in entry.findall("a:link[@rel='related']", NS)]

    before = links(by_id()["2026_96"])
    state.republish(replace(old, date="2026-12-29"), "2026-12-29T18:00:00+00:00")
    after = by_id()
    assert after["2026_94_amp2"].find("a:updated", NS).text == "2026-12-29T18:00:00Z"
    assert after["2026_96"].find("a:updated", NS).text == "2026-12-23T11:00:00Z"
    assert links(after["2026_96"]) == before == [old.url]
