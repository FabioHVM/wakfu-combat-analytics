"""Página dedicada de Novidades & Patch Notes (estilo Mobalytics) e resumo para a Home."""

from html import escape

import streamlit as st

from services.changelog_data import CHANGELOG_ENTRIES, obter_novidades
from ui.shared_ui import navegar_query, render_html, renderizar_cta_companion

_PILL_NEW_STYLE = (
    "display:inline-flex;align-items:center;background:linear-gradient(135deg,#0AC8B9 0%,#3b82f6 100%);"
    "color:#010A13;font-size:10px;font-weight:900;padding:2px 7px;border-radius:999px;letter-spacing:0.5px;"
)


def _renderizar_card_mudanca_mobalytics(item: dict):
    titulo = escape(str(item.get("titulo") or ""))
    versao = escape(str(item.get("versao") or ""))
    categoria = escape(str(item.get("categoria") or ""))
    tipo_badge = escape(str(item.get("tipo_badge") or "ATUALIZAÇÃO"))
    cor_badge = escape(str(item.get("cor_badge") or "#0AC8B9"))
    resumo = escape(str(item.get("resumo") or ""))
    is_new = bool(item.get("is_new"))

    pill_new = (
        f'<span class="tt-new-pill" style="{_PILL_NEW_STYLE}margin-left:4px;">NEW</span>'
        if is_new else ""
    )

    itens_antes = "".join(
        f'<li style="margin-bottom:6px;color:#E2D9D9;line-height:1.45;">{escape(str(linha))}</li>'
        for linha in (item.get("antes") or [])
    )
    itens_hoje = "".join(
        f'<li style="margin-bottom:6px;color:#F0E6D2;line-height:1.45;">{escape(str(linha))}</li>'
        for linha in (item.get("hoje") or [])
    )

    render_html(f"""
    <div style="background:linear-gradient(135deg,#0A1428 0%,#07101E 100%);
    border:1px solid #1E2328;border-left:4px solid {cor_badge};border-radius:10px;
    padding:18px 20px;margin-bottom:16px;box-shadow:0 4px 16px rgba(0,0,0,0.25);">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                <span style="background:rgba(10,200,185,0.14);color:{cor_badge};border:1px solid {cor_badge};
                font-size:10.5px;font-weight:800;padding:2px 8px;border-radius:4px;letter-spacing:0.4px;">
                    {tipo_badge}
                </span>
                <span style="background:#010A13;color:#C8AA6E;border:1px solid #3C3C41;
                font-size:11px;font-weight:700;padding:2px 8px;border-radius:4px;">
                    {categoria}
                </span>
                {pill_new}
            </div>
            <span style="font-size:11.5px;color:#A09B8C;font-weight:600;">🗓️ {versao}</span>
        </div>

        <div style="font-size:19px;font-weight:800;color:#F0E6D2;margin-bottom:6px;line-height:1.3;">
            {titulo}
        </div>
        <div style="font-size:13px;color:#C8C5BD;margin-bottom:14px;line-height:1.5;">
            {resumo}
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px;">
            <div style="background:rgba(239,68,68,0.07);border:1px solid rgba(239,68,68,0.32);
            border-radius:8px;padding:12px 14px;">
                <div style="font-size:11px;font-weight:900;color:#F87171;text-transform:uppercase;
                letter-spacing:0.5px;margin-bottom:8px;">
                    ❌ Antes / O que mudou
                </div>
                <ul style="margin:0;padding-left:18px;font-size:12.5px;">
                    {itens_antes}
                </ul>
            </div>

            <div style="background:rgba(10,200,185,0.08);border:1px solid rgba(10,200,185,0.38);
            border-radius:8px;padding:12px 14px;">
                <div style="font-size:11px;font-weight:900;color:#0AC8B9;text-transform:uppercase;
                letter-spacing:0.5px;margin-bottom:8px;">
                    ✅ Como está hoje em dia
                </div>
                <ul style="margin:0;padding-left:18px;font-size:12.5px;">
                    {itens_hoje}
                </ul>
            </div>
        </div>
    </div>
    """)


