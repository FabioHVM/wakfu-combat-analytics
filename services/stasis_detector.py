from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from typing import Iterable, Optional

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT_DIR / "config" / "dungeon_stasis_catalog.json"

MIN_RANKED_STASIS = 2
MIN_ENDGAME_LEVEL = 200
MIN_ENDGAME_STASIS = 2


@dataclass
class StasisDetectionResult:
    accepted: bool
    stasis_level: Optional[int]
    boss_name: Optional[str]
    dungeon_name: Optional[str]
    modulated_level: Optional[int]
    content_type: Optional[str]
    boss_max_hp: int
    pv_piso: int
    pv_teto: int
    expected_hp: Optional[int]
    reason: str


def obter_estase_minimo_por_nivel(modulated_level: Optional[int]) -> int:
    if modulated_level is not None and int(modulated_level) >= MIN_ENDGAME_LEVEL:
        return MIN_ENDGAME_STASIS
    return MIN_RANKED_STASIS


def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", str(texto or ""))
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


@lru_cache(maxsize=1)
def _carregar_indices_catalogo() -> tuple[dict[str, dict], dict[str, dict]]:
    if not CATALOG_PATH.exists():
        return {}, {}

    dados = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    por_dungeon: dict[str, dict] = {}
    por_boss: dict[str, dict] = {}

    for chave, info in dados.items():
        if not isinstance(info, dict):
            continue
        if dg_norm := _normalizar(info.get("dungeon") or chave):
            por_dungeon[dg_norm] = info
        if boss_norm := _normalizar(info.get("boss") or chave):
            por_boss[boss_norm] = info

    return por_dungeon, por_boss


def limpar_cache_catalogo() -> None:
    _carregar_indices_catalogo.cache_clear()


def calcular_intervalo_pv_entidade(df_eventos: pd.DataFrame, nome_entidade: str) -> tuple[int, int]:
    """Retorna (pv_piso, pv_teto) descontando o dano excedente (overkill) do golpe final."""
    if df_eventos is None or df_eventos.empty or not {"Alvo", "Tipo", "Valor"}.issubset(df_eventos.columns):
        return 0, 0

    alvo_norm = _normalizar(nome_entidade)
    alvo_df = df_eventos[df_eventos["Alvo"].astype(str).map(_normalizar) == alvo_norm]
    if alvo_df.empty:
        return 0, 0

    danos = alvo_df[alvo_df["Tipo"] == "Dano"]["Valor"]
    dano_pv = int(danos.sum())
    cura_pv = int(alvo_df[alvo_df["Tipo"] == "Cura"]["Valor"].sum())
    pv_teto = max(0, dano_pv - cura_pv)
    if pv_teto <= 0:
        return 0, 0

    ultimo_dano = int(danos.iloc[-1]) if not danos.empty else 0
    pv_piso = max(1, pv_teto - ultimo_dano + 1)
    return pv_piso, pv_teto


def calcular_pv_maximo_entidade(df_eventos: pd.DataFrame, nome_entidade: str) -> int:
    _, pv_teto = calcular_intervalo_pv_entidade(df_eventos, nome_entidade)
    return pv_teto


def _localizar_chefe_derrotado(
    dungeon_name: Optional[str],
    nocautes_json: Optional[dict],
    df_eventos: Optional[pd.DataFrame],
    vitoria_confirmada: bool,
) -> Optional[dict]:
    por_dungeon, por_boss = _carregar_indices_catalogo()
    nocautes_norm = {_normalizar(k): k for k in (nocautes_json or {})}

    if dungeon_name and (info := por_dungeon.get(_normalizar(dungeon_name))):
        boss_norm = _normalizar(info.get("boss", ""))
        if boss_norm in nocautes_norm:
            return {**info, "_matched_boss_log_name": nocautes_norm[boss_norm]}

    for ko_norm, ko_original in nocautes_norm.items():
        if info := por_boss.get(ko_norm):
            return {**info, "_matched_boss_log_name": ko_original}

    # Quando o chefe é o último inimigo abatido, o Wakfu encerra a luta sem linha de KO
    if vitoria_confirmada and df_eventos is not None and not df_eventos.empty and "Alvo" in df_eventos.columns:
        alvos_unicos = {_normalizar(a): str(a) for a in df_eventos["Alvo"].dropna().unique()}
        if dungeon_name and (info := por_dungeon.get(_normalizar(dungeon_name))):
            boss_norm = _normalizar(info.get("boss", ""))
            if boss_norm in alvos_unicos:
                return {**info, "_matched_boss_log_name": alvos_unicos[boss_norm]}
        for alvo_norm, nome_real in alvos_unicos.items():
            if info := por_boss.get(alvo_norm):
                return {**info, "_matched_boss_log_name": nome_real}

    return None


