# Alertas AESAN

Avisa en el móvil cuando la [Agencia Española de Seguridad Alimentaria y Nutrición](https://www.aesan.gob.es/alertas/buscador-alertas) publica una alerta alimentaria nueva. AESAN no ofrece RSS ni API, así que este proyecto lee su buscador cada 30 minutos.

## Cómo suscribirse

1. Instala la app [ntfy](https://ntfy.sh) (Android o iOS).
2. Suscríbete al tema que te haya pasado quien mantiene el proyecto.

Cada aviso lleva el título de la alerta, la fecha y un botón para abrir la ficha completa en AESAN. La app guarda el historial de avisos recibidos.

## Cómo funciona

| Pieza | Fichero | Qué hace |
| --- | --- | --- |
| Extractor | `alertas_aesan/extractor.py` | Lee la primera página del buscador por categoría y devuelve alertas normalizadas. |
| Alerta normalizada | `alertas_aesan/models.py` | Contrato entre piezas: id, categoría, título, fecha y enlace. |
| Estado | `data/state.json` | Alertas vistas y qué canales las han recibido. Se guarda en el propio repositorio. |
| Distribuidor | `alertas_aesan/distributor.py` | Envía lo pendiente a cada canal y reintenta los fallos en la siguiente ejecución. |
| Canales | `alertas_aesan/channels/` | Hoy, ntfy. Añadir otro canal es escribir una clase con `name` y `send(alert)`. |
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

El workflow `Vigilar alertas AESAN` se ejecuta cada 30 minutos y también a mano desde la pestaña Actions.

## Avisos de fallo

| Qué falla | Cómo te enteras | Qué hace falta |
| --- | --- | --- |
| AESAN no responde o cambia su web, o falla un envío | Aviso en el tema de `NTFY_OPS_TOPIC` | El secret `NTFY_OPS_TOPIC` y suscribirse a ese tema |
| Cualquier otro paso del pipeline (dependencias, guardar estado, tiempo agotado) | Aviso en el tema de `NTFY_OPS_TOPIC` con enlace a la ejecución | Lo mismo |
| El workflow deja de ejecutarse (GitHub lo desactiva, caída de GitHub) | Aviso de healthchecks.io por email o app | Una comprobación en healthchecks.io con periodo 30 min y gracia 1 h, y su URL en `HEALTHCHECK_URL` |

## Ejecutar en local o en un servidor propio

```bash
pip install -r requirements-dev.txt
pytest
NTFY_TOPIC=mi-tema-secreto python -m alertas_aesan
```

Con Docker (plan B, por ejemplo en un mini PC):

```bash
docker build -t alertas-aesan .
docker run --rm -v "$PWD/data:/data" -e NTFY_TOPIC=mi-tema-secreto alertas-aesan
```
