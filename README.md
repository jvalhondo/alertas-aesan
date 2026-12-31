# Alertas AESAN: feed RSS/Atom de alertas alimentarias

**Feed RSS/Atom no oficial de las alertas alimentarias de AESAN** (Agencia Española de Seguridad Alimentaria y Nutrición) y avisos en el móvil cuando se publica una nueva, por Listeria, Salmonella, cuerpos extraños… Por defecto vigila las alertas para toda la población; las de alergias y complementos se activan con `CATEGORIES`. AESAN no ofrece RSS ni API, así que este proyecto lee su [buscador de alertas](https://www.aesan.gob.es/alertas/buscador-alertas) cada 30 minutos.

- **Feed Atom:** <https://jvalhondo.github.io/alertas-aesan/feed.xml>
- **Canal de Telegram:** <https://t.me/alertas_alimentarias>
- **Página web:** <https://jvalhondo.github.io/alertas-aesan/>
- **Para agentes de IA:** <https://jvalhondo.github.io/alertas-aesan/llms.txt>

> **English:** unofficial RSS/Atom feed of food safety alerts and product recalls from AESAN, the Spanish Agency for Food Safety and Nutrition (Spain's food safety authority). AESAN has no RSS feed or API, so this project scrapes its alert search page every 30 minutes and publishes new alerts at <https://jvalhondo.github.io/alertas-aesan/feed.xml>. Not affiliated with AESAN; the official alert page always prevails.

## Cómo suscribirse

### Feed RSS/Atom (público, sin registro)

Añade `https://jvalhondo.github.io/alertas-aesan/feed.xml` a cualquier lector de feeds: Feeder, Inoreader, NetNewsWire, Thunderbird… o a Home Assistant con la integración *Feedreader*. Muestra las 50 alertas más recientes, cada una con su fecha, su categoría y el enlace a la ficha oficial en AESAN.

Si solo quieres consultarlas, están todas las guardadas (desde enero de 2025) en <https://jvalhondo.github.io/alertas-aesan/>, con un buscador y los pasos para suscribirse.

### Canal de Telegram (público)

El proyecto publica cada alerta nueva en un canal público de Telegram, pensado para quien no quiere complicarse: se abre el enlace y se pulsa «Unirse». El canal es <https://t.me/alertas_alimentarias>. Solo publica el bot del proyecto. Los suscriptores no se ven entre ellos, pero los administradores del canal sí pueden ver la lista. La web enlaza el canal cuando está configurado (ver «Tareas habituales»).

### Avisos en el móvil con ntfy (tema privado)

El proyecto también manda cada alerta nueva como notificación a un tema de [ntfy](https://ntfy.sh). Ese tema es privado: no se publica en ningún sitio y lo reparte quien mantiene el proyecto.

1. Instala la app [ntfy](https://ntfy.sh) (Android o iOS).
2. Suscríbete al tema que te haya pasado quien mantiene el proyecto.

Cada aviso lleva el título de la alerta, la fecha y un botón para abrir la ficha completa en AESAN. La app guarda el historial de avisos recibidos.

Si quieres avisos en el móvil sin pedir el tema, usa un lector de feeds que notifique las entradas nuevas. Según la app y el móvil, esos avisos pueden retrasarse o no llegar. La web lista varios lectores sin recomendar ninguno; Feedly no está porque en diciembre de 2026 su enlace directo respondía «Feed not found» con este feed.

### Para agentes de IA y programas

- `feed.xml` es Atom estándar: cada entrada lleva título, `published` (día de la alerta), `updated` (cuándo se detectó), categoría y enlace a la ficha oficial, que también es su `id`.
- `llms.txt` resume en Markdown qué es el feed, cómo leerlo y las últimas alertas (convención [llms.txt](https://llmstxt.org/)).
- `index.html` declara el feed con `<link rel="alternate" type="application/atom+xml">` y lleva metadatos schema.org (`Dataset`) en JSON-LD.
- Pide el feed como mucho cada 30 minutos: no cambia más a menudo.

## Fuente y condiciones de uso de los datos

Los títulos, fechas y enlaces de las alertas son de [AESAN](https://www.aesan.gob.es/alertas/buscador-alertas), que permite reutilizarlos según su [aviso legal](https://www.aesan.gob.es/aviso-legal). El proyecto cumple así sus tres condiciones:

- **No desnaturalizar la información:** los títulos no se reescriben. Telegram, ntfy y el feed llevan el título oficial entero; la web lo separa en producto, motivo y origen, y lo dice.
- **Citar la fuente:** cada aviso cita a AESAN y enlaza a su ficha.
- **Indicar la fecha de la última actualización:** cada aviso lleva la fecha de su ficha. AESAN publica una ficha nueva, con su propia fecha, cuando amplía o corrige una alerta.

Si reutilizas estos datos, tienes que cumplir las mismas condiciones. El diseño y los logos de AESAN no se usan.

## Cómo funciona

| Pieza | Fichero | Qué hace |
| --- | --- | --- |
| Extractor | `alertas_aesan/extractor.py` | Lee la primera página del buscador por categoría y devuelve alertas normalizadas. |
| Alerta normalizada | `alertas_aesan/models.py` | Contrato entre piezas: id, categoría, título, fecha y enlace. |
| Estado | `data/state.json` | Alertas vistas y qué canales las han recibido. Se guarda en el propio repositorio. |
| Distribuidor | `alertas_aesan/distributor.py` | Envía lo pendiente a cada canal y reintenta los fallos en la siguiente ejecución. |
| Canales | `alertas_aesan/channels/` | ntfy y Telegram. Añadir otro canal es escribir una clase con `name` y `send(alert)`. |
| Feed | `alertas_aesan/feed.py` | Genera `feed.xml` (Atom), `index.html`, `llms.txt` y `sitemap.xml` a partir del estado. No es un canal: es una vista del estado que se publica en GitHub Pages. La plantilla, el estilo y las imágenes de la página están en `alertas_aesan/web/`. |
| Monitor | `alertas_aesan/monitor.py` | Latido externo opcional y aviso técnico si algo falla. |

En la primera ejecución todas las alertas existentes se marcan como vistas, para no enviar una avalancha. Las ampliaciones de alertas anteriores llegan como "Actualización de alerta". También las fichas ya enviadas que AESAN actualiza sin crear otra: lo indica poniéndoles una fecha más reciente. En el feed, cada ampliación es una entrada propia con enlaces a las alertas anteriores del mismo caso (misma referencia oficial, p. ej. `ES2026/711`); en la página web, las alertas de un mismo caso salen agrupadas.

## Configuración en GitHub

En **Settings → Secrets and variables → Actions**:

| Nombre | Tipo | Obligatorio | Uso |
| --- | --- | --- | --- |
| `NTFY_TOPIC` | Secret | No | Tema de ntfy donde se publican las alertas. Usa un nombre largo y difícil de adivinar. |
| `TELEGRAM_BOT_TOKEN` | Secret | No | Token del bot que publica en el canal de Telegram. Va junto con `TELEGRAM_CHANNEL`. |
| `TELEGRAM_CHANNEL` | Variable | No | Nombre público del canal, p. ej. `@mi_canal`. La web lo enlaza. |
| `NTFY_OPS_TOPIC` | Secret | No | Tema aparte para avisos técnicos (web cambiada, envío fallido). |
| `HEALTHCHECK_URL` | Secret | No | URL de un servicio como healthchecks.io; avisa si pasan 12 horas sin poder leer AESAN (ver «Cuándo avisa de un fallo»). |
| `CATEGORIES` | Variable | No | `toda-la-poblacion` (por defecto), `alergias`, `complementos`, separadas por comas. |
| `NTFY_SERVER` | Variable | No | Servidor ntfy propio. Por defecto `https://ntfy.sh`. |

El workflow `Vigilar alertas AESAN` se ejecuta cada 30 minutos y también a mano desde la pestaña Actions. Cuando encuentra alertas nuevas, o cuando se fusiona en `main` un cambio en `alertas_aesan/`, vuelve a publicar el feed y la web en GitHub Pages. Para forzar la publicación (por ejemplo, tras cambiar la variable `TELEGRAM_CHANNEL`), lánzalo a mano marcando la casilla **Publicar el feed aunque no haya alertas nuevas**.

### Quién lanza el workflow cada 30 minutos

El cron de GitHub Actions (`schedule`) no es fiable: GitHub avisa en su [documentación](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) de que puede retrasarse y descartar ejecuciones cuando hay carga, y en este repo solo arranca unas 4 o 5 veces al día (medido en diciembre de 2026). Por eso el disparador principal es externo:

- **[cron-job.org](https://cron-job.org)** (cuenta de Jorge) hace cada 30 minutos (en los minutos :00 y :30) esta petición a la API de GitHub:

  ```
  POST https://api.github.com/repos/jvalhondo/alertas-aesan/actions/workflows/vigilar.yml/dispatches
  Authorization: Bearer <token>
  Accept: application/vnd.github+json
  X-GitHub-Api-Version: 2022-11-28

  {"ref":"main"}
  ```

  Si todo va bien, GitHub responde `204`. Esas ejecuciones aparecen en Actions con el evento `workflow_dispatch`.
- **El token** es un *fine-grained personal access token* de Jorge con acceso solo a este repositorio y un único permiso: **Actions: Read and write**. Caduca al año de crearse: **hay que renovarlo hacia diciembre de 2027** (ver «Tareas habituales»). No está en el repositorio ni en GitHub Secrets: solo en la cabecera del trabajo de cron-job.org.
- **El cron de GitHub se queda de respaldo** (`8,38 * * * *`): si cron-job.org se cae, siguen llegando unas cuantas ejecuciones al día. La `concurrency` del workflow evita que dos ejecuciones se pisen.

Las dependencias y las acciones se actualizan solas: Dependabot abre un PR al mes y, si los tests pasan, el workflow `Tests` lo fusiona, también las versiones mayores. Si una actualización rompe algo, llega el email de fallo de GitHub y basta con revertir ese commit. Las acciones están fijadas por hash (con la versión en un comentario) y cada job tiene solo los permisos que necesita.

Para activar GitHub Pages (una sola vez): **Settings → Pages → Build and deployment → Source: GitHub Actions**. Después, lanza el workflow a mano marcando **Publicar el feed aunque no haya alertas nuevas** para la primera publicación.

## Ejecutar en local o en un servidor propio

```bash
pip install -r requirements-dev.txt
pytest
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan          # buscar y enviar
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan buscar   # o por separado: buscar…
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan enviar   # …y enviar lo pendiente
python -m alertas_aesan historico          # carga puntual del histórico, sin enviar nada
python -m alertas_aesan.feed --out _site   # genera el feed y la página en _site/
```

Con Docker (plan B, por ejemplo en un mini PC):

```bash
docker build -t alertas-aesan .
docker run --rm -v "$PWD/data:/data" -e NTFY_TOPIC=mi-tema-secreto alertas-aesan
```

## Mantenimiento: si vuelves a esto dentro de meses

Para quien retome el proyecto sin recordar nada. Los detalles técnicos y las reglas de diseño están en [`AGENTS.md`](AGENTS.md); si usas un asistente de código, lo leerá solo.

### Comprobar que sigue funcionando

1. **Actions → Vigilar alertas AESAN**: debe haber una ejecución `workflow_dispatch` cada 30 minutos (las lanza cron-job.org) y alguna `schedule` suelta (el cron de GitHub). Verde es que todo fue bien.
2. **Historial de commits**: los commits `estado: actualizar alertas vistas` los hace el bot cada vez que aparece una alerta nueva. Si AESAN ha publicado alertas y no hay commits recientes, algo falla.
3. **El feed** (`https://jvalhondo.github.io/alertas-aesan/`) debe mostrar las últimas alertas de la web de AESAN.

### Cuándo avisa de un fallo

- **AESAN no responde un rato** (tiempo agotado, sin conexión o error 5xx): no avisa nadie. La ejecución sale en verde, con un `WARNING` en el log, y la siguiente lo vuelve a intentar.
- **AESAN lleva unas 12 horas sin responder, o el proceso ha dejado de ejecutarse**: avisa healthchecks.io, porque solo recibe un latido cuando se ha podido leer AESAN. El margen se configura allí, en el *Schedule* del check: **Period 30 minutos, Grace Time 12 horas**.
- **Cualquier otro fallo** (AESAN ha cambiado su web, no se puede enviar a un canal, falla la publicación): la ejecución falla y GitHub manda un email en el momento. Si falla la búsqueda o el envío, también avisan healthchecks.io y el tema `NTFY_OPS_TOPIC`, si están configurados.

Sin `HEALTHCHECK_URL`, una caída de AESAN también hace fallar la ejecución: si no, nadie se enteraría.

Con ese margen, healthchecks.io puede no notar que cron-job.org ha dejado de funcionar, porque el cron de GitHub sigue mandando algún latido. Para eso, activa en el trabajo de cron-job.org los avisos por email de fallo y de desactivación.

### Si deja de funcionar

| Síntoma | Causa probable | Qué hacer |
| --- | --- | --- |
| Falla con "El listado no tiene alertas", "Tarjeta de alerta incompleta" o "Enlace de alerta no reconocido" | AESAN ha cambiado el HTML de su web. Si solo falla alguna tarjeta, las demás se siguen enviando. | Guarda las tarjetas de la página actual en `tests/fixtures/`, ajusta los selectores de `alertas_aesan/extractor.py` y comprueba con `pytest`. |
| healthchecks.io avisa de que no llegan latidos | AESAN lleva horas sin responder ("No se pudo leer AESAN" en el log) o el workflow no se ejecuta. | Abre el buscador de AESAN en el navegador. Si va bien, mira en Actions si hay ejecuciones y qué dice su log: AESAN puede estar bloqueando a GitHub. |
| Falla con "No se pudo leer AESAN" y un error 4xx | La dirección del buscador ha cambiado o AESAN rechaza las peticiones. | Comprueba la dirección en el navegador y ajusta `alertas_aesan/config.py`. |
| El workflow aparece como desactivado | GitHub desactiva los workflows programados de repos públicos tras 60 días sin actividad. | **Actions → Vigilar alertas AESAN → Enable workflow**, y lánzalo a mano. |
| Ya no hay ejecuciones `workflow_dispatch` cada 30 minutos | El token de cron-job.org ha caducado o se ha revocado (cron-job.org mostrará errores `401`), o el trabajo de cron-job.org está desactivado. | Renueva el token (ver «Tareas habituales») o reactiva el trabajo en cron-job.org. Mientras tanto, el cron de GitHub sigue lanzando unas pocas ejecuciones al día. |
| Falla al enviar a ntfy | ntfy.sh caído o tema cambiado. | Revisa el secreto `NTFY_TOPIC`. Los envíos fallidos se reintentan solos durante 7 días. |
| Falla con "Telegram rechazó el mensaje" | El bot ya no es administrador del canal, el canal ha cambiado de nombre o el token se ha revocado. | Revisa los administradores del canal, `TELEGRAM_CHANNEL` y `TELEGRAM_BOT_TOKEN`. Se reintenta solo durante 7 días. |
| Falla el job `publicar` | GitHub Pages caído o desactivado, o cambio en las acciones de Pages. | Si es un fallo puntual, nada: la siguiente ejecución lo vuelve a publicar. Si se repite, revisa **Settings → Pages** (Source: GitHub Actions). |

### Tareas habituales

- **Cambiar el tema de ntfy** (por ejemplo, si se ha filtrado): crea uno nuevo largo y aleatorio, actualiza el secreto `NTFY_TOPIC` y pasa el nombre nuevo a quien esté suscrito.
- **Activar el canal de Telegram** (una sola vez):
  1. En Telegram, crea un canal **público** y elige su nombre (`t.me/nombre`).
  2. Habla con [@BotFather](https://t.me/BotFather), envía `/newbot` y sigue los pasos. Te da un token: es secreto.
  3. En el canal, añade el bot como administrador con permiso para publicar mensajes.
  4. En GitHub, crea el secreto `TELEGRAM_BOT_TOKEN` y la variable `TELEGRAM_CHANNEL`.
  5. Lanza el workflow a mano marcando **Publicar el feed aunque no haya alertas nuevas**, para que la web enlace el canal. Si la última alerta tiene menos de 7 días, se publica en el canal como primer mensaje; las anteriores no se envían.
- **Imágenes de perfil de Telegram**: están en `imagenes/telegram/` (`canal.png` para el canal y `bot.png` para el bot). La del canal se cambia editando el canal; la del bot, en @BotFather con `/setuserpic`.
- **Cambiar el token de Telegram** (por ejemplo, si se ha filtrado): pide uno nuevo a @BotFather con `/token` y actualiza el secreto.
- **Dejar de usar Telegram**: borra el secreto y la variable, y vuelve a publicar la web.
- **Vigilar otras categorías**: cambia la variable `CATEGORIES` (ver la tabla de configuración). Las alertas que ya están en la primera página de la categoría nueva se guardan como histórico: salen en la web, pero no se envían ni entran en el feed. Avisa a partir de la siguiente que se publique. Para tener también las de las demás páginas, carga su histórico (tarea siguiente).
- **Cargar las alertas antiguas de una categoría**: `CATEGORIES=alergias python -m alertas_aesan historico` en local, y sube el `data/state.json` resultante. Recorre todas las páginas del buscador una sola vez y añade lo que falte: sale en la web, pero no se envía a los canales ni entra en el feed, para que los lectores no lo marquen como nuevo. El histórico de «toda la población» se cargó en diciembre de 2026 (AESAN solo ofrece desde enero de 2025). Se guardan hasta 500 alertas (`max_alerts_kept`); a partir de ahí se borran las más antiguas.
- **Empezar de cero sin avalancha de avisos**: borra `data/state.json`. La siguiente ejecución marca lo de la primera página como visto sin enviar nada. Para recuperar el resto, carga el histórico.
- **Publicar la web tras cambiar el código**: no hay que hacer nada. Al fusionar en `main` un cambio en `alertas_aesan/` se publica sola en un par de minutos; si ese despliegue falla, lo repite la siguiente ejecución.
- **Renovar el token de cron-job.org** (caduca hacia diciembre de 2027; GitHub avisa por email unos días antes):
  1. En GitHub, **Settings (de tu cuenta) → Developer settings → Personal access tokens → Fine-grained tokens**. Abre el token actual y pulsa **Regenerate token**, o crea uno nuevo con *Repository access: Only select repositories → alertas-aesan*, permiso **Actions: Read and write** y caducidad de un año.
  2. En cron-job.org, edita el trabajo y cambia la cabecera `Authorization: Bearer <token>` por el token nuevo.
  3. Pulsa **Test run** en cron-job.org (debe responder `204`) y comprueba que aparece una ejecución `workflow_dispatch` en Actions.
  4. Si creaste uno nuevo, borra el antiguo en GitHub y apunta la nueva fecha de caducidad en este README.
- **Actualizar Python**: cambia la versión en `.github/workflows/*.yml` y en el `Dockerfile`, y comprueba que los tests pasan.
