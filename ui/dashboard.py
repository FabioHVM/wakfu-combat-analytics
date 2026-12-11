"""Orquestrador principal da interface e sincronização do Wakfu Combat Analytics (TikTatics)."""

import streamlit as st

from analytics.public_routes import resolve_public_route
from config.constants import DEFAULT_LOG_PATH, DISCORD_CONTATO_URL, SERVIDORES_DISPONIVEIS
from parser.combat_parser import extrair_combates_do_log
from parser.log_reader import ler_ultimas_linhas_log
from services.class_detector import classificar_tipo_combate, times_padrao_pvm
from services.database import (
    atualizar_privacidade_usuario,
    buscar_logs_pendentes_usuario,
    excluir_dados_usuario,
    gerar_hash_luta,
    get_supabase_client,
    login_usuario,
    marcar_log_pendente_processado,
    restaurar_sessao_por_user_id,
    salvar_combate_nuvem,
)
from services.icon_cache import ler_css
from services.mvp import calcular_pontuacao_mvp, detectar_time_vencedor, identificar_mvp_e_svp
from services.score_tt import DEFAULT_SCORE_TT_WEIGHTS
from ui.profile_view import renderizar_perfil_pessoal_opgg
from ui.public_view import (
    renderizar_conteudo_popover_conta,
    renderizar_home_publica,
    renderizar_pagina_dedicada_rankings,
    renderizar_pagina_novidades,
    renderizar_rodape_publico,
    renderizar_rota_publica,
)
from ui.shared_ui import renderizar_barra_topo_destaque

PREFIXOS_REJEICAO_DEFINITIVA = (
    "Partida PvM ignorada:",
    "Partida rejeitada pela validação de integridade:",
)

CSS_LAYOUT_BASE = """
section[data-testid="stSidebar"] { display: none !important; }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 1.25rem; }
div[data-baseweb="input"]:has(input[aria-label="Tag:"]) { position: relative !important; }
div[data-baseweb="input"]:has(input[aria-label="Tag:"])::before {
    content: "#"; position: absolute; left: 12px; top: 50%; transform: translateY(-50%);
    color: #C8AA6E; font-weight: 800; font-size: 15px; pointer-events: none; z-index: 5;
}
input[aria-label="Tag:"] { padding-left: 26px !important; }
"""


# ---------------------------------------------------------------------------
# Navegação e autenticação
# ---------------------------------------------------------------------------

def _resolver_pagina_ativa() -> str:
    page_qp = str(st.query_params.get("page") or "").strip().lower()
    if page_qp in {"novidades", "rankings"}:
        st.session_state["pagina_atual"] = page_qp
        return page_qp
    if st.session_state.get("pagina_atual") in {"novidades", "rankings"} and not page_qp:
        st.session_state["pagina_atual"] = "inicio"
    return str(st.session_state.get("pagina_atual") or "inicio").strip().lower()


def _ir_para_pagina(pagina: str):
    st.query_params.clear()
    st.session_state["combate_historico_aberto"] = None
    st.session_state["pagina_atual"] = pagina
    st.rerun(scope="app")


def _executar_busca_rapida_navbar(termo_raw: str, servidor_sel: str):
    termo = (termo_raw or "").strip()
    if not termo:
        return
    st.query_params.clear()
    st.session_state["pagina_atual"] = "inicio"
    eh_match_id = len(termo) in (32, 36, 64) and all(c in "0123456789abcdefABCDEF-" for c in termo)
    if eh_match_id:
        st.query_params["match"] = termo
    else:
        st.query_params["player"] = termo
        st.query_params["server"] = servidor_sel or "Ogrest"
    st.rerun(scope="app")


def _autenticar_para_popover(email: str, senha: str) -> dict | None:
    ok, _msg, dados_usuario = login_usuario(email, senha)
    if not ok or not dados_usuario:
        return None
    st.query_params.clear()
    st.session_state["combate_historico_aberto"] = None
    st.session_state["pagina_atual"] = "perfil"
    return dados_usuario


# ---------------------------------------------------------------------------
# Cabeçalho: Faixa em Destaque, Conta, Discord e Busca Rápida
# ---------------------------------------------------------------------------

