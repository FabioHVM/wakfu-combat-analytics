"""Views públicas do Wakfu Combat Analytics: Home, Busca, Perfil Público e Relatório."""

from html import escape
from typing import Dict, List
from urllib.parse import quote

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from analytics.competitive_meta import MIN_PARTIDAS_RANKING
from analytics.event_normalizer import normalizar_eventos
from analytics.match_insights import generate_match_insights
from config.constants import MAX_PLAYERS_PER_TEAM, SERVIDORES_DISPONIVEIS, SERVIDORES_EM_BREVE
from services.badges import calcular_badges_partida
from services.class_detector import (
    classificar_tipo_combate,
    deduzir_vencedor_por_eliminacao,
    inferir_classes_por_eventos,
    times_padrao_pvm,
)
from services.companion_download import carregar_companion_agent, obter_url_download_companion
from services.database import (
    buscar_partidas_publicas,
    buscar_perfis_publicos,
    carregar_historico_publico,
    carregar_partida_publica,
    carregar_perfil_publico,
)
from services.icon_cache import carregar_icone_local, obter_icone_neutro_b64
from services.mvp import calcular_pontuacao_mvp, identificar_mvp_e_svp
from services.profile_badges import (
    carregar_badges_e_elos_perfil,
    renderizar_badges_cabecalho_html,
    renderizar_progresso_elo_html,
)
from services.profile_history import (
    calcular_aliados_frequentes,
    calcular_maestria_classes,
    resultado_partida_perfil,
)
from services.score_tt import DEFAULT_SCORE_TT_WEIGHTS, SCORE_TT_VERSION
from ui.placar import renderizar_placar_interativo
from ui.rankings_view import renderizar_painel_rankings_e_meta
from ui.team_analysis import renderizar_analise_equipes
from ui.timeline_view import renderizar_linha_do_tempo


# ---------------------------------------------------------------------------
# Helpers de HTML, avatares e navegação
# ---------------------------------------------------------------------------

def _html_publico(conteudo: str):
    limpo = "\n".join(linha.strip() for linha in conteudo.strip().splitlines() if linha.strip())
    if hasattr(st, "html"):
        st.html(limpo)
    else:
        st.markdown(limpo, unsafe_allow_html=True)


def _formatar_timestamp(valor) -> str:
    texto = str(valor or "")[:16].replace("T", " ").strip()
    return texto or "Recente"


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


def _formatar_badges_ranked_pvm(partida: dict) -> str:
    if not bool(partida.get("is_ranked_pvm", False)):
        return ""
    pills = [
        '<span style="display:inline-block;background:rgba(10,200,185,0.16);color:#0AC8B9;'
        'border:1px solid rgba(10,200,185,0.45);font-size:10.5px;font-weight:800;padding:2px 7px;border-radius:4px;">🏅 PvM Rankeado</span>'
    ]
    if partida.get("adjusted_level"):
        pills.append(
            f'<span style="display:inline-block;background:rgba(200,170,110,0.14);color:#C8AA6E;'
            f'border:1px solid rgba(200,170,110,0.4);font-size:10.5px;font-weight:700;padding:2px 7px;border-radius:4px;">'
            f'⚖️ Nív. {int(partida["adjusted_level"])}</span>'
        )
    dungeon_name = str(partida.get("dungeon_name") or "").strip()
    if dungeon_name:
        pills.append(
            f'<span style="display:inline-block;background:rgba(59,130,246,0.14);color:#93C5FD;'
            f'border:1px solid rgba(59,130,246,0.35);font-size:10.5px;font-weight:600;padding:2px 7px;border-radius:4px;">'
            f'🏰 {escape(dungeon_name)}</span>'
        )
    return " ".join(pills)


def _abrir_match(match_id: str):
    st.query_params.clear()
    st.query_params["match"] = match_id
    st.rerun()


def _abrir_perfil(nome: str, servidor: str):
    st.query_params.clear()
    st.query_params["player"] = nome
    st.query_params["server"] = servidor
    st.rerun()


def _link_perfil_participante(nome: str, servidor: str) -> str:
    return f"?player={quote(nome, safe='')}&amp;server={quote(servidor, safe='')}"


def _renderizar_cta_companion(rotulo: str = "⬇️ Baixar WakfuCombatSync.exe (Windows)"):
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


def _renderizar_botao_copiar_link(rotulo: str):
    label = escape(rotulo, quote=True)
    components.html(
        f"""
        <button onclick="copyPublicUrl()" style="background:#0b7775;color:#fff;border:0;border-radius:4px;padding:9px 13px;font-weight:700;cursor:pointer;">
          {label}
        </button>
        <span id="copy-status" style="margin-left:8px;color:#0b7775;font:12px sans-serif"></span>
        <script>
          async function copyPublicUrl() {{
            const url = window.parent.location.href;
            try {{
              await window.parent.navigator.clipboard.writeText(url);
              document.getElementById('copy-status').textContent = 'Link copiado';
            }} catch (error) {{
              const field = window.parent.document.createElement('textarea');
              field.value = url;
              window.parent.document.body.appendChild(field);
              field.select();
              window.parent.document.execCommand('copy');
              field.remove();
              document.getElementById('copy-status').textContent = 'Link copiado';
            }}
          }}
        </script>
        """,
        height=42,
    )


# ---------------------------------------------------------------------------
# Normalização de partidas públicas
# ---------------------------------------------------------------------------

