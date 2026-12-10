"""Interface pública de Rankings e Meta Competitiva (Painel Compacto + Página Dedicada)."""

from dataclasses import dataclass
from html import escape
from typing import Callable, List, Optional
from urllib.parse import quote

import pandas as pd
import plotly.express as px
import streamlit as st

from analytics.competitive_meta import (
    MIN_PARTIDAS_RANKING,
    calcular_meta_classes,
    calcular_ranking_pvm,
)
from config.constants import CLASSES_WAKFU, SERVIDORES_DISPONIVEIS, SERVIDORES_EM_BREVE
from config.seasons import DEFAULT_SEASON_ID, listar_temporadas
from services.class_detector import FAIXAS_MODULADAS_WAKFU
from services.icon_cache import carregar_icone_local, obter_icone_neutro_b64

SERVIDOR_PRINCIPAL = "Ogrest"


@dataclass(frozen=True)
class FiltrosRanking:
    season_id: str
    season_name: str
    servidor: str
    faixa_modulada: Optional[int]
    classe: Optional[str]
    dungeon: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers visuais e de formatação
# ---------------------------------------------------------------------------

def _html_rk(conteudo: str):
    limpo = "\n".join(linha.strip() for linha in conteudo.strip().splitlines() if linha.strip())
    if hasattr(st, "html"):
        st.html(limpo)
    else:
        st.markdown(limpo, unsafe_allow_html=True)


def _medalha_rank(posicao: int) -> str:
    return {1: "🥇 #1", 2: "🥈 #2", 3: "🥉 #3"}.get(posicao, f"#{posicao}")


def _icone_classe_html(classe: str, tamanho: int = 20, borda: str = "") -> str:
    src = carregar_icone_local(classe) or obter_icone_neutro_b64()
    borda_css = f"border:{borda};" if borda else ""
    return (
        f'<img src="{src}" width="{tamanho}" height="{tamanho}" alt="{escape(classe)}" '
        f'style="border-radius:50%;{borda_css}object-fit:cover;vertical-align:middle;flex-shrink:0;">'
    )


def _obter_opcoes_servidor() -> List[str]:
    ativos = list(SERVIDORES_DISPONIVEIS) or [SERVIDOR_PRINCIPAL]
    if SERVIDOR_PRINCIPAL in ativos:
        ativos.remove(SERVIDOR_PRINCIPAL)
        ativos.insert(0, SERVIDOR_PRINCIPAL)
    futuros = [s for s in SERVIDORES_EM_BREVE if s not in ativos]
    return ativos + [f"{s} (em breve)" for s in futuros]


def _renderizar_legenda_elegibilidade(filtros: FiltrosRanking):
    st.caption(
        f"Critério de elegibilidade da **{filtros.season_name}** (**{filtros.servidor}** · PvM Modulado): "
        f"mínimo de **{MIN_PARTIDAS_RANKING} partidas válidas** em calabouços modulados "
        f"(**Estase 5+** até o nível 185 / abaixo do 200 e **Estase 2+** a partir do nível 200; "
        f"partidas privadas excluídas e tags Ankama ocultadas respeitadas)."
    )


