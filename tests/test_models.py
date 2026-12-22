import json
from collections import defaultdict
from pathlib import Path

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
        ("2026_65_rev", "Ampliación de información sobre la alerta por presencia de gluten", True),
        ("2026_33_ampliacion_4", "Corrección de errores sobre la alerta por presencia de Salmonella spp.", True),
        ("2025_56_Correc", "Corrección de errores sobre la alerta por presencia de Listeria monocytogenes", True),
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


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        # Formatos reales de AESAN
        ("Alerta en huevos. (Ref. ES2026/711)", "ES2026/711"),
        ("Alerta en lácteos. (Ref.ES2026/678)", "ES2026/678"),
        ("Alerta en gominolas (Ref ES2026/087)", "ES2026/087"),
        ("Alerta en leche (Ref:ES2025/723)", "ES2025/723"),
        ("Alerta en zinc (Ref: ES2025/455)", "ES2025/455"),
        ("Alerta en salsas. (Ref. ES2026/517 )", "ES2026/517"),
        # Variantes
        ("Alerta en gominolas (Ref. ES2026/87)", "ES2026/087"),
        ("Alerta sin referencia", None),
    ],
)
def test_reference(title, expected):
    assert make_alert("2026_1", title).reference == expected


def test_real_history_links_every_update():
    """Con las 195 alertas publicadas en 2025 y 2026, cada ampliación comparte caso con una alerta."""
    path = Path(__file__).parent / "fixtures" / "historico_aesan.json"
    alerts = [make_alert(a["id"], a["title"]) for a in json.loads(path.read_text(encoding="utf-8"))]
    by_case = defaultdict(list)
    for alert in alerts:
        assert alert.reference, f"{alert.id} sin referencia"
        by_case[alert.reference].append(alert)
    updates = [a for a in alerts if a.is_update]
    assert (len(alerts), len(by_case), len(updates)) == (195, 148, 41)
    for update in updates:
        assert any(not a.is_update for a in by_case[update.reference]), f"{update.id} sin alerta original"