def _normalizar_partida_para_exibicao(partida: dict) -> dict:
    jogadores = [dict(p) for p in (partida.get("participants") or [])]
    classes_json = partida.get("classes_json") or {}
    classes = {
        str(p.get("character_name")): str(
            classes_json.get(p["character_name"], p.get("class_name") or "Desconhecida") or "Desconhecida"
        )
        for p in jogadores
        if p.get("character_name")
    }

    eventos = normalizar_eventos(partida.get("telemetry_json"), jogadores)
    classes = inferir_classes_por_eventos(classes, eventos)
    participantes = list(classes)
    tipo = classificar_tipo_combate(classes, partida.get("match_type"))
    partida["_is_mob_comum_ignorado"] = tipo == "Ignorado"
    partida["_is_unranked_pvm_ignorado"] = tipo == "PvM" and not bool(partida.get("is_ranked_pvm", False))

    if tipo in {"PvM", "Ignorado"}:
        times = times_padrao_pvm(participantes, classes, eventos)
        partida["match_type"] = "PvM"
    else:
        times = {str(p.get("character_name") or ""): str(p.get("team") or "Azul") for p in jogadores}

    for jogador in jogadores:
        nome = str(jogador.get("character_name") or "")
        jogador["class_name"] = classes.get(nome, "Desconhecida")
        jogador["team"] = times.get(nome, jogador.get("team") or "Azul")

    vencedor = deduzir_vencedor_por_eliminacao(
        participantes,
        times,
        partida.get("knockouts_json") or {},
        partida.get("winner_team"),
    )
    if vencedor:
        partida["winner_team"] = vencedor

    partida["participants"] = jogadores
    partida["classes_json"] = classes
    return partida


def _filtrar_partidas_publicas_visiveis(partidas: list) -> list:
    visiveis = []
    for partida in partidas:
        normalizada = _normalizar_partida_para_exibicao(dict(partida))
        if not normalizada.get("_is_mob_comum_ignorado") and not normalizada.get("_is_unranked_pvm_ignorado"):
            visiveis.append(normalizada)
    return visiveis


# ---------------------------------------------------------------------------
# Cards de busca e feed público
# ---------------------------------------------------------------------------

def _renderizar_card_perfil_busca(perfil: dict, indice: int, key_prefix: str, servidor_padrao: str):
    chars = perfil.get("personagens") or []
    nomes = ", ".join(str(c.get("nome", "")) for c in chars if c.get("nome")) or "Sem personagens listados"
    nome_exibir = str(perfil.get("nickname_wakfu") or nomes.split(",")[0] or "Jogador")
    servidor_exibir = str(perfil.get("servidor") or servidor_padrao or "Ogrest")
    elo = perfil.get("elo_pvp", 1000)
    classe_principal = chars[0].get("classe", "Desconhecida") if chars else "Desconhecida"

    avatar_html = _avatar_classe_html(
        classe_principal, 48, borda="2px solid #C8AA6E", raio="10px", fallback_emoji="⚔️"
    )
    chips_chars = [
        f'<span style="display:inline-flex;align-items:center;gap:4px;background:#010A13;border:1px solid #1E2328;'
        f'border-radius:5px;padding:2px 7px;font-size:11px;color:#F0E6D2;">'
        f'{_avatar_classe_html(c.get("classe", "Desconhecida"), 14, estilo_extra="vertical-align:middle;")} '
        f'{escape(str(c.get("nome", "")))}</span>'
        for c in chars[:6]
    ]
    if len(chars) > 6:
        chips_chars.append(f'<span style="font-size:11px;color:#A09B8C;">+{len(chars) - 6}</span>')
    chips_html = "".join(chips_chars) or f'<span style="font-size:11.5px;color:#A09B8C;">{escape(nomes)}</span>'

    badge_conta = (
        '<span style="background:rgba(59,130,246,0.16);color:#60A5FA;border:1px solid rgba(59,130,246,0.4);'
        'font-size:10px;font-weight:700;padding:1px 6px;border-radius:4px;">Conta Registrada</span>'
        if perfil.get("is_registrado", True) else
        '<span style="background:rgba(200,170,110,0.12);color:#C8AA6E;border:1px solid rgba(200,170,110,0.35);'
        'font-size:10px;font-weight:700;padding:1px 6px;border-radius:4px;">Histórico Global</span>'
    )

    c_card, c_btn = st.columns([5.2, 1], vertical_alignment="center")
    with c_card:
        _html_publico(f"""
        <div style="display:flex;align-items:center;gap:14px;background:linear-gradient(135deg,#0A1428 0%,#091428 100%);
        border:1px solid #1E2328;border-left:4px solid #C8AA6E;border-radius:8px;padding:11px 14px;">
            {avatar_html}
            <div style="min-width:0;flex:1;">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span style="font-size:16px;font-weight:800;color:#F0E6D2;">{escape(nome_exibir)}</span>
                    {badge_conta}
                    <span style="font-size:12px;color:#A09B8C;">{escape(servidor_exibir)} • ELO PvP <b style="color:#C8AA6E;">{elo}</b></span>
                </div>
                <div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:6px;">{chips_html}</div>
            </div>
        </div>
        """)
    with c_btn:
        if st.button("Ver Perfil", key=f"{key_prefix}_search_profile_{indice}_{perfil.get('id')}", use_container_width=True):
            _abrir_perfil(nome_exibir, servidor_exibir)


