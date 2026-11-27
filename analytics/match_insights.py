"""Pure, schema-agnostic match diagnosis from normalized combat events."""

from collections import defaultdict
from typing import Dict, Iterable, Mapping, Optional


_EVENT_ALIASES = {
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
    "res_removida": "control",
    "resistance_removed": "control",
}


def _value(event: Mapping, *keys, default=None):
    for key in keys:
        if key in event:
            return event[key]
    return default


def _event_type(event: Mapping) -> str:
    raw = str(_value(event, "Tipo", "event_type", "type", default="")).strip().lower()
    return _EVENT_ALIASES.get(raw, raw)


def generate_match_insights(
    events: Iterable[Mapping],
    participants: Optional[Iterable[str]] = None,
    teams: Optional[Mapping[str, str]] = None,
    knockouts: Optional[Mapping[str, int]] = None,
) -> Dict[str, list]:
    """Return 2-4 measured insight badges per participant.

    Accepts legacy normalized event rows (Turno/Atacante/Tipo/Valor) and
    canonical telemetry rows (turn/actor_id/event_type/value).
    """
    if hasattr(events, "to_dict"):
        rows = events.to_dict(orient="records")
    else:
        rows = list(events or [])
    teams = teams or {}
    knockouts = knockouts or {}
    names = list(dict.fromkeys(str(name) for name in (participants or []) if name))
    if not names:
        for event in rows:
            for key in ("Atacante", "Alvo", "actor_id", "target_id"):
                name = event.get(key)
                if name:
                    names.append(str(name))
        names = list(dict.fromkeys(names))

    max_turn = max(
        (int(_value(event, "Turno", "turn", default=0) or 0) for event in rows),
        default=0,
    )
    damage_by_player = defaultdict(int)
    damage_by_turn = defaultdict(int)
    damage_taken = defaultdict(int)
    armor_absorbed = defaultdict(int)
    control = defaultdict(int)
    active_turns = defaultdict(set)
    knockout_participation = defaultdict(set)

    for event in rows:
        kind = _event_type(event)
        actor = _value(event, "Atacante", "actor_id")
        target = _value(event, "Alvo", "target_id")
        turn = int(_value(event, "Turno", "turn", default=0) or 0)
        amount = max(0, int(_value(event, "Valor", "value", default=0) or 0))
        actor = str(actor) if actor is not None else None
        target = str(target) if target is not None else None

        if actor and kind in {"damage", "healing", "armor", "control"} and amount > 0:
            active_turns[actor].add(turn)
        if actor and kind == "damage":
            damage_by_player[actor] += amount
            damage_by_turn[(actor, turn)] += amount
        if target and kind == "damage":
            damage_taken[target] += amount
        if target and kind == "armor_absorbed":
            armor_absorbed[target] += amount
        if actor and kind == "control":
            control[actor] += amount
        if actor and target and target in knockouts:
            ko_turn = int(knockouts[target])
            if turn == ko_turn and (not teams or teams.get(actor) != teams.get(target)):
                knockout_participation[actor].add(target)

    output = {}
    for player in names:
        player_damage = damage_by_player[player]
        peak = max((value for (name, _), value in damage_by_turn.items() if name == player), default=0)
        impact_turns = len(active_turns[player])
        idle_turns = max(0, max_turn - impact_turns)
        kill_count = len(knockout_participation[player])
        insight_list = []

        if peak >= 1200 and player_damage and peak / player_damage >= 0.45:
            insight_list.append({"type": "strength", "title": "Burst Decisivo", "detail": f"{peak} de dano concentrado em um turno."})
        tanked = damage_taken[player] + armor_absorbed[player]
        if tanked >= 2500 and player not in knockouts:
            insight_list.append({"type": "strength", "title": "Muralha Tática", "detail": f"Suportou {tanked} de dano/escudo sem nocaute."})
        if control[player] >= 4:
            insight_list.append({"type": "strength", "title": "Controle de Turno", "detail": f"Aplicou {control[player]} pontos de remoção de recursos/resistência."})
        if player in knockouts and int(knockouts[player]) <= 2:
            insight_list.append({"type": "attention", "title": "Queda Precoce", "detail": f"Nocaute no turno {int(knockouts[player])}."})
        if player_damage >= 1500 and kill_count == 0:
            insight_list.append({"type": "attention", "title": "Dano Disperso", "detail": f"{player_damage} de dano sem participação registrada em nocaute."})
        if max_turn >= 4 and idle_turns >= max(2, max_turn // 2):
            insight_list.append({"type": "attention", "title": "Turnos Ociosos", "detail": f"Sem evento de impacto em {idle_turns} de {max_turn} turnos."})

        if len(insight_list) < 2:
            if player_damage:
                insight_list.append({"type": "strength", "title": "Pressão Ofensiva", "detail": f"Contribuiu com {player_damage} de dano total."})
            elif control[player] or active_turns[player]:
                insight_list.append({"type": "strength", "title": "Utilidade Tática", "detail": f"Registrou impacto em {impact_turns} turno(s)."})
            else:
                insight_list.append({"type": "attention", "title": "Baixo Impacto Registrado", "detail": "A telemetria não registrou ações de impacto para este jogador."})
        if len(insight_list) < 2:
            insight_list.append({"type": "info", "title": "Participação em Abates", "detail": f"Participou de {kill_count} nocaute(s) inimigo(s)."})
        output[player] = insight_list[:4]

    return output


analyze_match_insights = generate_match_insights