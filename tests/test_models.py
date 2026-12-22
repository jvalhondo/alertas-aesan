import pytest

from alertas_aesan.models import Alert


def make_alert(alert_id: str, title: str) -> Alert:
    return Alert(
        id=alert_id,
        category="toda-la-poblacion",
        title=title,
        date="2026-12-18",
        url=f"https://www.aesan.gob.es/alertas/{alert_id}",
    )


@pytest.mark.parametrize(
    ("alert_id", "title", "expected"),
    [
        # Casos reales de AESAN
        ("2026_55_ampliacion_1", "Ampliación de información sobre la alerta por presencia de Salmonella spp. en salchichón", True),
        ("2026_87_ampliacion", "Ampliación de información sobre la alerta por posible presencia de Salmonella Enteritidis en huevos", True),
        ("2026_94_amp", "Ampliación de información sobre la alerta por presencia de semillas de Abrus precatorius", True),
        ("2026_86", "Ampliación de información sobre la alerta por posible presencia de Salmonella Enteritidis en huevos", True),
        ("2026_94", "Alerta por presencia de semillas de Abrus precatorius en pimienta rosa", False),
        ("2026_95", "Alerta por presencia de semillas de Abrus precatorius en sazonadores de pimienta", False),
        # Variantes de formato y falsos positivos a evitar
        ("2026_99_amp_2", "Nota sobre la alerta previa", True),
        ("2026_99_amp2", "Nota sobre la alerta previa", True),
        ("2026_99_ampliacion2", "Nota sobre la alerta previa", True),
        ("2026_99-ampliacion", "Nota sobre la alerta previa", True),
        ("2026_99-amp", "Nota sobre la alerta previa", True),
        ("2026_99ampliacion", "Nota sobre la alerta previa", True),
        ("2026_99", "Ampliacion de informacion sin tildes", True),
        ("2026_99_campo", "Alerta en producto de campo", False),
        ("2026_99_ejemplo", "Alerta por ampliación en el etiquetado", False),
    ],
)
def test_is_update(alert_id, title, expected):
    assert make_alert(alert_id, title).is_update is expected
