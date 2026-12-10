"""Interface pública de Rankings e Meta Competitiva (Marco 12A — Temporada 0 Beta)."""

from dataclasses import dataclass
from html import escape
from typing import List, Optional
from urllib.parse import quote

import pandas as pd
import streamlit as st

from analytics.competitive_meta import (
    MIN_PARTIDAS_RANKING,
    calcular_meta_classes,
    calcular_ranking_pvm,
)
from config.constants import CLASSES_WAKFU, SERVIDORES_DISPONIVEIS, SERVIDORES_EM_BREVE
from config.seasons import DEFAULT_SEASON_ID, listar_temporadas
from services.class_detector import FAIXAS_MODULADAS_WAKFU
from services.icon_cache import carregar_icone_local

SERVIDOR_PRINCIPAL = "Ogrest"


@dataclass(frozen=True)
class FiltrosRanking:
    season_id: str
    season_name: str
    servidor: str
    faixa_modulada: Optional[int]
    classe: Optional[str]


def _medalha_rank(posicao: int) -> str:
    return {1: "🥇 #1", 2: "🥈 #2", 3: "🥉 #3"}.get(posicao, f"#{posicao}")


def _obter_opcoes_servidor() -> List[str]:
    ativos = list(SERVIDORES_DISPONIVEIS) or [SERVIDOR_PRINCIPAL]
    if SERVIDOR_PRINCIPAL in ativos:
        ativos.remove(SERVIDOR_PRINCIPAL)
        ativos.insert(0, SERVIDOR_PRINCIPAL)
    futuros = [s for s in SERVIDORES_EM_BREVE if s not in ativos]
    return ativos + [f"{s} (em breve)" for s in futuros]


def _renderizar_filtros_ranking() -> FiltrosRanking:
    temporadas = listar_temporadas()
    mapa_temporadas = {t.name: t.id for t in temporadas}
    nomes_temporadas = list(mapa_temporadas.keys())
    idx_padrao = next(
        (i for i, t in enumerate(temporadas) if t.id == DEFAULT_SEASON_ID),
        0,
    )

    opcoes_servidor = _obter_opcoes_servidor()
    opcoes_faixa = ["Todas as Faixas"] + [f"Nív. {f}" for f in FAIXAS_MODULADAS_WAKFU]
    opcoes_cls = ["Todas"] + sorted(CLASSES_WAKFU.keys())

    # Linha 1: Temporada e Modo Competitivo (largos, sem truncar texto)
    col_temp, col_modo = st.columns([1.15, 1.35], gap="small")
    with col_temp:
        nome_temp_sel = st.selectbox(
            "Temporada",
            nomes_temporadas,
            index=idx_padrao,
            key="ranking_temporada_sel",
        )
    with col_modo:
        st.selectbox(
            "Modo Competitivo",
            ["🐉 PvM · Estase Modulado"],
            index=0,
            disabled=True,
            key="ranking_modo_sel",
            help="Na Temporada 0 (Beta), apenas calabouços PvM com nível modulado contam para o ranking.",
        )

    # Linha 2: Servidor, Faixa Modulada e Classe
    col_srv, col_faixa, col_cls = st.columns([1.0, 1.15, 1.15], gap="small")
    with col_srv:
        srv_sel = st.selectbox(
            "Servidor",
            opcoes_servidor,
            index=0,
            key="ranking_servidor_sel",
        )
    with col_faixa:
        faixa_sel = st.selectbox(
            "Faixa Modulada",
            opcoes_faixa,
            index=0,
            key="ranking_faixa_sel",
        )
    with col_cls:
        cls_sel = st.selectbox(
            "Filtrar Classe",
            opcoes_cls,
            index=0,
            key="ranking_classe_sel",
        )

    faixa_filtro = None if faixa_sel == "Todas as Faixas" else int(faixa_sel.replace("Nív. ", ""))
    classe_filtro = None if cls_sel == "Todas" else cls_sel

    return FiltrosRanking(
        season_id=mapa_temporadas[nome_temp_sel],
        season_name=nome_temp_sel,
        servidor=srv_sel,
        faixa_modulada=faixa_filtro,
        classe=classe_filtro,
    )