def _renderizar_cartao_partida(partida: dict, indice: int, key_prefix: str = "public"):
    partida = _normalizar_partida_para_exibicao(partida)
    jogadores = partida.get("participants") or []
    azuis = [p for p in jogadores if p.get("team") == "Azul"]
    vermelhos = [p for p in jogadores if p.get("team") == "Vermelho"]

    estilos_vencedor = {
        "Azul": ("#3b82f6", "rgba(59, 130, 246, 0.08)", "AZUL VENCEU"),
        "Vermelho": ("#ef4444", "rgba(239, 68, 68, 0.08)", "VERMELHO VENCEU"),
    }
    cor_status, bg_card, txt_vencedor = estilos_vencedor.get(
        partida.get("winner_team") or "", ("#C8AA6E", "rgba(200, 170, 110, 0.06)", "INDEFINIDO")
    )

    ranked_info_html = ""
    if bool(partida.get("is_ranked_pvm", False)):
        lvl_str = f" • Nív. {int(partida['adjusted_level'])}" if partida.get("adjusted_level") else ""
        dungeon_name = str(partida.get("dungeon_name") or "").strip()
        dg_str = (
            f"<div style='font-size:10px;color:#93C5FD;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
            f"🏰 {escape(dungeon_name)}</div>"
            if dungeon_name else ""
        )
        ranked_info_html = f"<div style='font-size:10px;font-weight:800;color:#0AC8B9;margin-top:2px;'>🏅 Rankeado{lvl_str}</div>{dg_str}"

    candidatos_destaque = azuis if partida.get("match_type") == "PvM" and azuis else jogadores
    destaque = next((p for p in candidatos_destaque if p.get("is_mvp")), None) or (
        max(candidatos_destaque, key=lambda p: float(p.get("score_mvp") or 0.0)) if candidatos_destaque else None
    )
    if destaque:
        av_mvp = _avatar_classe_html(
            destaque.get("class_name") or "Desconhecida", 34, borda="2px solid #C8AA6E", fallback_emoji="👑"
        )
        nome_dest = escape(str(destaque.get("character_name") or "Jogador"))
        score_dest = float(destaque.get("score_mvp") or 0.0)
        tag_dest = (
            '<span style="background:#C8AA6E;color:#010A13;font-weight:800;font-size:9.5px;padding:1px 5px;border-radius:3px;">👑 MVP</span>'
            if destaque.get("is_mvp") else
            '<span style="color:#A09B8C;font-size:10px;">Destaque</span>'
        )
        bloco_destaque = (
            f'<div style="display:flex;align-items:center;gap:9px;min-width:0;">{av_mvp}'
            f'<div style="min-width:0;overflow:hidden;">'
            f'<div style="font-size:13px;font-weight:700;color:#F0E6D2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{nome_dest}</div>'
            f'<div style="font-size:10.5px;color:#A09B8C;">{tag_dest} • <b style="color:#C8AA6E;">{score_dest:.1f} pts</b></div>'
            f'</div></div>'
        )
    else:
        bloco_destaque = '<div style="font-size:12px;color:#A09B8C;">Sem destaque</div>'

    def _mini_time(lista: list) -> str:
        itens = [
            f'<div style="display:flex;align-items:center;font-size:11px;color:#C8C5BD;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:110px;">'
            f'{_avatar_classe_html(p.get("class_name") or "Desconhecida", 13, estilo_extra="vertical-align:middle;margin-right:3px;")}'
            f'<span style="overflow:hidden;text-overflow:ellipsis;">{escape(str(p.get("character_name") or "?"))}</span></div>'
            for p in lista[:MAX_PLAYERS_PER_TEAM]
        ]
        return "".join(itens) or '<div style="font-size:11px;color:#78716C;">—</div>'

    timestamp = _formatar_timestamp(partida.get("match_timestamp"))
    modo = escape(str(partida.get("match_type") or "Partida"))
    turnos = partida.get("turn_count") or "?"

    c_card, c_btn = st.columns([5.3, 1.0], vertical_alignment="center")
    with c_card:
        _html_publico(f"""
        <div style="display:grid;grid-template-columns:126px 158px 1fr 1fr;align-items:center;gap:10px;
        background:{bg_card};border:1px solid #1E2328;border-left:4px solid {cor_status};border-radius:6px;padding:9px 12px;min-height:70px;">
            <div style="min-width:0;">
                <div style="font-size:10.5px;font-weight:700;color:#A09B8C;">{modo} • {escape(timestamp)}</div>
                <div style="font-size:12.5px;font-weight:900;color:{cor_status};margin:2px 0;">{txt_vencedor}</div>
                <div style="font-size:10px;color:#78716C;">{turnos} Turnos</div>
                {ranked_info_html}
            </div>
            {bloco_destaque}
            <div style="display:flex;flex-direction:column;gap:1px;">
                <div style="font-size:9.5px;font-weight:800;color:#3b82f6;text-transform:uppercase;margin-bottom:2px;">Azul</div>
                {_mini_time(azuis)}
            </div>
            <div style="display:flex;flex-direction:column;gap:1px;">
                <div style="font-size:9.5px;font-weight:800;color:#ef4444;text-transform:uppercase;margin-bottom:2px;">Vermelho</div>
                {_mini_time(vermelhos)}
            </div>
        </div>
        """)
    with c_btn:
        if st.button("Abrir", key=f"{key_prefix}_match_{indice}_{partida.get('match_id')}", use_container_width=True):
            _abrir_match(str(partida.get("match_id")))


def _renderizar_lista_partidas_paginada(partidas: list, key_prefix: str):
    chave_limite = f"{key_prefix}_limite_partidas"
    limite = int(st.session_state.setdefault(chave_limite, 10))
    exibidas = partidas[:limite]
    st.caption(f"Exibindo {len(exibidas)} de {len(partidas)} partidas.")
    for indice, partida in enumerate(exibidas):
        _renderizar_cartao_partida(partida, indice, key_prefix=key_prefix)
    if len(partidas) > limite and st.button("Carregar mais 5 partidas", key=f"{key_prefix}_carregar_mais"):
        st.session_state[chave_limite] = limite + 5
        st.rerun()