def _renderizar_filtros_ranking(
    key_prefix: str = "ranking",
    *,
    dungeons_disponiveis: Optional[List[str]] = None,
) -> FiltrosRanking:
    temporadas = listar_temporadas()
    mapa_temporadas = {t.name: t.id for t in temporadas}
    nomes_temporadas = list(mapa_temporadas.keys())
    idx_padrao = next((i for i, t in enumerate(temporadas) if t.id == DEFAULT_SEASON_ID), 0)

    opcoes_servidor = _obter_opcoes_servidor()
    opcoes_faixa = ["Todas as Faixas"] + [f"Nív. {f}" for f in FAIXAS_MODULADAS_WAKFU]
    opcoes_cls = ["Todas"] + sorted(CLASSES_WAKFU.keys())

    col_temp, col_modo = st.columns([1.15, 1.35], gap="small")
    with col_temp:
        nome_temp_sel = st.selectbox(
            "Temporada",
            nomes_temporadas,
            index=idx_padrao,
            key=f"{key_prefix}_temporada_sel",
        )
    with col_modo:
        st.selectbox(
            "Modo Competitivo",
            ["🐉 PvM · Estase Modulado"],
            index=0,
            disabled=True,
            key=f"{key_prefix}_modo_sel",
            help=(
                "Na Temporada 0 (Beta), apenas calabouços PvM com nível modulado contam para o ranking "
                "(Estase 5+ abaixo do nível 200 e Estase 2+ a partir do nível 200)."
            ),
        )

    if dungeons_disponiveis is not None:
        col_srv, col_faixa, col_cls, col_dg = st.columns([1.0, 1.1, 1.1, 1.35], gap="small")
    else:
        col_srv, col_faixa, col_cls = st.columns([1.0, 1.15, 1.15], gap="small")
        col_dg = None

    with col_srv:
        srv_sel = st.selectbox("Servidor", opcoes_servidor, index=0, key=f"{key_prefix}_servidor_sel")
    with col_faixa:
        faixa_sel = st.selectbox("Faixa Modulada", opcoes_faixa, index=0, key=f"{key_prefix}_faixa_sel")
    with col_cls:
        cls_sel = st.selectbox("Filtrar Classe", opcoes_cls, index=0, key=f"{key_prefix}_classe_sel")

    dg_filtro: Optional[str] = None
    if col_dg is not None:
        with col_dg:
            opcoes_dg = ["Todos os Calabouços"] + sorted(dungeons_disponiveis, key=str.casefold)
            dg_sel = st.selectbox("Calabouço (DG)", opcoes_dg, index=0, key=f"{key_prefix}_dungeon_sel")
            dg_filtro = None if dg_sel == "Todos os Calabouços" else dg_sel

    faixa_filtro = None if faixa_sel == "Todas as Faixas" else int(faixa_sel.replace("Nív. ", ""))
    classe_filtro = None if cls_sel == "Todas" else cls_sel

    return FiltrosRanking(
        season_id=mapa_temporadas[nome_temp_sel],
        season_name=nome_temp_sel,
        servidor=srv_sel,
        faixa_modulada=faixa_filtro,
        classe=classe_filtro,
        dungeon=dg_filtro,
    )


# ---------------------------------------------------------------------------
# Componentes de tabelas, pódio, tier list e calabouços
# ---------------------------------------------------------------------------

def _renderizar_podio_top3(entradas: List[dict]):
    top3 = entradas[:3]
    if not top3:
        return

    estilos = [
        ("🥇 #1", "#C8AA6E", "rgba(200, 170, 110, 0.12)"),
        ("🥈 #2", "#CBD5E1", "rgba(203, 213, 225, 0.09)"),
        ("🥉 #3", "#D97706", "rgba(217, 119, 6, 0.10)"),
    ]
    cols = st.columns(len(top3), gap="medium")
    for idx, item in enumerate(top3):
        medalha, cor, bg = estilos[idx]
        nome = item["character_name"]
        srv = item["server"]
        classe = item["main_class"]
        href = f"?player={quote(nome, safe='')}&amp;server={quote(srv, safe='')}"
        avatar = _icone_classe_html(classe, 46, borda=f"2px solid {cor}")
        tag_html = (
            f'<span style="color:#A09B8C;font-size:11px;"> · {escape(item["ankama_tag"])}</span>'
            if item.get("ankama_tag") else ""
        )
        with cols[idx]:
            _html_rk(f"""
            <div style="background:{bg};border:1px solid #1E2328;border-top:3px solid {cor};
            border-radius:10px;padding:13px 15px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                    <span style="font-size:13px;font-weight:900;color:{cor};">{medalha}</span>
                    <span style="font-size:12px;font-weight:800;color:#0AC8B9;">Índice {item['ranking_score']:.1f}</span>
                </div>
                <div style="display:flex;align-items:center;gap:11px;">
                    {avatar}
                    <div style="min-width:0;flex:1;">
                        <a href="{href}" target="_self" style="font-size:15.5px;font-weight:800;color:#F0E6D2;text-decoration:none;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                            {escape(nome)}
                        </a>
                        <div style="font-size:11.5px;color:#C8C5BD;">{escape(classe)}{tag_html}</div>
                    </div>
                </div>
                <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:11px;padding-top:9px;border-top:1px solid rgba(255,255,255,0.06);text-align:center;">
                    <div>
                        <div style="font-size:9.5px;color:#A09B8C;">SCORE TT</div>
                        <div style="font-size:13px;font-weight:800;color:#F0E6D2;">{item['score_tt_medio']:.1f}</div>
                    </div>
                    <div>
                        <div style="font-size:9.5px;color:#A09B8C;">WINRATE</div>
                        <div style="font-size:13px;font-weight:800;color:#168a68;">{item['winrate_pct']:.1f}%</div>
                    </div>
                    <div>
                        <div style="font-size:9.5px;color:#A09B8C;">MVPs</div>
                        <div style="font-size:13px;font-weight:800;color:#C8AA6E;">👑 {item['mvps']}</div>
                    </div>
                </div>
            </div>
            """)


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
            "Winrate": st.column_config.ProgressColumn("Winrate (%)", format="%.1f%%", min_value=0, max_value=100),
            "Score TT Médio": st.column_config.NumberColumn("Score TT Médio", format="%.2f"),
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
        _html_rk(f'<div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:6px;">{"".join(top_links)}</div>')


