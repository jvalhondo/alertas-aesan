# Alertas AESAN

Avisa en el móvil cuando la [Agencia Española de Seguridad Alimentaria y Nutrición](https://www.aesan.gob.es/alertas/buscador-alertas) publica una alerta alimentaria nueva. AESAN no ofrece RSS ni API, así que este proyecto lee su buscador cada 30 minutos.

## Cómo suscribirse

1. Instala la app [ntfy](https://ntfy.sh) (Android o iOS).
2. Suscríbete al tema que te haya pasado quien mantiene el proyecto.

Cada aviso lleva el título de la alerta, la fecha y un botón para abrir la ficha completa en AESAN. La app guarda el historial de avisos recibidos.

### Feed RSS/Atom e historial web

Sin instalar nada: el historial de alertas está en `https://jvalhondo.github.io/alertas-aesan/` y el feed en `https://jvalhondo.github.io/alertas-aesan/feed.xml`. Añade el feed a cualquier lector (Feedly, Inoreader, NetNewsWire, Thunderbird…) o a Home Assistant con la integración *Feedreader*. Muestra las 50 alertas más recientes.

## Cómo funciona

| Pieza | Fichero | Qué hace |
| --- | --- | --- |
| Extractor | `alertas_aesan/extractor.py` | Lee la primera página del buscador por categoría y devuelve alertas normalizadas. |
| Alerta normalizada | `alertas_aesan/models.py` | Contrato entre piezas: id, categoría, título, fecha y enlace. |
| Estado | `data/state.json` | Alertas vistas y qué canales las han recibido. Se guarda en el propio repositorio. |
| Distribuidor | `alertas_aesan/distributor.py` | Envía lo pendiente a cada canal y reintenta los fallos en la siguiente ejecución. |
| Canales | `alertas_aesan/channels/` | Hoy, ntfy. Añadir otro canal es escribir una clase con `name` y `send(alert)`. |
| Feed | `alertas_aesan/feed.py` | Genera `feed.xml` (Atom) e `index.html` a partir del estado. No es un canal: es una vista del estado que se publica en GitHub Pages. |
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

Las dependencias y las acciones se actualizan solas: Dependabot abre un PR al mes y, si es una versión menor o de parche y los tests pasan, el workflow `Tests` lo fusiona. Las versiones mayores quedan abiertas para revisarlas a mano. Las acciones están fijadas por hash (con la versión en un comentario) y cada job tiene solo los permisos que necesita.

Para activar GitHub Pages (una sola vez): **Settings → Pages → Build and deployment → Source: GitHub Actions**. Después, lanza el workflow a mano para la primera publicación.

## Ejecutar en local o en un servidor propio

```bash
pip install -r requirements-dev.txt
pytest
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan
python -m alertas_aesan.feed --out _site   # genera el feed y la página en _site/
```

Con Docker (plan B, por ejemplo en un mini PC):

```bash
docker build -t alertas-aesan .
docker run --rm -v "$PWD/data:/data" -e NTFY_TOPIC=mi-tema-secreto alertas-aesan
```