def renderizar_busca_publica(key_prefix: str = "home", servidor_padrao: str = ""):
    st.markdown("### Encontre uma partida ou jogador")
    coluna_busca, coluna_servidor, coluna_acao = st.columns([4, 1.4, 1], vertical_alignment="bottom")
    with coluna_busca:
        st.caption("Jogador, personagem ou ID da partida")
        termo = st.text_input(
            "Jogador, personagem ou ID da partida",
            placeholder="Ex.: Aria, personagem ou ID da partida",
            label_visibility="collapsed",
            key=f"{key_prefix}_busca_publica_termo",
        )
    with coluna_servidor:
        st.caption("Servidor")
        idx_srv = SERVIDORES_DISPONIVEIS.index(servidor_padrao) if servidor_padrao in SERVIDORES_DISPONIVEIS else 0
        servidor = st.selectbox(
            "Servidor",
            SERVIDORES_DISPONIVEIS,
            index=idx_srv,
            key=f"{key_prefix}_busca_publica_servidor",
            label_visibility="collapsed",
        )
    with coluna_acao:
        buscar = st.button("Buscar", type="primary", key=f"{key_prefix}_btn_buscar_publico", use_container_width=True)
    st.caption("Outros servidores: " + " · ".join(f"{nome} (em breve)" for nome in SERVIDORES_EM_BREVE))

    chave_exec = f"{key_prefix}_busca_publica_executada"
    chave_srv = f"{key_prefix}_busca_publica_servidor_resultado"
    if buscar and termo.strip():
        match = carregar_partida_publica(termo.strip())
        if match:
            _abrir_match(str(match["match_id"]))
        st.session_state[chave_exec] = termo.strip()
        st.session_state[chave_srv] = servidor

    busca = st.session_state.get(chave_exec, "")
    if busca:
        st.markdown("#### Resultados da busca")
        perfis = buscar_perfis_publicos(busca, st.session_state.get(chave_srv, servidor), limite=10)
        partidas = _filtrar_partidas_publicas_visiveis(buscar_partidas_publicas(100))
        busca_cf = busca.casefold()
        partidas_encontradas = [
            partida for partida in partidas
            if busca_cf in str(partida.get("match_id", "")).casefold()
            or any(busca_cf in str(p.get("character_name", "")).casefold() for p in partida.get("participants", []))
        ]
        for indice, perfil in enumerate(perfis):
            _renderizar_card_perfil_busca(perfil, indice, key_prefix, servidor)
        if partidas_encontradas:
            _renderizar_lista_partidas_paginada(partidas_encontradas, key_prefix=f"{key_prefix}_search")
        if not perfis and not partidas_encontradas:
            st.info("Nenhum resultado público encontrado para essa busca e servidor.")


# ---------------------------------------------------------------------------
# Modal explicativo do Ranking & Meta (Temporada 0 - PvM Modulado)
# ---------------------------------------------------------------------------

def _conteudo_popup_ranking_meta():
    st.markdown(
        f"""
        ### Como funciona o Ranking & Meta na Temporada 0 (Beta)?
        Nesta temporada, o **Ranking de Jogadores** e o **Meta de Classes** avaliam **exclusivamente partidas PvM em Calabouços (DGs) com nível modulado (Estase Modulado)**.

        > *Partidas PvP continuam visíveis no feed recente e no seu perfil, mas o modo PvP rankeado ficará para temporadas futuras.*

        * **🏰 O que entra na conta:** Apenas runs válidas em calabouços modulados sincronizadas pela comunidade. Para entrar na tabela oficial da temporada, é necessário completar no mínimo **{MIN_PARTIDAS_RANKING} partidas válidas** no servidor.
        * **⭐ Score TT (Desempenho na DG):** Mede o seu impacto real dentro do calabouço — dano causado aos monstros e chefes, cura em aliados, geração de armadura/escudo, controle de PA/PM, remoção de resistência e sobrevivência.
        * **👑 Índice de Ranking & MVPs:** Combina o seu Score TT médio com a taxa de vitória e conquistas de **MVP** nas DGs moduladas para definir sua posição.
        * **📊 Meta de Classes (PvM):** Cruza a taxa de vitória, popularidade (Pickrate) e Score TT médio de cada classe nas DGs moduladas, mostrando quais classes se destacam em cada faixa de nível.

        ---

        ### 🚀 Participe e ajude a construir o Meta do servidor!
        O Wakfu salva o histórico de lutas apenas localmente no seu computador (`wakfu_chat.log`).
        Por isso, **baixar o nosso app de sincronização (Companion Agent) é fundamental**:

        1. **Sincronização automática:** Lê suas DGs em segundo plano com total segurança, sem interferir no jogo.
        2. **Seu perfil sempre atualizado:** Cada run modulada sobe direto para o seu histórico público e atualiza sua posição no ranking.
        3. **Dados reais para toda a comunidade:** Quanto mais jogadores sincronizando, mais preciso fica o Meta de classes e calabouços.
        """
    )
    _renderizar_cta_companion("⬇️ Baixar Companion Agent (Windows)")
    st.caption(
        "Passo a passo: 1. Baixe e abra o WakfuCombatSync.exe • "
        "2. Crie sua conta ou entre • 3. Faça suas DGs moduladas normalmente!"
    )


_dialog_decorator = getattr(st, "dialog", None) or getattr(st, "experimental_dialog", None)
if _dialog_decorator:
    @_dialog_decorator("🏆 Ranking & Meta · Como funciona?")
    def _abrir_popup_ranking_meta():
        _conteudo_popup_ranking_meta()
else:
    def _abrir_popup_ranking_meta():
        with st.expander("🏆 Ranking & Meta · Como funciona?", expanded=True):
            _conteudo_popup_ranking_meta()


# ---------------------------------------------------------------------------
# Home Pública (2 colunas: Feed Recente + Rankings & Meta)
# ---------------------------------------------------------------------------

