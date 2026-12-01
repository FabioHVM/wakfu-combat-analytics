from typing import Iterable, List, Mapping

from services.class_detector import classificar_tipo_combate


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
        str(p.get("nome_personagem") or "").strip().casefold()
        for p in participantes_raw
        if isinstance(p, Mapping) and p.get("nome_personagem")
    } or {
        str(nome).strip().casefold()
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
                str(p.get("nome_personagem") or "").strip().casefold(),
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
) -> List[dict]:
    """Keep the account's own, reportable matches in newest-first order, deduplicated."""
    nomes_validos = {str(nome).strip().casefold() for nome in nomes_proprios if nome}
    modo_pedido = filtro_modo.replace("🌐", "").replace("⚔️", "").replace("🐉", "").strip()
    partidas_validas = []

    for registro in historico:
        if not isinstance(registro, Mapping):
            continue
        nome_jogador = str(registro.get("nome_personagem") or "").strip()
        if not nome_jogador or nome_jogador.casefold() not in nomes_validos:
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
        modo_salvo = combate.get("modo") if classes_desconhecidas else None
        modo_detectado = classificar_tipo_combate(classes, modo_salvo) if classes else combate.get("modo", "")
        if modo_detectado == "Ignorado":
            continue
        if modo_pedido in {"PvP", "PvM"} and modo_detectado != modo_pedido:
            continue

        registro_copia = dict(registro)
        registro_copia["_modo_detectado"] = modo_detectado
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