# Alertas AESAN: feed RSS/Atom de alertas alimentarias

**Feed RSS/Atom no oficial de las alertas alimentarias de AESAN** (Agencia Española de Seguridad Alimentaria y Nutrición) y avisos en el móvil cuando se publica una nueva: retiradas de productos, alérgenos no declarados, Listeria, Salmonella, cuerpos extraños… AESAN no ofrece RSS ni API, así que este proyecto lee su [buscador de alertas](https://www.aesan.gob.es/alertas/buscador-alertas) cada 30 minutos.

- **Feed Atom:** <https://jvalhondo.github.io/alertas-aesan/feed.xml>
- **Historial web:** <https://jvalhondo.github.io/alertas-aesan/>
- **Para agentes de IA:** <https://jvalhondo.github.io/alertas-aesan/llms.txt>

> **English:** unofficial RSS/Atom feed of food safety alerts and product recalls from AESAN, the Spanish Agency for Food Safety and Nutrition (Spain's food safety authority). AESAN has no RSS feed or API, so this project scrapes its alert search page every 30 minutes and publishes new alerts at <https://jvalhondo.github.io/alertas-aesan/feed.xml>. Not affiliated with AESAN; the official alert page always prevails.

## Cómo suscribirse

1. Instala la app [ntfy](https://ntfy.sh) (Android o iOS).
2. Suscríbete al tema que te haya pasado quien mantiene el proyecto.

Cada aviso lleva el título de la alerta, la fecha y un botón para abrir la ficha completa en AESAN. La app guarda el historial de avisos recibidos.

### Feed RSS/Atom e historial web

Sin instalar nada: el historial de alertas está en `https://jvalhondo.github.io/alertas-aesan/` y el feed en `https://jvalhondo.github.io/alertas-aesan/feed.xml`. Añade el feed a cualquier lector (Feedly, Inoreader, NetNewsWire, Thunderbird…) o a Home Assistant con la integración *Feedreader*. Muestra las 50 alertas más recientes.

### Para agentes de IA y programas

- `feed.xml` es Atom estándar: cada entrada lleva título, `published` (día de la alerta), `updated` (cuándo se detectó), categoría y enlace a la ficha oficial, que también es su `id`.
- `llms.txt` resume en Markdown qué es el feed, cómo leerlo y las últimas alertas (convención [llms.txt](https://llmstxt.org/)).
- `index.html` declara el feed con `<link rel="alternate" type="application/atom+xml">` y lleva metadatos schema.org (`Dataset`) en JSON-LD.
- Pide el feed como mucho cada 30 minutos: no cambia más a menudo.

## Cómo funciona

| Pieza | Fichero | Qué hace |
| --- | --- | --- |
| Extractor | `alertas_aesan/extractor.py` | Lee la primera página del buscador por categoría y devuelve alertas normalizadas. |
| Alerta normalizada | `alertas_aesan/models.py` | Contrato entre piezas: id, categoría, título, fecha y enlace. |
| Estado | `data/state.json` | Alertas vistas y qué canales las han recibido. Se guarda en el propio repositorio. |
| Distribuidor | `alertas_aesan/distributor.py` | Envía lo pendiente a cada canal y reintenta los fallos en la siguiente ejecución. |
| Canales | `alertas_aesan/channels/` | Hoy, ntfy. Añadir otro canal es escribir una clase con `name` y `send(alert)`. |
| Feed | `alertas_aesan/feed.py` | Genera `feed.xml` (Atom), `index.html`, `llms.txt` y `sitemap.xml` a partir del estado. No es un canal: es una vista del estado que se publica en GitHub Pages. |
| Monitor | `alertas_aesan/monitor.py` | Latido externo opcional y aviso técnico si algo falla. |

En la primera ejecución todas las alertas existentes se marcan como vistas, para no enviar una avalancha. Las ampliaciones de alertas anteriores llegan como "Actualización de alerta".

## Configuración en GitHub

En **Settings → Secrets and variables → Actions**:

| Nombre | Tipo | Obligatorio | Uso |
| --- | --- | --- | --- |
| `NTFY_TOPIC` | Secret | Sí | Tema de ntfy donde se publican las alertas. Usa un nombre largo y difícil de adivinar. |
| `NTFY_OPS_TOPIC` | Secret | No | Tema aparte para avisos técnicos (web cambiada, envío fallido). |
| `HEALTHCHECK_URL` | Secret | No | URL de un servicio como healthchecks.io; avisa si el proceso deja de ejecutarse. |
| `CATEGORIES` | Variable | No | `toda-la-poblacion` (por defecto), `alergias`, `complementos`, separadas por comas. |
| `NTFY_SERVER` | Variable | No | Servidor ntfy propio. Por defecto `https://ntfy.sh`. |

El workflow `Vigilar alertas AESAN` se ejecuta cada 30 minutos y también a mano desde la pestaña Actions. Cuando encuentra alertas nuevas (o al lanzarlo a mano) vuelve a publicar el feed en GitHub Pages.

Las dependencias y las acciones se actualizan solas: Dependabot abre un PR al mes y, si los tests pasan, el workflow `Tests` lo fusiona, también las versiones mayores. Si una actualización rompe algo, llega el email de fallo de GitHub y basta con revertir ese commit. Las acciones están fijadas por hash (con la versión en un comentario) y cada job tiene solo los permisos que necesita.

Para activar GitHub Pages (una sola vez): **Settings → Pages → Build and deployment → Source: GitHub Actions**. Después, lanza el workflow a mano para la primera publicación.

## Ejecutar en local o en un servidor propio

```bash
pip install -r requirements-dev.txt
pytest
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan          # buscar y enviar
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan buscar   # o por separado: buscar…
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan enviar   # …y enviar lo pendiente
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

1. **Actions → Vigilar alertas AESAN**: debe haber una ejecución cada 30 minutos (GitHub puede retrasarlas unos minutos). Verde es que todo fue bien.
2. **Historial de commits**: los commits `estado: actualizar alertas vistas` los hace el bot cada vez que aparece una alerta nueva. Si AESAN ha publicado alertas y no hay commits recientes, algo falla.
3. **El feed** (`https://jvalhondo.github.io/alertas-aesan/`) debe mostrar las últimas alertas de la web de AESAN.

Si una ejecución falla, GitHub manda un email a quien es dueño del repositorio. Si están configurados, también llegan un aviso al tema `NTFY_OPS_TOPIC` y un aviso de healthchecks.io cuando las ejecuciones dejan de llegar.

### Si deja de funcionar

| Síntoma | Causa probable | Qué hacer |
| --- | --- | --- |
| Falla con "El listado no tiene alertas" o "Tarjeta de alerta incompleta" | AESAN ha cambiado el HTML de su web. | Guarda la página actual en `tests/fixtures/`, ajusta los selectores de `alertas_aesan/extractor.py` y comprueba con `pytest`. |
| Falla con "No se pudo leer AESAN" de vez en cuando | La web de AESAN estuvo caída un rato. | Nada: la siguiente ejecución lo recoge. Solo hay que mirarlo si se repite durante horas. |
| El workflow aparece como desactivado | GitHub desactiva los workflows programados de repos públicos tras 60 días sin actividad. | **Actions → Vigilar alertas AESAN → Enable workflow**, y lánzalo a mano. |
| Falla al enviar a ntfy | ntfy.sh caído o tema cambiado. | Revisa el secreto `NTFY_TOPIC`. Los envíos fallidos se reintentan solos durante 7 días. |
| Falla el job `publicar` | GitHub Pages desactivado o cambio en las acciones de Pages. | Revisa **Settings → Pages** (Source: GitHub Actions). |

### Tareas habituales

- **Cambiar el tema de ntfy** (por ejemplo, si se ha filtrado): crea uno nuevo largo y aleatorio, actualiza el secreto `NTFY_TOPIC` y pasa el nombre nuevo a quien esté suscrito.
- **Vigilar otras categorías**: cambia la variable `CATEGORIES` (ver la tabla de configuración). Ojo: las alertas que ya están en la primera página de la categoría nueva se enviarán todas en la siguiente ejecución.
- **Empezar de cero sin avalancha de avisos**: borra `data/state.json`. La siguiente ejecución marca todo lo existente como visto sin enviar nada.
- **Publicar la web tras cambiar `feed.py`**: el feed solo se vuelve a publicar cuando hay alertas nuevas. Si cambias el aspecto o los metadatos de la página, lanza el workflow a mano.
- **Actualizar Python**: cambia la versión en `.github/workflows/*.yml` y en el `Dockerfile`, y comprueba que los tests pasan.