def renderizar_home_publica():
    feed = _filtrar_partidas_publicas_visiveis(buscar_partidas_publicas(250))

    col_feed, col_ranking = st.columns([1.4, 1.1], gap="large")

    with col_feed:
        st.markdown("#### 📡 Partidas Públicas Recentes")
        if not feed:
            st.info("Ainda não há partidas públicas disponíveis. As partidas privadas não aparecem nesta lista.")
        else:
            _renderizar_lista_partidas_paginada(feed, key_prefix="home_feed")

    with col_ranking:
        col_tit_rk, col_btn_rk = st.columns([2.2, 1.15], vertical_alignment="center")
        with col_tit_rk:
            st.markdown("#### 🏆 Rankings & Meta · T0 (Beta)")
        with col_btn_rk:
            if st.button("ℹ️ Como funciona?", key="btn_como_funciona_ranking", use_container_width=True):
                _abrir_popup_ranking_meta()

        renderizar_painel_rankings_e_meta(feed)


# ---------------------------------------------------------------------------
# Perfil Público
# ---------------------------------------------------------------------------

def _renderizar_empty_state_perfil():
    with st.container(border=True):
        st.markdown("#### Suas partidas ainda não chegaram ao perfil")
        st.caption("Sincronize suas lutas para montar seu histórico competitivo público.")
        _renderizar_cta_companion("⬇️ Baixar WakfuCombatSync.exe")
        primeiro, segundo, terceiro = st.columns(3)
        primeiro.markdown("**1. Baixe e execute**\n\nInstale o WakfuCombatSync no Windows.")
        segundo.markdown("**2. Conecte sua conta**\n\nEntre com a conta do Wakfu Combat Analytics.")
        terceiro.markdown("**3. Jogue uma luta**\n\nAs partidas detectadas aparecem aqui automaticamente.")


def _normalizar_item_historico_perfil(item: dict) -> dict:
    item_norm = dict(item)
    partida_bruta = item_norm.get("match")
    if isinstance(partida_bruta, dict):
        partida = _normalizar_partida_para_exibicao(dict(partida_bruta))
        item_norm["match"] = partida
        nome_proprio = str(item_norm.get("character_name") or "").casefold()
        for p in partida.get("participants") or []:
            if str(p.get("character_name") or "").casefold() == nome_proprio:
                item_norm["team"] = p.get("team") or item_norm.get("team")
                item_norm["class_name"] = p.get("class_name") or item_norm.get("class_name")
                break
    return item_norm