def _renderizar_bloco_calibracao(em_calibracao: List[dict], expandido: bool):
    if not em_calibracao:
        return
    with st.expander(
        f"⏳ Jogadores em calibração ({len(em_calibracao)} jogador(es) com menos de {MIN_PARTIDAS_RANKING} partidas)",
        expanded=expandido,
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


def _renderizar_tier_list_meta(meta_classes: List[dict]):
    ordenadas = sorted(
        meta_classes,
        key=lambda c: (c["winrate_pct"] * 0.45) + (c["score_tt_medio"] * 0.40) + (c["pickrate_pct"] * 0.15),
        reverse=True,
    )
    total = max(len(ordenadas) - 1, 1)
    buckets: dict[str, List[dict]] = {"S": [], "A": [], "B": [], "C": []}
    for idx, item in enumerate(ordenadas):
        pct = 1.0 - (idx / total) if len(ordenadas) > 1 else 1.0
        tier = "S" if pct >= 0.80 else ("A" if pct >= 0.55 else ("B" if pct >= 0.30 else "C"))
        buckets[tier].append(item)

    config_tiers = [
        ("S", "#C8AA6E", "rgba(200, 170, 110, 0.14)"),
        ("A", "#0AC8B9", "rgba(10, 200, 185, 0.12)"),
        ("B", "#3B82F6", "rgba(59, 130, 246, 0.12)"),
        ("C", "#A09B8C", "rgba(160, 155, 140, 0.10)"),
    ]
    for letra, cor, bg in config_tiers:
        membros = buckets[letra]
        if not membros:
            continue
        chips = "".join(
            f'<span style="display:inline-flex;align-items:center;gap:6px;background:#010A13;border:1px solid #1E2328;'
            f'border-radius:7px;padding:5px 10px;font-size:12px;color:#F0E6D2;">'
            f'{_icone_classe_html(m["classe"], 19)} '
            f'<b>{escape(m["classe"])}</b> '
            f'<span style="color:#168a68;font-weight:700;">{m["winrate_pct"]:.1f}% WR</span> '
            f'<span style="color:#A09B8C;font-size:11px;">({m["score_tt_medio"]:.1f} TT)</span></span>'
            for m in membros
        )
        _html_rk(f"""
        <div style="display:flex;align-items:center;gap:14px;background:{bg};border:1px solid #1E2328;
        border-left:4px solid {cor};border-radius:8px;padding:10px 14px;margin-bottom:8px;">
            <div style="min-width:56px;text-align:center;">
                <div style="font-size:19px;font-weight:900;color:{cor};line-height:1;">TIER {letra}</div>
                <div style="font-size:9.5px;color:#A09B8C;margin-top:2px;">{len(membros)} cls</div>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:8px;flex:1;">{chips}</div>
        </div>
        """)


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
            "Pickrate": st.column_config.ProgressColumn("Pickrate (%)", format="%.1f%%", min_value=0, max_value=100),
            "Winrate": st.column_config.ProgressColumn("Winrate (%)", format="%.1f%%", min_value=0, max_value=100),
            "Taxa MVP": st.column_config.NumberColumn("Taxa MVP (%)", format="%.1f%%"),
            "Score TT Médio": st.column_config.NumberColumn("Score TT Médio", format="%.2f"),
        },
    )