def _inferir_estase_por_amostras(
    amostras_db: Optional[Iterable[dict]],
    stasis_minimo: int,
    pv_piso: int,
    pv_teto: int,
) -> Optional[int]:
    """Retorna o maior Estase calibrado no Supabase cujo intervalo intercepta [pv_piso, pv_teto]."""
    if not amostras_db:
        return None

    melhor_estase: Optional[int] = None
    for amostra in amostras_db:
        estase = int(amostra.get("stasis_level") or 0)
        if estase < stasis_minimo:
            continue
        db_piso = int(amostra.get("pv_piso") or 0)
        db_teto = int(amostra.get("pv_teto") or 0)
        if db_teto <= 0:
            continue
        if max(pv_piso, db_piso) <= min(pv_teto, db_teto):
            if melhor_estase is None or estase > melhor_estase:
                melhor_estase = estase

    return melhor_estase


def _resultado(
    accepted: bool,
    info_chefe: Optional[dict],
    boss_name: Optional[str],
    dungeon_name: Optional[str],
    pv_piso: int,
    pv_teto: int,
    stasis_level: Optional[int],
    reason: str,
) -> StasisDetectionResult:
    return StasisDetectionResult(
        accepted=accepted,
        stasis_level=stasis_level,
        boss_name=boss_name,
        dungeon_name=(info_chefe.get("dungeon") if info_chefe else None) or dungeon_name,
        modulated_level=(
            (info_chefe.get("modulated_level") or info_chefe.get("boss_level")) if info_chefe else None
        ),
        content_type=info_chefe.get("content_type") if info_chefe else None,
        boss_max_hp=pv_teto,
        pv_piso=pv_piso,
        pv_teto=pv_teto,
        expected_hp=None,
        reason=reason,
    )


def avaliar_combate_estase(
    modo: str,
    df_eventos: pd.DataFrame,
    nocautes_json: Optional[dict],
    dungeon_name: Optional[str] = None,
    min_stasis: Optional[int] = None,
    chest_count: int = 0,
    dungeon_token_count: int = 0,
    amostras_db: Optional[Iterable[dict]] = None,
) -> StasisDetectionResult:
    if str(modo).upper() != "PVM":
        return _resultado(
            True, None, None, dungeon_name, 0, 0, None,
            "Modo não-PvM liberado sem filtro de Estase.",
        )

    vitoria_confirmada = bool(nocautes_json) or chest_count > 0 or dungeon_token_count > 0
    info_chefe = _localizar_chefe_derrotado(
        dungeon_name, nocautes_json, df_eventos, vitoria_confirmada=vitoria_confirmada
    )
    if not info_chefe:
        return _resultado(
            False, None, None, dungeon_name, 0, 0, None,
            "Nenhum chefe de calabouço foi derrotado nesta luta (sala comum ou derrota).",
        )

    boss_log_name = info_chefe["_matched_boss_log_name"]
    mod_level = info_chefe.get("modulated_level") or info_chefe.get("boss_level")
    stasis_minimo = min_stasis if min_stasis is not None else obter_estase_minimo_por_nivel(mod_level)
    pv_piso, pv_teto = calcular_intervalo_pv_entidade(df_eventos, boss_log_name)

    if pv_teto <= 0:
        return _resultado(
            False, info_chefe, boss_log_name, dungeon_name, 0, 0, None,
            f"PV observado inválido (0) para o chefe '{boss_log_name}'.",
        )

    # 1. Baú do Calabouço presente -> Estase exato (1..10) e intervalo pronto para gravar no banco
    if chest_count and int(chest_count) > 0:
        estase_bau = min(10, int(chest_count))
        if estase_bau < stasis_minimo:
            return _resultado(
                False, info_chefe, boss_log_name, dungeon_name, pv_piso, pv_teto, estase_bau,
                f"Baú de Estase {estase_bau} inferior ao mínimo ranqueado ({stasis_minimo}) para '{boss_log_name}'.",
            )
        return _resultado(
            True, info_chefe, boss_log_name, dungeon_name, pv_piso, pv_teto, estase_bau,
            f"Calabouço validado no Estase {estase_bau} ({estase_bau}x Baú | PV [{pv_piso}..{pv_teto}]).",
        )

    # 2. Sem baú -> deduz o Estase exato pelas amostras calibradas no Supabase
    estase_calibrado = _inferir_estase_por_amostras(amostras_db, stasis_minimo, pv_piso, pv_teto)
    if estase_calibrado is not None:
        return _resultado(
            True, info_chefe, boss_log_name, dungeon_name, pv_piso, pv_teto, estase_calibrado,
            f"Estase {estase_calibrado} identificado via calibração de PV [{pv_piso}..{pv_teto}] para '{boss_log_name}'.",
        )

    # 3. Sem baú e sem amostra calibrada ainda -> aceita no Estase mínimo ranqueado
    return _resultado(
        True, info_chefe, boss_log_name, dungeon_name, pv_piso, pv_teto, stasis_minimo,
        f"Calabouço ranqueado validado para '{boss_log_name}' (Estase >= {stasis_minimo}).",
    )