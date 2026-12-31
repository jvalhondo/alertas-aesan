# AGENTS.md

Guía para asistentes de código (y personas) que trabajen en este repositorio. El `README.md` explica el proyecto a quien lo usa; este fichero explica cómo está hecho y qué reglas hay que respetar al cambiarlo.

El proyecto, los comentarios, los mensajes de commit y la documentación están en **español**. Mantén ese idioma.

## Qué hace

Vigila el [buscador de alertas de AESAN](https://www.aesan.gob.es/alertas/buscador-alertas) y avisa cuando aparece una alerta alimentaria nueva. AESAN no tiene RSS ni API, así que se hace scraping del HTML. Se ejecuta en GitHub Actions cada 30 minutos, lanzado desde fuera por cron-job.org.

## Arquitectura

Flujo de una ejecución (`python -m alertas_aesan`, en `alertas_aesan/__main__.py`):

1. **Extractor** (`extractor.py`): descarga la primera página del buscador para cada categoría de `CATEGORIES` y la convierte en objetos `Alert`. Si la web no responde, reintenta una sola vez al minuto (los cortes puntuales de AESAN son normales). Si sigue sin responder (o da un 5xx) lanza `SourceDownError`; si el HTML cambia de forma o responde un 4xx, `ExtractionError`. Nunca devuelve una lista vacía en silencio. Si solo falla alguna tarjeta, el error lleva las demás en `alerts` y se tratan igual: el fallo se nota sin retrasar el resto. El nombre de la ficha se acepta tal cual, sin exigirle un formato, porque AESAN lo cambia.
2. **Alerta normalizada** (`models.py`): `Alert` es el único contrato entre el extractor y el resto. El `id` es el slug estable del enlace de detalle (`2026_94`, `2026_55_ampliacion_1`).
3. **Estado** (`state.py`, guardado en `data/state.json`): alertas vistas, cuándo se vieron (`first_seen`) y qué canales las han recibido (`delivered`). Si AESAN amplía una alerta en su misma ficha, con el mismo enlace y una fecha más reciente (la `2026_94_amp2` pasó del 22 al 29 de diciembre de 2026 con productos nuevos), `State.republish()` actualiza título y fecha, apunta el momento en `republished` y vacía `delivered` para que se vuelva a avisar. Un cambio de título sin fecha nueva no avisa. Se escribe de forma atómica y se versiona en el propio repo: el workflow hace commit cuando cambia.
4. **Distribuidor** (`distributor.py`): para cada canal, envía las alertas pendientes en orden cronológico. Si un envío falla, para ese canal y lo reintenta en la próxima ejecución (durante `retry_days`). Un canal que falla no bloquea a los demás.
5. **Canales** (`channels/`): `NtfyChannel` (tema privado) y `TelegramChannel` (canal público; un bot publica en él). Un canal es cualquier clase con `name` y `send(alert)` que lance excepción si falla (protocolo `Channel` en `channels/base.py`). Se registran en `build_channels()` de `__main__.py`.
6. **Feed** (`feed.py`): genera `feed.xml` (Atom), `index.html`, `llms.txt` y `sitemap.xml` a partir del estado y se publica en GitHub Pages. **No es un canal**: es una vista del estado, se regenera entera y no lleva marcas de entrega. `index.html` lleva los metadatos para que buscadores y agentes encuentren el feed (`link rel="alternate"`, description, OpenGraph, JSON-LD `Dataset`). No hay `robots.txt`: en una web de proyecto (`usuario.github.io/repo/`) los buscadores solo leen el de la raíz del dominio, que no controlamos; el sitemap se da de alta a mano en Google Search Console o Bing Webmaster Tools. La etiqueta `google-site-verification` de `web/pagina.html` acredita a Jorge en Search Console: no la quites, porque Google la vuelve a comprobar (no es secreta; una copia propia del proyecto debe poner la suya). La licencia de los datos (`LICENSE_URL`) es el aviso legal de AESAN, no una licencia nuestra: permite reutilizar la información citando la fuente y la fecha y sin desnaturalizarla. Por eso cada mensaje, entrada del feed y fila de la web lleva la fecha de su ficha y cita a AESAN, y los títulos no se reescriben: en los canales y el feed van enteros, y la web solo los separa en partes. El diseño y los logos del portal no se pueden reutilizar.
   La página es la portada pública del proyecto, para gente sin conocimientos técnicos. Plantilla (`string.Template`), CSS, JS e imágenes están en `alertas_aesan/web/`; `feed.py` solo rellena los huecos y copia los ficheros de `WEB_FILES`. No carga nada de terceros (la fuente va incluida) y debe leerse entera sin JavaScript. Cada título se separa en producto, motivo y origen con `split_title()`; si no encaja en el patrón, sale entero. El orden es a propósito (decisión de Jorge): la página está para suscribirse, no para consultar alertas. Primero Telegram, con un botón que va directo al canal; luego RSS, con Home Assistant dentro; después la lista, con pocas filas a la vista (`RECENT_ROWS`), que da confianza y permite contrastar con AESAN. El mensaje de ejemplo sale de `format_message()` del canal de Telegram, así que siempre es el real. Si cambias la portada, rehaz `web/compartir.png` (1200×630, la imagen que sale al compartir el enlace).
   El canal de Telegram (`web/telegram.html`, menú, botón y textos de la portada, título y descripción para buscadores, y `llms.txt`) solo aparece si existe `TELEGRAM_CHANNEL`. El tema de ntfy es privado y no se menciona nunca en la web: quien lo conozca puede publicar en él. En Telegram solo publican los administradores.
   Las alertas de un mismo caso se relacionan por la referencia oficial del título (`Alert.reference`, p. ej. `ES2026/711`), calculada al generar y sin guardar nada en el estado. En `feed.xml` cada alerta es una entrada propia que enlaza solo a las anteriores de su caso; en `index.html` se agrupan por caso. Un caso ocupa una sola fila, igual que una alerta suelta y sin colores propios: enseña la más reciente, nombra los demás productos y pliega el resto. El feed lleva las 50 últimas (`MAX_ENTRIES`); la web, todo el estado (hasta `max_alerts_kept`), con las antiguas en un desplegable.
7. **Monitor** (`monitor.py`): latido opcional a un servicio tipo healthchecks.io (`HEALTHCHECK_URL`) y aviso técnico por ntfy (`NTFY_OPS_TOPIC`) si algo falla. Además, si la ejecución falla, el proceso sale con código 1 y GitHub avisa por email. Una caída de AESAN (`SourceDownError`) es la excepción, por decisión de Jorge: ni falla ni manda latido, y si dura más que el margen de healthchecks.io (12 horas), avisa ese servicio. Sin `HEALTHCHECK_URL` sí falla, porque nadie más lo notaría. El latido de éxito solo lo manda quien lee AESAN (`buscar` o `todo`); `enviar` solo avisa de fallos, para no tapar una caída.

Un canal nuevo no recibe todo lo reciente de golpe: `State.start_channel()` apunta una sola vez en `channels` del estado desde qué tanda recibe (la última detectada) y no lo vuelve a tocar.

En el primer arranque (estado vacío) todas las alertas se marcan como entregadas con la marca `bootstrap`, para no mandar una avalancha. Si lo nuevo es solo la categoría (se añade a `CATEGORIES`), su primera página se guarda como `historico`.

El comando `historico` (`load_history()`) recorre una vez todas las páginas del buscador y añade las alertas antiguas con la marca `historico`: salen en la web, pero no se envían ni entran en el feed, porque un lector RSS marca como nueva cualquier entrada que no conozca. Su `first_seen` es el momento de la carga, no la fecha de la alerta: así las entradas ya publicadas en el feed no cambian. Lo nuevo de la primera página de una categoría ya vigilada no lo toca: es de `buscar`, que avisa. No está en ningún workflow.

Configuración: variables de entorno, leídas en `config.py` (`Settings.from_env()`). Los identificadores de categoría de AESAN también están ahí.

### Workflows (`.github/workflows/`)

- `vigilar.yml`: lo lanza cada 30 minutos **cron-job.org** con `workflow_dispatch` vía API (token fine-grained de Jorge, solo este repo, permiso Actions read/write, caduca hacia diciembre de 2027; detalles y renovación en el `README.md`). El cron propio `8,38 * * * *` se queda de respaldo: el `schedule` de GitHub descarta muchas franjas (está documentado que puede retrasarse y descartar ejecuciones con carga) y aquí solo arranca unas pocas veces al día. No quites ninguno de los dos disparadores. Job `vigilar` ejecuta el proceso y hace commit de `data/state.json` si cambió. También se lanza con cada push a `main` que toca `alertas_aesan/` o el propio workflow, y entonces publica siempre. En los demás casos, los jobs `generar-feed` y `publicar` solo corren si la huella del feed (`python -m alertas_aesan.feed --fingerprint`) cambió o no coincide con la publicada (`huella.txt` en la web, para repetir un despliegue que falló), o si se lanzó a mano con el input `publicar` marcado. El checkout de `vigilar` usa la rama y no el commit de la petición (`ref`): una ejecución que esperó en cola o relanzada a mano vería un estado antiguo y repetiría avisos. No condiciones nada a `github.event_name == 'workflow_dispatch'`: así llegan también las ejecuciones de cron-job.org, y desplegaría Pages cada 30 minutos. `generar-feed` y `publicar` están separados a propósito (ver el comentario en el workflow).
- `tests.yml`: `pytest` en cada push y PR (ignora los push que solo tocan `data/`).
- `dependabot.yml`: un PR al mes para las dependencias de Python y otro para las acciones. El job `fusion-dependabot` de `tests.yml` los fusiona si pasan los tests, también las versiones mayores (decisión de Jorge: mínimo mantenimiento; un fallo se ve por el email de GitHub y se revierte).

Las acciones se fijan por hash con la versión en un comentario (`uses: owner/accion@<sha> # vX.Y.Z`) y cada job declara solo los `permissions` que necesita. Mantén las dos cosas al añadir pasos o workflows. No protejas `main` con checks obligatorios: el bot hace push directo del estado.

## Desarrollo y tests

Python 3.15 en CI y en el `Dockerfile` (`pyproject.toml` admite >= 3.11).

```bash
pip install -r requirements-dev.txt
pytest -q
```

Los tests no hacen peticiones reales: el extractor se prueba con el HTML guardado en `tests/fixtures/listado_toda_poblacion.html`. Si AESAN cambia su web, actualiza esa fixture con las tarjetas (`a.seeMoreCard`) de la página real, sin el resto de su diseño y ajusta el extractor y los tests.

Para probar a mano sin enviar nada, ejecuta sin `NTFY_TOPIC` (solo actualiza el estado) y usa `STATE_PATH` para no tocar `data/state.json`:

```bash
STATE_PATH=/tmp/state.json python -m alertas_aesan
python -m alertas_aesan.feed --state /tmp/state.json --out _site
```

Dependencias de ejecución: solo `requests` y `beautifulsoup4`. No añadas otras sin una buena razón.

## Reglas clave

- **El estado solo cambia cuando hay alertas nuevas o entregas nuevas.** Cada cambio en `data/state.json` es un commit del bot, cada 30 minutos. No añadas al estado marcas de tiempo de ejecución (`last_run` se borra a propósito), contadores ni nada que cambie en cada vuelta. La escritura con `sort_keys=True` también evita diffs falsos.
- **El feed solo se publica cuando cambia lo que se ve en él.** Si añades campos al estado, decide si deben entrar en `fingerprint()` de `feed.py`. Lo generado no debe depender de la hora de ejecución (las fechas salen del estado), para que dos generaciones seguidas den el mismo resultado. La huella incluye también el código del paquete y los ficheros de `web/`, así que un cambio fusionado se publica solo. Un cambio de `TELEGRAM_CHANNEL` no: hay que lanzar el workflow a mano con `publicar` marcado.
- **Las alertas se relacionan por la referencia, nunca por el número del id.** Revisado con las 195 alertas de 2025 y 2026 (`tests/fixtures/historico_aesan.json`): todas llevan referencia y las 41 ampliaciones o correcciones la comparten con su alerta, pero en 6 de ellas el número del id no lleva a la original (`2026_46_Ampliacion` amplía la `2026_45`). Un caso puede tener varias alertas originales de productos distintos, así que se habla de "alertas relacionadas", no de "la original". Sin referencia, o si la original no está en el estado, no hay enlace y no es un error.
- **Una entrada publicada en el feed no cambia.** Por eso solo enlaza hacia atrás (orden por `first_seen`): si la original se modificara con cada ampliación, algunos lectores RSS la volverían a marcar como nueva. La excepción es una ficha que AESAN actualiza (`republished`): cambian su fecha y su `updated`, a propósito, pero `first_seen` no, para no tocar las demás entradas del caso.
- **Extractor y canales desacoplados.** El extractor no sabe nada de canales y los canales solo reciben `Alert`. Todo lo que pasa entre ellos va por `Alert` y el estado. Un canal nuevo no debe exigir tocar el extractor, y un cambio en la web de AESAN no debe exigir tocar los canales.
- **Si algo falla, que se note.** Los errores de extracción y de envío se acumulan y hacen que el proceso salga con código 1 (salvo una caída de AESAN, que vigila healthchecks.io; ver «Monitor»). No los silencies ni devuelvas listas vacías para "seguir adelante".
- **Respeto a la web de AESAN.** Una sola página por categoría, pausa entre peticiones, `User-Agent` identificable. No aumentes la frecuencia ni pagines en la vigilancia periódica; el histórico solo se recorre a mano con `historico`.
- **Secretos en GitHub Secrets.** `NTFY_TOPIC`, `NTFY_OPS_TOPIC`, `TELEGRAM_BOT_TOKEN` y `HEALTHCHECK_URL` son secretos: no los escribas en el código, en los tests, en los logs ni en la documentación. El token de cron-job.org no está en el repo ni en GitHub Secrets, solo en cron-job.org: tampoco lo escribas en ningún sitio. La URL de la API de Telegram lleva el token: no dejes que un error de `requests` salga tal cual de ese canal. `CATEGORIES`, `NTFY_SERVER` y `TELEGRAM_CHANNEL` son variables normales del repositorio. La lista completa está en el `README.md`.
- **No edites `data/state.json` a mano** salvo para arreglar un estado roto o subir una carga de `historico`; lo mantiene el bot. Los commits `estado: actualizar alertas vistas` son del workflow.
- Si cambias la configuración, los canales o el despliegue, actualiza también el `README.md`.