def _renderizar_meta_calaboucos(partidas_filtradas: List[dict]):
    stats_dg: dict[str, dict] = {}
    for p in partidas_filtradas:
        if not bool(p.get("is_ranked_pvm", False)):
            continue
        dg_nome = str(p.get("dungeon_name") or "").strip() or "Calabouço Modulado"
        venceu = p.get("winner_team") == "Azul"
        turnos = int(p.get("turn_count") or 0)
        nivel = int(p.get("adjusted_level") or 0)

        entry = stats_dg.setdefault(dg_nome, {
            "runs": 0,
            "vitorias": 0,
            "soma_turnos": 0,
            "niveis": [],
            "classes_win": {},
        })
        entry["runs"] += 1
        entry["vitorias"] += int(venceu)
        entry["soma_turnos"] += turnos
        if nivel > 0:
            entry["niveis"].append(nivel)

        if venceu:
            for jog in p.get("participants") or []:
                if jog.get("team") == "Azul":
                    cls = str(jog.get("class_name") or "Desconhecida")
                    if cls != "Desconhecida":
                        entry["classes_win"][cls] = entry["classes_win"].get(cls, 0) + 1

    if not stats_dg:
        st.info("Ainda não há runs moduladas registradas por calabouço neste recorte.")
        return

    ordenados = sorted(stats_dg.items(), key=lambda kv: (kv[1]["runs"], kv[1]["vitorias"]), reverse=True)
    linhas_html = []
    for dg_nome, d in ordenados:
        runs = d["runs"]
        wr = (d["vitorias"] / runs) * 100.0 if runs else 0.0
        turnos_med = d["soma_turnos"] / runs if runs else 0.0
        nivel_comum = f"Nív. {max(set(d['niveis']), key=d['niveis'].count)}" if d["niveis"] else "—"
        top_cls = sorted(d["classes_win"].items(), key=lambda kv: kv[1], reverse=True)[:3]
        chips_cls = "".join(
            f'<span style="display:inline-flex;align-items:center;gap:4px;background:#010A13;border:1px solid #1E2328;'
            f'border-radius:5px;padding:2px 7px;font-size:11px;color:#F0E6D2;margin-right:4px;">'
            f'{_icone_classe_html(c, 15)} {escape(c)}</span>'
            for c, _ in top_cls
        ) or '<span style="color:#A09B8C;">—</span>'

        linhas_html.append(
            f'<tr style="border-bottom:1px solid #1E2328;">'
            f'<td style="padding:9px 8px;font-weight:700;color:#F0E6D2;">🏰 {escape(dg_nome)}</td>'
            f'<td style="padding:9px 8px;text-align:center;color:#C8AA6E;font-weight:700;">{nivel_comum}</td>'
            f'<td style="padding:9px 8px;text-align:right;color:#F0E6D2;">{runs}</td>'
            f'<td style="padding:9px 8px;text-align:right;font-weight:700;color:#168a68;">{wr:.1f}%</td>'
            f'<td style="padding:9px 8px;text-align:right;color:#A09B8C;">{turnos_med:.1f}</td>'
            f'<td style="padding:9px 8px;">{chips_cls}</td>'
            f'</tr>'
        )

    _html_rk(
        '<table style="width:100%;border-collapse:collapse;background:#091428;border:1px solid #1E2328;border-radius:8px;overflow:hidden;font-size:12.5px;">'
        '<thead><tr style="background:#050D1A;color:#A09B8C;font-size:11px;text-transform:uppercase;border-bottom:1px solid #1E2328;">'
        '<th style="padding:9px 8px;text-align:left;">Calabouço</th>'
        '<th style="padding:9px 8px;text-align:center;">Faixa Comum</th>'
        '<th style="padding:9px 8px;text-align:right;">Runs</th>'
        '<th style="padding:9px 8px;text-align:right;">Taxa Sucesso</th>'
        '<th style="padding:9px 8px;text-align:right;">Turnos Médios</th>'
        '<th style="padding:9px 8px;text-align:left;">Classes Mais Vitoriosas</th>'
        '</tr></thead><tbody>' + "".join(linhas_html) + "</tbody></table>"
    )


