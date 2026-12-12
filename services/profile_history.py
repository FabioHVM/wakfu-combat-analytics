from collections import defaultdict
from typing import Iterable, List, Mapping

from analytics.event_normalizer import normalizar_nome_personagem
from services.class_detector import classificar_tipo_combate


def _contexto_partida_perfil(partida: Mapping) -> dict:
    combate = partida.get("match") or partida.get("combates") or {}
    nome = str(
        partida.get("character_name")
        or partida.get("nome_personagem")
        or partida.get("player_name")
        or ""
    ).strip()
    nome_normalizado = normalizar_nome_personagem(nome)
    participantes = combate.get("participants") or combate.get("combate_participantes") or []
    participante_proprio = next(
        (
            participante for participante in participantes
            if isinstance(participante, Mapping)
            and normalizar_nome_personagem(
                participante.get("character_name") or participante.get("nome_personagem")
            ) == nome_normalizado
        ),
        {},
    )
    classes = combate.get("classes_json") or {}
    classe = (
        partida.get("class_name")
        or partida.get("classe")
        or participante_proprio.get("class_name")
        or participante_proprio.get("classe")
        or next(
            (valor for chave, valor in classes.items() if normalizar_nome_personagem(chave) == nome_normalizado),
            None,
        )
        or "Desconhecida"
    )
    team = partida.get("team") or participante_proprio.get("team") or participante_proprio.get("time")
    winner = combate.get("winner_team") or combate.get("time_vencedor")
    turnos = int(combate.get("turn_count") or combate.get("turnos") or 0)
    if not turnos:
        eventos = combate.get("telemetry_json") or combate.get("eventos_json") or []
        turnos = max(
            (int(evento.get("Turno", evento.get("turn", 0)) or 0) for evento in eventos if isinstance(evento, Mapping)),
            default=0,
        )
    id_partida = (
        combate.get("match_id")
        or partida.get("match_id")
        or combate.get("id")
        or partida.get("id")
    )
    return {
        "combate": combate,
        "nome": nome,
        "participantes": participantes,
        "participante_proprio": participante_proprio,
        "classe": str(classe).strip() or "Desconhecida",
        "team": team,
        "winner": winner,
        "turnos": max(1, turnos),
        "id_partida": str(id_partida) if id_partida is not None else None,
        "is_ranked_pvm": bool(combate.get("is_ranked_pvm") or partida.get("is_ranked_pvm") or False),
        "adjusted_level": combate.get("adjusted_level") or partida.get("adjusted_level"),
        "dungeon_name": combate.get("dungeon_name") or partida.get("dungeon_name"),
    }


def resultado_partida_perfil(time_proprio: object, time_vencedor: object) -> str:
    """Return the outcome from the profile character's team's perspective."""
    if not time_proprio or not time_vencedor:
        return "INDEFINIDO"
    return "VITÓRIA" if time_proprio == time_vencedor else "DERROTA"


def _venceu_partida(contexto: Mapping) -> bool:
    return resultado_partida_perfil(contexto.get("team"), contexto.get("winner")) == "VITÓRIA"


