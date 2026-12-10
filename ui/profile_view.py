from datetime import datetime, timezone
from html import escape as escape_html
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from analytics.event_normalizer import normalizar_eventos
from config.constants import MAX_PLAYERS_PER_TEAM
from services.badges import calcular_badges_partida
from services.database import carregar_historico_usuario
from services.icon_cache import carregar_icone_local, obter_icone_neutro_b64
from services.profile_badges import (
    carregar_badges_e_elos_perfil,
    renderizar_badges_cabecalho_html,
    renderizar_progresso_elo_html,
)
from services.profile_history import (
    calcular_aliados_frequentes,
    calcular_maestria_classes,
    filtrar_historico_perfil,
)
from services.score_tt import DEFAULT_SCORE_TT_WEIGHTS
from services.statistics import soma_jogador
from ui.placar import renderizar_placar_interativo
from ui.public_view import renderizar_busca_publica

EIXOS_TEIA_METRICAS = [
    "Dano Causado",
    "Cura Realizada",
    "Armadura / Escudo",
    "Dano Tanque",
    "Controle PA/PM",
    "Remoção RES",
]


def _limpar_html(html: str) -> str:
    """Remove indentação e linhas vazias para evitar bloqueio de código no Markdown do Streamlit."""
    return "\n".join(linha.strip() for linha in html.strip().splitlines() if linha.strip())


def _html(conteudo: str):
    limpo = _limpar_html(conteudo)
    if hasattr(st, "html"):
        st.html(limpo)
    else:
        st.markdown(limpo, unsafe_allow_html=True)


def _fmt_num(valor) -> str:
    return f"{int(valor or 0):,}".replace(",", ".")


def _avatar_classe_html(
    classe: str,
    tamanho: int,
    *,
    borda: str = "",
    raio: str = "50%",
    estilo_extra: str = "",
    fallback_emoji: str = "",
) -> str:
    icone = carregar_icone_local(classe or "Desconhecida")
    if icone or not fallback_emoji:
        src = icone or obter_icone_neutro_b64()
        borda_css = f"border:{borda};" if borda else ""
        return (
            f'<img src="{src}" width="{tamanho}" height="{tamanho}" alt="Ícone de classe" '
            f'style="border-radius:{raio};{borda_css}object-fit:cover;flex-shrink:0;{estilo_extra}">'
        )
    borda_css = f"border:{borda};" if borda else ""
    return (
        f'<div style="width:{tamanho}px;height:{tamanho}px;border-radius:{raio};{borda_css}'
        f'background:#010A13;display:flex;align-items:center;justify-content:center;'
        f'font-size:{max(14, tamanho // 2)}px;flex-shrink:0;{estilo_extra}">{fallback_emoji}</div>'
    )


def _mapa_dano_recebido(df_eventos: pd.DataFrame) -> dict:
    if df_eventos.empty or not {"Tipo", "Alvo", "Valor"}.issubset(df_eventos.columns):
        return {}
    return df_eventos[df_eventos["Tipo"] == "Dano"].groupby("Alvo")["Valor"].sum().to_dict()


def _formatar_tempo_relativo(criado_em_str: str) -> str:
    if not criado_em_str:
        return ""
    try:
        dt = datetime.fromisoformat(str(criado_em_str).replace("Z", "+00:00"))
        segs = int((datetime.now(timezone.utc) - dt).total_seconds())
        if segs < 60:
            return "Agora"
        if segs < 3600:
            return f"Há {segs // 60}m"
        if segs < 86400:
            return f"Há {segs // 3600}h"
        if segs < 604800:
            return f"Há {segs // 86400}d"
        return dt.strftime("%d/%m")
    except Exception:
        return str(criado_em_str)[:10]


def _extrair_metricas_teia_partida(eventos_json: list, nome_char: str) -> dict:
    if not eventos_json:
        return {k: 0.0 for k in EIXOS_TEIA_METRICAS}

    df = pd.DataFrame(normalizar_eventos(eventos_json))
    if df.empty or "Tipo" not in df.columns:
        return {k: 0.0 for k in EIXOS_TEIA_METRICAS}

    meus_atos = df[df["Atacante"] == nome_char]
    participantes = [nome_char]
    controle = float(meus_atos[meus_atos["Tipo"].isin(["PA_Rem", "PM_Rem", "PA_Conc", "PM_Conc"])]["Valor"].sum())

    return {
        "Dano Causado": float(soma_jogador(df, "Dano", "Atacante", participantes)[nome_char]),
        "Cura Realizada": float(soma_jogador(df, "Cura", "Atacante", participantes)[nome_char]),
        "Armadura / Escudo": float(soma_jogador(df, "Armadura", "Atacante", participantes)[nome_char]),
        "Dano Tanque": float(soma_jogador(df, "Dano", "Alvo", participantes)[nome_char]),
        "Controle PA/PM": controle,
        "Remoção RES": float(soma_jogador(df, "RES_Rem", "Atacante", participantes)[nome_char]),
    }


def _gerar_grafico_rosca_recente(vitorias: int, derrotas: int, mvps: int, svps: int) -> go.Figure:
    total = max(vitorias + derrotas, 1)
    wr = round((vitorias / total) * 100)

    fig = go.Figure(data=[go.Pie(
        labels=["Vitórias", "Derrotas"],
        values=[vitorias, derrotas] if (vitorias + derrotas) > 0 else [1, 0],
        hole=0.68,
        marker=dict(colors=["#3b82f6", "#ef4444"]),
        textinfo="none",
        hoverinfo="label+value+percent",
    )])
    fig.update_layout(
        showlegend=False,
        margin=dict(l=4, r=4, t=4, b=4),
        height=145,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        annotations=[dict(
            text=f"<b>{wr}%</b><br><span style='font-size:10px;color:#A09B8C'>{mvps} MVP • {svps} SVP</span>",
            x=0.5, y=0.5, font=dict(size=16, color="#F0E6D2"), showarrow=False,
        )],
    )
    return fig


