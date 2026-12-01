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


def inferir_classe_comunitaria(sb, nome_personagem: str, servidor: str) -> str:
    """Resolve an unknown class from public matches for this character/server."""
    nome = str(nome_personagem or "").strip()
    server = str(servidor or "").strip()
    if not nome or not server:
        return UNKNOWN_CLASS

    try:
        characters = (
            sb.table("characters")
            .select("id")
            .eq("name", nome)
            .eq("server", server)
            .execute()
            .data or []
        )
        character_ids = [row["id"] for row in characters if row.get("id")]
        if not character_ids:
            return UNKNOWN_CLASS

        participants = (
            sb.table("match_participants")
            .select("match_id, class_name, character_id")
            .in_("character_id", character_ids)
            .execute()
            .data or []
        )
        match_ids = list(dict.fromkeys(
            row.get("match_id") for row in participants if row.get("match_id")
        ))
        if not match_ids:
            return UNKNOWN_CLASS

        now = datetime.now(timezone.utc)
        cutoff = (now - timedelta(days=HISTORY_WINDOW_DAYS)).isoformat()
        matches = (
            sb.table("matches")
            .select("match_id, is_public, confidence_score, match_timestamp")
            .in_("match_id", match_ids)
            .eq("is_public", True)
            .gte("confidence_score", MIN_CONFIDENCE_SCORE)
            .gte("match_timestamp", cutoff)
            .execute()
            .data or []
        )
        valid_matches = {row.get("match_id"): row for row in matches}
        history = [
            {**valid_matches[row["match_id"]], "class_name": row.get("class_name")}
            for row in participants
            if row.get("match_id") in valid_matches
        ]
        return inferir_classe_de_historico(history, referencia=now)
    except Exception:
        return UNKNOWN_CLASS