import plotly.graph_objects as go
import streamlit as st
from services.icon_cache import obter_icone_magia_b64
from services.statistics import formatar_milhar_py
from services.timeline import (
    calcular_serie_turnos,
    extrair_momentos_chave,
    extrair_eventos_detalhados_turno
)


def renderizar_linha_do_tempo(
    df, participantes, config_times, nocautes_turnos, nocauteados, pesos_mvp
):
    if df.empty:
        st.info("Sem eventos suficientes para montar a linha do tempo.")
        return

    col_graf, col_marcos = st.columns([1.35, 1], gap="large")

    with col_graf:
        aba_tl = st.radio(
            "Métrica da Linha do Tempo:",
            ["Ranking MVP", "Dano", "Curas", "Armadura", "PA/PM Ganho", "PA/PM Removido", "RES Removida"],
            horizontal=True,
            label_visibility="collapsed",
            key="radio_aba_timeline"
        )

        is_mvp_tl = aba_tl == "Ranking MVP"
        df_tl = calcular_serie_turnos(df, aba_tl, participantes, nocauteados, pesos_mvp)

        fig = go.Figure()
        for p in participantes:
            df_p = df_tl[df_tl["Jogador"] == p].sort_values("Turno")
            is_azul = config_times.get(p) == "Azul"
            cor_linha = "#0AC8B9" if is_azul else "#E84057"
            cor_fill = "rgba(10, 200, 185, 0.14)" if is_azul else "rgba(232, 64, 87, 0.14)"

            fig.add_trace(go.Scatter(
                x=df_p["Turno"],
                y=df_p["Valor"],
                name=p,
                mode="lines+markers",
                line=dict(color=cor_linha, width=3, shape="linear"),
                marker=dict(size=8, color="#010A13", line=dict(color=cor_linha, width=2.5)),
                fill="tozeroy",
                fillcolor=cor_fill,
                hovertemplate=(
                    f"<b>{p}</b>: %{{y:.2f}} pts<extra></extra>"
                    if is_mvp_tl
                    else f"<b>{p}</b>: %{{y:,.0f}}<extra></extra>"
                )
            ))

        fig.update_layout(
            plot_bgcolor="#010A13",
            paper_bgcolor="#010A13",
            height=360,
            font=dict(color="#F0E6D2", family="Segoe UI"),
            hovermode="x unified",
            hoverlabel=dict(bgcolor="#091428", bordercolor="#C8AA6E", font=dict(color="#F0E6D2", size=12)),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title=None),
            margin=dict(l=16, r=16, t=36, b=16),
            xaxis=dict(
                tickmode="linear", dtick=1, tickprefix="T",
                gridcolor="rgba(30, 35, 40, 0.6)", zeroline=False, title=None
            ),
            yaxis=dict(
                gridcolor="rgba(30, 35, 40, 0.6)", zeroline=False,
                title="Impacto (pts)" if is_mvp_tl else aba_tl,
                range=[0, 108] if is_mvp_tl else None
            )
        )
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    with col_marcos:
        momentos = extrair_momentos_chave(df, participantes, config_times, nocautes_turnos)
        if not momentos:
            st.info("Nenhum marco crítico destacado neste combate.")
        else:
            itens_html = []
            for m in momentos:
                ico_b64 = obter_icone_magia_b64(m["magia"]) if m["magia"] else None
                icone_html = f'<img src="{ico_b64}" class="tl-icon">' if ico_b64 else f'<div class="tl-icon">{m["emoji"]}</div>'
                itens_html.append(
                    f'<div class="tl-item {m["time"]}">'
                    f'<div class="tl-turn-badge">T{m["turno"]}</div>'
                    f'{icone_html}'
                    f'<div class="tl-content">'
                    f'<div class="tl-headline">{m["tag"]}{m["titulo"]}</div>'
                    f'<div class="tl-sub">{m["sub"]}</div>'
                    f'</div></div>'
                )

            st.markdown(f'<div class="timeline-feed-container">{"".join(itens_html)}</div>', unsafe_allow_html=True)

    # Inspetor Detalhado por Turno (Passo 4)
    turnos_disponiveis = sorted([int(t) for t in df["Turno"].unique()])
    if turnos_disponiveis:
        st.markdown("---")
        col_sel, col_resumo = st.columns([1, 2.4], gap="medium")

        with col_sel:
            turno_escolhido = st.selectbox(
                "🔍 Inspecionar Turno Específico:",
                options=turnos_disponiveis,
                index=len(turnos_disponiveis) - 1,
                format_func=lambda t: f"Turno {t} (T{t})",
                key="select_inspetor_turno"
            )

        detalhes_t = extrair_eventos_detalhados_turno(
            df, turno_escolhido, participantes, config_times, nocautes_turnos
        )

        with col_resumo:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("⚔️ Dano no T" + str(turno_escolhido), formatar_milhar_py(detalhes_t["dano"]))
            m2.metric("💚 Curas no T" + str(turno_escolhido), f"+{formatar_milhar_py(detalhes_t['cura'])}")
            m3.metric("🛡️ Armadura no T" + str(turno_escolhido), f"+{formatar_milhar_py(detalhes_t['armadura'])}")
            m4.metric("⏳ Controle no T" + str(turno_escolhido), f"-{detalhes_t['controle']} PA/PM")

        acoes = detalhes_t["acoes"]
        if not acoes:
            st.caption(f"Nenhuma ação relevante registrada no Turno {turno_escolhido}.")
        else:
            cards_acoes = []
            for ac in acoes:
                ico_b64 = obter_icone_magia_b64(ac["magia"]) if ac["magia"] else None
                icone_html = f'<img src="{ico_b64}" class="tl-icon">' if ico_b64 else f'<div class="tl-icon">{ac["emoji"]}</div>'
                cards_acoes.append(
                    f'<div class="tl-item {ac["time"]}">'
                    f'<div class="tl-turn-badge">T{turno_escolhido}</div>'
                    f'{icone_html}'
                    f'<div class="tl-content">'
                    f'<div class="tl-headline">{ac["texto"]}</div>'
                    f'<div class="tl-sub">{ac["sub"]}</div>'
                    f'</div></div>'
                )
            st.markdown(
                f'<div class="timeline-feed-container" style="max-height:280px;">{"".join(cards_acoes)}</div>',
                unsafe_allow_html=True
            )