def calcular_maestria_classes(
    partidas: Iterable[Mapping], personagens_conta: Iterable[Mapping] | Mapping | None = None
) -> List[dict]:
    """Aggregate a profile's games by class, preserving stable output ordering."""
    niveis_por_classe = {}
    if isinstance(personagens_conta, Mapping):
        personagens_conta = personagens_conta.values() if isinstance(personagens_conta.get("personagens"), type(None)) else personagens_conta.get("personagens") or []
    if isinstance(personagens_conta, Iterable) and not isinstance(personagens_conta, (str, bytes)):
        for personagem in personagens_conta:
            if not isinstance(personagem, Mapping):
                continue
            classe = str(personagem.get("classe") or personagem.get("class_name") or "").strip()
            nivel = personagem.get("nivel") if "nivel" in personagem else personagem.get("level")
            try:
                nivel = int(nivel or 0)
            except (TypeError, ValueError):
                nivel = 0
            if classe and nivel:
                chave = classe.casefold()
                niveis_por_classe[chave] = max(niveis_por_classe.get(chave, 0), nivel)

    acumulado = defaultdict(lambda: {
        "classe": "", "partidas": 0, "vitorias": 0, "derrotas": 0,
        "score_total": 0.0, "dano_total": 0, "cura_total": 0, "turnos_total": 0,
    })
    for partida in partidas:
        if not isinstance(partida, Mapping):
            continue
        contexto = _contexto_partida_perfil(partida)
        if not contexto["nome"]:
            continue
        combatente = contexto["participante_proprio"]
        score = float(partida.get("score_mvp") or partida.get("score_tt") or 0.0)
        dano = int(partida.get("damage") or partida.get("dano") or combatente.get("damage") or combatente.get("dano") or 0)
        cura = int(partida.get("healing") or partida.get("cura") or combatente.get("healing") or combatente.get("cura") or 0)
        classe = contexto["classe"]
        stats = acumulado[classe.casefold()]
        stats["classe"] = classe
        stats["partidas"] += 1
        stats["vitorias"] += int(_venceu_partida(contexto))
        stats["derrotas"] += int(
            bool(contexto.get("team") and contexto.get("winner") and not _venceu_partida(contexto))
        )
        stats["score_total"] += score
        stats["dano_total"] += dano
        stats["cura_total"] += cura
        stats["turnos_total"] += contexto["turnos"]

    resultado = []
    for stats in acumulado.values():
        jogos = stats["partidas"]
        nivel = niveis_por_classe.get(stats["classe"].casefold(), 0)
        item = {
            "classe": stats["classe"],
            "partidas": jogos,
            "vitorias": stats["vitorias"],
            "derrotas": stats["derrotas"],
            "win_rate": round(
                100 * stats["vitorias"] / (stats["vitorias"] + stats["derrotas"]), 1
            ) if stats["vitorias"] + stats["derrotas"] else 0,
            "score_tt_medio": round(stats["score_total"] / jogos, 2),
            "dano_por_turno_medio": round(stats["dano_total"] / stats["turnos_total"], 2),
            "cura_por_turno_media": round(stats["cura_total"] / stats["turnos_total"], 2),
        }
        if personagens_conta is not None:
            item["nivel"] = nivel
            item["level"] = nivel
        resultado.append(item)
    return sorted(resultado, key=lambda item: (-item["partidas"], item["classe"].casefold()))


def calcular_aliados_frequentes(partidas: Iterable[Mapping], limite: int = 5) -> List[dict]:
    """Return teammates most often seen alongside the profile, in stable order."""
    acumulado = defaultdict(lambda: {"nome": "", "servidor": "", "partidas_juntos": 0, "vitorias": 0, "derrotas": 0})
    partidas_processadas = set()
    for partida in partidas:
        if not isinstance(partida, Mapping):
            continue
        contexto = _contexto_partida_perfil(partida)
        nome_proprio = contexto["nome"]
        time_proprio = contexto["team"]
        if not nome_proprio or not time_proprio:
            continue
        id_partida = contexto["id_partida"]
        chave_partida = (id_partida, normalizar_nome_personagem(nome_proprio)) if id_partida else None
        if chave_partida and chave_partida in partidas_processadas:
            continue
        if chave_partida:
            partidas_processadas.add(chave_partida)
        venceu = _venceu_partida(contexto)
        aliados_vistos = set()
        for participante in contexto["participantes"]:
            if not isinstance(participante, Mapping):
                continue
            nome_aliado = str(participante.get("character_name") or participante.get("nome_personagem") or "").strip()
            time_aliado = participante.get("team") or participante.get("time")
            if not nome_aliado or normalizar_nome_personagem(nome_aliado) == normalizar_nome_personagem(nome_proprio) or time_aliado != time_proprio:
                continue
            chave_aliado = normalizar_nome_personagem(nome_aliado)
            if chave_aliado in aliados_vistos:
                continue
            aliados_vistos.add(chave_aliado)
            stats = acumulado[chave_aliado]
            stats["nome"] = nome_aliado
            servidor_aliado = str(participante.get("servidor") or participante.get("server") or "").strip()
            if servidor_aliado:
                stats["servidor"] = servidor_aliado
            stats["partidas_juntos"] += 1
            stats["vitorias"] += int(venceu)
            stats["derrotas"] += int(bool(contexto.get("winner") and not venceu))

    resultado = []
    for stats in acumulado.values():
        jogos = stats["partidas_juntos"]
        item = {k: v for k, v in stats.items() if k != "servidor" or v}
        resultado.append({
            **item,
            "win_rate": round(
                100 * stats["vitorias"] / (stats["vitorias"] + stats["derrotas"]), 1
            ) if stats["vitorias"] + stats["derrotas"] else 0,
        })
    resultado.sort(key=lambda item: (-item["partidas_juntos"], normalizar_nome_personagem(item["nome"])))
    return resultado[:max(0, int(limite))]


