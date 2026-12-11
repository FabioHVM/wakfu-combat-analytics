"""Componentes HTML, avatares, CTAs e navegação compartilhados entre as views públicas e de perfil."""

from html import escape

import streamlit as st
import streamlit.components.v1 as components

from services.changelog_data import tem_novidades_recentes
from services.companion_download import carregar_companion_agent, obter_url_download_companion
from services.icon_cache import carregar_icone_local, obter_icone_neutro_b64


def limpar_html(html: str) -> str:
    return "\n".join(linha.strip() for linha in html.strip().splitlines() if linha.strip())


def render_html(conteudo: str) -> None:
    limpo = limpar_html(conteudo)
    if hasattr(st, "html"):
        st.html(limpo)
    else:
        st.markdown(limpo, unsafe_allow_html=True)


def fmt_num(valor) -> str:
    return f"{int(valor or 0):,}".replace(",", ".")


def navegar_query(params: dict | None = None, pagina: str | None = None) -> None:
    st.query_params.clear()
    for chave, valor in (params or {}).items():
        st.query_params[chave] = valor
    if pagina is not None:
        st.session_state["pagina_atual"] = pagina
    st.rerun()


def avatar_classe_html(
    classe: str,
    tamanho: int,
    *,
    borda: str = "",
    raio: str = "50%",
    estilo_extra: str = "",
    fallback_emoji: str = "",
) -> str:
    icone = carregar_icone_local(classe or "Desconhecida")
    borda_css = f"border:{borda};" if borda else ""
    if icone or not fallback_emoji:
        src = icone or obter_icone_neutro_b64()
        return (
            f'<img src="{src}" width="{tamanho}" height="{tamanho}" alt="Ícone de classe" '
            f'style="border-radius:{raio};{borda_css}object-fit:cover;flex-shrink:0;{estilo_extra}">'
        )
    return (
        f'<div style="width:{tamanho}px;height:{tamanho}px;border-radius:{raio};{borda_css}'
        f'background:#010A13;display:flex;align-items:center;justify-content:center;'
        f'font-size:{max(14, tamanho // 2)}px;flex-shrink:0;{estilo_extra}">{fallback_emoji}</div>'
    )


def formatar_badges_ranked_pvm(
    *,
    is_ranked_pvm: bool,
    stasis_level=None,
    adjusted_level=None,
    dungeon_name: str = "",
    rotulo_nivel: str = "Nív.",
    font_size: str = "10.5px",
    padding: str = "2px 7px",
) -> str:
    if not is_ranked_pvm:
        return ""

    base = f"display:inline-block;font-size:{font_size};padding:{padding};border-radius:4px;"
    pills = [
        f'<span style="{base}background:rgba(10,200,185,0.16);color:#0AC8B9;'
        f'border:1px solid rgba(10,200,185,0.45);font-weight:800;">🏅 PvM Rankeado</span>'
    ]
    if stasis_level:
        pills.append(
            f'<span style="{base}background:rgba(168,85,247,0.14);color:#C084FC;'
            f'border:1px solid rgba(168,85,247,0.4);font-weight:700;">⚡ Estase {int(stasis_level)}</span>'
        )
    if adjusted_level:
        pills.append(
            f'<span style="{base}background:rgba(200,170,110,0.14);color:#C8AA6E;'
            f'border:1px solid rgba(200,170,110,0.4);font-weight:700;">⚖️ {rotulo_nivel} {int(adjusted_level)}</span>'
        )
    dg = str(dungeon_name or "").strip()
    if dg:
        pills.append(
            f'<span style="{base}background:rgba(59,130,246,0.14);color:#93C5FD;'
            f'border:1px solid rgba(59,130,246,0.35);font-weight:600;">🏰 {escape(dg)}</span>'
        )
    return " ".join(pills)


def renderizar_cta_companion(rotulo: str = "⬇️ Baixar WakfuCombatSync.exe (Windows)") -> None:
    url = obter_url_download_companion()
    if url:
        st.link_button(rotulo, url, type="primary", use_container_width=True)
        return

    agente = carregar_companion_agent()
    if agente:
        st.download_button(
            rotulo,
            data=agente,
            file_name="WakfuCombatSync.exe",
            mime="application/vnd.microsoft.portable-executable",
            type="primary",
            use_container_width=True,
        )
    else:
        st.button("⬇️ Instalador indisponível neste servidor", disabled=True, use_container_width=True)


def renderizar_botao_copiar_link(rotulo: str, height: int = 58) -> None:
    label = escape(rotulo, quote=True)
    components.html(
        f"""
        <button onclick="copyPublicUrl()" style="background:#0b7775;color:#fff;border:0;border-radius:6px;padding:9px 14px;font-weight:700;cursor:pointer;width:100%;">
          {label}
        </button>
        <div id="copy-status" style="margin-top:4px;text-align:center;color:#0AC8B9;font:11.5px sans-serif"></div>
        <script>
          async function copyPublicUrl() {{
            const url = window.parent.location.href;
            try {{
              await window.parent.navigator.clipboard.writeText(url);
              document.getElementById('copy-status').textContent = 'Link copiado!';
            }} catch (error) {{
              const field = window.parent.document.createElement('textarea');
              field.value = url;
              window.parent.document.body.appendChild(field);
              field.select();
              window.parent.document.execCommand('copy');
              field.remove();
              document.getElementById('copy-status').textContent = 'Link copiado!';
            }}
          }}
        </script>
        """,
        height=height,
    )


