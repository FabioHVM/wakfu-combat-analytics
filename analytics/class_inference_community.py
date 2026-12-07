"""Conservative class inference from validated public match history."""

from datetime import datetime, timedelta, timezone
from typing import Iterable, Mapping, Optional

from services.class_detector import normalizar_classe


UNKNOWN_CLASS = "Desconhecida"
HISTORY_WINDOW_DAYS = 90
MIN_CONFIDENCE_SCORE = 80


def inferir_classe_de_historico(
    registros: Iterable[Mapping],
    referencia: Optional[datetime] = None,
) -> str:
    """Return a class only when recent public, high-confidence history agrees."""
    now = referencia or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    cutoff = now - timedelta(days=HISTORY_WINDOW_DAYS)

    classes = set()
    for registro in registros:
        if registro.get("is_public") is not True:
            continue
        try:
            if float(registro.get("confidence_score")) < MIN_CONFIDENCE_SCORE:
                continue
            timestamp = datetime.fromisoformat(
                str(registro.get("match_timestamp") or "").replace("Z", "+00:00")
            )
        except (TypeError, ValueError):
            continue
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        if timestamp < cutoff or timestamp > now:
            continue

        class_name = normalizar_classe(str(registro.get("class_name") or UNKNOWN_CLASS))
        if class_name and class_name != UNKNOWN_CLASS:
            classes.add(class_name)

    return next(iter(classes)) if len(classes) == 1 else UNKNOWN_CLASS