def _renderizar_menu_usuario_logado(user: dict):
    nick_plat = user.get("nickname_wakfu") or "Jogador"
    tag_ankama = user.get("ankama_tag") or ""
    st.success(f"Conectado: **{nick_plat}** ({user['servidor']})")
    if tag_ankama:
        st.caption(f"Conta Ankama: **{tag_ankama}**")

    nomes_chars = [c["nome"] for c in (user.get("personagens") or []) if c.get("nome")]
    if nomes_chars:
        st.caption(f"Personagens ({user['servidor']}): **{', '.join(nomes_chars)}**")

    if st.button("👤 Ver meu perfil", use_container_width=True):
        _ir_para_pagina("perfil")

    with st.expander("Privacidade e Dados da Conta", expanded=False):
        ankama_publica = st.toggle(
            "Mostrar minha Conta Ankama no Perfil",
            value=bool(user.get("ankama_tag_publica", True)),
            key="privacidade_ankama_publica",
        )
        st.caption(
            "Controla se a sua Conta Ankama aparece no seu perfil privado. "
            "Na visualização pública, apenas o personagem pesquisado é exibido."
        )
        if st.button("Salvar privacidade", use_container_width=True):
            ok, msg = atualizar_privacidade_usuario(user, ankama_publica, False)
            if ok:
                user["ankama_tag_publica"] = ankama_publica
                st.success(msg)
            else:
                st.error(msg)

        st.divider()
        confirmar = st.checkbox("Confirmo a exclusão definitiva dos meus dados", key="confirmar_exclusao")
        if st.button("Excluir meus dados", type="secondary", use_container_width=True, disabled=not confirmar):
            ok, msg = excluir_dados_usuario(user)
            if ok:
                st.session_state["user_session"] = None
                st.success(msg)
                st.rerun(scope="app")
            else:
                st.error(msg)

    if st.button("🚪 Sair", use_container_width=True):
        st.session_state["user_session"] = None
        st.session_state["combates_sincronizados_sessao"] = set()
        _ir_para_pagina("inicio")


def _renderizar_popover_conta():
    if not get_supabase_client():
        return

    user = st.session_state.get("user_session")
    rotulo = "👤 Entrar / Criar Conta" if not user else f"👤 {user.get('nickname_wakfu') or 'Minha Conta'}"
    with st.popover(rotulo, use_container_width=True):
        if user:
            _renderizar_menu_usuario_logado(user)
        else:
            renderizar_conteudo_popover_conta(
                autenticar_fn=_autenticar_para_popover,
                session_user_key="user_session",
            )


def _renderizar_barra_navegacao():
    pagina_ativa = _resolver_pagina_ativa()
    renderizar_barra_topo_destaque(pagina_ativa)

    user = st.session_state.get("user_session")
    servidor_padrao = (user or {}).get("servidor") or "Ogrest"
    idx_srv = SERVIDORES_DISPONIVEIS.index(servidor_padrao) if servidor_padrao in SERVIDORES_DISPONIVEIS else 0

    col_inicio, col_conta, col_discord, col_busca = st.columns([0.75, 1.3, 1.05, 2.45], vertical_alignment="top")
    with col_inicio:
        st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)
        if st.button("Início", use_container_width=True):
            _ir_para_pagina("inicio")
    with col_conta:
        st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)
        _renderizar_popover_conta()
    with col_discord:
        st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)
        st.link_button(
            "💬 Discord Dev",
            DISCORD_CONTATO_URL,
            use_container_width=True,
            help="Fale diretamente com o desenvolvedor no Discord.",
        )
    with col_busca:
        st.markdown(
            '<div style="font-size:12px; font-weight:700; color:#C8AA6E; margin-bottom:4px;">'
            '🔎 Encontre uma partida ou jogador '
            '<span style="font-weight:400; color:#A09B8C; font-size:11px;">'
            '(Personagem, Tag#0000 ou ID da partida)</span></div>',
            unsafe_allow_html=True,
        )
        with st.form("navbar_quick_search_form", border=False):
            c_in, c_srv, c_btn = st.columns([2.35, 1.05, 0.8], vertical_alignment="center")
            with c_in:
                termo_busca = st.text_input(
                    "Buscar",
                    placeholder="Ex.: Caius Vinius, Tag#0000 ou ID da partida...",
                    label_visibility="collapsed",
                    key="navbar_search_input",
                )
            with c_srv:
                srv_busca = st.selectbox(
                    "Servidor",
                    SERVIDORES_DISPONIVEIS,
                    index=idx_srv,
                    label_visibility="collapsed",
                    key="navbar_search_server",
                )
            with c_btn:
                enviou = st.form_submit_button("Buscar", type="primary", use_container_width=True)
        st.markdown(
            '<div style="font-size:10.5px; color:#A09B8C; margin-top:-8px;">'
            'Servidor ativo: <b style="color:#F0E6D2;">Ogrest</b> · Rubilax e Pandora (em breve)</div>',
            unsafe_allow_html=True,
        )
        if enviou:
            _executar_busca_rapida_navbar(termo_busca, srv_busca)

    st.divider()


# ---------------------------------------------------------------------------
# Sincronização automática (Log local + Fila do Companion Agent)
# ---------------------------------------------------------------------------

def _hash_combate(comb) -> str:
    return comb.match_id or gerar_hash_luta(comb.df, comb.participantes)