def renderizar_resumo_novidades_home():
    """Bloco compacto na Home logo abaixo de Partidas Recentes e Rankings."""
    st.divider()

    col_tit, col_cta = st.columns([4.1, 1.3], vertical_alignment="center")
    with col_tit:
        render_html(f"""
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <span style="font-size:20px;font-weight:800;color:#F0E6D2;">
                ✨ Novidades &amp; Mudanças da Ferramenta
            </span>
            <span class="tt-new-pill" style="{_PILL_NEW_STYLE}">NEW</span>
        </div>
        <div style="font-size:12.5px;color:#A09B8C;margin-top:2px;">
            Resumo rápido do que mudou recentemente no sistema de elos, telemetria e perfis.
        </div>
        """)
    with col_cta:
        if st.button(
            "Ver mais detalhes ↗",
            key="home_btn_ver_novidades",
            type="primary",
            use_container_width=True,
        ):
            navegar_query({"page": "novidades"}, pagina="novidades")

    destaques = CHANGELOG_ENTRIES[:2]
    cols = st.columns(len(destaques), gap="medium")
    for idx, item in enumerate(destaques):
        with cols[idx]:
            antes_resumo = escape(str((item.get("antes") or [""])[0]))
            hoje_resumo = escape(str((item.get("hoje") or [""])[0]))
            cor = escape(str(item.get("cor_badge") or "#0AC8B9"))
            badge_new = (
                f'<span class="tt-new-pill" style="{_PILL_NEW_STYLE}">NEW</span>'
                if item.get("is_new") else ""
            )

            render_html(f"""
            <div style="background:#091428;border:1px solid #1E2328;border-left:4px solid {cor};
            border-radius:8px;padding:13px 15px;height:100%;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:6px;">
                    <span style="font-size:10px;font-weight:800;color:{cor};text-transform:uppercase;">
                        {escape(str(item.get("tipo_badge") or ""))}
                    </span>
                    <div style="display:flex;align-items:center;gap:6px;">
                        {badge_new}
                        <span style="font-size:10.5px;color:#A09B8C;">{escape(str(item.get("data") or ""))}</span>
                    </div>
                </div>
                <div style="font-size:14.5px;font-weight:800;color:#F0E6D2;margin-bottom:8px;line-height:1.3;">
                    {escape(str(item.get("titulo") or ""))}
                </div>
                <div style="font-size:11.5px;color:#F87171;margin-bottom:5px;line-height:1.4;">
                    <b>Antes:</b> <span style="color:#C8C5BD;">{antes_resumo}</span>
                </div>
                <div style="font-size:11.5px;color:#0AC8B9;line-height:1.4;">
                    <b>Hoje:</b> <span style="color:#F0E6D2;">{hoje_resumo}</span>
                </div>
            </div>
            """)


def renderizar_pagina_novidades():
    """Página completa de Novidades & Patch Notes no estilo Mobalytics."""
    from ui.public_view import renderizar_rodape_publico

    col_head, col_back = st.columns([4.4, 1.1], vertical_alignment="center")
    with col_head:
        render_html(f"""
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
            <span style="font-size:28px;font-weight:900;color:#F0E6D2;">
                ✨ Novidades &amp; Mudanças do Sistema
            </span>
            <span class="tt-new-pill" style="{_PILL_NEW_STYLE}">TEMPORADA 0 · BETA</span>
        </div>
        <div style="font-size:13.5px;color:#A09B8C;margin-top:4px;">
            Acompanhe de forma clara tudo o que foi alterado na ferramenta, nos Elos PvM e no Companion Agent.
        </div>
        """)
    with col_back:
        if st.button("← Voltar ao Início", key="novidades_btn_voltar", use_container_width=True):
            navegar_query(pagina="inicio")

    st.write("")

    categorias = ["Todas"] + list(dict.fromkeys(str(i["categoria"]) for i in CHANGELOG_ENTRIES))
    col_filtro, col_sync = st.columns([3.4, 1.6], vertical_alignment="center")
    with col_filtro:
        cat_selecionada = st.radio(
            "Filtrar por área:",
            categorias,
            horizontal=True,
            key="changelog_filtro_categoria",
        )
    with col_sync:
        renderizar_cta_companion("⬇️ Baixar WakfuCombatSync.exe")

    st.divider()

    itens = obter_novidades(cat_selecionada)
    st.caption(f"Exibindo {len(itens)} registro(s) de atualização.")
    for item in itens:
        _renderizar_card_mudanca_mobalytics(item)

    renderizar_rodape_publico()