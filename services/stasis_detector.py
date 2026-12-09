from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from typing import Optional

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT_DIR / "config" / "dungeon_stasis_catalog.json"

MIN_RANKED_STASIS = 5
MIN_ENDGAME_LEVEL = 200
MIN_ENDGAME_STASIS = 2
DEFAULT_HP_TOLERANCE = 0.025  # 2,5% de margem para arredondamentos do servidor


@dataclass
class StasisDetectionResult:
    accepted: bool
    stasis_level: Optional[int]
    boss_name: Optional[str]
    dungeon_name: Optional[str]
    modulated_level: Optional[int]
    content_type: Optional[str]
    boss_max_hp: int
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
        dg_norm = _normalizar(info.get("dungeon") or chave)
        boss_norm = _normalizar(info.get("boss") or chave)

        if dg_norm:
            por_dungeon[dg_norm] = info
        if boss_norm:
            por_boss[boss_norm] = info

    return por_dungeon, por_boss


def limpar_cache_catalogo() -> None:
    _carregar_indices_catalogo.cache_clear()


def calcular_pv_maximo_entidade(df_eventos: pd.DataFrame, nome_entidade: str) -> int:
    if df_eventos is None or df_eventos.empty:
        return 0
    if not {"Alvo", "Tipo", "Valor"}.issubset(df_eventos.columns):
        return 0

    alvo_norm = _normalizar(nome_entidade)
    alvos_series = df_eventos["Alvo"].astype(str).map(_normalizar)
    alvo_df = df_eventos[alvos_series == alvo_norm]

    if alvo_df.empty:
        return 0

    dano_pv = int(alvo_df[alvo_df["Tipo"] == "Dano"]["Valor"].sum())
    cura_pv = int(alvo_df[alvo_df["Tipo"] == "Cura"]["Valor"].sum())
    return max(0, dano_pv - cura_pv)


def _localizar_chefe_derrotado(
    dungeon_name: Optional[str],
    nocautes_json: Optional[dict],
) -> Optional[dict]:
    por_dungeon, por_boss = _carregar_indices_catalogo()
    nocautes_norm = {_normalizar(k): k for k in (nocautes_json or {}).keys()}

    if dungeon_name:
        info = por_dungeon.get(_normalizar(dungeon_name))
        if info:
            boss_norm = _normalizar(info.get("boss", ""))
            if boss_norm in nocautes_norm:
                return {**info, "_matched_boss_log_name": nocautes_norm[boss_norm]}

    for ko_norm, ko_original in nocautes_norm.items():
        info = por_boss.get(ko_norm)
        if info:
            return {**info, "_matched_boss_log_name": ko_original}

    return None


def avaliar_combate_estase(
    modo: str,
    df_eventos: pd.DataFrame,
    nocautes_json: Optional[dict],
    dungeon_name: Optional[str] = None,
    min_stasis: Optional[int] = None,
    tolerancia: float = DEFAULT_HP_TOLERANCE,
) -> StasisDetectionResult:
    """
    Gatekeeper principal:
      - Combates PvP passam direto.
      - Calabouços nível >= 200 são aceitos a partir do Estase 2.
      - Calabouços nível < 200 são aceitos a partir do Estase 5.
    """
    if str(modo).upper() != "PVM":
        return StasisDetectionResult(
            accepted=True,
            stasis_level=None,
            boss_name=None,
            dungeon_name=dungeon_name,
            modulated_level=None,
            content_type=None,
            boss_max_hp=0,
            expected_hp=None,
            reason="Modo não-PvM liberado sem filtro de Estase.",
        )

    info_chefe = _localizar_chefe_derrotado(dungeon_name, nocautes_json)
    if not info_chefe:
        return StasisDetectionResult(
            accepted=False,
            stasis_level=None,
            boss_name=None,
            dungeon_name=dungeon_name,
            modulated_level=None,
            content_type=None,
            boss_max_hp=0,
            expected_hp=None,
            reason="Nenhum chefe de calabouço foi nocauteado nesta luta (sala comum ou derrota).",
        )

    boss_log_name = info_chefe["_matched_boss_log_name"]
    dg_catalogo = info_chefe.get("dungeon") or dungeon_name
    mod_level = info_chefe.get("modulated_level") or info_chefe.get("boss_level")
    content_type = info_chefe.get("content_type")
    stasis_minimo = min_stasis if min_stasis is not None else obter_estase_minimo_por_nivel(mod_level)

    pv_real = calcular_pv_maximo_entidade(df_eventos, boss_log_name)
    if pv_real <= 0:
        return StasisDetectionResult(
            accepted=False,
            stasis_level=None,
            boss_name=boss_log_name,
            dungeon_name=dg_catalogo,
            modulated_level=mod_level,
            content_type=content_type,
            boss_max_hp=0,
            expected_hp=None,
            reason=f"PV observado inválido (0) para o chefe '{boss_log_name}'.",
        )

    faixas_hp: dict = info_chefe.get("stasis_hp") or {}
    if not faixas_hp:
        return StasisDetectionResult(
            accepted=False,
            stasis_level=None,
            boss_name=boss_log_name,
            dungeon_name=dg_catalogo,
            modulated_level=mod_level,
            content_type=content_type,
            boss_max_hp=pv_real,
            expected_hp=None,
            reason=f"Chefe '{boss_log_name}' ainda sem PV base calibrado (PV observado: {pv_real}).",
        )

    melhor_estase: Optional[int] = None
    melhor_pv_ref: Optional[int] = None
    menor_erro = float("inf")

    for estase_str, pv_ref in faixas_hp.items():
        estase_num = int(estase_str)
        if estase_num < stasis_minimo or not pv_ref or pv_ref <= 0:
            continue

        erro_rel = abs(pv_real - pv_ref) / pv_ref
        if erro_rel <= tolerancia and erro_rel < menor_erro:
            menor_erro = erro_rel
            melhor_estase = estase_num
            melhor_pv_ref = int(pv_ref)

    if melhor_estase is None:
        pv_min = faixas_hp.get(str(stasis_minimo))
        return StasisDetectionResult(
            accepted=False,
            stasis_level=None,
            boss_name=boss_log_name,
            dungeon_name=dg_catalogo,
            modulated_level=mod_level,
            content_type=content_type,
            boss_max_hp=pv_real,
            expected_hp=pv_min,
            reason=(
                f"Estase inferior a {stasis_minimo} para '{boss_log_name}' (Nív. {mod_level}) "
                f"(PV observado: {pv_real} | Mínimo Estase {stasis_minimo}: {pv_min})."
            ),
        )

    return StasisDetectionResult(
        accepted=True,
        stasis_level=melhor_estase,
        boss_name=boss_log_name,
        dungeon_name=dg_catalogo,
        modulated_level=mod_level,
        content_type=content_type,
        boss_max_hp=pv_real,
        expected_hp=melhor_pv_ref,
        reason=f"Calabouço validado no Estase {melhor_estase} ({pv_real} PV).",
    )