"""Feed Atom, página web, llms.txt y sitemap.xml, generados a partir del estado.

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
import pathlib
import re
import shutil
import string
import xml.etree.ElementTree as ET
from collections.abc import Sequence

from .channels.telegram import format_message
from .config import CATEGORY_LABELS, telegram_channel
from .models import Alert
from .state import HISTORY, State, detected_at

ATOM_NS = "http://www.w3.org/2005/Atom"
FEED_TITLE = "Alertas alimentarias AESAN"
FEED_SUBTITLE = "Alertas publicadas por la Agencia Española de Seguridad Alimentaria y Nutrición (no oficial)."
MAX_ENTRIES = 50  # solo del feed; la web enseña todo el estado
RECENT_ROWS = 5  # filas de la web a la vista; el resto va en un desplegable
SOURCE_URL = "https://www.aesan.gob.es/alertas/buscador-alertas"
# Condiciones de reutilización de AESAN: permite reproducir y modificar la información, también con fines
# comerciales, si se cita la fuente y la fecha de actualización y no se desnaturaliza el contenido.
LICENSE_URL = "https://www.aesan.gob.es/aviso-legal"
REPO_URL = "https://github.com/jvalhondo/alertas-aesan"

# Plantilla, estilo y ficheros estáticos de la página.
WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
WEB_FILES = ("figtree.woff2", "figtree-LICENSE.txt", "icono.svg", "compartir.png")

# Texto para buscadores y agentes de IA. Español primero (es el público), inglés para quien busque desde fuera.
DESCRIPTION = (
    "Feed RSS/Atom no oficial con las alertas alimentarias de AESAN (Agencia Española de Seguridad "
    "Alimentaria y Nutrición): avisos por Listeria, Salmonella, fragmentos de vidrio… "
    "Se actualiza cada 30 minutos."
)
DESCRIPTION_EN = (
    "Unofficial RSS/Atom feed of food safety alerts and product recalls published by AESAN, "
    "the Spanish Agency for Food Safety and Nutrition. Updated every 30 minutes."
)
# Lo que enseñan Google y las tarjetas al compartir: qué consigue la persona, no el formato.
WEB_DESCRIPTION = (
    "Recibe gratis {via} las alertas alimentarias que publica AESAN: avisos por Listeria, Salmonella, "
    "fragmentos de vidrio y otros riesgos. Web independiente, no oficial."
)
KEYWORDS = [
    "AESAN", "alertas alimentarias", "seguridad alimentaria", "retirada de productos",
    "Telegram", "RSS", "Atom", "España", "food safety", "food recall", "Spain",
]


MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def entries(state: State) -> list[dict]:
    """Todas las alertas del estado, de la más reciente a la más antigua."""
    return sorted(state.alerts.values(), key=lambda e: (e["date"], e["first_seen"], e["id"]), reverse=True)


def feed_entries(state: State) -> list[dict]:
    """Las que salen en el feed: las más recientes, sin el histórico cargado después.

    Un lector RSS marca como nueva cualquier entrada que no conozca, por antigua que sea su fecha.
    """
    return [e for e in entries(state) if HISTORY not in e["delivered"]][:MAX_ENTRIES]


def cases(state: State) -> dict[str, list[dict]]:
    """Todas las alertas del estado agrupadas por su referencia oficial, en orden de aparición.

    Usa el estado completo, no solo lo que cabe en el feed: una ampliación puede llegar meses
    después. Las alertas sin referencia no se agrupan. El orden empieza por `first_seen` para
    que una alerta nueva nunca se cuele delante de otra ya publicada; dentro de una misma
    tanda, la alerta va antes que sus ampliaciones del mismo día.
    """
    grouped: dict[str, list[dict]] = {}
    for entry in state.alerts.values():
        reference = Alert.from_dict(entry).reference
        if reference:
            grouped.setdefault(reference, []).append(entry)
    for group in grouped.values():
        group.sort(key=lambda e: (e["first_seen"], e["date"], Alert.from_dict(e).is_update, e["id"]))
    return grouped


def _previous(entry: dict, grouped: dict[str, list[dict]]) -> list[Alert]:
    """Alertas del mismo caso anteriores a esta, de la más antigua a la más reciente.

    El feed solo enlaza hacia atrás: así una entrada ya publicada no cambia cuando llega una
    ampliación, y los lectores RSS no la vuelven a marcar como nueva.
    """
    group = grouped.get(Alert.from_dict(entry).reference or "", [])
    ids = [e["id"] for e in group]
    return [Alert.from_dict(e) for e in group[:ids.index(entry["id"])]] if group else []


def fingerprint(state: State) -> str:
    """Cambia solo si cambian las alertas que se ven o el código (no con last_run ni con las entregas)."""
    fields = ("id", "category", "title", "date", "url", "first_seen")
    data = [{k: e[k] for k in fields} for e in entries(state)]
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    # Todo el paquete, sin elegir ficheros: alguna publicación de más no molesta; una de menos, sí.
    package = pathlib.Path(__file__).parent
    for path in sorted([*package.rglob("*.py"), *(package / "web").iterdir()]):
        digest.update(path.relative_to(package).as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def _kind(alert: Alert) -> str:
    return "Actualización de alerta" if alert.is_update else "Nueva alerta"


def _published(date: str) -> str:
    # AESAN solo da el día; se usa mediodía UTC para que caiga en ese día en España.
    return f"{date}T12:00:00Z"


def _updated(entry: dict) -> str:
    return detected_at(entry).replace("+00:00", "Z")


def _ddmmyyyy(date: str) -> str:
    return f"{date[8:10]}/{date[5:7]}/{date[0:4]}"


def build_atom(state: State, base_url: str) -> bytes:
    base_url = base_url.rstrip("/") + "/"
    items = feed_entries(state)
    grouped = cases(state)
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
    sub(feed, "link", rel="related", type="text/html", href=SOURCE_URL)
    sub(feed, "updated", _last_updated(state))
    author = sub(feed, "author")
    sub(author, "name", "alertas-aesan")
    sub(author, "uri", REPO_URL)
    sub(feed, "rights", f"Fuente: AESAN. Información reutilizada según su aviso legal: {LICENSE_URL}")
    sub(feed, "generator", "alertas-aesan", uri=REPO_URL)

    for entry in items:
        alert = Alert.from_dict(entry)
        category = CATEGORY_LABELS.get(alert.category, alert.category)
        item = sub(feed, "entry")
        sub(item, "id", alert.url)
        sub(item, "title", alert.title)
        sub(item, "link", rel="alternate", type="text/html", href=alert.url)
        previous = _previous(entry, grouped)
        for other in previous:
            sub(item, "link", rel="related", type="text/html", href=other.url, title=other.title)
        sub(item, "published", _published(alert.date))
        sub(item, "updated", _updated(entry))
        sub(item, "category", term=alert.category, label=category)
        # La fuente y la fecha de cada ficha van en author y rights, y no en summary: el texto de una entrada
        # ya publicada no cambia.
        source = sub(item, "author")
        sub(source, "name", "AESAN")
        sub(source, "uri", SOURCE_URL)
        sub(item, "rights", f"Fuente: AESAN, ficha del {_ddmmyyyy(alert.date)}. Aviso legal: {LICENSE_URL}")
        summary = f"{_kind(alert)} · {_ddmmyyyy(alert.date)} · {category}"
        sub(item, "summary", summary)
        if previous:
            # Casi ningún lector enseña los link rel="related"; en el contenido sí se ven.
            sub(item, "content", _related_html(summary, alert.reference, previous), type="html")

    ET.indent(feed)
    return ET.tostring(feed, encoding="utf-8", xml_declaration=True) + b"\n"


def _related_html(summary: str, reference: str, previous: list[Alert]) -> str:
    links = "".join(
        f'<li>{_ddmmyyyy(a.date)}: <a href="{html.escape(a.url)}">{html.escape(a.title)}</a></li>' for a in previous
    )
    return f"<p>{html.escape(summary)}</p><p>Alertas relacionadas (Ref. {reference}):</p><ul>{links}</ul>"


def _last_updated(state: State) -> str:
    """Fecha de la alerta vista más recientemente; estable entre ejecuciones sin alertas nuevas."""
    return max((_updated(e) for e in feed_entries(state)), default="1970-01-01T00:00:00Z")


def _json_ld(base_url: str, updated: str) -> str:
    """Metadatos schema.org (Dataset con distribución Atom): los leen Google Dataset Search y los agentes."""
    data = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": FEED_TITLE,
        "alternateName": "AESAN food safety alerts feed (unofficial)",
        "description": f"{DESCRIPTION} {DESCRIPTION_EN}",
        "url": base_url,
        "sameAs": REPO_URL,
        "keywords": KEYWORDS,
        "inLanguage": "es",
        "isAccessibleForFree": True,
        "spatialCoverage": {"@type": "Place", "name": "España"},
        "dateModified": updated,
        "isBasedOn": SOURCE_URL,
        "license": LICENSE_URL,
        "creator": {"@type": "Organization", "name": "alertas-aesan", "url": REPO_URL},
        "distribution": [
            {"@type": "DataDownload", "encodingFormat": "application/atom+xml", "contentUrl": base_url + "feed.xml"},
        ],
    }
    # "</" no puede aparecer dentro de <script>; json.dumps no lo escapa por sí solo.
    return json.dumps(data, ensure_ascii=False, indent=2).replace("</", "<\\/")


# "Alerta por <motivo> en <producto> [procedente de <origen>]", con o sin "Ampliación de información sobre la".
_TITLE_RE = re.compile(
    r"(?:(?:Ampliaci[oó]n|Correcci[oó]n)\b.*?\balerta|Alerta) por (?P<motivo>.+?),? en (?P<producto>.+?)"
    r"(?:,? procedentes? de (?P<origen>.+))?",
    re.IGNORECASE,
)
_REF_SUFFIX_RE = re.compile(r"\s*\(\s*Ref[^)]*\)[\s.]*$", re.IGNORECASE)
# "en el etiquetado de…", "en uno de los campos…": lo que sigue a "en" no es el producto.
_NOT_PRODUCT_RE = re.compile(r"(?:el|la|los|las|un[oa]?|etiquetado)\b", re.IGNORECASE)


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def split_title(title: str) -> tuple[str, str | None, str | None]:
    """(producto, motivo, origen) para la web. Si el título no sigue el patrón, va entero y sin motivo."""
    text = _REF_SUFFIX_RE.sub("", title).strip().rstrip(".")
    match = _TITLE_RE.fullmatch(text)
    if not match or _NOT_PRODUCT_RE.match(match["producto"]):
        return text, None, None
    return _capital(match["producto"]), _capital(match["motivo"]), match["origen"]


def _title_html(alert: Alert, product: str) -> str:
    label = "Corrección" if alert.title.lower().startswith("correcci") else "Actualización"
    badge = f' <span class="upd">{label}</span>' if alert.is_update else ""
    return f'<a href="{html.escape(alert.url)}">{html.escape(product)}</a>{badge}'


def _row(alert: Alert, related: Sequence[Alert] = ()) -> str:
    """Una fila de la lista. Un caso ocupa lo mismo que una alerta suelta: enseña la más reciente
    y pliega las demás (`related`), pero nombra los otros productos para que nadie los pase por alto.
    """
    product, reason, origin = split_title(alert.title)
    reason_html = f'<p class="motivo">{html.escape(reason)}</p>' if reason else ""
    details = [f"Origen: {origin}"] if origin else []
    if alert.reference:
        details.append(f"Ref. {alert.reference}")
    details_html = f'<p class="datos">{html.escape(" · ".join(details))}</p>' if details else ""
    return (
        f'<li><article class="alerta"><time datetime="{alert.date}">{_ddmmyyyy(alert.date)}</time>'
        f"<div><h3>{_title_html(alert, product)}</h3>"
        f"{reason_html}{details_html}{_related_rows(product, related)}</div></article></li>"
    )


def _related_rows(product: str, related: Sequence[Alert]) -> str:
    if not related:
        return ""
    others: dict[str, str] = {}  # sin repetir, aunque cambien las mayúsculas
    items = []
    for alert in related:
        name, reason, _ = split_title(alert.title)
        if name.lower() != product.lower():
            others.setdefault(name.lower(), name)
        reason_html = f"<p>{html.escape(reason)}</p>" if reason else ""
        items.append(
            f'<li><time datetime="{alert.date}">{_ddmmyyyy(alert.date)}</time>'
            f"<div>{_title_html(alert, name)}{reason_html}</div></li>"
        )
    others_html = f'<p class="datos">También en este caso: {html.escape("; ".join(others.values()))}</p>' if others else ""
    label = "Ver 1 alerta más de este caso" if len(related) == 1 else f"Ver {len(related)} alertas más de este caso"
    inner = "\n".join(items)
    return f'{others_html}<details class="caso"><summary>{label}</summary>\n<ul>\n{inner}\n</ul></details>'


def _example(state: State) -> str:
    """La alerta más reciente, tal como llega al canal de Telegram."""
    latest = entries(state)[:1]
    if not latest:
        return ""
    message = format_message(Alert.from_dict(latest[0]))
    button = message["reply_markup"]["inline_keyboard"][0][0]
    # El texto ya viene escapado y solo lleva <b>: el HTML que admite Telegram vale también aquí.
    return (
        '<figure class="ejemplo"><figcaption>Así llega cada aviso</figcaption>'
        f'<div class="mensaje">{message["text"]}</div>'
        f'<a href="{html.escape(button["url"])}">{html.escape(button["text"])}</a></figure>\n'
    )


def _missing(state: State) -> list[str]:
    """Categorías de AESAN que no se siguen, según las que hay en el estado."""
    present = {e["category"] for e in state.alerts.values()}
    return [f"«{label}»" for key, label in CATEGORY_LABELS.items() if key not in present] if present else []


def _scope(state: State) -> str:
    """Aviso junto a la lista: quien tenga una alergia no debe creer que aquí están sus alertas."""
    missing = _missing(state)
    if not missing:
        return ""
    return (
        f"<p>No están las que AESAN clasifica en {' ni en '.join(missing)}: "
        f'consúltalas en <a href="{SOURCE_URL}">su buscador</a>.</p>'
    )


def _since(state: State) -> str:
    """Mes de la alerta más antigua, p. ej. "enero de 2025"."""
    if not state.alerts:
        return "que empezó a funcionar"
    date = entries(state)[-1]["date"]
    return f"{MONTHS[int(date[5:7]) - 1]} de {date[:4]}"


def _latest_date(state: State) -> str:
    """Fecha de la ficha más reciente, para el pie: AESAN pide indicar la última actualización."""
    latest = entries(state)[:1]
    return f" Última ficha recogida: {_ddmmyyyy(latest[0]['date'])}." if latest else ""


def _summary(state: State) -> str:
    total = len(state.alerts)
    return f"<p>{total} alertas desde {_since(state)}.</p>" if total > 1 else ""


def _list_html(rows: list[str]) -> str:
    """Lista de alertas; las antiguas, en un desplegable que funciona sin JavaScript."""
    recent = "\n".join(rows[:RECENT_ROWS]) or "<li>Aún no hay alertas.</li>"
    result = f'<ul class="alertas">\n{recent}\n</ul>'
    if older := "\n".join(rows[RECENT_ROWS:]):
        result += (
            '\n<details class="anteriores"><summary><span class="boton claro">Ver alertas anteriores</span></summary>'
            f'\n<ul class="alertas">\n{older}\n</ul></details>'
        )
    return result


def _web(name: str) -> str:
    with open(os.path.join(WEB_DIR, name), encoding="utf-8") as fh:
        return fh.read()


def _telegram(channel: str | None, state: State) -> dict[str, str]:
    """Huecos de la plantilla que dependen del canal de Telegram; sin canal, la web no lo menciona."""
    if not channel:
        return {
            "telegram": "", "menu_telegram": "", "boton_telegram": "", "pista": "", "rss_claro": "", "via": "por RSS",
            "titulo_web": "Alertas alimentarias de AESAN por RSS (no oficial)",
            "descripcion_web": WEB_DESCRIPTION.format(via="por RSS"),
        }
    url = f"https://t.me/{channel}"
    return {
        "telegram": string.Template(_web("telegram.html")).substitute(canal=url, nombre=channel, ejemplo=_example(state)),
        "menu_telegram": '<a href="#telegram">Telegram</a>',
        # Va directo al canal: https://t.me abre la app si está instalada y, si no, una página para descargarla.
        "boton_telegram": f'<a class="boton" href="{url}"><svg class="i"><use href="#i-telegram"/></svg>'
                          "Unirme al canal de Telegram</a>",
        "pista": '<p class="pista">Se abre Telegram, pulsas «Unirse» y ya está. '
                 '<a href="#telegram">¿No tienes Telegram?</a></p>\n',
        "rss_claro": " claro",
        "via": "con un mensaje de Telegram",
        "titulo_web": "Alertas alimentarias de AESAN en Telegram y RSS (no oficial)",
        "descripcion_web": WEB_DESCRIPTION.format(via="en Telegram o por RSS"),
    }


def build_index(state: State, base_url: str, telegram: str | None = None) -> str:
    """Página web: cada caso con varias alertas sale una vez, a la altura de la más reciente."""
    base_url = base_url.rstrip("/") + "/"
    grouped = cases(state)
    rows = []
    done: set[str] = set()
    for entry in entries(state):
        alert = Alert.from_dict(entry)
        group = grouped.get(alert.reference or "", [])
        if len(group) < 2:
            rows.append(_row(alert))
        elif alert.reference not in done:
            done.add(alert.reference)
            # Por fecha, no por first_seen: las del histórico se cargaron después que otras más recientes.
            by_date = sorted(group, key=lambda e: (e["date"], Alert.from_dict(e).is_update, e["first_seen"], e["id"]))
            latest, *related = [Alert.from_dict(e) for e in reversed(by_date)]
            rows.append(_row(latest, related))
    feed_url = base_url + "feed.xml"
    missing = _missing(state)
    return string.Template(_web("pagina.html")).substitute(
        titulo=FEED_TITLE,
        descripcion_en=html.escape(DESCRIPTION_EN),
        base=html.escape(base_url),
        feed=html.escape(feed_url),
        fuente=SOURCE_URL,
        licencia=LICENSE_URL,
        ultima_ficha=_latest_date(state),
        repo=REPO_URL,
        json_ld=_json_ld(base_url, _last_updated(state)),
        estilo=_web("estilo.css"),
        guion=_web("guion.js"),
        ilustracion=_web("productos.svg"),
        alertas=_list_html(rows),
        resumen=_summary(state),
        alcance=_scope(state),
        excluidas=f" No incluye las alertas de {' ni de '.join(missing)}." if missing else "",
        desde=_since(state),
        **_telegram(telegram, state),
    )


def build_llms_txt(state: State, base_url: str, telegram: str | None = None) -> str:
    """Resumen en Markdown para agentes de IA (convención llms.txt, https://llmstxt.org/)."""
    base_url = base_url.rstrip("/") + "/"
    latest = []
    for entry in entries(state)[:10]:
        alert = Alert.from_dict(entry)
        latest.append(f"- [{alert.title}]({alert.url}): {_kind(alert)}, {alert.date}")
    telegram_md = f"\n- [Canal de Telegram](https://t.me/{telegram}): cada alerta nueva, como mensaje." if telegram else ""
    latest_md = "\n".join(latest) or "- Aún no hay alertas."
    return f"""# {FEED_TITLE}

> {DESCRIPTION} {DESCRIPTION_EN}

AESAN no publica RSS ni API de sus alertas. Este proyecto independiente lee su buscador
({SOURCE_URL}) cada 30 minutos y publica las alertas nuevas como feed Atom.
Fuente de los datos: AESAN, reutilizados según su aviso legal ({LICENSE_URL}). Si los reutilizas, cita a AESAN y la
fecha de cada ficha, y no alteres su contenido.
No es una fuente oficial: ante cualquier duda, prevalece la ficha de AESAN enlazada en cada entrada.

## Cómo usarlo

- [Feed Atom]({base_url}feed.xml): las {MAX_ENTRIES} alertas más recientes, de la más nueva a la más antigua. Cada entrada tiene título, fecha de publicación (`published`, solo el día), momento en que se detectó (`updated`), categoría y enlace a la ficha oficial. El `id` de cada entrada es la URL de la ficha.
- [Historial web]({base_url}): todas las alertas guardadas, también las anteriores al feed, en HTML.{telegram_md}
- [Código fuente]({REPO_URL}): Python, GitHub Actions y GitHub Pages. Se puede desplegar una copia propia con avisos por ntfy.

Las ampliaciones y correcciones de alertas anteriores son entradas propias, con su propia ficha. Las alertas de un mismo caso comparten la referencia oficial del título (p. ej. `ES2026/711`): cada entrada enlaza a las anteriores de su caso con `link rel="related"`. Un caso puede abarcar varios productos.

## Últimas alertas

{latest_md}
"""


def build_sitemap(state: State, base_url: str) -> str:
    base_url = base_url.rstrip("/") + "/"
    lastmod = _last_updated(state)[:10]
    urls = "\n".join(
        f"  <url><loc>{html.escape(base_url + path)}</loc><lastmod>{lastmod}</lastmod></url>"
        for path in ("", "feed.xml", "llms.txt")
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{urls}
</urlset>
"""


def write_site(state: State, out_dir: str, base_url: str, telegram: str | None = None) -> None:
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "feed.xml"), "wb") as fh:
        fh.write(build_atom(state, base_url))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(build_index(state, base_url, telegram))
    with open(os.path.join(out_dir, "llms.txt"), "w", encoding="utf-8") as fh:
        fh.write(build_llms_txt(state, base_url, telegram))
    with open(os.path.join(out_dir, "sitemap.xml"), "w", encoding="utf-8") as fh:
        fh.write(build_sitemap(state, base_url))
    with open(os.path.join(out_dir, "huella.txt"), "w", encoding="utf-8") as fh:
        fh.write(fingerprint(state) + "\n")  # la lee vigilar.yml para saber si lo publicado está al día
    for name in WEB_FILES:
        shutil.copyfile(os.path.join(WEB_DIR, name), os.path.join(out_dir, name))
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
    write_site(state, args.out, args.base_url, telegram_channel(os.getenv("TELEGRAM_CHANNEL")))
    print(f"Feed con {len(feed_entries(state))} alertas y web con {len(entries(state))} en {args.out}/")


if __name__ == "__main__":
    main()