def _renderizar_tabela_leaderboard(entradas: List[dict]):
    linhas = []
    for item in entradas:
        nome = item["character_name"]
        tag = f" ({item['ankama_tag']})" if item.get("ankama_tag") else ""
        classe = item["main_class"]
        icone_cls = CLASSES_WAKFU.get(classe, "⚔️")
        linhas.append({
            "Posição": _medalha_rank(item["rank"]),
            "Jogador": f"{nome}{tag}",
            "Classe": f"{icone_cls} {classe}",
            "Servidor": item["server"],
            "Partidas": item["partidas"],
            "V / D": f"{item['vitorias']}V · {item['derrotas']}D",
            "Winrate": item["winrate_pct"],
            "MVPs": item["mvps"],
            "Score TT Médio": item["score_tt_medio"],
            "Índice Ranking": item["ranking_score"],
        })

    st.dataframe(
        pd.DataFrame(linhas),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Winrate": st.column_config.ProgressColumn(
                "Winrate (%)",
                format="%.1f%%",
                min_value=0,
                max_value=100,
            ),
            "Score TT Médio": st.column_config.NumberColumn(
                "Score TT Médio",
                format="%.2f",
            ),
            "Índice Ranking": st.column_config.NumberColumn(
                "Índice Ranking",
                format="%.2f",
                help="Score TT médio ponderado pela taxa de vitória na temporada.",
            ),
        },
    )

    top_links = []
    for item in entradas[:5]:
        nome = item["character_name"]
        srv = item["server"]
        href = f"?player={quote(nome, safe='')}&amp;server={quote(srv, safe='')}"
        ic_b64 = carregar_icone_local(item["main_class"])
        img_tag = (
            f'<img src="{ic_b64}" width="18" height="18" '
            f'style="border-radius:50%;vertical-align:middle;margin-right:5px;">'
            if ic_b64 else ""
        )
        top_links.append(
            f'<a href="{href}" target="_self" style="text-decoration:none;color:#F0E6D2;'
            f'background:rgba(200,170,110,0.12);border:1px solid rgba(200,170,110,0.35);'
            f'padding:4px 10px;border-radius:999px;font-size:12px;font-weight:600;">'
            f'{_medalha_rank(item["rank"])} · {img_tag}{escape(nome)}</a>'
        )
    if top_links:
        st.markdown(
            f'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:6px;">{"".join(top_links)}</div>',
            unsafe_allow_html=True,
        )


def _renderizar_tabela_meta(meta_classes: List[dict]):
    if not meta_classes:
        st.info("Ainda não há dados suficientes de classes para este filtro na temporada selecionada.")
        return

    linhas = [
        {
            "Classe": f"{CLASSES_WAKFU.get(item['classe'], '⚔️')} {item['classe']}",
            "Partidas": item["participacoes"],
            "Pickrate": item["pickrate_pct"],
            "Winrate": item["winrate_pct"],
            "Taxa MVP": item["mvp_rate_pct"],
            "Score TT Médio": item["score_tt_medio"],
        }
        for item in meta_classes
    ]

    st.dataframe(
        pd.DataFrame(linhas),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Pickrate": st.column_config.ProgressColumn(
                "Pickrate (%)",
                format="%.1f%%",
                min_value=0,
                max_value=100,
            ),
            "Winrate": st.column_config.ProgressColumn(
                "Winrate (%)",
                format="%.1f%%",
                min_value=0,
                max_value=100,
            ),
            "Taxa MVP": st.column_config.NumberColumn(
                "Taxa MVP (%)",
                format="%.1f%%",
            ),
            "Score TT Médio": st.column_config.NumberColumn(
                "Score TT Médio",
                format="%.2f",
            ),
        },
    )


def renderizar_painel_rankings_e_meta(partidas_publicas: List[dict]):
    filtros = _renderizar_filtros_ranking()

    if filtros.servidor.endswith("(em breve)"):
        st.info(
            f"O servidor **{filtros.servidor.replace(' (em breve)', '')}** estará disponível em breve. "
            f"Durante a **{filtros.season_name}**, o ranking competitivo está ativo exclusivamente para o servidor **{SERVIDOR_PRINCIPAL}**."
        )
        return

    st.caption(
        f"Critério de elegibilidade da **{filtros.season_name}** (**{filtros.servidor}** · PvM Modulado): "
        f"mínimo de **{MIN_PARTIDAS_RANKING} partidas válidas** em calabouços modulados "
        f"(partidas privadas excluídas; tags Ankama ocultadas respeitadas)."
    )

    dados_ranking = calcular_ranking_pvm(
        partidas_publicas,
        season_id=filtros.season_id,
        faixa_modulada=filtros.faixa_modulada,
        servidor=filtros.servidor,
        classe=filtros.classe,
        min_partidas=MIN_PARTIDAS_RANKING,
    )
    dados_meta = calcular_meta_classes(
        partidas_publicas,
        modo="PvM",
        season_id=filtros.season_id,
        faixa_modulada=filtros.faixa_modulada,
        servidor=filtros.servidor,
    )

    sub_rank, sub_meta = st.tabs(["🏆 Classificação de Jogadores", "📊 Meta de Classes"])

    with sub_rank:
        leaderboard = dados_ranking["leaderboard"]
        em_calibracao = dados_ranking["em_calibracao"]

        if leaderboard:
            _renderizar_tabela_leaderboard(leaderboard)
        else:
            st.info(
                f"Nenhum jogador atingiu o mínimo de {MIN_PARTIDAS_RANKING} partidas válidas "
                f"no servidor {filtros.servidor} neste filtro ainda."
            )

        if em_calibracao:
            with st.expander(
                f"⏳ Jogadores em calibração ({len(em_calibracao)} jogador(es) com menos de {MIN_PARTIDAS_RANKING} partidas)",
                expanded=not bool(leaderboard),
            ):
                linhas_cal = [
                    {
                        "Jogador": item["character_name"],
                        "Classe": f"{CLASSES_WAKFU.get(item['main_class'], '⚔️')} {item['main_class']}",
                        "Servidor": item["server"],
                        "Partidas": f"{item['partidas']}/{MIN_PARTIDAS_RANKING}",
                        "Faltam": f"{item['partidas_restantes']} partida(s)",
                        "Score TT Médio": item["score_tt_medio"],
                    }
                    for item in em_calibracao
                ]
                st.dataframe(pd.DataFrame(linhas_cal), use_container_width=True, hide_index=True)

    with sub_meta:
        _renderizar_tabela_meta(dados_meta)