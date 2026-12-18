"""Feed Atom y página de historial, generados a partir del estado.

No es un canal del distribuidor: es una vista del estado. Se regenera entera en cada
publicación, así que no necesita reintentos ni marcas de entrega.

Uso:
    python -m alertas_aesan.feed --out _site --base-url https://usuario.github.io/alertas-aesan/
    python -m alertas_aesan.feed --fingerprint   # huella del contenido, para saber si hay que publicar
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import xml.etree.ElementTree as ET

from .config import CATEGORY_LABELS
from .models import Alert
from .state import State

ATOM_NS = "http://www.w3.org/2005/Atom"
FEED_TITLE = "Alertas alimentarias AESAN"
FEED_SUBTITLE = "Alertas publicadas por la Agencia Española de Seguridad Alimentaria y Nutrición (no oficial)."
MAX_ENTRIES = 50


def entries(state: State, limit: int = MAX_ENTRIES) -> list[dict]:
    """Alertas del estado, de la más reciente a la más antigua."""
    ordered = sorted(state.alerts.values(), key=lambda e: (e["date"], e["first_seen"], e["id"]), reverse=True)
    return ordered[:limit]


def fingerprint(state: State) -> str:
    """Cambia solo si cambia algo que se ve en el feed (no con last_run ni con las entregas)."""
    fields = ("id", "category", "title", "date", "url", "first_seen")
    data = [{k: e[k] for k in fields} for e in entries(state)]
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _kind(alert: Alert) -> str:
    return "Actualización de alerta" if alert.is_update else "Nueva alerta"


def _published(date: str) -> str:
    # AESAN solo da el día; se usa mediodía UTC para que caiga en ese día en España.
    return f"{date}T12:00:00Z"


def _updated(entry: dict) -> str:
    return entry["first_seen"].replace("+00:00", "Z")


def _ddmmyyyy(date: str) -> str:
    return f"{date[8:10]}/{date[5:7]}/{date[0:4]}"


def build_atom(state: State, base_url: str) -> bytes:
    base_url = base_url.rstrip("/") + "/"
    items = entries(state)
    ET.register_namespace("", ATOM_NS)

    def sub(parent, tag, text=None, **attrs):
        el = ET.SubElement(parent, f"{{{ATOM_NS}}}{tag}", attrs)
        if text is not None:
            el.text = text
        return el

    feed = ET.Element(f"{{{ATOM_NS}}}feed", {"{http://www.w3.org/XML/1998/namespace}lang": "es"})
    sub(feed, "id", base_url + "feed.xml")
    sub(feed, "title", FEED_TITLE)
    sub(feed, "subtitle", FEED_SUBTITLE)
    sub(feed, "link", rel="self", type="application/atom+xml", href=base_url + "feed.xml")
    sub(feed, "link", rel="alternate", type="text/html", href=base_url)
    sub(feed, "link", rel="related", type="text/html", href="https://www.aesan.gob.es/alertas/buscador-alertas")
    sub(feed, "updated", max((_updated(e) for e in items), default="1970-01-01T00:00:00Z"))
    author = sub(feed, "author")
    sub(author, "name", "alertas-aesan")
    sub(feed, "generator", "alertas-aesan")

    for entry in items:
        alert = Alert.from_dict(entry)
        category = CATEGORY_LABELS.get(alert.category, alert.category)
        item = sub(feed, "entry")
        sub(item, "id", alert.url)
        sub(item, "title", alert.title)
        sub(item, "link", rel="alternate", type="text/html", href=alert.url)
        sub(item, "published", _published(alert.date))
        sub(item, "updated", _updated(entry))
        sub(item, "category", term=alert.category, label=category)
        sub(item, "summary", f"{_kind(alert)} · {_ddmmyyyy(alert.date)} · {category}")

    ET.indent(feed)
    return ET.tostring(feed, encoding="utf-8", xml_declaration=True) + b"\n"


def build_index(state: State, base_url: str) -> str:
    base_url = base_url.rstrip("/") + "/"
    rows = []
    for entry in entries(state):
        alert = Alert.from_dict(entry)
        badge = '<span class="upd">Actualización</span> ' if alert.is_update else ""
        rows.append(
            f'<li><time datetime="{alert.date}">{_ddmmyyyy(alert.date)}</time> '
            f'{badge}<a href="{html.escape(alert.url)}">{html.escape(alert.title)}</a></li>'
        )
    items = "\n".join(rows) or "<li>Aún no hay alertas.</li>"
    feed_url = html.escape(base_url + "feed.xml")
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{FEED_TITLE}</title>
<link rel="alternate" type="application/atom+xml" title="{FEED_TITLE}" href="{feed_url}">
<style>
body {{ font: 16px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem; color: #222; }}
li {{ margin: .6rem 0; }}
time {{ color: #666; font-variant-numeric: tabular-nums; margin-right: .3rem; }}
.upd {{ font-size: .8em; background: #eef; border-radius: .3em; padding: 0 .4em; }}
.feed {{ display: inline-block; margin: .5rem 0 1rem; }}
small {{ color: #666; }}
</style>
</head>
<body>
<h1>{FEED_TITLE}</h1>
<p>{FEED_SUBTITLE} Se revisa cada 30 minutos.</p>
<a class="feed" href="{feed_url}">Suscribirse al feed (Atom)</a>
<ul>
{items}
</ul>
<p><small>Fuente: <a href="https://www.aesan.gob.es/alertas/buscador-alertas">buscador de alertas de AESAN</a>.
En caso de duda, prevalece la ficha oficial.</small></p>
</body>
</html>
"""


def write_site(state: State, out_dir: str, base_url: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "feed.xml"), "wb") as fh:
        fh.write(build_atom(state, base_url))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(build_index(state, base_url))
    open(os.path.join(out_dir, ".nojekyll"), "w").close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--state", default=os.getenv("STATE_PATH") or "data/state.json")
    parser.add_argument("--out", default="_site")
    parser.add_argument("--base-url", default=os.getenv("FEED_BASE_URL") or "http://localhost:8000/")
    parser.add_argument("--fingerprint", action="store_true", help="imprime la huella del contenido y termina")
    args = parser.parse_args()
    state = State.load(args.state)
    if args.fingerprint:
        print(fingerprint(state))
        return
    write_site(state, args.out, args.base_url)
    print(f"Feed con {len(entries(state))} alertas en {args.out}/")


if __name__ == "__main__":
    main()
