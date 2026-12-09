"""Motor analítico de rankings competitivos e meta por classe (Marco 12A)."""

from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional

from analytics.event_normalizer import normalizar_nome_personagem
from config.seasons import DEFAULT_SEASON_ID, partida_pertence_a_temporada
from services.class_detector import (
    FAIXAS_MODULADAS_WAKFU,
    eh_chefe_pvm,
    eh_companheiro,
    eh_monstro_comum,
    eh_monstro_ou_invocacao,
    normalizar_classe,
)

MIN_PARTIDAS_RANKING = 3

_CLASSES_IGNORADAS = frozenset({
    "",
    "desconhecida",
    "unknown",
    "mob",
    "chefe",
    "boss",
    "invocacao",
    "invocação",
    "npc",
    "sistema",
})


def _eh_partida_publica(partida: dict) -> bool:
    if "is_public" in partida:
        return bool(partida.get("is_public"))
    if "is_publico" in partida:
        return bool(partida.get("is_publico"))
    return True


def _extrair_participantes(partida: dict) -> List[dict]:
    return (
        partida.get("participants")
        or partida.get("match_participants")
        or partida.get("combate_participantes")
        or []
    )


def _eh_entidade_nao_jogavel(nome: str, classe: str) -> bool:
    if not nome or nome == "Sistema":
        return True
    if eh_chefe_pvm(nome) or eh_monstro_comum(nome) or eh_monstro_ou_invocacao(nome) or eh_companheiro(nome):
        return True
    return normalizar_classe(classe).strip().casefold() in {"mob", "chefe", "boss", "invocacao", "invocação", "npc"}


def _mascarar_identidade_publica(participante: dict) -> Optional[str]:
    if participante.get("ankama_tag_publica") is False:
        return None
    tag = str(participante.get("ankama_tag") or "").strip()
    return tag or None


def _eh_pvm_competitivo_valido(partida: dict) -> bool:
    modo = str(partida.get("match_type") or partida.get("modo") or "").strip().casefold()
    if modo != "pvm":
        return False

    faixa = partida.get("adjusted_level")
    if not isinstance(faixa, int) or faixa not in FAIXAS_MODULADAS_WAKFU:
        return False

    stasis = partida.get("stasis_level")
    if isinstance(stasis, int):
        stasis_minimo = 2 if faixa >= 200 else 5
        return stasis >= stasis_minimo

    return bool(partida.get("is_ranked_pvm"))


def _calcular_indice_ranking(score_tt_medio: float, winrate_pct: float) -> float:
    fator_vitoria = 0.70 + 0.30 * (max(0.0, min(100.0, winrate_pct)) / 100.0)
    return round(score_tt_medio * fator_vitoria, 2)


