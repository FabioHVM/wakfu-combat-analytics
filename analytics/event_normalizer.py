from collections.abc import Mapping
from typing import Iterable


_EVENT_TYPE_ALIASES = {
    "dano": "damage",
    "damage": "damage",
    "cura": "healing",
    "healing": "healing",
    "armadura": "armor",
    "armor": "armor",
    "armadura_quebrada": "armor_absorbed",
    "armor_absorbed": "armor_absorbed",
    "pa_pm_perdido": "control",
    "pa_pm_lost": "control",
    "ap_pm_lost": "control",
    "res_removida": "resistance_removed",
    "resistance_removed": "resistance_removed",
    "control": "control",
}

_LEGACY_EVENT_LABELS = {
    "damage": "Dano",
    "healing": "Cura",
    "armor": "Armadura",
    "armor_absorbed": "Armadura_Quebrada",
    "control": "PA_PM_Perdido",
    "resistance_removed": "RES_Removida",
}


def normalizar_nome_personagem(nome: object) -> str:
    return str(nome or "").strip().casefold()


def tipo_evento_canonico(tipo: object) -> str:
    valor = str(tipo or "").strip().casefold()
    return _EVENT_TYPE_ALIASES.get(valor, valor)


def _valor(row: Mapping, *keys, default=None):
    for key in keys:
        if key in row:
            return row[key]
    return default


def _linhas_eventos(payload: object):
    if isinstance(payload, Mapping):
        return payload.get("events") or payload.get("telemetry_json") or [], payload.get("participants") or []
    if hasattr(payload, "to_dict"):
        return payload.to_dict(orient="records"), []
    return payload or [], []


def normalizar_eventos(
    payload: object,
    participantes: Iterable[Mapping] | None = None,
) -> list[dict]:
    """Normalize legacy rows and canonical telemetry to the legacy UI shape."""
    event_rows, payload_participants = _linhas_eventos(payload)
    participant_map = {
        str(item.get("entity_id")): item.get("display_name")
        for item in payload_participants or participantes or []
        if isinstance(item, Mapping) and item.get("entity_id") and item.get("display_name")
    }

    normalizados = []
    for row in event_rows:
        if not isinstance(row, Mapping):
            continue
        actor = _valor(row, "Atacante", "actor_id")
        target = _valor(row, "Alvo", "target_id")
        raw_type = _valor(row, "Tipo", "event_type", "type", default="")
        canonical_type = tipo_evento_canonico(raw_type)
        normalizados.append({
            "Turno": int(_valor(row, "Turno", "turn", default=1) or 1),
            "Atacante": participant_map.get(str(actor), actor),
            "Alvo": participant_map.get(str(target), target),
            "Tipo": _LEGACY_EVENT_LABELS.get(canonical_type, raw_type),
            "Valor": int(_valor(row, "Valor", "value", default=0) or 0),
            "Magia": _valor(row, "Magia", "action", "detail", default=""),
            "Detalhe": _valor(row, "Detalhe", "detail", default=""),
        })
    return normalizados