def _chaves_dedup_partida(registro: Mapping, combate: Mapping) -> List[tuple]:
    chaves: List[tuple] = []
    match_id = str(combate.get("match_id") or "").strip()
    if match_id:
        chaves.append(("match_id", match_id))

    hash_luta = str(combate.get("hash_luta") or "").strip()
    if hash_luta:
        chaves.append(("hash_luta", hash_luta))

    participantes_raw = combate.get("combate_participantes") or []
    classes = combate.get("classes_json") or {}
    nomes_part = sorted({
        normalizar_nome_personagem(p.get("nome_personagem"))
        for p in participantes_raw
        if isinstance(p, Mapping) and p.get("nome_personagem")
    } or {
        normalizar_nome_personagem(nome)
        for nome in classes.keys()
        if nome
    })

    eventos = combate.get("eventos_json") or []
    if isinstance(eventos, list) and eventos:
        amostra = tuple(
            (
                int(e.get("Turno", 1) or 1),
                str(e.get("Atacante") or "").strip(),
                str(e.get("Alvo") or "").strip(),
                str(e.get("Tipo") or "").strip(),
                int(e.get("Valor", 0) or 0),
            )
            for e in eventos[:15]
            if isinstance(e, Mapping)
        )
        if amostra:
            chaves.append(("events", tuple(nomes_part), int(combate.get("turnos") or 0), amostra))

    if participantes_raw and (
        combate.get("turnos")
        or any(
            int(p.get("dano") or 0) > 0 or int(p.get("cura") or 0) > 0 or int(p.get("armadura") or 0) > 0
            for p in participantes_raw
            if isinstance(p, Mapping)
        )
    ):
        stats_sig = tuple(sorted(
            (
                normalizar_nome_personagem(p.get("nome_personagem")),
                int(p.get("dano") or 0),
                int(p.get("cura") or 0),
                int(p.get("armadura") or 0),
            )
            for p in participantes_raw
            if isinstance(p, Mapping) and p.get("nome_personagem")
        ))
        chaves.append(("stats", str(registro.get("_modo_detectado") or ""), int(combate.get("turnos") or 0), stats_sig))

    return chaves


def filtrar_historico_perfil(
    historico: Iterable[Mapping],
    nomes_proprios: Iterable[str],
    filtro_modo: str = "Todas",
    somente_ranked_pvm: bool = True,
) -> List[dict]:
    """Keep the account's own, reportable matches in newest-first order, deduplicated."""
    nomes_validos = {normalizar_nome_personagem(nome) for nome in nomes_proprios if nome}
    modo_pedido = filtro_modo.replace("🌐", "").replace("⚔️", "").replace("🐉", "").strip()
    partidas_validas = []

    for registro in historico:
        if not isinstance(registro, Mapping):
            continue
        nome_jogador = str(registro.get("nome_personagem") or "").strip()
        if not nome_jogador or normalizar_nome_personagem(nome_jogador) not in nomes_validos:
            continue

        combate = registro.get("combates")
        if not isinstance(combate, Mapping) or not combate:
            continue
        classes = combate.get("classes_json") or {}
        if not classes:
            classes = {
                str(participante.get("nome_personagem")): participante.get("classe", "Desconhecida")
                for participante in (combate.get("combate_participantes") or [])
                if participante.get("nome_personagem")
            }
        classes_desconhecidas = bool(classes) and all(
            str(classe or "Desconhecida").strip().casefold() == "desconhecida"
            for classe in classes.values()
        )
        is_ranked_pvm_flag = bool(combate.get("is_ranked_pvm", False))
        modo_salvo = combate.get("modo") if (classes_desconhecidas or is_ranked_pvm_flag) else None
        modo_detectado = classificar_tipo_combate(classes, modo_salvo) if classes else combate.get("modo", "")
        if is_ranked_pvm_flag and modo_detectado == "Ignorado":
            modo_detectado = "PvM"
        if modo_detectado == "Ignorado":
            continue

        is_ranked_pvm = bool(combate.get("is_ranked_pvm", False))
        if somente_ranked_pvm and modo_detectado == "PvM" and not is_ranked_pvm:
            continue

        if modo_pedido in {"PvP", "PvM"} and modo_detectado != modo_pedido:
            continue

        registro_copia = dict(registro)
        registro_copia["_modo_detectado"] = modo_detectado
        registro_copia["_is_ranked_pvm"] = is_ranked_pvm
        registro_copia["_adjusted_level"] = combate.get("adjusted_level")
        registro_copia["_dungeon_name"] = combate.get("dungeon_name")
        partidas_validas.append(registro_copia)

    partidas_validas.sort(
        key=lambda registro: (
            (registro.get("combates") or {}).get("criado_em")
            or (registro.get("combates") or {}).get("created_at")
            or registro.get("created_at")
            or str(registro.get("id", ""))
        ),
        reverse=True,
    )

    partidas_unicas = []
    chaves_vistas = set()
    for registro in partidas_validas:
        combate = registro.get("combates") or {}
        chaves = _chaves_dedup_partida(registro, combate)
        if chaves and any(chave in chaves_vistas for chave in chaves):
            continue
        chaves_vistas.update(chaves)
        partidas_unicas.append(registro)

    return partidas_unicas