def _agregar_desempenho_jogadores(
    partidas_filtradas: List[dict],
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    min_partidas: int = MIN_PARTIDAS_RANKING,
) -> Dict[str, List[dict]]:
    servidor_filtro = str(servidor or "").strip().casefold()
    classe_filtro = normalizar_classe(classe).casefold() if classe and classe != "Todas" else ""

    acumulado: Dict[tuple, dict] = {}

    for partida in partidas_filtradas:
        vencedor = str(partida.get("winner_team") or partida.get("time_vencedor") or "").strip()
        if vencedor not in {"Azul", "Vermelho"}:
            continue

        servidor_partida = str(partida.get("server") or partida.get("servidor") or "").strip()

        for part in _extrair_participantes(partida):
            nome = str(part.get("character_name") or part.get("nome_personagem") or "").strip()
            classe_bruta = str(part.get("class_name") or part.get("classe") or "Desconhecida")
            if _eh_entidade_nao_jogavel(nome, classe_bruta):
                continue

            classe_norm = normalizar_classe(classe_bruta)
            if classe_filtro and classe_norm.casefold() != classe_filtro:
                continue

            srv_jogador = str(part.get("server") or part.get("servidor") or servidor_partida or "Ogrest").strip()
            if servidor_filtro and srv_jogador.casefold() != servidor_filtro:
                continue

            equipe = str(part.get("team") or part.get("time") or "").strip()
            if equipe not in {"Azul", "Vermelho"}:
                continue

            chave = (normalizar_nome_personagem(nome), srv_jogador.casefold())
            reg = acumulado.setdefault(
                chave,
                {
                    "character_name": nome,
                    "server": srv_jogador,
                    "profile_id": part.get("profile_id") or part.get("user_id"),
                    "ankama_tag": _mascarar_identidade_publica(part),
                    "partidas": 0,
                    "vitorias": 0,
                    "derrotas": 0,
                    "mvps": 0,
                    "score_tt_soma": 0.0,
                    "dano_soma": 0,
                    "cura_soma": 0,
                    "classes_counter": Counter(),
                },
            )

            if part.get("ankama_tag_publica") is False:
                reg["ankama_tag"] = None
            elif not reg["ankama_tag"]:
                reg["ankama_tag"] = _mascarar_identidade_publica(part)

            reg["partidas"] += 1
            if equipe == vencedor:
                reg["vitorias"] += 1
            else:
                reg["derrotas"] += 1

            if part.get("is_mvp"):
                reg["mvps"] += 1

            reg["score_tt_soma"] += float(part.get("score_mvp") or 0.0)
            reg["dano_soma"] += int(part.get("damage") or part.get("dano") or 0)
            reg["cura_soma"] += int(part.get("healing") or part.get("cura") or 0)
            if classe_norm != "Desconhecida":
                reg["classes_counter"][classe_norm] += 1

    leaderboard: List[dict] = []
    em_calibracao: List[dict] = []

    for reg in acumulado.values():
        total = reg["partidas"]
        winrate = round((reg["vitorias"] / total) * 100.0, 1) if total else 0.0
        score_medio = round(reg["score_tt_soma"] / total, 2) if total else 0.0
        classe_principal = (
            reg["classes_counter"].most_common(1)[0][0]
            if reg["classes_counter"]
            else "Desconhecida"
        )
        calibrado = total >= min_partidas

        entrada = {
            "character_name": reg["character_name"],
            "server": reg["server"],
            "profile_id": reg["profile_id"],
            "ankama_tag": reg["ankama_tag"],
            "main_class": classe_principal,
            "partidas": total,
            "vitorias": reg["vitorias"],
            "derrotas": reg["derrotas"],
            "winrate_pct": winrate,
            "mvps": reg["mvps"],
            "score_tt_medio": score_medio,
            "ranking_score": _calcular_indice_ranking(score_medio, winrate),
            "calibrado": calibrado,
            "partidas_restantes": max(0, min_partidas - total),
        }
        if calibrado:
            leaderboard.append(entrada)
        else:
            em_calibracao.append(entrada)

    leaderboard.sort(
        key=lambda item: (
            -item["ranking_score"],
            -item["winrate_pct"],
            -item["partidas"],
            item["character_name"].casefold(),
        )
    )
    for pos, item in enumerate(leaderboard, start=1):
        item["rank"] = pos

    em_calibracao.sort(
        key=lambda item: (
            -item["partidas"],
            -item["score_tt_medio"],
            item["character_name"].casefold(),
        )
    )

    return {
        "leaderboard": leaderboard,
        "em_calibracao": em_calibracao,
        "total_partidas": len(partidas_filtradas),
        "min_partidas": min_partidas,
    }


def calcular_ranking_pvp(
    partidas: Iterable[dict],
    season_id: str = DEFAULT_SEASON_ID,
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    min_partidas: int = MIN_PARTIDAS_RANKING,
) -> Dict[str, object]:
    validas = [
        p for p in partidas
        if _eh_partida_publica(p)
        and partida_pertence_a_temporada(p, season_id=season_id)
        and str(p.get("match_type") or p.get("modo") or "").strip().casefold() == "pvp"
    ]
    resultado = _agregar_desempenho_jogadores(
        validas,
        servidor=servidor,
        classe=classe,
        min_partidas=min_partidas,
    )
    resultado["season_id"] = season_id
    resultado["modo"] = "PvP"
    return resultado