def _renderizar_card_partida_perfil(item: dict, indice: int, servidor: str, key_prefix: str):
    item = _normalizar_item_historico_perfil(item)
    partida = item.get("match") or {}
    participantes = partida.get("participants") or []
    nome_proprio = str(item.get("character_name") or "")
    time_proprio = item.get("team")
    vencedor = partida.get("winner_team")
    resultado = resultado_partida_perfil(time_proprio, vencedor)
    venceu = resultado == "VITÓRIA"
    cor_status = "#168a68" if venceu else "#cf5148" if time_proprio and vencedor else "#9b8a5e"
    bg_status = (
        "rgba(22,138,104,0.10)" if venceu
        else "rgba(207,81,72,0.10)" if resultado == "DERROTA"
        else "rgba(155,138,94,0.10)"
    )

    score = float(item.get("score_mvp") or 0)
    modo = str(partida.get("match_type") or "Partida")
    turnos = partida.get("turn_count") or "?"
    timestamp = _formatar_timestamp(partida.get("match_timestamp"))
    selo = "MVP" if item.get("is_mvp") else "SVP" if item.get("is_svp") else ""
    status_label = "🟢 VITÓRIA" if venceu else "🔴 DERROTA" if resultado == "DERROTA" else "⚪ SEM RESULTADO"
    classe_propria = str(item.get("class_name") or "Desconhecida")
    selo_label = f" · {selo}" if selo else ""

    ranked_parts = []
    if bool(partida.get("is_ranked_pvm", False)):
        ranked_parts.append("🏅 Rankeado")
        if partida.get("adjusted_level"):
            ranked_parts.append(f"Nív. {int(partida['adjusted_level'])}")
        if str(partida.get("dungeon_name") or "").strip():
            ranked_parts.append(str(partida["dungeon_name"]).strip())
    ranked_suffix = f"  ·  {' · '.join(ranked_parts)}" if ranked_parts else ""

    with st.expander(
        f"{status_label}  ·  {modo}{ranked_suffix}  ·  {turnos} turnos  ·  {classe_propria}  ·  {score:.1f} TT{selo_label}  ·  {timestamp}",
        expanded=False,
    ):
        col_status, col_abrir = st.columns([4.2, 1.4], vertical_alignment="center")
        with col_status:
            _html_publico(
                f'<div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:2px 0 8px;">'
                f'<span style="display:inline-block;padding:3px 8px;border:1px solid {cor_status};border-radius:4px;'
                f'background:{bg_status};color:{cor_status};font-size:11px;font-weight:800;">{resultado}</span>'
                f'{_formatar_badges_ranked_pvm(partida)}</div>'
            )
        with col_abrir:
            match_id_card = str(partida.get("match_id") or "").strip()
            if match_id_card and st.button(
                "🔗 Abrir combate",
                key=f"{key_prefix}_open_match_{indice}_{match_id_card}",
                use_container_width=True,
            ):
                _abrir_match(match_id_card)

        eventos = normalizar_eventos(partida.get("telemetry_json") or [], participantes)
        nomes = [str(p.get("character_name") or "") for p in participantes if p.get("character_name")]
        times = {str(p.get("character_name")): str(p.get("team") or "") for p in participantes if p.get("character_name")}
        badges = generate_match_insights(eventos, nomes, times, partida.get("knockouts_json") or {}).get(nome_proprio, [])
        if badges:
            cores_badge = {"strength": "#168a68", "attention": "#cf8b36"}
            badges_html = [
                f'<span style="display:inline-block;margin:0 5px 5px 0;padding:3px 7px;'
                f'border:1px solid {cores_badge.get(b["type"], "#87929b")};border-radius:3px;font-size:10px;color:#e3eaf0;">'
                f'{escape(b["title"])}</span>'
                for b in badges
            ]
            _html_publico("".join(badges_html))

        blocos_times = []
        for nome_time, cor_time in (("Azul", "#3478c8"), ("Vermelho", "#c74c45")):
            links = [
                f'<a href="{_link_perfil_participante(str(p.get("character_name") or "Jogador"), servidor)}" '
                f'style="display:inline-block;color:#e3eaf0;text-decoration:none;margin:0 12px 5px 0;font-size:12px;">'
                f'{_avatar_classe_html(str(p.get("class_name") or "Desconhecida"), 15, estilo_extra="vertical-align:middle;margin-right:4px;")}'
                f'{escape(str(p.get("character_name") or "Jogador"))} '
                f'<span style="color:#9ba8b5;">{escape(str(p.get("class_name") or "Desconhecida"))}</span></a>'
                for p in participantes
                if p.get("team") == nome_time
            ]
            blocos_times.append(
                f'<div style="margin:0 0 6px;"><b style="display:inline-block;width:58px;color:{cor_time};font-size:10px;">{nome_time}</b>'
                f'{"".join(links) or "<span style=\"color:#9ba8b5;font-size:11px;\">—</span>"}</div>'
            )
        _html_publico(f'<div style="padding:8px 0 5px;border-bottom:1px solid #263343;margin-bottom:8px;">{"".join(blocos_times)}</div>')

        metricas = {
            str(p["character_name"]): {
                "Dano Causado": int(p.get("damage") or 0),
                "Dano Tanqueado": 0,
                "Cura": int(p.get("healing") or 0),
                "Armadura": int(p.get("armor") or 0),
                "Controle PA/PM": 0,
            }
            for p in participantes
            if p.get("character_name")
        }
        for evento in eventos:
            tipo = str(evento.get("Tipo") or "").casefold()
            alvo = str(evento.get("Alvo") or "")
            ator = str(evento.get("Atacante") or "")
            valor = max(0, int(evento.get("Valor") or 0))
            if tipo in {"dano", "armadura_quebrada", "armadura quebrada"} and alvo in metricas:
                metricas[alvo]["Dano Tanqueado"] += valor
            elif tipo in {"pa_pm_perdido", "res_removida"} and ator in metricas:
                metricas[ator]["Controle PA/PM"] += valor

        linhas = []
        for metrica in ("Dano Causado", "Dano Tanqueado", "Cura", "Armadura", "Controle PA/PM"):
            maior = max((valores[metrica] for valores in metricas.values()), default=0) or 1
            linhas.append(f'<div style="font-size:11px;font-weight:800;color:#cbd5df;margin:10px 0 3px;">{metrica}</div>')
            for p in participantes:
                nome_p = str(p.get("character_name") or "")
                if nome_p not in metricas:
                    continue
                valor = metricas[nome_p][metrica]
                largura = round(100 * valor / maior)
                cor_barra = "#3478c8" if p.get("team") == "Azul" else "#c74c45"
                link_nome = f'<a href="{_link_perfil_participante(nome_p, servidor)}" style="color:#e3eaf0;text-decoration:none;">{escape(nome_p)}</a>'
                linhas.append(
                    f'<div style="display:grid;grid-template-columns:minmax(90px,130px) 1fr 54px;gap:8px;align-items:center;margin:3px 0;font-size:10px;">'
                    f'<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:#e3eaf0;">{link_nome}</span>'
                    f'<span style="height:7px;background:#263343;border-radius:5px;overflow:hidden;"><span style="display:block;width:{largura}%;height:100%;background:{cor_barra};"></span></span>'
                    f'<span style="text-align:right;color:#cbd5df;">{valor:,}</span></div>'
                )
        st.markdown("**Comparativo da partida**")
        _html_publico("".join(linhas) or "<span style='color:#9ba8b5;font-size:12px;'>Sem estatísticas comparativas disponíveis.</span>")


