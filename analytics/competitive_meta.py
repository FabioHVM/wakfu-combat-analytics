"""Motor analítico de rankings competitivos e meta por classe (Marco 12A)."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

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
STASIS_MINIMO_PVM = 2
SERVIDOR_FALLBACK = "Ogrest"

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


@dataclass(frozen=True)
class ParticipanteNormalizado:
    nome: str
    classe: str
    equipe: str
    servidor: str
    profile_id: Optional[str]
    ankama_tag: Optional[str]
    ankama_tag_oculta: bool
    is_mvp: bool
    score_tt: float
    dano: int
    cura: int

    @property
    def possui_conta_vinculada(self) -> bool:
        return bool(self.profile_id)


@dataclass
class _AcumuladorJogador:
    character_name: str
    server: str
    profile_id: Optional[str]
    ankama_tag: Optional[str]
    partidas: int = 0
    vitorias: int = 0
    derrotas: int = 0
    mvps: int = 0
    score_tt_soma: float = 0.0
    dano_soma: int = 0
    cura_soma: int = 0
    classes_counter: Counter = field(default_factory=Counter)


@dataclass
class _AcumuladorClasse:
    participacoes: int = 0
    vitorias: int = 0
    mvps: int = 0
    score_tt_soma: float = 0.0


# ---------------------------------------------------------------------------
# Regras de elegibilidade de partidas e participantes
# ---------------------------------------------------------------------------

def _eh_partida_publica(partida: dict) -> bool:
    if "is_public" in partida:
        return bool(partida.get("is_public"))
    if "is_publico" in partida:
        return bool(partida.get("is_publico"))
    return True


def _extrair_participantes_brutos(partida: dict) -> List[dict]:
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
    return normalizar_classe(classe).strip().casefold() in _CLASSES_IGNORADAS - {"", "desconhecida", "unknown"}


def _mascarar_identidade_publica(participante: dict) -> Optional[str]:
    if participante.get("ankama_tag_publica") is False:
        return None
    return str(participante.get("ankama_tag") or "").strip() or None


def _extrair_profile_id(participante: dict) -> Optional[str]:
    if participante.get("is_registrado") is False:
        return None
    raw_id = (
        participante.get("profile_id")
        or participante.get("user_id")
        or participante.get("usuario_id")
        or participante.get("conta_id")
    )
    texto = str(raw_id or "").strip()
    if not texto or texto.startswith("unlinked:") or texto.lower() in {"none", "null"}:
        return None
    return texto


def _eh_pvm_competitivo_valido(partida: dict) -> bool:
    modo = str(partida.get("match_type") or partida.get("modo") or "").strip().casefold()
    if modo != "pvm":
        return False

    faixa = partida.get("adjusted_level")
    if not isinstance(faixa, int) or faixa not in FAIXAS_MODULADAS_WAKFU:
        return False

    stasis = partida.get("stasis_level")
    if isinstance(stasis, int):
        return stasis >= STASIS_MINIMO_PVM

    return bool(partida.get("is_ranked_pvm"))


def _filtrar_partidas_competitivas(
    partidas: Iterable[dict],
    *,
    modo: str,
    season_id: str,
    faixa_modulada: Optional[int] = None,
) -> List[dict]:
    modo_norm = str(modo or "PvP").strip().casefold()
    resultado: List[dict] = []

    for partida in partidas:
        if not _eh_partida_publica(partida) or not partida_pertence_a_temporada(partida, season_id=season_id):
            continue

        vencedor = str(partida.get("winner_team") or partida.get("time_vencedor") or "").strip()
        if vencedor not in {"Azul", "Vermelho"}:
            continue

        if modo_norm == "pvm":
            if not _eh_pvm_competitivo_valido(partida):
                continue
            if faixa_modulada is not None and partida.get("adjusted_level") != faixa_modulada:
                continue
        elif str(partida.get("match_type") or partida.get("modo") or "").strip().casefold() != "pvp":
            continue

        resultado.append(partida)

    return resultado


def _iterar_participantes_validos(
    partidas: Iterable[dict],
    *,
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    ignorar_classe_desconhecida: bool = False,
) -> Iterator[Tuple[str, ParticipanteNormalizado]]:
    servidor_filtro = str(servidor or "").strip().casefold()
    classe_filtro = normalizar_classe(classe).casefold() if classe and classe != "Todas" else ""

    for partida in partidas:
        vencedor = str(partida.get("winner_team") or partida.get("time_vencedor") or "").strip()
        if vencedor not in {"Azul", "Vermelho"}:
            continue

        srv_partida = str(partida.get("server") or partida.get("servidor") or "").strip()

        for raw in _extrair_participantes_brutos(partida):
            nome = str(raw.get("character_name") or raw.get("nome_personagem") or "").strip()
            classe_bruta = str(raw.get("class_name") or raw.get("classe") or "Desconhecida")
            if _eh_entidade_nao_jogavel(nome, classe_bruta):
                continue

            classe_norm = normalizar_classe(classe_bruta)
            if ignorar_classe_desconhecida and classe_norm.casefold() in _CLASSES_IGNORADAS:
                continue
            if classe_filtro and classe_norm.casefold() != classe_filtro:
                continue

            srv_jogador = str(
                raw.get("server") or raw.get("servidor") or srv_partida or SERVIDOR_FALLBACK
            ).strip()
            if servidor_filtro and srv_jogador.casefold() != servidor_filtro:
                continue

            equipe = str(raw.get("team") or raw.get("time") or "").strip()
            if equipe not in {"Azul", "Vermelho"}:
                continue

            yield vencedor, ParticipanteNormalizado(
                nome=nome,
                classe=classe_norm,
                equipe=equipe,
                servidor=srv_jogador,
                profile_id=_extrair_profile_id(raw),
                ankama_tag=_mascarar_identidade_publica(raw),
                ankama_tag_oculta=raw.get("ankama_tag_publica") is False,
                is_mvp=bool(raw.get("is_mvp")),
                score_tt=float(raw.get("score_mvp") or 0.0),
                dano=int(raw.get("damage") or raw.get("dano") or 0),
                cura=int(raw.get("healing") or raw.get("cura") or 0),
            )


# ---------------------------------------------------------------------------
# Agregação do Ranking de Jogadores e Meta de Classes
# ---------------------------------------------------------------------------

def _calcular_indice_ranking(score_tt_medio: float, winrate_pct: float) -> float:
    fator_vitoria = 0.70 + 0.30 * (max(0.0, min(100.0, winrate_pct)) / 100.0)
    return round(score_tt_medio * fator_vitoria, 2)


def _agregar_desempenho_jogadores(
    partidas_filtradas: List[dict],
    *,
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    min_partidas: int = MIN_PARTIDAS_RANKING,
    exigir_conta_vinculada: bool = True,
) -> Dict[str, object]:
    acumulado: Dict[Tuple[str, str], _AcumuladorJogador] = {}

    for vencedor, part in _iterar_participantes_validos(
        partidas_filtradas,
        servidor=servidor,
        classe=classe,
        ignorar_classe_desconhecida=False,
    ):
        if exigir_conta_vinculada and not part.possui_conta_vinculada:
            continue

        chave = (normalizar_nome_personagem(part.nome), part.servidor.casefold())
        reg = acumulado.get(chave)
        if reg is None:
            reg = _AcumuladorJogador(
                character_name=part.nome,
                server=part.servidor,
                profile_id=part.profile_id,
                ankama_tag=part.ankama_tag,
            )
            acumulado[chave] = reg

        if part.ankama_tag_oculta:
            reg.ankama_tag = None
        elif not reg.ankama_tag and part.ankama_tag:
            reg.ankama_tag = part.ankama_tag

        if not reg.profile_id and part.profile_id:
            reg.profile_id = part.profile_id

        reg.partidas += 1
        if part.equipe == vencedor:
            reg.vitorias += 1
        else:
            reg.derrotas += 1

        if part.is_mvp:
            reg.mvps += 1

        reg.score_tt_soma += part.score_tt
        reg.dano_soma += part.dano
        reg.cura_soma += part.cura
        if part.classe != "Desconhecida":
            reg.classes_counter[part.classe] += 1

    leaderboard: List[dict] = []
    em_calibracao: List[dict] = []

    for reg in acumulado.values():
        total = reg.partidas
        winrate = round((reg.vitorias / total) * 100.0, 1) if total else 0.0
        score_medio = round(reg.score_tt_soma / total, 2) if total else 0.0
        classe_principal = reg.classes_counter.most_common(1)[0][0] if reg.classes_counter else "Desconhecida"
        calibrado = total >= min_partidas

        entrada = {
            "character_name": reg.character_name,
            "server": reg.server,
            "profile_id": reg.profile_id,
            "ankama_tag": reg.ankama_tag,
            "main_class": classe_principal,
            "partidas": total,
            "vitorias": reg.vitorias,
            "derrotas": reg.derrotas,
            "winrate_pct": winrate,
            "mvps": reg.mvps,
            "score_tt_medio": score_medio,
            "ranking_score": _calcular_indice_ranking(score_medio, winrate),
            "calibrado": calibrado,
            "partidas_restantes": max(0, min_partidas - total),
        }
        (leaderboard if calibrado else em_calibracao).append(entrada)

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
        key=lambda item: (-item["partidas"], -item["score_tt_medio"], item["character_name"].casefold())
    )

    return {
        "leaderboard": leaderboard,
        "em_calibracao": em_calibracao,
        "total_partidas": len(partidas_filtradas),
        "min_partidas": min_partidas,
    }


def _calcular_ranking_modo(
    partidas: Iterable[dict],
    *,
    modo: str,
    season_id: str = DEFAULT_SEASON_ID,
    faixa_modulada: Optional[int] = None,
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    min_partidas: int = MIN_PARTIDAS_RANKING,
    exigir_conta_vinculada: bool = True,
) -> Dict[str, object]:
    validas = _filtrar_partidas_competitivas(
        partidas,
        modo=modo,
        season_id=season_id,
        faixa_modulada=faixa_modulada,
    )
    resultado = _agregar_desempenho_jogadores(
        validas,
        servidor=servidor,
        classe=classe,
        min_partidas=min_partidas,
        exigir_conta_vinculada=exigir_conta_vinculada,
    )
    resultado["season_id"] = season_id
    resultado["modo"] = modo
    if modo.casefold() == "pvm":
        resultado["faixa_modulada"] = faixa_modulada
    return resultado


def calcular_ranking_pvp(
    partidas: Iterable[dict],
    season_id: str = DEFAULT_SEASON_ID,
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    min_partidas: int = MIN_PARTIDAS_RANKING,
    exigir_conta_vinculada: bool = True,
) -> Dict[str, object]:
    return _calcular_ranking_modo(
        partidas,
        modo="PvP",
        season_id=season_id,
        servidor=servidor,
        classe=classe,
        min_partidas=min_partidas,
        exigir_conta_vinculada=exigir_conta_vinculada,
    )


def calcular_ranking_pvm(
    partidas: Iterable[dict],
    season_id: str = DEFAULT_SEASON_ID,
    faixa_modulada: Optional[int] = None,
    servidor: Optional[str] = None,
    classe: Optional[str] = None,
    min_partidas: int = MIN_PARTIDAS_RANKING,
    exigir_conta_vinculada: bool = True,
) -> Dict[str, object]:
    """Calcula o ranking PvM modulado apenas com jogadores que possuem conta vinculada."""
    return _calcular_ranking_modo(
        partidas,
        modo="PvM",
        season_id=season_id,
        faixa_modulada=faixa_modulada,
        servidor=servidor,
        classe=classe,
        min_partidas=min_partidas,
        exigir_conta_vinculada=exigir_conta_vinculada,
    )


def calcular_meta_classes(
    partidas: Iterable[dict],
    modo: str = "PvP",
    season_id: str = DEFAULT_SEASON_ID,
    faixa_modulada: Optional[int] = None,
    servidor: Optional[str] = None,
) -> List[dict]:
    """Calcula o meta de classes considerando TODOS os jogadores (com ou sem conta vinculada)."""
    validas = _filtrar_partidas_competitivas(
        partidas,
        modo=modo,
        season_id=season_id,
        faixa_modulada=faixa_modulada,
    )
    por_classe: Dict[str, _AcumuladorClasse] = defaultdict(_AcumuladorClasse)
    total_aparicoes = 0

    for vencedor, part in _iterar_participantes_validos(
        validas,
        servidor=servidor,
        ignorar_classe_desconhecida=True,
    ):
        stats = por_classe[part.classe]
        stats.participacoes += 1
        total_aparicoes += 1
        if part.equipe == vencedor:
            stats.vitorias += 1
        if part.is_mvp:
            stats.mvps += 1
        stats.score_tt_soma += part.score_tt

    resumo: List[dict] = []
    for classe_nome, stats in por_classe.items():
        part_total = stats.participacoes
        resumo.append({
            "classe": classe_nome,
            "participacoes": part_total,
            "pickrate_pct": round((part_total / total_aparicoes) * 100.0, 1) if total_aparicoes else 0.0,
            "vitorias": stats.vitorias,
            "winrate_pct": round((stats.vitorias / part_total) * 100.0, 1) if part_total else 0.0,
            "mvp_rate_pct": round((stats.mvps / part_total) * 100.0, 1) if part_total else 0.0,
            "score_tt_medio": round(stats.score_tt_soma / part_total, 2) if part_total else 0.0,
        })

    resumo.sort(key=lambda item: (-item["winrate_pct"], -item["participacoes"], item["classe"]))
    return resumo