def calcular_ranking_pvm(
    partidas: Iterable[dict],
    season_id: str = DEFAULT_SEASON_ID,
    faixa_modulada: Optional[int] = None,
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    min_partidas: int = MIN_PARTIDAS_RANKING,
) -> Dict[str, object]:
    validas = [
        p for p in partidas
        if _eh_partida_publica(p)
        and partida_pertence_a_temporada(p, season_id=season_id)
        and _eh_pvm_competitivo_valido(p)
        and (faixa_modulada is None or p.get("adjusted_level") == faixa_modulada)
    ]
    resultado = _agregar_desempenho_jogadores(
        validas,
        servidor=servidor,
        classe=classe,
        min_partidas=min_partidas,
    )
    resultado["season_id"] = season_id
    resultado["modo"] = "PvM"
    resultado["faixa_modulada"] = faixa_modulada
    return resultado


def calcular_meta_classes(
    partidas: Iterable[dict],
    modo: str = "PvP",
    season_id: str = DEFAULT_SEASON_ID,
    faixa_modulada: Optional[int] = None,
    servidor: Optional[str] = None,
) -> List[dict]:
    modo_norm = str(modo or "PvP").strip().casefold()
    servidor_filtro = str(servidor or "").strip().casefold()

    por_classe: Dict[str, dict] = defaultdict(
        lambda: {
            "participacoes": 0,
            "vitorias": 0,
            "mvps": 0,
            "score_tt_soma": 0.0,
        }
    )
    total_aparicoes = 0

    for partida in partidas:
        if not _eh_partida_publica(partida):
            continue
        if not partida_pertence_a_temporada(partida, season_id=season_id):
            continue

        if modo_norm == "pvm":
            if not _eh_pvm_competitivo_valido(partida):
                continue
            if faixa_modulada is not None and partida.get("adjusted_level") != faixa_modulada:
                continue
        else:
            if str(partida.get("match_type") or partida.get("modo") or "").strip().casefold() != "pvp":
                continue

        vencedor = str(partida.get("winner_team") or partida.get("time_vencedor") or "").strip()
        if vencedor not in {"Azul", "Vermelho"}:
            continue

        srv_partida = str(partida.get("server") or partida.get("servidor") or "").strip()

        for part in _extrair_participantes(partida):
            nome = str(part.get("character_name") or part.get("nome_personagem") or "").strip()
            classe_bruta = str(part.get("class_name") or part.get("classe") or "Desconhecida")
            if _eh_entidade_nao_jogavel(nome, classe_bruta):
                continue

            classe_norm = normalizar_classe(classe_bruta)
            if classe_norm.casefold() in _CLASSES_IGNORADAS:
                continue

            srv_jogador = str(part.get("server") or part.get("servidor") or srv_partida or "Ogrest").strip()
            if servidor_filtro and srv_jogador.casefold() != servidor_filtro:
                continue

            equipe = str(part.get("team") or part.get("time") or "").strip()
            if equipe not in {"Azul", "Vermelho"}:
                continue

            stats = por_classe[classe_norm]
            stats["participacoes"] += 1
            total_aparicoes += 1
            if equipe == vencedor:
                stats["vitorias"] += 1
            if part.get("is_mvp"):
                stats["mvps"] += 1
            stats["score_tt_soma"] += float(part.get("score_mvp") or 0.0)

    resumo: List[dict] = []
    for classe_nome, stats in por_classe.items():
        part_total = stats["participacoes"]
        resumo.append({
            "classe": classe_nome,
            "participacoes": part_total,
            "pickrate_pct": round((part_total / total_aparicoes) * 100.0, 1) if total_aparicoes else 0.0,
            "vitorias": stats["vitorias"],
            "winrate_pct": round((stats["vitorias"] / part_total) * 100.0, 1) if part_total else 0.0,
            "mvp_rate_pct": round((stats["mvps"] / part_total) * 100.0, 1) if part_total else 0.0,
            "score_tt_medio": round(stats["score_tt_soma"] / part_total, 2) if part_total else 0.0,
        })

    resumo.sort(key=lambda item: (-item["winrate_pct"], -item["participacoes"], item["classe"]))
    return resumo