def renderizar_barra_topo_destaque(pagina_atual: str = "inicio") -> None:
    """Faixa superior em destaque com marca e menu de navegação (Novidades + Rankings)."""
    pagina_norm = str(pagina_atual or "inicio").strip().lower()
    tem_new = tem_novidades_recentes()

    balao_new = (
        '<span class="tt-new-balloon" title="Novas atualizações disponíveis!">NEW</span>'
        if tem_new else ""
    )

    estilo_novidades = (
        "background:rgba(10,200,185,0.22);border:1px solid #0AC8B9;color:#FFFFFF;"
        if pagina_norm == "novidades" else
        "background:rgba(10,200,185,0.10);border:1px solid rgba(10,200,185,0.45);color:#0AC8B9;"
    )
    estilo_rankings = (
        "background:rgba(200,170,110,0.22);border:1px solid #C8AA6E;color:#FFFFFF;"
        if pagina_norm == "rankings" else
        "background:rgba(200,170,110,0.08);border:1px solid rgba(200,170,110,0.35);color:#F0E6D2;"
    )

    render_html(f"""
    <style>
    @keyframes ttNewFloat {{
        0%, 100% {{ transform: translateY(0px) scale(1); box-shadow: 0 0 0 0 rgba(10, 200, 185, 0.70); }}
        50% {{ transform: translateY(-2px) scale(1.06); box-shadow: 0 0 10px 3px rgba(10, 200, 185, 0.35); }}
    }}
    .tt-new-balloon {{
        display: inline-flex;
        align-items: center;
        justify-content: center;
        background: linear-gradient(135deg, #0AC8B9 0%, #3b82f6 100%);
        color: #010A13;
        font-size: 9.5px;
        font-weight: 900;
        letter-spacing: 0.6px;
        padding: 1px 6px;
        border-radius: 999px;
        margin-left: 6px;
        text-transform: uppercase;
        animation: ttNewFloat 1.8s ease-in-out infinite;
    }}
    .tt-new-pill {{
        animation: ttNewFloat 2.2s ease-in-out infinite;
    }}
    .tt-top-nav-link {{
        display: inline-flex;
        align-items: center;
        text-decoration: none !important;
        font-size: 12.5px;
        font-weight: 700;
        padding: 6px 12px;
        border-radius: 7px;
        transition: all 0.15s ease;
        white-space: nowrap;
    }}
    .tt-top-nav-link:hover {{
        filter: brightness(1.18);
        transform: translateY(-1px);
    }}
    .tt-top-nav-soon {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        font-size: 12px;
        font-weight: 600;
        color: #78716C;
        background: rgba(255,255,255,0.03);
        border: 1px solid #1E2328;
        padding: 6px 11px;
        border-radius: 7px;
        cursor: not-allowed;
        white-space: nowrap;
    }}
    .tt-soon-tag {{
        font-size: 9px;
        font-weight: 800;
        color: #C8AA6E;
        background: rgba(200,170,110,0.14);
        border: 1px solid rgba(200,170,110,0.35);
        padding: 1px 5px;
        border-radius: 4px;
        text-transform: uppercase;
    }}
    </style>

    <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;
    background:linear-gradient(90deg,#091428 0%,#0D1B36 55%,#091428 100%);
    border:1px solid #1E2328;border-bottom:2px solid #C8AA6E;border-radius:10px;
    padding:11px 18px;margin-bottom:14px;">
        <a href="?" target="_self" style="text-decoration:none;display:inline-flex;align-items:center;gap:9px;">
            <span style="font-size:20px;">⚔️</span>
            <span style="font-size:19px;font-weight:900;color:#F0E6D2;letter-spacing:0.2px;">
                Wakfu Combat Analytics · <span style="color:#C8AA6E;">Versão Alfa</span>
            </span>
        </a>

        <nav aria-label="Menu principal" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <a href="?page=novidades" target="_self" class="tt-top-nav-link" style="{estilo_novidades}">
                ✨ Novidades {balao_new}
            </a>
            <a href="?page=rankings" target="_self" class="tt-top-nav-link" style="{estilo_rankings}">
                🏆 Ranking
            </a>
            <span class="tt-top-nav-soon" title="Disponível em breve na próxima atualização">
                🎭 Ranking de Classes <span class="tt-soon-tag">Em breve</span>
            </span>
            <span class="tt-top-nav-soon" title="Disponível em breve na próxima atualização">
                🏰 Calabouços <span class="tt-soon-tag">Em breve</span>
            </span>
        </nav>
    </div>
    """)