# ---------------------------------------------------------------------------
# Views exportadas: Painel Compacto (Home) e Página Dedicada Completa
# ---------------------------------------------------------------------------

def renderizar_painel_rankings_e_meta(partidas_publicas: List[dict]):
    """Painel compacto exibido na coluna direita da página inicial."""
    filtros = _renderizar_filtros_ranking(key_prefix="home_rk")

    if filtros.servidor.endswith("(em breve)"):
        st.info(
            f"O servidor **{filtros.servidor.replace(' (em breve)', '')}** estará disponível em breve. "
            f"Durante a **{filtros.season_name}**, o ranking competitivo está ativo exclusivamente para o servidor **{SERVIDOR_PRINCIPAL}**."
        )
        return

    _renderizar_legenda_elegibilidade(filtros)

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
        _renderizar_bloco_calibracao(em_calibracao, expandido=not bool(leaderboard))

    with sub_meta:
        _renderizar_tabela_meta(dados_meta)


def renderizar_pagina_rankings_e_meta(
    partidas_publicas: List[dict],
    *,
    on_voltar_inicio: Optional[Callable[[], None]] = None,
    on_abrir_como_funciona: Optional[Callable[[], None]] = None,
):
    """Página dedicada completa de Rankings & Meta (Temporada 0 - PvM Modulado)."""
    col_voltar, col_tit, col_ajuda = st.columns([1.05, 3.6, 1.2], vertical_alignment="center")
    with col_voltar:
        if st.button("← Voltar à Home", key="btn_voltar_home_rankings", use_container_width=True):
            if on_voltar_inicio:
                on_voltar_inicio()
            else:
                st.query_params.clear()
                st.session_state["pagina_atual"] = "inicio"
                st.rerun()
    with col_tit:
        st.markdown("## 🏆 Rankings & Meta · Temporada 0 (Beta)")
        st.caption("Classificação oficial de jogadores, Tier List de classes e estatísticas por calabouço modulado.")
    with col_ajuda:
        if on_abrir_como_funciona and st.button(
            "ℹ️ Como funciona?", key="btn_como_funciona_rk_dedicada", use_container_width=True
        ):
            on_abrir_como_funciona()

    dungeons_disponiveis = sorted({
        str(p.get("dungeon_name") or "").strip()
        for p in partidas_publicas
        if bool(p.get("is_ranked_pvm", False)) and str(p.get("dungeon_name") or "").strip()
    })
    filtros = _renderizar_filtros_ranking(key_prefix="dedicada_rk", dungeons_disponiveis=dungeons_disponiveis)

    if filtros.servidor.endswith("(em breve)"):
        st.info(
            f"O servidor **{filtros.servidor.replace(' (em breve)', '')}** estará disponível em breve. "
            f"Durante a **{filtros.season_name}**, o ranking competitivo está ativo exclusivamente para o servidor **{SERVIDOR_PRINCIPAL}**."
        )
        return

    partidas_recorte = [
        p for p in partidas_publicas
        if not filtros.dungeon or str(p.get("dungeon_name") or "").strip() == filtros.dungeon
    ]

    dados_ranking = calcular_ranking_pvm(
        partidas_recorte,
        season_id=filtros.season_id,
        faixa_modulada=filtros.faixa_modulada,
        servidor=filtros.servidor,
        classe=filtros.classe,
        min_partidas=MIN_PARTIDAS_RANKING,
    )
    dados_meta = calcular_meta_classes(
        partidas_recorte,
        modo="PvM",
        season_id=filtros.season_id,
        faixa_modulada=filtros.faixa_modulada,
        servidor=filtros.servidor,
    )

    leaderboard = dados_ranking["leaderboard"]
    em_calibracao = dados_ranking["em_calibracao"]

    _renderizar_legenda_elegibilidade(filtros)

    # KPIs do recorte
    runs_ranked = [
        p for p in partidas_recorte
        if bool(p.get("is_ranked_pvm", False))
        and (filtros.faixa_modulada is None or int(p.get("adjusted_level") or 0) == filtros.faixa_modulada)
    ]
    total_participacoes = sum(c["participacoes"] for c in dados_meta) or 1
    score_medio_global = (
        sum(c["score_tt_medio"] * c["participacoes"] for c in dados_meta) / total_participacoes
        if dados_meta else 0.0
    )

    k1, k2, k3, k4 = st.columns(4, gap="medium")
    k1.metric("🏰 Runs Moduladas Válidas", len(runs_ranked))
    k2.metric("🏅 Jogadores Elegíveis", len(leaderboard), delta=f"+{len(em_calibracao)} em calibração" if em_calibracao else None)
    k3.metric("🎭 Classes no Meta", len(dados_meta))
    k4.metric("⭐ Score TT Médio", f"{score_medio_global:.2f} pts")

    st.write("")
    tab_jogadores, tab_classes, tab_dungeons = st.tabs([
        "🏆 Classificação de Jogadores",
        "📊 Meta & Tier List de Classes",
        "🏰 Meta por Calabouço (DG)",
    ])

    with tab_jogadores:
        if leaderboard:
            _renderizar_podio_top3(leaderboard)
            st.write("")
            _renderizar_tabela_leaderboard(leaderboard)
        else:
            st.info(
                f"Nenhum jogador atingiu o mínimo de {MIN_PARTIDAS_RANKING} partidas válidas "
                f"no servidor {filtros.servidor} neste filtro ainda."
            )
        _renderizar_bloco_calibracao(em_calibracao, expandido=not bool(leaderboard))

    with tab_classes:
        if not dados_meta:
            st.info("Ainda não há dados suficientes de classes para este filtro na temporada selecionada.")
        else:
            st.markdown("#### 🎖️ Tier List da Comunidade (PvM Modulado)")
            _renderizar_tier_list_meta(dados_meta)

            st.write("")
            col_chart, col_tbl = st.columns([1.15, 1.55], gap="large")
            with col_chart:
                st.markdown("#### 📈 Winrate × Pickrate")
                df_chart = pd.DataFrame(dados_meta)
                fig = px.scatter(
                    df_chart,
                    x="pickrate_pct",
                    y="winrate_pct",
                    size="participacoes",
                    color="score_tt_medio",
                    text="classe",
                    color_continuous_scale=["#3B82F6", "#0AC8B9", "#C8AA6E"],
                    labels={
                        "pickrate_pct": "Pickrate (%)",
                        "winrate_pct": "Winrate (%)",
                        "score_tt_medio": "Score TT",
                    },
                )
                fig.update_traces(textposition="top center", textfont=dict(color="#F0E6D2", size=11))
                fig.update_layout(
                    height=350,
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="#091428",
                    font=dict(color="#F0E6D2"),
                    xaxis=dict(gridcolor="#1E2328"),
                    yaxis=dict(gridcolor="#1E2328"),
                    margin=dict(l=10, r=10, t=20, b=10),
                )
                st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

            with col_tbl:
                st.markdown("#### 📋 Estatísticas Detalhadas por Classe")
                _renderizar_tabela_meta(dados_meta)

    with tab_dungeons:
        _renderizar_meta_calaboucos(runs_ranked)