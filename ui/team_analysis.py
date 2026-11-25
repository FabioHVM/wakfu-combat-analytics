import streamlit as st
from config.constants import CLASSES_WAKFU
from services.icon_cache import carregar_icone_local
from services.statistics import soma_jogador, formatar_milhar_py

def renderizar_analise_equipes(
    df, participantes, config_times, config_classes,
    scores_mvp, mvp_jogador, svp_jogador
):
    dano_causado = soma_jogador(df, "Dano", "Atacante", participantes)
    dano_sofrido = soma_jogador(df, "Dano", "Alvo", participantes)
    cura_feita = soma_jogador(df, "Cura", "Atacante", participantes)
    papm_gerado = soma_jogador(df, "PA_PM_Gerado", "Atacante", participantes)
    papm_concedido = soma_jogador(df, "PA_PM_Concedido", "Atacante", participantes)
    papm_ganho_total = {p: papm_gerado[p] + papm_concedido[p] for p in participantes}
    papm_removido = soma_jogador(df, "PA_PM_Perdido", "Atacante", participantes)
    res_removida = soma_jogador(df, "RES_Removida", "Atacante", participantes)

    blocos = [
        {"titulo": "🏆 Pontuação Geral de Impacto (MVP & SVP)", "dados": scores_mvp, "is_mvp": True},
        {"titulo": "Dano Causado", "dados": dano_causado, "is_mvp": False},
        {"titulo": "Dano Sofrido", "dados": dano_sofrido, "is_mvp": False},
        {"titulo": "Curas Realizadas", "dados": cura_feita, "is_mvp": False},
        {"titulo": "PA/PM Ganho", "dados": papm_ganho_total, "is_mvp": False},
        {"titulo": "PA/PM Removido", "dados": papm_removido, "is_mvp": False},
        {"titulo": "RES Removida", "dados": res_removida, "is_mvp": False},
    ]

    azuis = sorted(
        [p for p in participantes if config_times.get(p) == "Azul"],
        key=lambda x: scores_mvp.get(x, 0),
        reverse=True
    )
    vermelhos = sorted(
        [p for p in participantes if config_times.get(p) == "Vermelho"],
        key=lambda x: scores_mvp.get(x, 0),
        reverse=True
    )

    def avatar_html(jogador, cor_borda):
        cls = config_classes.get(jogador, "Desconhecida")
        icone = carregar_icone_local(cls)
        if icone:
            return f'<img src="{icone}" class="opgg-avatar" title="{jogador} ({cls})" style="border: 1px solid {cor_borda};">'
        emoji = CLASSES_WAKFU.get(cls, "❓")
        return f'<div class="opgg-avatar" title="{jogador} ({cls})" style="border: 1px solid {cor_borda};">{emoji}</div>'

    def badge_jogador_html(jogador):
        if jogador == mvp_jogador:
            return f'<span class="opgg-player-name-tag"><span class="opgg-badge-mvp">👑 MVP</span>{jogador}</span>'
        if jogador == svp_jogador:
            return f'<span class="opgg-player-name-tag"><span class="opgg-badge-svp">🛡️ SVP</span>{jogador}</span>'
        return f'<span class="opgg-player-name-tag">{jogador}</span>'

    cards_html = []

    for bloco in blocos:
        mapa = bloco["dados"]
        is_mvp = bloco["is_mvp"]
        max_indiv = max(mapa.values()) if mapa else 0
        max_indiv = max(max_indiv, 0.01 if is_mvp else 1)

        tot_azul = sum(mapa.get(p, 0) for p in azuis)
        tot_vermelho = sum(mapa.get(p, 0) for p in vermelhos)
        soma_geral = tot_azul + tot_vermelho

        if soma_geral > 0:
            pct_azul = tot_azul / soma_geral
            pct_verm = tot_vermelho / soma_geral
        else:
            pct_azul = 0.5
            pct_verm = 0.5

        tamanho_svg = 116 if is_mvp else 96
        centro = tamanho_svg / 2
        raio = 46 if is_mvp else 38
        espessura = 12 if is_mvp else 10
        circunferencia = 2 * 3.14159265 * raio

        dash_azul = pct_azul * circunferencia
        dash_verm = pct_verm * circunferencia

        def formatar_valor_bloco(v):
            return f"{v:.2f}".replace(".", ",") + " pts" if is_mvp else formatar_milhar_py(v)

        linhas_azul = []
        for p in azuis:
            val = mapa.get(p, 0)
            largura = max((val / max_indiv) * 100, 3) if val > 0 else 0
            label_esq = badge_jogador_html(p) if is_mvp else ""
            linhas_azul.append(
                f'<div class="opgg-player-row">{avatar_html(p, "#0AC8B9")}'
                f'<div class="opgg-bar-bg"><div class="opgg-bar-fill-azul" style="width: {largura:.1f}%;"></div>'
                f'{label_esq}<span class="opgg-bar-val">{formatar_valor_bloco(val)}</span></div></div>'
            )

        linhas_verm = []
        for p in vermelhos:
            val = mapa.get(p, 0)
            largura = max((val / max_indiv) * 100, 3) if val > 0 else 0
            label_esq = badge_jogador_html(p) if is_mvp else ""
            linhas_verm.append(
                f'<div class="opgg-player-row">{avatar_html(p, "#E84057")}'
                f'<div class="opgg-bar-bg"><div class="opgg-bar-fill-vermelho" style="width: {largura:.1f}%;"></div>'
                f'{label_esq}<span class="opgg-bar-val">{formatar_valor_bloco(val)}</span></div></div>'
            )

        tot_azul_str = f"{tot_azul:.1f}%".replace(".", ",") if is_mvp else formatar_milhar_py(tot_azul)
        tot_verm_str = f"{tot_vermelho:.1f}%".replace(".", ",") if is_mvp else formatar_milhar_py(tot_vermelho)

        donut_svg = f"""
        <div class="opgg-donut-wrap" style="width:{tamanho_svg}px; height:{tamanho_svg}px;">
            <svg width="{tamanho_svg}" height="{tamanho_svg}" viewBox="0 0 {tamanho_svg} {tamanho_svg}" style="transform: rotate(-90deg);">
                <circle cx="{centro}" cy="{centro}" r="{raio}" fill="transparent" stroke="#1E2328" stroke-width="{espessura}" />
                <circle cx="{centro}" cy="{centro}" r="{raio}" fill="transparent" stroke="#E84057" stroke-width="{espessura}"
                        stroke-dasharray="{dash_verm:.2f} {circunferencia:.2f}" stroke-dashoffset="0" />
                <circle cx="{centro}" cy="{centro}" r="{raio}" fill="transparent" stroke="#0AC8B9" stroke-width="{espessura}"
                        stroke-dasharray="{dash_azul:.2f} {circunferencia:.2f}" stroke-dashoffset="-{dash_verm:.2f}" />
            </svg>
            <div class="opgg-donut-center" style="font-size:{'13px' if is_mvp else '12px'};">
                <span class="opgg-tot-azul">{tot_azul_str}</span>
                <div class="opgg-tot-divider"></div>
                <span class="opgg-tot-vermelho">{tot_verm_str}</span>
            </div>
        </div>
        """

        classe_card = "opgg-card opgg-card-hero" if is_mvp else "opgg-card"
        cards_html.append(
            f'<div class="{classe_card}"><div class="opgg-card-title">{bloco["titulo"]}</div>'
            f'<div class="opgg-body"><div class="opgg-team-col">{"".join(linhas_azul)}</div>'
            f'{donut_svg}<div class="opgg-team-col">{"".join(linhas_verm)}</div></div></div>'
        )

    html_final = f"""
    <div class="opgg-container">
        <div class="opgg-legend">
            <div class="opgg-legend-item"><span class="opgg-dot" style="background:#0AC8B9;"></span>Equipe Azul</div>
            <div class="opgg-legend-item"><span class="opgg-dot" style="background:#E84057;"></span>Equipe Vermelha</div>
        </div>
        <div class="opgg-grid">{"".join(cards_html)}</div>
    </div>
    """
    st.markdown(html_final, unsafe_allow_html=True)