def _renderizar_perfil_publico(nome: str, servidor: str):
    perfil = carregar_perfil_publico(nome, servidor)
    if not perfil:
        st.title("Perfil não encontrado")
        st.info("Este perfil não existe ou não autorizou a exibição pública.")
        if st.button("Voltar à busca"):
            st.query_params.clear()
            st.rerun()
        return

    nome_perfil = perfil.get("nickname_wakfu") or nome
    servidor_perfil = perfil.get("servidor") or servidor
    st.title(nome_perfil)
    partes_subtitulo = [
        "Perfil público" if perfil.get("is_registrado", True) else "Personagem sem conta vinculada (Histórico global)",
        servidor_perfil,
        f"ELO PvP {perfil.get('elo_pvp', 1000)}",
    ]
    if perfil.get("ankama_tag"):
        partes_subtitulo.insert(1, f"Conta Ankama: {perfil['ankama_tag']}")
    st.caption(" · ".join(partes_subtitulo))
    _renderizar_botao_copiar_link("🔗 Copiar Link do Perfil")

    historico_bruto = carregar_historico_publico(str(perfil["id"]), 40, somente_ranked_pvm=True)
    historico = [
        item_norm for item in historico_bruto
        if not (item_norm := _normalizar_item_historico_perfil(item)).get("match", {}).get("_is_mob_comum_ignorado")
        and not item_norm.get("match", {}).get("_is_unranked_pvm_ignorado")
    ]
    dados_badges = carregar_badges_e_elos_perfil(
        str(perfil["id"]) if perfil.get("is_registrado", True) else "",
        historico=historico,
        sincronizar=False,
    )
    badges_cabecalho_html = renderizar_badges_cabecalho_html(
        dados_badges["badges_permanentes"],
        dados_badges["elo_atual"],
        dados_badges["historico_temporadas"],
    )
    if badges_cabecalho_html:
        _html_publico(badges_cabecalho_html)

    if not historico:
        _renderizar_empty_state_perfil()
        return

    total = len(historico)
    resultados_confirmados = [
        item for item in historico
        if item.get("team") and (item.get("match") or {}).get("winner_team")
    ]
    vitorias = sum(1 for item in resultados_confirmados if item["team"] == item["match"]["winner_team"])
    derrotas = len(resultados_confirmados) - vitorias
    sem_resultado = total - len(resultados_confirmados)
    win_rate = round(100 * vitorias / len(resultados_confirmados), 1) if resultados_confirmados else 0
    media_score = sum(float(item.get("score_mvp") or 0) for item in historico) / total
    maestria = calcular_maestria_classes(historico, perfil.get("personagens") or [])
    aliados = calcular_aliados_frequentes(historico, limite=5)
    coluna_resumo, coluna_historico = st.columns([1, 2.4], gap="large")

    with coluna_resumo:
        _html_publico(renderizar_progresso_elo_html(dados_badges["elo_atual"]))
        st.subheader("Resumo competitivo")
        st.metric("Score TT médio", f"{media_score:.1f}")
        st.caption(f"{total} partidas · {vitorias} vitórias · {derrotas} derrotas · {sem_resultado} sem resultado")
        _html_publico(f"""
        <div style="height:9px;display:flex;overflow:hidden;border-radius:5px;background:#263343;margin:5px 0 3px;">
          <div style="width:{win_rate}%;background:#168a68;"></div><div style="width:{100-win_rate}%;background:#cf5148;"></div>
        </div><div style="display:flex;justify-content:space-between;font-size:11px;color:#9ba8b5;">
          <span>{win_rate:.1f}% Win Rate</span><span>{vitorias}V / {derrotas}D</span></div>
        """)

        st.markdown("**Maestria por Classe**")
        linhas_maestria = []
        for stats in maestria:
            classe = stats["classe"]
            icone = carregar_icone_local(classe)
            imagem = f'<img src="{icone}" width="18" height="18" style="border-radius:50%;vertical-align:middle;margin-right:5px;">' if icone else ""
            nivel = stats.get("nivel") or 0
            nivel_html = f'<span style="color:#9ba8b5;">Nv. {nivel}</span>' if nivel else '<span style="color:#6f7d89;">Nv. —</span>'
            linhas_maestria.append(
                f'<tr style="color:#d6dee7;"><td style="padding:6px 3px;white-space:nowrap;">{imagem}{escape(classe)}<br>{nivel_html}</td>'
                f'<td style="text-align:right;padding:6px 3px;">{stats["partidas"]}</td>'
                f'<td style="text-align:right;padding:6px 3px;">{stats["win_rate"]:.1f}%</td>'
                f'<td style="text-align:right;padding:6px 3px;">{stats["score_tt_medio"]:.1f}</td></tr>'
            )
        _html_publico(
            '<table style="width:100%;border-collapse:collapse;font-size:11px;color:#d6dee7;"><thead>'
            '<tr style="color:#9ba8b5;border-bottom:1px solid #263343;">'
            '<th style="text-align:left;padding:5px 3px;font-weight:600;">Classe</th>'
            '<th style="text-align:right;padding:5px 3px;font-weight:600;">Jogos</th>'
            '<th style="text-align:right;padding:5px 3px;font-weight:600;">WR</th>'
            '<th style="text-align:right;padding:5px 3px;font-weight:600;">TT</th></tr></thead><tbody>'
            + "".join(linhas_maestria) + "</tbody></table>"
        )

        st.markdown("**Jogou recentemente com**")
        if aliados:
            linhas_aliados = [
                f'<div style="display:flex;justify-content:space-between;gap:8px;padding:6px 2px;border-bottom:1px solid #e7ecef;font-size:11px;">'
                f'<a href="{_link_perfil_participante(aliado["nome"], str(servidor_perfil))}" style="color:#263743;text-decoration:none;font-weight:700;">{escape(aliado["nome"])}</a>'
                f'<span style="color:#9ba8b5;white-space:nowrap;">{aliado["partidas_juntos"]}J · {aliado["win_rate"]:.0f}% WR</span></div>'
                for aliado in aliados
            ]
            _html_publico("".join(linhas_aliados))
        else:
            st.caption("Ainda não há aliados recorrentes registrados.")

    with coluna_historico:
        st.subheader("Histórico de partidas")
        seletor_modo, seletor_classe = st.columns([2, 1], vertical_alignment="bottom")
        with seletor_modo:
            modo_selecionado = st.pills(
                "Modo", ["Todas", "PvP", "PvM"], selection_mode="single",
                default="Todas", label_visibility="collapsed",
                key=f"perfil_modo_{perfil.get('id')}", width="stretch",
            )
        classes = sorted({str(item.get("class_name") or "Desconhecida") for item in historico}, key=str.casefold)
        with seletor_classe:
            classe_selecionada = st.selectbox("Classe", ["Todas"] + classes, key=f"perfil_classe_{perfil.get('id')}")

        filtradas = [
            item for item in historico
            if (modo_selecionado == "Todas" or modo_selecionado.casefold() in str((item.get("match") or {}).get("match_type") or "").casefold())
            and (classe_selecionada == "Todas" or str(item.get("class_name") or "Desconhecida") == classe_selecionada)
        ]
        st.caption(f"{len(filtradas)} de {total} partidas")
        if not filtradas:
            st.info("Nenhuma partida corresponde aos filtros selecionados.")
        else:
            for indice, item in enumerate(filtradas):
                _renderizar_card_partida_perfil(item, indice, str(servidor_perfil), f"perfil_pub_{perfil.get('id')}")