def _sincronizar_combates_automaticamente(combates_brutos: list, pesos_mvp: dict, user_session: dict) -> set:
    if not user_session or not combates_brutos:
        return set()

    sincronizados = st.session_state.setdefault("combates_sincronizados_sessao", set())
    resolvidos_chamada = set()
    novos_salvos = 0

    for comb in combates_brutos:
        if comb.df.empty or len(comb.participantes) < 2:
            continue

        h_luta = _hash_combate(comb)
        if h_luta in sincronizados:
            resolvidos_chamada.add(h_luta)
            continue

        parts = comb.participantes
        classes_c = {p: comb.classes.get(p, "Desconhecida") for p in parts}
        tipo_c = classificar_tipo_combate(comb.classes, comb.mode)
        times_c = (
            times_padrao_pvm(parts)
            if tipo_c == "PvM"
            else {p: ("Azul" if i % 2 == 0 else "Vermelho") for i, p in enumerate(parts)}
        )

        sc_mvp, det_papel = calcular_pontuacao_mvp(comb.df, parts, comb.nocauteados, pesos_mvp, times_c)
        vencedor_c = detectar_time_vencedor(parts, times_c, comb.nocauteados, "Auto (Detectar por K.O.)")
        mvp_j, svp_j = identificar_mvp_e_svp(parts, times_c, sc_mvp, vencedor_c, comb.nocauteados)

        ok, msg = salvar_combate_nuvem(
            comb, tipo_c, times_c, classes_c, sc_mvp, det_papel,
            mvp_j, svp_j, vencedor_c, user_session
        )
        if ok:
            sincronizados.add(h_luta)
            resolvidos_chamada.add(h_luta)
            novos_salvos += 1
        elif any(str(msg or "").startswith(prefixo) for prefixo in PREFIXOS_REJEICAO_DEFINITIVA):
            sincronizados.add(h_luta)
            resolvidos_chamada.add(h_luta)

    if novos_salvos > 0:
        st.toast(f"☁️ {novos_salvos} partida(s) sincronizada(s) automaticamente no histórico!", icon="✅")

    return resolvidos_chamada


def _processar_fila_agente_local(pesos_mvp: dict, user_session: dict) -> list:
    pendentes_nuvem = buscar_logs_pendentes_usuario(user_session) if user_session else []
    if not pendentes_nuvem:
        return []

    combates_fila, itens_com_hashes = [], []
    for item in pendentes_nuvem:
        extraidos = extrair_combates_do_log(item.get("linhas_combate") or [])
        hashes_item = [_hash_combate(c) for c in extraidos if not c.df.empty and len(c.participantes) >= 2]
        combates_fila.extend(extraidos)
        itens_com_hashes.append((item["id"], hashes_item))

    resolvidos = _sincronizar_combates_automaticamente(combates_fila, pesos_mvp, user_session) if combates_fila else set()
    for item_id, hashes_item in itens_com_hashes:
        if all(h in resolvidos for h in hashes_item):
            marcar_log_pendente_processado(item_id, user_session)

    return combates_fila


def _sincronizar_combates_usuario(user_session: dict, caminho_log: str, pesos_mvp: dict):
    combates_todos = extrair_combates_do_log(ler_ultimas_linhas_log(caminho_log))
    ids_existentes = {_hash_combate(c) for c in combates_todos}

    for c_ag in _processar_fila_agente_local(pesos_mvp, user_session):
        h = _hash_combate(c_ag)
        if h not in ids_existentes:
            combates_todos.append(c_ag)
            ids_existentes.add(h)

    if combates_todos:
        _sincronizar_combates_automaticamente(combates_todos, pesos_mvp, user_session)


# ---------------------------------------------------------------------------
# Roteador de conteúdo e ponto de entrada
# ---------------------------------------------------------------------------

def _renderizar_conteudo_principal():
    pagina_ativa = _resolver_pagina_ativa()

    if pagina_ativa == "novidades":
        renderizar_pagina_novidades()
        return

    if pagina_ativa == "rankings":
        renderizar_pagina_dedicada_rankings()
        return

    rota_publica = resolve_public_route(st.query_params)
    if rota_publica:
        renderizar_rota_publica(rota_publica)
        return

    user_session = st.session_state.get("user_session")
    if not user_session or pagina_ativa == "inicio":
        renderizar_home_publica()
        return

    _sincronizar_combates_usuario(user_session, DEFAULT_LOG_PATH, DEFAULT_SCORE_TT_WEIGHTS)
    renderizar_perfil_pessoal_opgg(user_session)
    renderizar_rodape_publico()


def iniciar_aplicacao():
    st.set_page_config(page_title="Wakfu Combat Analytics · Versão Alfa", page_icon="⚔️", layout="wide")
    st.markdown(f"<style>{ler_css('estilo_app.css')}</style>", unsafe_allow_html=True)
    st.markdown(f"<style>{CSS_LAYOUT_BASE}</style>", unsafe_allow_html=True)

    st.session_state.setdefault("user_session", None)
    if not st.session_state["user_session"] and st.query_params.get("uid"):
        sessao_restaurada = restaurar_sessao_por_user_id(st.query_params.get("uid"))
        if sessao_restaurada:
            st.session_state["user_session"] = sessao_restaurada

    _renderizar_barra_navegacao()
    _renderizar_conteudo_principal()