def _gerar_grafico_teia_perfil(partidas_filtradas: list) -> go.Figure:
    acumulado = {k: [] for k in EIXOS_TEIA_METRICAS}
    for reg in partidas_filtradas:
        comb = reg.get("combates") or {}
        m = _extrair_metricas_teia_partida(comb.get("eventos_json") or [], reg.get("nome_personagem", ""))
        for k in EIXOS_TEIA_METRICAS:
            acumulado[k].append(m[k])

    medias = {k: (sum(v) / len(v) if v else 0.0) for k, v in acumulado.items()}
    pisos = {
        "Dano Causado": 4000.0,
        "Cura Realizada": 2500.0,
        "Armadura / Escudo": 2500.0,
        "Dano Tanque": 4000.0,
        "Controle PA/PM": 6.0,
        "Remoção RES": 120.0,
    }
    tetos = {k: max(max(acumulado[k], default=1.0), pisos[k]) for k in EIXOS_TEIA_METRICAS}

    valores_norm = [min(100.0, (medias[k] / tetos[k]) * 100.0) for k in EIXOS_TEIA_METRICAS]
    textos_hover = [f"{k}: {medias[k]:,.1f} / luta".replace(",", ".") for k in EIXOS_TEIA_METRICAS]

    fig = go.Figure(data=[go.Scatterpolar(
        r=valores_norm + [valores_norm[0]],
        theta=EIXOS_TEIA_METRICAS + [EIXOS_TEIA_METRICAS[0]],
        fill="toself",
        fillcolor="rgba(59, 130, 246, 0.22)",
        line=dict(color="#3b82f6", width=2.2),
        marker=dict(color="#C8AA6E", size=6),
        text=textos_hover + [textos_hover[0]],
        hovertemplate="%{text}<extra></extra>",
    )])
    fig.update_layout(
        polar=dict(
            bgcolor="rgba(1, 10, 19, 0.65)",
            radialaxis=dict(visible=True, range=[0, 100], showticklabels=False, gridcolor="#1E2328", linecolor="#1E2328"),
            angularaxis=dict(gridcolor="#1E2328", linecolor="#3C3C41", tickfont=dict(size=10, color="#F0E6D2")),
        ),
        showlegend=False,
        margin=dict(l=68, r=68, t=24, b=24),
        height=230,
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def _padronizar_equipes(comb: dict, lista_parts: list, nome_personagem_usuario: str):
    """Padroniza Equipe Azul como vencedora e Equipe Vermelha como perdedora."""
    time_vencedor_original = comb.get("time_vencedor")
    if not time_vencedor_original:
        nocautes = comb.get("nocautes_json") or {}
        times = {p.get("time") for p in lista_parts if p.get("time")}
        if {"Azul", "Vermelho"}.issubset(times):
            azul_vivos = [p for p in lista_parts if p.get("time") == "Azul" and p.get("nome_personagem") not in nocautes]
            verm_vivos = [p for p in lista_parts if p.get("time") == "Vermelho" and p.get("nome_personagem") not in nocautes]
            time_vencedor_original = "Vermelho" if (not azul_vivos and verm_vivos) else "Azul"
        else:
            time_vencedor_original = "Azul"

    time_azul, time_vermelho = [], []
    for p in lista_parts:
        p_copia = dict(p)
        if p.get("time", "Azul") == time_vencedor_original:
            p_copia["time_padronizado"] = "Azul"
            time_azul.append(p_copia)
        else:
            p_copia["time_padronizado"] = "Vermelho"
            time_vermelho.append(p_copia)

    time_azul.sort(key=lambda x: float(x.get("score_mvp", 0.0)), reverse=True)
    time_vermelho.sort(key=lambda x: float(x.get("score_mvp", 0.0)), reverse=True)

    user_low = (nome_personagem_usuario or "").strip().lower()
    user_venceu = any(p.get("nome_personagem", "").strip().lower() == user_low for p in time_azul)
    return time_azul, time_vermelho, user_venceu


def _gerar_html_card_fechado(
    reg: dict,
    comb: dict,
    user_venceu: bool,
    time_azul: list,
    time_vermelho: list,
    nome_usuario: str,
) -> str:
    modo = comb.get("modo", "PvP")
    turnos = comb.get("turnos", 1)
    tempo_rel = _formatar_tempo_relativo(comb.get("criado_em"))

    is_ranked_pvm = bool(comb.get("is_ranked_pvm") or reg.get("_is_ranked_pvm") or False)
    adjusted_level = comb.get("adjusted_level") or reg.get("_adjusted_level")
    dungeon_name = str(comb.get("dungeon_name") or reg.get("_dungeon_name") or "").strip()

    cor_status = "#3b82f6" if user_venceu else "#ef4444"
    bg_card = "rgba(59, 130, 246, 0.07)" if user_venceu else "rgba(239, 68, 68, 0.07)"
    texto_status = "VITÓRIA" if user_venceu else "DERROTA"

    img_avatar = _avatar_classe_html(
        reg.get("classe", "Desconhecida"), 36, borda=f"2px solid {cor_status}", fallback_emoji="⚔️"
    )
    nocautes_json = comb.get("nocautes_json") or {}

    badges_html = []
    if reg.get("is_mvp"):
        badges_html.append('<span style="background:#C8AA6E; color:#010A13; font-weight:800; font-size:10px; padding:1px 5px; border-radius:3px;">👑 MVP</span>')
    elif reg.get("is_svp"):
        badges_html.append('<span style="background:#A09B8C; color:#010A13; font-weight:800; font-size:10px; padding:1px 5px; border-radius:3px;">🛡️ SVP</span>')
    if reg.get("nome_personagem") in nocautes_json:
        badges_html.append('<span style="background:#3C161D; color:#E84057; font-weight:700; font-size:10px; padding:1px 5px; border-radius:3px; border:1px solid #E84057;">💀 K.O.</span>')

    nivel_tag = f" • Nív. {int(adjusted_level)}" if adjusted_level else ""
    ranked_subline = ""
    if is_ranked_pvm:
        dg_label = f" • {escape_html(dungeon_name)}" if dungeon_name else ""
        ranked_subline = (
            f'<div style="font-size:10px; color:#0AC8B9; font-weight:700; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin-top:2px;">'
            f'🏅 PvM Rankeado{dg_label}</div>'
        )

    user_low = (nome_usuario or "").strip().lower()

    def _render_mini_lista(membros: list) -> str:
        itens = []
        for p in membros[:MAX_PLAYERS_PER_TEAM]:
            p_nome = p.get("nome_personagem", "")
            is_u = p_nome.strip().lower() == user_low
            avatar_mini = _avatar_classe_html(
                p.get("classe", "Desconhecida"), 14, estilo_extra="vertical-align:middle; margin-right:3px;"
            )
            itens.append(
                f'<div style="display:flex; align-items:center; font-size:11px; max-width:98px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; '
                f'color:{"#FFFFFF" if is_u else "#A09B8C"}; font-weight:{"800" if is_u else "500"};">'
                f'{avatar_mini}<span style="overflow:hidden; text-overflow:ellipsis;">{p_nome}</span></div>'
            )
        return "".join(itens)

    raw_html = f"""<div class="opgg-card-compact" style="background:{bg_card}; border-left:4px solid {cor_status};">
<div class="opgg-b1">
<div style="font-size:11px; font-weight:700; color:#A09B8C; line-height:1.2;">{modo} <span style="font-size:9.5px; opacity:0.8;">• {tempo_rel}</span></div>
<div style="font-size:14px; font-weight:900; color:{cor_status}; letter-spacing:0.4px; margin:2px 0;">{texto_status}</div>
<div style="font-size:10.5px; color:#78716C;">{turnos} Turnos<span style="color:#C8AA6E; font-weight:700;">{nivel_tag}</span></div>
</div>
<div class="opgg-b2">
{img_avatar}
<div style="min-width:0; overflow:hidden;">
<div style="font-size:13.5px; font-weight:700; color:#F0E6D2; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{reg.get("nome_personagem")}</div>
<div style="font-size:11px; color:#A09B8C; margin-top:1px;">{reg.get("papel", "Destaque")} {" ".join(badges_html)}</div>
{ranked_subline}
</div>
</div>
<div class="opgg-b3">
<div style="font-size:13px; font-weight:800; color:#F0E6D2;">{float(reg.get("score_mvp", 0.0)):.1f} <span style="font-size:10.5px; font-weight:500; color:#C8AA6E;">pts</span></div>
<div style="font-size:10.5px; color:#A09B8C; line-height:1.35; margin-top:2px;">💥 {_fmt_num(reg.get("dano"))} &nbsp; 💚 {_fmt_num(reg.get("cura"))}<br>🛡️ {_fmt_num(reg.get("armadura"))}</div>
</div>
<div class="opgg-b4">
<div style="display:flex; flex-direction:column; gap:1px;">
<div style="font-size:9.5px; font-weight:800; color:#3b82f6; text-transform:uppercase; margin-bottom:2px;">Azul</div>
{_render_mini_lista(time_azul)}
</div>
<div style="display:flex; flex-direction:column; gap:1px;">
<div style="font-size:9.5px; font-weight:800; color:#ef4444; text-transform:uppercase; margin-bottom:2px;">Vermelho</div>
{_render_mini_lista(time_vermelho)}
</div>
</div>
</div>"""
    return _limpar_html(raw_html)


def _renderizar_aba_visao_geral(comb: dict, time_azul: list, time_vermelho: list, nome_usuario: str):
    df_eventos = pd.DataFrame(comb.get("eventos_json") or [])
    nocautes_json = comb.get("nocautes_json") or {}
    dano_rec_map = _mapa_dano_recebido(df_eventos)

    todos_membros = time_azul + time_vermelho
    max_dano_global = max([int(p.get("dano", 0)) for p in todos_membros] + [1])

    dano_tot_azul_fmt = _fmt_num(sum(int(p.get("dano", 0)) for p in time_azul))
    abates_azul = sum(1 for p in time_vermelho if p.get("nome_personagem") in nocautes_json)
    dano_tot_verm_fmt = _fmt_num(sum(int(p.get("dano", 0)) for p in time_vermelho))
    abates_verm = sum(1 for p in time_azul if p.get("nome_personagem") in nocautes_json)

    ordenados = sorted(todos_membros, key=lambda x: float(x.get("score_mvp", 0.0)), reverse=True)
    posicoes_map = {p.get("nome_personagem"): idx + 1 for idx, p in enumerate(ordenados)}
    user_low = (nome_usuario or "").strip().lower()

    def _linhas_tabela_time(membros: list, cor_tema: str) -> str:
        linhas = []
        for p in membros:
            p_nome = p.get("nome_personagem", "")
            is_u = p_nome.strip().lower() == user_low
            cls = p.get("classe", "Desconhecida")
            avatar_html = _avatar_classe_html(cls, 26, borda=f"1px solid {cor_tema}")

            if p.get("is_mvp"):
                badge_pos = '<span style="background:#C8AA6E; color:#010A13; font-weight:800; font-size:10px; padding:1px 5px; border-radius:3px;">👑 MVP</span>'
            elif p.get("is_svp"):
                badge_pos = '<span style="background:#A09B8C; color:#010A13; font-weight:800; font-size:10px; padding:1px 5px; border-radius:3px;">🛡️ SVP</span>'
            else:
                badge_pos = f'<span style="color:#A09B8C; font-size:11px; font-weight:700;">#{posicoes_map.get(p_nome, 1)}</span>'

            dano_val = int(p.get("dano", 0))
            pct_dano = min(100, round((dano_val / max_dano_global) * 100))
            tag_voce = "<span style='color:#C8AA6E; font-size:10px;'> (Você)</span>" if is_u else ""

            linhas.append(
                f'<tr style="background:{"rgba(200, 170, 110, 0.08)" if is_u else "rgba(10, 20, 40, 0.35)"}; border-bottom:1px solid rgba(255,255,255,0.05);">'
                f'<td style="padding:6px 10px; display:flex; align-items:center; gap:8px;">{avatar_html}'
                f'<div><div style="font-size:12.5px; font-weight:{"800" if is_u else "600"}; color:{"#F0E6D2" if is_u else "#C8C5BD"};">{p_nome}{tag_voce}</div>'
                f'<div style="font-size:10.5px; color:#A09B8C;">{cls} • {p.get("papel", "Destaque")}</div></div></td>'
                f'<td style="padding:6px 8px; text-align:center;"><div style="font-weight:800; font-size:12px; color:#F0E6D2;">{float(p.get("score_mvp", 0.0)):.2f}</div><div>{badge_pos}</div></td>'
                f'<td style="padding:6px 8px; width:130px;">'
                f'<div style="display:flex; justify-content:space-between; font-size:11.5px; font-weight:700; color:#F0E6D2; margin-bottom:2px;">'
                f'<span>{_fmt_num(dano_val)}</span><span style="font-size:10px; color:#A09B8C;">{pct_dano}%</span></div>'
                f'<div style="background:rgba(255,255,255,0.08); width:100%; height:5px; border-radius:3px; overflow:hidden;">'
                f'<div style="background:{cor_tema}; width:{pct_dano}%; height:5px; border-radius:3px;"></div></div></td>'
                f'<td style="padding:6px 8px; text-align:center; font-size:12px; font-weight:700; color:#0AC8B9;">{_fmt_num(p.get("cura"))}</td>'
                f'<td style="padding:6px 8px; text-align:center; font-size:12px; font-weight:700; color:#C8AA6E;">{_fmt_num(p.get("armadura"))}</td>'
                f'<td style="padding:6px 8px; text-align:center; font-size:12px; font-weight:700; color:#E84057;">{_fmt_num(dano_rec_map.get(p_nome, 0))}</td>'
                f'</tr>'
            )
        return "".join(linhas)

    cabecalho_cols = (
        '<thead><tr style="color:#A09B8C; font-size:10.5px; text-transform:uppercase; border-bottom:1px solid rgba(255,255,255,0.08);">'
        '<th style="padding:6px 10px; text-align:left;">Jogador</th>'
        '<th style="padding:6px 8px; text-align:center;">Score TT</th>'
        '<th style="padding:6px 8px; text-align:left;">Dano Causado</th>'
        '<th style="padding:6px 8px; text-align:center;">Cura</th>'
        '<th style="padding:6px 8px; text-align:center;">Escudo</th>'
        '<th style="padding:6px 8px; text-align:center;">Dano Recebido</th>'
        '</tr></thead>'
    )

    _html(f"""<div style="margin-top:6px; font-family:'Segoe UI', sans-serif;">
<div style="background:rgba(59, 130, 246, 0.12); border:1px solid rgba(59, 130, 246, 0.3); border-radius:6px 6px 0 0; padding:7px 12px; display:flex; justify-content:space-between; align-items:center;">
<div style="font-size:12.5px; font-weight:900; color:#3b82f6;">🔵 EQUIPE AZUL (VITÓRIA)</div>
<div style="font-size:11.5px; color:#F0E6D2; font-weight:700;">Abates: <span style="color:#3b82f6;">{abates_azul}</span> &nbsp;•&nbsp; Dano Total: <span style="color:#3b82f6;">{dano_tot_azul_fmt}</span></div>
</div>
<table style="width:100%; border-collapse:collapse; background:#07101E; font-size:12px;">{cabecalho_cols}<tbody>{_linhas_tabela_time(time_azul, "#3b82f6")}</tbody></table>
<div style="background:#091428; border-top:1px solid #1E2328; border-bottom:1px solid #1E2328; padding:8px 14px; margin:4px 0; display:flex; justify-content:space-around; font-size:12px; font-weight:800;">
<div style="color:#3b82f6;">🔵 AZUL: {abates_azul} Abates • {dano_tot_azul_fmt} Dano</div>
<div style="color:#A09B8C; font-weight:600;">VS</div>
<div style="color:#ef4444;">🔴 VERMELHO: {abates_verm} Abates • {dano_tot_verm_fmt} Dano</div>
</div>
<div style="background:rgba(239, 68, 68, 0.12); border:1px solid rgba(239, 68, 68, 0.3); padding:7px 12px; display:flex; justify-content:space-between; align-items:center;">
<div style="font-size:12.5px; font-weight:900; color:#ef4444;">🔴 EQUIPE VERMELHA (DERROTA)</div>
<div style="font-size:11.5px; color:#F0E6D2; font-weight:700;">Abates: <span style="color:#ef4444;">{abates_verm}</span> &nbsp;•&nbsp; Dano Total: <span style="color:#ef4444;">{dano_tot_verm_fmt}</span></div>
</div>
<table style="width:100%; border-collapse:collapse; background:#140A0F; font-size:12px; border-radius:0 0 6px 6px; overflow:hidden;">{cabecalho_cols}<tbody>{_linhas_tabela_time(time_vermelho, "#ef4444")}</tbody></table>
</div>""")


def _renderizar_aba_pontuacao_mvp(comb: dict, time_azul: list, time_vermelho: list, nome_usuario: str):
    dano_rec_map = _mapa_dano_recebido(pd.DataFrame(comb.get("eventos_json") or []))
    nocautes_json = comb.get("nocautes_json") or {}
    todos = sorted(time_azul + time_vermelho, key=lambda x: float(x.get("score_mvp", 0.0)), reverse=True)
    user_low = (nome_usuario or "").strip().lower()

    linhas_html = []
    for pos, p in enumerate(todos, start=1):
        p_nome = p.get("nome_personagem", "")
        is_u = p_nome.strip().lower() == user_low
        eh_azul = p.get("time_padronizado") == "Azul"

        if p.get("is_mvp"):
            selo = '<span style="background:#C8AA6E; color:#010A13; font-weight:800; font-size:10.5px; padding:2px 6px; border-radius:3px;">👑 MVP</span>'
        elif p.get("is_svp"):
            selo = '<span style="background:#A09B8C; color:#010A13; font-weight:800; font-size:10.5px; padding:2px 6px; border-radius:3px;">🛡️ SVP</span>'
        else:
            selo = f'<span style="font-weight:700; color:#A09B8C;">#{pos}</span>'

        sobreviveu = "Sim" if p_nome not in nocautes_json else f"KO (T{nocautes_json[p_nome]})"
        tag_voce = "<span style='color:#C8AA6E; font-size:10px;'> (Você)</span>" if is_u else ""

        linhas_html.append(
            f'<tr style="background:{"rgba(200, 170, 110, 0.09)" if is_u else "rgba(10, 20, 40, 0.35)"}; border-bottom:1px solid rgba(255,255,255,0.05); font-size:12px;">'
            f'<td style="padding:6px 10px; text-align:center;">{selo}</td>'
            f'<td style="padding:6px 10px; font-weight:700; color:{"#F0E6D2" if is_u else "#C8C5BD"};">'
            f'{p_nome}{tag_voce}<div style="font-size:10.5px; color:#A09B8C; font-weight:400;">{p.get("classe", "Desconhecida")}</div></td>'
            f'<td style="padding:6px 8px; text-align:center; font-weight:700; color:{"#3b82f6" if eh_azul else "#ef4444"};">{"Azul" if eh_azul else "Vermelho"}</td>'
            f'<td style="padding:6px 8px; text-align:right; font-weight:600; color:#F0E6D2;">{_fmt_num(p.get("dano"))}</td>'
            f'<td style="padding:6px 8px; text-align:right; font-weight:600; color:#0AC8B9;">{_fmt_num(p.get("cura"))}</td>'
            f'<td style="padding:6px 8px; text-align:right; font-weight:600; color:#C8AA6E;">{_fmt_num(p.get("armadura"))}</td>'
            f'<td style="padding:6px 8px; text-align:right; font-weight:600; color:#E84057;">{_fmt_num(dano_rec_map.get(p_nome, 0))}</td>'
            f'<td style="padding:6px 8px; text-align:center; font-size:11px; font-weight:700; color:{"#0AC8B9" if p_nome not in nocautes_json else "#E84057"};">{sobreviveu}</td>'
            f'<td style="padding:6px 10px; text-align:right; font-weight:900; font-size:13px; color:#F0E6D2;">{float(p.get("score_mvp", 0.0)):.2f}</td>'
            f'</tr>'
        )

    _html(f"""<div style="margin-top:6px; font-family:'Segoe UI', sans-serif;">
<table style="width:100%; border-collapse:collapse; background:#07101E; border-radius:6px; overflow:hidden;">
<thead>
<tr style="color:#A09B8C; font-size:10.5px; text-transform:uppercase; border-bottom:1px solid rgba(255,255,255,0.08); background:#091428;">
<th style="padding:7px 10px; text-align:center;">Rank</th>
<th style="padding:7px 10px; text-align:left;">Jogador</th>
<th style="padding:7px 10px; text-align:center;">Equipe</th>
<th style="padding:7px 8px; text-align:right;">Dano</th>
<th style="padding:7px 8px; text-align:right;">Cura</th>
<th style="padding:7px 8px; text-align:right;">Escudo</th>
<th style="padding:7px 8px; text-align:right;">Tank</th>
<th style="padding:7px 8px; text-align:center;">Sobrevivência</th>
<th style="padding:7px 10px; text-align:right;">Score TT</th>
</tr>
</thead>
<tbody>{''.join(linhas_html)}</tbody>
</table>
</div>""")


def _renderizar_aba_analise_equipe(comb: dict, time_azul: list, time_vermelho: list):
    dano_rec_map = _mapa_dano_recebido(pd.DataFrame(comb.get("eventos_json") or []))
    nocautes_json = comb.get("nocautes_json") or {}

    def _totais(equipe: list, oponentes: list) -> list:
        return [
            sum(1 for p in oponentes if p.get("nome_personagem") in nocautes_json),
            sum(int(p.get("armadura", 0)) for p in equipe),
            sum(int(p.get("cura", 0)) for p in equipe),
            sum(int(dano_rec_map.get(p.get("nome_personagem"), 0)) for p in equipe),
            sum(int(p.get("dano", 0)) for p in equipe),
        ]

    metricas = ["Abates", "Escudo", "Cura", "Dano Recebido", "Dano Causado"]
    vals_az = _totais(time_azul, time_vermelho)
    vals_vm = _totais(time_vermelho, time_azul)

    fig = go.Figure()
    for nome_serie, valores, cor in (
        ("Equipe Azul (Vitória)", vals_az, "#3b82f6"),
        ("Equipe Vermelha (Derrota)", vals_vm, "#ef4444"),
    ):
        fig.add_trace(go.Bar(
            y=metricas,
            x=valores,
            name=nome_serie,
            orientation="h",
            marker=dict(color=cor),
            text=[_fmt_num(v) for v in valores],
            textposition="auto",
        ))

    fig.update_layout(
        barmode="group",
        height=240,
        margin=dict(l=10, r=10, t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5, font=dict(color="#F0E6D2", size=11)),
        xaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.06)", tickfont=dict(color="#A09B8C")),
        yaxis=dict(tickfont=dict(color="#F0E6D2", size=11)),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def _renderizar_aba_timeline(comb: dict):
    eventos = comb.get("eventos_json") or []
    if not eventos:
        st.info("Nenhum evento detalhado salvo para esta partida.")
        return

    df = pd.DataFrame(eventos)
    if df.empty or "Turno" not in df.columns:
        st.info("Formato de eventos incompatível para exibição de linha do tempo.")
        return

    nocautes_json = comb.get("nocautes_json") or {}
    cards_turno = []
    for t in sorted(df["Turno"].unique()):
        df_t = df[df["Turno"] == t]
        dano_t_fmt = _fmt_num(df_t[df_t["Tipo"] == "Dano"]["Valor"].sum())
        cura_t_fmt = _fmt_num(df_t[df_t["Tipo"] == "Cura"]["Valor"].sum())
        kos_t = [p for p, turn in nocautes_json.items() if turn == t]

        hits = df_t[df_t["Tipo"] == "Dano"]
        hit_str = ""
        if not hits.empty:
            m_hit = hits.loc[hits["Valor"].idxmax()]
            hit_str = f"💥 <b>{m_hit['Atacante']}</b> causou <b>{_fmt_num(m_hit['Valor'])} PV</b> em {m_hit['Alvo']} ({m_hit.get('Magia', 'Ataque')})"

        curas = df_t[df_t["Tipo"] == "Cura"]
        cura_str = ""
        if not curas.empty and curas["Valor"].max() > 0:
            m_cura = curas.loc[curas["Valor"].idxmax()]
            cura_str = f"💚 <b>{m_cura['Atacante']}</b> curou <b>{_fmt_num(m_cura['Valor'])} PV</b> em {m_cura['Alvo']} ({m_cura.get('Magia', 'Cura')})"

        badges_ko = "".join(
            f'<span style="background:#3C161D; color:#E84057; font-weight:800; padding:1px 6px; border-radius:3px; margin-left:6px; font-size:10.5px;">💀 Nocaute: {k}</span>'
            for k in kos_t
        )
        cards_turno.append(
            f'<div style="background:#091428; border:1px solid #1E2328; border-radius:6px; padding:8px 12px; margin-bottom:6px; font-size:12px;">'
            f'<div style="display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid rgba(255,255,255,0.05); padding-bottom:4px; margin-bottom:5px;">'
            f'<div style="font-weight:800; color:#C8AA6E; font-size:12.5px;">Turno {t} {badges_ko}</div>'
            f'<div style="font-size:11px; color:#A09B8C;">Total: <span style="color:#F0E6D2; font-weight:700;">{dano_t_fmt}</span> Dano &nbsp;•&nbsp; <span style="color:#0AC8B9; font-weight:700;">{cura_t_fmt}</span> Cura</div>'
            f'</div>'
            f'<div style="font-size:11.5px; color:#C8C5BD; line-height:1.45;">'
            f'{"<div>" + hit_str + "</div>" if hit_str else ""}'
            f'{"<div>" + cura_str + "</div>" if cura_str else ""}'
            f'</div></div>'
        )

    _html(f'<div style="max-height:360px; overflow-y:auto; padding-right:4px;">{"".join(cards_turno)}</div>')


def _renderizar_detalhes_partida_expandida(
    reg: dict,
    comb: dict,
    user_session: dict,
    time_azul: list,
    time_vermelho: list,
    user_venceu: bool,
):
    st.html('<div class="opgg-expanded-panel">')

    is_ranked_pvm = bool(comb.get("is_ranked_pvm") or reg.get("_is_ranked_pvm") or False)
    adjusted_level = comb.get("adjusted_level") or reg.get("_adjusted_level")
    dungeon_name = str(comb.get("dungeon_name") or reg.get("_dungeon_name") or "").strip()
    match_id_alvo = str(comb.get("match_id") or reg.get("match_id") or comb.get("id") or "").strip()

    pills = []
    if is_ranked_pvm:
        pills.append('<span style="background:rgba(10,200,185,0.16); color:#0AC8B9; border:1px solid rgba(10,200,185,0.45); font-size:11px; font-weight:800; padding:2px 8px; border-radius:4px;">🏅 PvM Rankeado</span>')
        if adjusted_level:
            pills.append(f'<span style="background:rgba(200,170,110,0.14); color:#C8AA6E; border:1px solid rgba(200,170,110,0.4); font-size:11px; font-weight:700; padding:2px 8px; border-radius:4px;">⚖️ Nível Modulado: {int(adjusted_level)}</span>')
        if dungeon_name:
            pills.append(f'<span style="background:rgba(59,130,246,0.14); color:#93C5FD; border:1px solid rgba(59,130,246,0.35); font-size:11px; font-weight:600; padding:2px 8px; border-radius:4px;">🏰 {escape_html(dungeon_name)}</span>')

    if pills or match_id_alvo:
        col_pills, col_abrir = st.columns([4.3, 1.4], vertical_alignment="center")
        with col_pills:
            if pills:
                _html(f'<div style="display:flex; flex-wrap:wrap; gap:6px; margin-bottom:4px;">{"".join(pills)}</div>')
        with col_abrir:
            if match_id_alvo and st.button(
                "🔗 Abrir página do combate",
                key=f"perfil_auth_open_match_{match_id_alvo}_{reg.get('id', '')}",
                use_container_width=True,
            ):
                st.query_params.clear()
                st.query_params["match"] = match_id_alvo
                st.rerun()

    tab_placar, tab_visao, tab_mvp, tab_analise, tab_timeline = st.tabs([
        "Placar interativo",
        "Visão geral",
        "Pontuação MVP",
        "Análise de equipe",
        "Timeline",
    ])

    nome_u = reg.get("nome_personagem", "")
    participantes = [p for p in (time_azul + time_vermelho) if p.get("nome_personagem")]
    nomes = [p["nome_personagem"] for p in participantes]
    config_times = {p["nome_personagem"]: p.get("time_padronizado", "Azul") for p in participantes}
    config_classes = {p["nome_personagem"]: p.get("classe", "Desconhecida") for p in participantes}
    scores = {p["nome_personagem"]: float(p.get("score_mvp", 0)) for p in participantes}
    papeis = {p["nome_personagem"]: p.get("papel", "Destaque") for p in participantes}
    mvp = next((p["nome_personagem"] for p in participantes if p.get("is_mvp")), None)
    svp = next((p["nome_personagem"] for p in participantes if p.get("is_svp")), None)
    nocautes = comb.get("nocautes_json") or {}
    df_eventos = pd.DataFrame(comb.get("eventos_json") or [])

    with tab_placar:
        if df_eventos.empty:
            st.info("Esta partida não possui eventos detalhados para o placar interativo.")
        else:
            badges = calcular_badges_partida(df_eventos, nomes, config_times, config_classes, nocautes)
            renderizar_placar_interativo(
                df_eventos,
                nomes,
                config_times,
                config_classes,
                scores,
                papeis,
                mvp,
                svp,
                badges_jogadores=badges,
                pesos_mvp=DEFAULT_SCORE_TT_WEIGHTS,
                nocautes_turnos=nocautes,
                servidor=user_session.get("servidor", "Ogrest"),
            )

    with tab_visao:
        _renderizar_aba_visao_geral(comb, time_azul, time_vermelho, nome_u)

    with tab_mvp:
        _renderizar_aba_pontuacao_mvp(comb, time_azul, time_vermelho, nome_u)

    with tab_analise:
        _renderizar_aba_analise_equipe(comb, time_azul, time_vermelho)

    with tab_timeline:
        _renderizar_aba_timeline(comb)

    st.html('</div>')


def renderizar_perfil_pessoal_opgg(user_session: dict):
    css_opgg = """
    .opgg-card-compact {
        display: grid;
        grid-template-columns: 110px 185px 140px 1fr;
        align-items: center;
        gap: 12px;
        border: 1px solid #1E2328;
        border-radius: 6px;
        padding: 9px 14px;
        width: 100%;
        min-height: 72px;
        height: auto;
        box-sizing: border-box;
        transition: filter 0.12s ease;
    }
    .opgg-card-compact:hover { filter: brightness(1.12); }
    .opgg-b1 { display: flex; flex-direction: column; justify-content: center; }
    .opgg-b2 { display: flex; align-items: center; gap: 10px; overflow: hidden; }
    .opgg-b3 { display: flex; flex-direction: column; justify-content: center; text-align: center; }
    .opgg-b4 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; min-width: 0; overflow: visible; }
    .opgg-expanded-panel {
        background: #050D1A;
        border: 1px solid #1E2328;
        border-top: none;
        border-radius: 0 0 8px 8px;
        padding: 10px 14px;
        margin-top: -6px;
        margin-bottom: 12px;
    }
    div[data-testid="stButton"]:has(button[key*="btn_toggle_"]) button {
        height: 72px !important;
        background: #091428 !important;
        border: 1px solid #1E2328 !important;
        color: #C8AA6E !important;
        font-size: 18px !important;
        font-weight: 800 !important;
        border-radius: 6px !important;
        padding: 0 !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
    }
    div[data-testid="stButton"]:has(button[key*="btn_toggle_"]) button:hover {
        border-color: #C8AA6E !important;
        background: #0A1932 !important;
    }
    """
    st.html(f"<style>{_limpar_html(css_opgg)}</style>")

    personagens_conta = user_session.get("personagens") or []
    prefixo_email = (user_session.get("email") or "").split("@")[0].strip().lower()
    nick_raw = (user_session.get("nickname_wakfu") or "").strip()

    if nick_raw and nick_raw.lower() != prefixo_email:
        nick_plat = nick_raw
    elif personagens_conta and personagens_conta[0].get("nome"):
        nick_plat = personagens_conta[0]["nome"]
    else:
        nick_plat = nick_raw or "Jogador"

    tag_ankama_raw = (user_session.get("ankama_tag") or "").strip() if user_session.get("ankama_tag_publica", True) else ""
    if "#" in tag_ankama_raw:
        n_acc, num_acc = tag_ankama_raw.split("#", 1)
        tag_formatada = f"{n_acc.strip()} #{num_acc.strip()}"
    else:
        tag_formatada = tag_ankama_raw

    servidor = user_session.get("servidor", "Ogrest")
    classe_principal = personagens_conta[0]["classe"] if personagens_conta else "Desconhecida"
    nivel_principal = personagens_conta[0].get("nivel", "") if personagens_conta else ""

    uid = user_session.get("id") or user_session.get("user_id")
    filtro_modo_atual = st.session_state.get("opgg_filtro_modo", "🌐 Todas")
    chave_paginacao = f"historico_visivel_{uid}_{filtro_modo_atual}"
    limite_visivel = int(st.session_state.setdefault(chave_paginacao, 10))
    nomes_proprios = {
        str(p.get("nome", "")).strip() for p in personagens_conta if p.get("nome")
    }
    if user_session.get("nickname_wakfu"):
        nomes_proprios.add(str(user_session["nickname_wakfu"]).strip())

    limite_historico = max(15, limite_visivel + 5)
    historico_bruto = carregar_historico_usuario(uid, limite=limite_historico, nomes_personagens=sorted(nomes_proprios))
    historico_todas = filtrar_historico_perfil(historico_bruto, nomes_proprios, "🌐 Todas", somente_ranked_pvm=True)
    dados_badges = carregar_badges_e_elos_perfil(uid, historico=historico_todas, sincronizar=True)
    badges_cabecalho_html = renderizar_badges_cabecalho_html(
        dados_badges["badges_permanentes"],
        dados_badges["elo_atual"],
        dados_badges["historico_temporadas"],
    )

    col_head_info, col_head_btn = st.columns([4.1, 1.2])
    with col_head_info:
        avatar_html = _avatar_classe_html(
            classe_principal, 74, borda="2px solid #C8AA6E", raio="14px", fallback_emoji="⚔️"
        )
        badge_nvl = (
            f'<div style="background:#1E2328;color:#C8AA6E;font-size:11px;font-weight:700;'
            f'text-align:center;border-radius:8px;padding:1px 6px;margin-top:-10px;border:1px solid #C8AA6E;">'
            f'Nvl {nivel_principal}</div>'
            if nivel_principal else ""
        )
        tag_sub_html = f'<span style="color:#3b82f6;font-weight:700;font-size:14px;">{tag_formatada}</span> • ' if tag_formatada else ""

        _html(
            f'<div style="display:flex; align-items:center; gap:18px; background:linear-gradient(135deg,#0A1428 0%,#091428 100%); '
            f'border:1px solid #3C3C41; border-left:4px solid #C8AA6E; border-radius:10px; padding:16px 20px;">'
            f'<div style="display:flex; flex-direction:column; align-items:center;">{avatar_html}{badge_nvl}</div>'
            f'<div><div style="font-size:26px; font-weight:800; color:#F0E6D2; line-height:1.15;">{nick_plat}</div>'
            f'<div style="margin-top:4px; color:#A09B8C; font-size:13px;">{tag_sub_html}'
            f'Servidor <b style="color:#F0E6D2;">{servidor}</b> • '
            f'ELO PvP <b style="color:#C8AA6E;">{user_session.get("elo_pvp", 1000)}</b></div>'
            f'{badges_cabecalho_html}'
            f'</div></div>'
        )

    with col_head_btn:
        st.write("")
        if st.button("🔄 Atualizar Histórico", use_container_width=True, help="Recarrega suas partidas mais recentes"):
            st.session_state["combates_sincronizados_sessao"] = set()
            st.toast("Histórico atualizado!", icon="✅")
            st.rerun()

    st.write("")
    with st.container(border=True):
        renderizar_busca_publica(key_prefix="perfil", servidor_padrao=servidor)
    st.write("")

    filtro_modo = st.radio(
        "Filtrar Histórico:",
        ["🌐 Todas", "⚔️ PvP", "🐉 PvM"],
        horizontal=True,
        label_visibility="collapsed",
        key="opgg_filtro_modo",
    )

    chave_paginacao = f"historico_visivel_{uid}_{filtro_modo}"
    limite_visivel = int(st.session_state.setdefault(chave_paginacao, 10))
    historico = filtrar_historico_perfil(historico_bruto, nomes_proprios, filtro_modo, somente_ranked_pvm=True)

    classes_disponiveis = sorted({str(reg.get("classe") or "Desconhecida") for reg in historico}, key=str.casefold)
    classe_selecionada = st.selectbox("Classe", ["Todas"] + classes_disponiveis, key=f"opgg_filtro_classe_{uid}")
    if classe_selecionada != "Todas":
        historico = [reg for reg in historico if str(reg.get("classe") or "Desconhecida") == classe_selecionada]

    st.divider()
    col_esq, col_dir = st.columns([1.15, 2.55])

    with col_esq:
        _html(renderizar_progresso_elo_html(dados_badges["elo_atual"]))
        st.markdown("#### 🏆 Ranking da Conta (MVP / SVP)")
        stats_por_char = {}
        for reg in historico:
            comb = reg.get("combates")
            if not isinstance(comb, dict) or not comb:
                continue
            if str(comb.get("modo") or "").strip().casefold() == "pvm" and not bool(comb.get("is_ranked_pvm", False)):
                continue
            nome_p = reg.get("nome_personagem", "Desconhecido")
            st_c = stats_por_char.setdefault(nome_p, {
                "nome": nome_p,
                "classe": reg.get("classe", "Desconhecida"),
                "nivel": 0,
                "jogos": 0,
                "vitorias": 0,
                "mvps": 0,
                "svps": 0,
                "soma_score": 0.0,
            })
            st_c["jogos"] += 1
            if comb.get("time_vencedor") and reg.get("time") == comb.get("time_vencedor"):
                st_c["vitorias"] += 1
            st_c["mvps"] += int(bool(reg.get("is_mvp")))
            st_c["svps"] += int(bool(reg.get("is_svp")))
            st_c["soma_score"] += float(reg.get("score_mvp", 0.0))

        ranking_chars = sorted(
            stats_por_char.values(),
            key=lambda x: (
                x["mvps"] + x["svps"],
                x["mvps"],
                (x["soma_score"] / x["jogos"]) if x["jogos"] > 0 else 0.0,
                x["nivel"],
            ),
            reverse=True,
        )

        mostrar_todos = bool(st.session_state.setdefault("ver_todos_chars_ranking", False))
        if not ranking_chars:
            st.info("Nenhum personagem encontrado nas partidas rankeadas ainda.")
        else:
            for pos, ch in enumerate(ranking_chars if mostrar_todos else ranking_chars[:5], start=1):
                ic_b64 = carregar_icone_local(ch["classe"])
                img_tag = (
                    f'<img src="{ic_b64}" width="38" height="38" style="border-radius:50%;border:1px solid #C8AA6E;">'
                    if ic_b64 else '<span style="font-size:22px;">🛡️</span>'
                )
                jogos = ch["jogos"]
                wr_c = round((ch["vitorias"] / jogos) * 100) if jogos > 0 else 0
                media_sc = (ch["soma_score"] / jogos) if jogos > 0 else 0.0
                taxa_destaque = round(((ch["mvps"] + ch["svps"]) / jogos) * 100) if jogos > 0 else 0
                cor_pos = "#C8AA6E" if pos == 1 else ("#3b82f6" if pos == 2 else "#A09B8C")
                nivel_str = f" • Nvl {ch['nivel']}" if ch["nivel"] else ""

                _html(
                    f'<div style="display:flex; align-items:center; justify-content:space-between; '
                    f'background:#091428; border:1px solid #1E2328; border-radius:8px; padding:9px 12px; margin-bottom:8px;">'
                    f'<div style="display:flex; align-items:center; gap:10px;">'
                    f'<span style="font-weight:800; color:{cor_pos}; font-size:14px; width:22px;">#{pos}</span>{img_tag}'
                    f'<div><div style="font-weight:700; color:#F0E6D2; font-size:13.5px;">{ch["nome"]}</div>'
                    f'<div style="font-size:11px; color:#A09B8C;">{ch["classe"]}{nivel_str} • {jogos}J ({wr_c}% WR)</div></div></div>'
                    f'<div style="text-align:right;">'
                    f'<div style="font-size:12px; font-weight:800; color:#C8AA6E;">👑 {ch["mvps"]} MVP • 🛡️ {ch["svps"]} SVP</div>'
                    f'<div style="font-size:11px; color:#3b82f6;">{taxa_destaque}% Destaque • {media_sc:.0f} pts</div>'
                    f'</div></div>'
                )

            if len(ranking_chars) > 5:
                rotulo_btn = "🔼 Mostrar menos" if mostrar_todos else f"🔽 Ver mais (+{len(ranking_chars) - 5})"
                if st.button(rotulo_btn, key="btn_ver_mais_ranking", use_container_width=True):
                    st.session_state["ver_todos_chars_ranking"] = not mostrar_todos
                    st.rerun()

        st.markdown("#### Maestria por Classe")
        maestria = calcular_maestria_classes(historico)
        if maestria:
            linhas_maestria = []
            for stats in maestria:
                icone = carregar_icone_local(stats["classe"])
                imagem = f'<img src="{icone}" width="17" height="17" style="border-radius:50%;vertical-align:middle;margin-right:5px;">' if icone else ""
                linhas_maestria.append(
                    f'<tr><td style="padding:5px 2px;white-space:nowrap;">{imagem}{escape_html(stats["classe"])}</td>'
                    f'<td style="text-align:right;padding:5px 2px;">{stats["partidas"]}</td>'
                    f'<td style="text-align:right;padding:5px 2px;">{stats["win_rate"]:.0f}%</td>'
                    f'<td style="text-align:right;padding:5px 2px;">{stats["score_tt_medio"]:.1f}</td></tr>'
                )
            _html(
                '<table style="width:100%;border-collapse:collapse;font-size:10.5px;color:#C8C5BD;">'
                '<thead><tr style="color:#A09B8C;border-bottom:1px solid #1E2328;">'
                '<th style="text-align:left;padding:4px 2px;">Classe</th><th style="text-align:right;padding:4px 2px;">J</th>'
                '<th style="text-align:right;padding:4px 2px;">WR</th><th style="text-align:right;padding:4px 2px;">TT</th>'
                '</tr></thead><tbody>' + "".join(linhas_maestria) + '</tbody></table>'
            )
            st.markdown("#### Jogou recentemente com")
            for aliado in calcular_aliados_frequentes(historico, limite=5):
                href = f'?player={quote(aliado["nome"], safe="")}&amp;server={quote(str(servidor), safe="")}'
                _html(
                    f'<div style="display:flex;justify-content:space-between;gap:6px;padding:5px 1px;border-bottom:1px solid #1E2328;font-size:10.5px;">'
                    f'<a href="{href}" style="color:#F0E6D2;text-decoration:none;font-weight:700;">{escape_html(aliado["nome"])}</a>'
                    f'<span style="color:#A09B8C;white-space:nowrap;">{aliado["partidas_juntos"]}J · {aliado["win_rate"]:.0f}% WR</span></div>'
                )

    with col_dir:
        if not historico:
            st.info(
                f"Nenhuma partida rankeada salva encontrada para o filtro **{filtro_modo}**. "
                "As partidas detectadas no seu log são salvas automaticamente!"
            )
            if len(historico_bruto) >= limite_historico and st.button(
                "Carregar mais 5 partidas", key=f"carregar_mais_historico_{uid}_{filtro_modo}"
            ):
                st.session_state[chave_paginacao] += 5
                st.rerun()
            return

        total_j = len(historico)
        vitorias = sum(
            1 for r in historico
            if (r.get("combates") or {}).get("time_vencedor") and r.get("time") == (r.get("combates") or {}).get("time_vencedor")
        )
        derrotas = total_j - vitorias
        mvps = sum(1 for r in historico if r.get("is_mvp"))
        svps = sum(1 for r in historico if r.get("is_svp"))
        media_dano = sum(int(r.get("dano", 0)) for r in historico) / total_j
        media_cura = sum(int(r.get("cura", 0)) for r in historico) / total_j
        media_score = sum(float(r.get("score_mvp", 0.0)) for r in historico) / total_j

        st.markdown("#### 📊 Desempenho Recente & Radar de Atributos")
        c_donut, c_kpis, c_radar = st.columns([1.15, 1.15, 1.6])
        with c_donut:
            st.caption(f"**{total_j}J {vitorias}V {derrotas}D**")
            st.plotly_chart(_gerar_grafico_rosca_recente(vitorias, derrotas, mvps, svps), use_container_width=True, config={"displayModeBar": False})
        with c_kpis:
            taxa_mvp_svp = round(((mvps + svps) / total_j) * 100)
            _html(
                f'<div style="background:#091428; border:1px solid #1E2328; border-radius:8px; padding:12px; margin-top:18px;">'
                f'<div style="font-size:11px; color:#A09B8C;">TAXA MVP / SVP</div>'
                f'<div style="font-size:20px; font-weight:800; color:#C8AA6E;">{taxa_mvp_svp}%</div>'
                f'<div style="font-size:11.5px; color:#F0E6D2; margin-top:6px;">'
                f'💥 Dano Médio: <b>{_fmt_num(media_dano)}</b><br>'
                f'💚 Cura Média: <b>{_fmt_num(media_cura)}</b><br>'
                f'⭐ Score TT: <b>{media_score:.1f} pts</b>'
                f'</div></div>'
            )
        with c_radar:
            st.plotly_chart(_gerar_grafico_teia_perfil(historico), use_container_width=True, config={"displayModeBar": False})

        st.divider()
        st.markdown(f"#### 📜 Histórico de Partidas ({len(historico)})")
        exibidos = min(limite_visivel, len(historico))
        st.caption(f"Exibindo {exibidos} de {len(historico)} partidas. Clique na seta ⌄ para expandir os detalhes.")

        for idx, reg in enumerate(historico[:exibidos]):
            comb = reg.get("combates") or {}
            match_id = comb.get("id") or reg.get("combate_id") or str(reg.get("id")) or f"m_{idx}"
            lista_parts = comb.get("combate_participantes") or []
            nome_char_user = reg.get("nome_personagem", "")

            time_azul, time_vermelho, user_venceu = _padronizar_equipes(comb, lista_parts, nome_char_user)
            state_key = f"match_open_{match_id}"
            is_open = st.session_state.get(state_key, False)

            c_card, c_arrow = st.columns([11.3, 0.7], vertical_alignment="center")
            with c_card:
                _html(_gerar_html_card_fechado(reg, comb, user_venceu, time_azul, time_vermelho, nome_char_user))
            with c_arrow:
                st.write("")
                if st.button("⌃" if is_open else "⌄", key=f"btn_toggle_{match_id}_{idx}", use_container_width=True, help="Expandir / Recolher detalhes"):
                    st.session_state[state_key] = not is_open
                    st.rerun()

            if is_open:
                _renderizar_detalhes_partida_expandida(reg, comb, user_session, time_azul, time_vermelho, user_venceu)

            st.write("")

        if (exibidos < len(historico) or len(historico_bruto) >= limite_historico) and st.button(
            "Carregar mais 5 partidas", key=f"carregar_mais_historico_{uid}_{filtro_modo}"
        ):
            st.session_state[chave_paginacao] += 5
            st.rerun()