# ---------------------------------------------------------------------------
# Relatório Público de Partida
# ---------------------------------------------------------------------------

def _renderizar_relatorio_publico(match_id: str):
    partida = carregar_partida_publica(match_id)
    if not partida:
        st.title("Partida indisponível")
        st.info("A partida não existe, está privada ou não possui consentimento público válido.")
        if st.button("Voltar à página inicial"):
            st.query_params.clear()
            st.rerun()
        return

    jogadores_registros = [r for r in (partida.get("participants") or []) if r.get("character_name")]
    participantes = [r["character_name"] for r in jogadores_registros]
    config_times = {r["character_name"]: r.get("team") or "Azul" for r in jogadores_registros}
    classes_json = partida.get("classes_json") or {}
    config_classes = {
        r["character_name"]: classes_json.get(r["character_name"], r.get("class_name") or "Desconhecida")
        for r in jogadores_registros
    }
    knockouts = {str(name): int(turn) for name, turn in (partida.get("knockouts_json") or {}).items()}
    eventos = normalizar_eventos(partida.get("telemetry_json"), jogadores_registros)
    config_classes = inferir_classes_por_eventos(config_classes, eventos)

    tipo_combate = classificar_tipo_combate(config_classes, partida.get("match_type"))
    if tipo_combate in {"PvM", "Ignorado"}:
        config_times = times_padrao_pvm(participantes, config_classes, eventos)
        tipo_combate = "PvM"

    df = pd.DataFrame(eventos, columns=["Turno", "Atacante", "Alvo", "Tipo", "Valor", "Magia", "Detalhe"])
    nocauteados = set(knockouts)
    vencedor = deduzir_vencedor_por_eliminacao(participantes, config_times, knockouts, partida.get("winner_team"))
    scores, papeis = calcular_pontuacao_mvp(df, participantes, nocauteados, DEFAULT_SCORE_TT_WEIGHTS, config_times)
    mvp, svp = identificar_mvp_e_svp(participantes, config_times, scores, vencedor, nocauteados)
    badges = (
        calcular_badges_partida(df, participantes, config_times, config_classes, knockouts)
        if not df.empty else {}
    )

    resultado_txt = (
        "AZUL VENCEU" if vencedor == "Azul"
        else "VERMELHO VENCEU" if vencedor == "Vermelho"
        else "INDEFINIDO"
    )
    titulo = f"{tipo_combate or partida.get('match_type') or 'Partida'} · {resultado_txt} · {match_id}"
    total_turnos = partida.get("turn_count") or (int(df["Turno"].max()) if not df.empty else 0)

    col_tit, col_btn = st.columns([4.5, 1.2], vertical_alignment="center")
    with col_tit:
        st.title("Relatório da partida")
        st.caption(
            f"{titulo} · {_formatar_timestamp(partida.get('match_timestamp'))} · "
            f"{total_turnos} turnos · Score TT {SCORE_TT_VERSION}"
        )
        badges_ranked = _formatar_badges_ranked_pvm(partida)
        if badges_ranked:
            _html_publico(f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:2px;">{badges_ranked}</div>')
    with col_btn:
        _renderizar_botao_copiar_link("🔗 Copiar Link da Partida")

    if not eventos:
        st.warning("A partida contém apenas estatísticas agregadas; eventos detalhados não estão disponíveis para gráficos ou timeline.")
        st.dataframe(pd.DataFrame(jogadores_registros), use_container_width=True, hide_index=True)
        return

    renderizar_placar_interativo(
        df,
        participantes,
        config_times,
        config_classes,
        scores,
        papeis,
        mvp,
        svp,
        badges_jogadores=badges,
        pesos_mvp=DEFAULT_SCORE_TT_WEIGHTS,
        nocautes_turnos=knockouts,
    )

    st.divider()
    st.subheader("📊 Análise comparativa por equipe")
    renderizar_analise_equipes(df, participantes, config_times, config_classes, scores, mvp, svp)

    st.divider()
    st.subheader("⏱️ Timeline por turno")
    renderizar_linha_do_tempo(df, participantes, config_times, knockouts, nocauteados, DEFAULT_SCORE_TT_WEIGHTS)

    with st.expander("🧠 Diagnóstico por jogador (Detalhes táticos)", expanded=False):
        diagnosticos = generate_match_insights(eventos, participantes, config_times, knockouts)
        colunas = st.columns(min(max(len(participantes), 1), 3))
        for indice, jogador in enumerate(participantes):
            with colunas[indice % len(colunas)]:
                st.markdown(f"**{jogador}** · {config_classes.get(jogador, 'Desconhecida')}")
                for item in diagnosticos.get(jogador, []):
                    tipo = "🟢" if item["type"] == "strength" else ("🟠" if item["type"] == "attention" else "⚪")
                    with st.container(border=True):
                        st.markdown(f"{tipo} **{item['title']}**")
                        st.caption(item["detail"])


# ---------------------------------------------------------------------------
# Roteador público
# ---------------------------------------------------------------------------

def renderizar_rota_publica(route: dict):
    if route["type"] == "match":
        _renderizar_relatorio_publico(route["match_id"])
    else:
        _renderizar_perfil_publico(route["player"], route.get("server", ""))