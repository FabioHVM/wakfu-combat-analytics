import streamlit.components.v1 as components
from config.constants import CLASSES_WAKFU
from services.icon_cache import ler_css, carregar_icone_local, obter_icone_magia_b64
from services.statistics import soma_jogador, formatar_milhar_py

def renderizar_card_exportacao(
    combate_titulo, df, participantes, config_times, config_classes,
    scores_mvp, detalhes_papel, mvp_jogador, svp_jogador, time_vencedor,
    badges_jogadores=None
):
    badges_jogadores = badges_jogadores or {}
    df_danos = df[df["Tipo"] == "Dano"]
    df_curas = df[df["Tipo"] == "Cura"]

    dano_causado = soma_jogador(df, "Dano", "Atacante", participantes)
    dano_sofrido = soma_jogador(df, "Dano", "Alvo", participantes)
    cura_feita = soma_jogador(df, "Cura", "Atacante", participantes)
    papm_ganho = {
        p: soma_jogador(df, "PA_PM_Gerado", "Atacante", participantes)[p] +
           soma_jogador(df, "PA_PM_Concedido", "Atacante", participantes)[p]
        for p in participantes
    }
    papm_rem = soma_jogador(df, "PA_PM_Perdido", "Atacante", participantes)

    max_dano = max(max(dano_causado.values()) if dano_causado else 1, 1)
    max_cura = max(max(cura_feita.values()) if cura_feita else 1, 1)
    total_turnos = int(df["Turno"].max()) if not df.empty else 1

    if time_vencedor == "Azul":
        badge_azul = '<span class="mc-result-badge mc-win">🏆 VITÓRIA</span>'
        badge_verm = '<span class="mc-result-badge mc-loss">DERROTA</span>'
    elif time_vencedor == "Vermelho":
        badge_azul = '<span class="mc-result-badge mc-loss">DERROTA</span>'
        badge_verm = '<span class="mc-result-badge mc-win">🏆 VITÓRIA</span>'
    else:
        badge_azul = '<span class="mc-result-badge mc-loss">EQUIPE AZUL</span>'
        badge_verm = '<span class="mc-result-badge mc-loss">EQUIPE VERMELHA</span>'

    if not df_danos.empty:
        mh = df_danos.loc[df_danos["Valor"].idxmax()]
        ico_mh = obter_icone_magia_b64(mh["Magia"])
        img_mh = f'<img src="{ico_mh}" class="mc-hl-icon">' if ico_mh else '<div class="mc-hl-icon">💥</div>'
        val_mh = f"{formatar_milhar_py(mh['Valor'])} PV"
        sub_mh = f"{mh['Atacante']} • {mh['Magia']} (T{mh['Turno']})"
    else:
        img_mh, val_mh, sub_mh = '<div class="mc-hl-icon">💥</div>', "0 PV", "Sem registro"

    if not df_curas.empty:
        mc = df_curas.loc[df_curas["Valor"].idxmax()]
        ico_mc = obter_icone_magia_b64(mc["Magia"])
        img_mc = f'<img src="{ico_mc}" class="mc-hl-icon">' if ico_mc else '<div class="mc-hl-icon">💚</div>'
        val_mc = f"+{formatar_milhar_py(mc['Valor'])} PV"
        sub_mc = f"{mc['Atacante']} • {mc['Magia']} (T{mc['Turno']})"
    else:
        img_mc, val_mc, sub_mc = '<div class="mc-hl-icon">💚</div>', "+0 PV", "Sem registro"

    if mvp_jogador:
        cls_mvp = config_classes.get(mvp_jogador, "Desconhecida")
        ico_mvp = carregar_icone_local(cls_mvp)
        img_mvp = f'<img src="{ico_mvp}" class="mc-hl-icon">' if ico_mvp else '<div class="mc-hl-icon">👑</div>'
        pts_mvp = f"{scores_mvp.get(mvp_jogador, 0):.2f}".replace(".", ",")
        val_mvp = f"👑 {mvp_jogador}"
        sub_mvp = f"{pts_mvp} pts • {cls_mvp} ({detalhes_papel.get(mvp_jogador, '')})"
    else:
        img_mvp, val_mvp, sub_mvp = '<div class="mc-hl-icon">👑</div>', "N/A", ""

    jogadores_ordenados = sorted(
        participantes,
        key=lambda x: (
            0 if x == mvp_jogador else (1 if x == svp_jogador else 2),
            -scores_mvp.get(x, 0)
        )
    )
    linhas_html = []

    for p in jogadores_ordenados:
        time = config_times.get(p, "Azul")
        is_azul = time == "Azul"
        cor_time = "#0AC8B9" if is_azul else "#E84057"
        cls = config_classes.get(p, "Desconhecida")
        ico_cls = carregar_icone_local(cls)
        emoji_cls = CLASSES_WAKFU.get(cls, "❓")

        avatar_td = (
            f'<img src="{ico_cls}" class="mc-p-avatar" style="border: 2px solid {cor_time};">'
            if ico_cls
            else f'<div class="mc-p-avatar" style="border: 2px solid {cor_time};">{emoji_cls}</div>'
        )

        badge_premio = ""
        if p == mvp_jogador:
            badge_premio = ' <span class="opgg-badge-mvp">👑 MVP</span>'
        elif p == svp_jogador:
            badge_premio = ' <span class="opgg-badge-svp">🛡️ SVP</span>'

        lista_badges = badges_jogadores.get(p, [])
        badges_card_html = ""
        if lista_badges:
            pills = "".join(
                f'<span style="font-size:9px; font-weight:bold; padding:1px 5px; border-radius:4px; '
                f'color:{b["cor"]}; border:1px solid {b["cor"]}; background:rgba(1,10,19,0.8);">{b["icone"]} {b["titulo"]}</span>'
                for b in lista_badges
            )
            badges_card_html = f'<div style="display:flex; gap:4px; flex-wrap:wrap; margin-top:3px;">{pills}</div>'

        d_caus, d_sofr, c_feit = dano_causado[p], dano_sofrido[p], cura_feita[p]
        pct_dano = max((d_caus / max_dano) * 100, 4) if d_caus > 0 else 0
        pct_cura = max((c_feit / max_cura) * 100, 4) if c_feit > 0 else 0
        pts_fmt = f"{scores_mvp.get(p, 0):.2f}".replace(".", ",")

        linhas_html.append(
            f'<tr><td><div class="mc-player-cell">{avatar_td}'
            f'<div><div><b>{p}</b>{badge_premio}</div>'
            f'<div style="font-size:11px; color:#A09B8C;">{cls} • <span style="color:{cor_time};">Time {time}</span></div>'
            f'{badges_card_html}</div></div></td>'
            f'<td class="num"><b>{formatar_milhar_py(d_caus)}</b><div class="mc-mini-bar-wrap"><div class="mc-mini-bar-fill" style="width:{pct_dano:.0f}%; background:#E84057;"></div></div></td>'
            f'<td class="num" style="color:#A09B8C;">{formatar_milhar_py(d_sofr)}</td>'
            f'<td class="num"><b style="color:#0AC8B9;">{formatar_milhar_py(c_feit)}</b><div class="mc-mini-bar-wrap"><div class="mc-mini-bar-fill" style="width:{pct_cura:.0f}%; background:#0AC8B9;"></div></div></td>'
            f'<td class="num" style="font-size:12px;"><span style="color:#0AC8B9;">+{papm_ganho[p]}</span> / <span style="color:#E84057;">-{papm_rem[p]}</span></td>'
            f'<td class="num"><b style="color:#C8AA6E; font-size:14px;">{pts_fmt}</b><div style="font-size:10px; color:#A09B8C;">{detalhes_papel.get(p, "")}</div></td></tr>'
        )

    css_app = ler_css("estilo_app.css")
    altura_card = max(490, len(participantes) * 68 + 350)

    html_export = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ margin: 0; padding: 12px; background: transparent; }}
            {css_app}
            .btn-download {{
                display: block; margin: 0 auto 16px auto;
                background: linear-gradient(180deg, #1E282D 0%, #091428 100%);
                color: #C8AA6E; border: 1px solid #C8AA6E;
                padding: 10px 22px; border-radius: 8px;
                font-size: 13px; font-weight: bold; cursor: pointer;
                transition: all 0.2s ease;
            }}
            .btn-download:hover {{ background: #C8AA6E; color: #010A13; }}
        </style>
        <script src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js"></script>
    </head>
    <body>
        <button class="btn-download" onclick="baixarImagem()">📸 Baixar Card em PNG para Discord</button>
        <div class="match-card" id="card-captura">
            <div class="mc-banner">
                <div class="mc-team-side"><span class="mc-team-name" style="color:#0AC8B9;">EQUIPE AZUL</span>{badge_azul}</div>
                <div class="mc-center-vs"><div class="mc-vs-title">WAKFU PVP</div><div class="mc-vs-meta">{combate_titulo.split('—')[0].strip()} • {total_turnos} Turnos</div></div>
                <div class="mc-team-side right"><span class="mc-team-name" style="color:#E84057;">EQUIPE VERMELHA</span>{badge_verm}</div>
            </div>
            <div class="mc-highlights">
                <div class="mc-hl-card">{img_mh}<div><div class="mc-hl-label">💥 Maior Golpe</div><div class="mc-hl-main">{val_mh}</div><div class="mc-hl-sub">{sub_mh}</div></div></div>
                <div class="mc-hl-card">{img_mc}<div><div class="mc-hl-label">💚 Maior Cura</div><div class="mc-hl-main">{val_mc}</div><div class="mc-hl-sub">{sub_mc}</div></div></div>
                <div class="mc-hl-card gold">{img_mvp}<div><div class="mc-hl-label">🏆 MVP da Partida</div><div class="mc-hl-main" style="color:#C8AA6E;">{val_mvp}</div><div class="mc-hl-sub">{sub_mvp}</div></div></div>
            </div>
            <table class="mc-table">
                <thead><tr><th>Jogador / Classe</th><th class="num">Dano</th><th class="num">Sofrido</th><th class="num">Curas</th><th class="num">PA/PM</th><th class="num">Impacto</th></tr></thead>
                <tbody>{"".join(linhas_html)}</tbody>
            </table>
            <div class="mc-footer"><span>Relatório Oficial de Combate • Wakfu PvP</span><span>🛡️ SVP: {svp_jogador if svp_jogador else '—'}</span></div>
        </div>
        <script>
            function baixarImagem() {{
                html2canvas(document.getElementById("card-captura"), {{ backgroundColor: "#010A13", scale: 2 }}).then(canvas => {{
                    const link = document.createElement("a");
                    link.download = "resumo_combate_wakfu.png";
                    link.href = canvas.toDataURL("image/png");
                    link.click();
                }});
            }}
        </script>
    </body>
    </html>
    """
    components.html(html_export, height=altura_card)