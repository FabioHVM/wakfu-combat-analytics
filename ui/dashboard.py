import base64
import os
import pandas as pd
import streamlit as st
from analytics.share_card import gerar_card_compartilhavel
from analytics.public_routes import resolve_public_route
from config.constants import CLASSES_WAKFU, DEFAULT_LOG_PATH, SERVIDORES_DISPONIVEIS
from models.combat import Combat
from parser.log_reader import ler_ultimas_linhas_log
from parser.combat_parser import extrair_combates_do_log
from services.icon_cache import ler_css, carregar_icone_local, obter_icone_magia_b64
from services.companion_download import carregar_companion_agent, obter_url_download_companion
from services.mvp import detectar_time_vencedor, calcular_pontuacao_mvp, identificar_mvp_e_svp
from services.class_detector import classificar_tipo_combate, times_padrao_pvm
from services.badges import calcular_badges_partida
from services.score_tt import DEFAULT_SCORE_TT_WEIGHTS
from services.statistics import soma_jogador
from services.database import (
    get_supabase_client, login_usuario,
    salvar_combate_nuvem, gerar_hash_luta, carregar_combate_por_id,
    restaurar_sessao_por_user_id, buscar_logs_pendentes_usuario,
    marcar_log_pendente_processado,
    atualizar_privacidade_usuario,
    excluir_dados_usuario
)
from ui.placar import renderizar_placar_interativo
from ui.team_analysis import renderizar_analise_equipes
from ui.timeline_view import renderizar_linha_do_tempo
from ui.export_card import renderizar_card_exportacao
from ui.profile_view import renderizar_perfil_pessoal_opgg
from ui.public_view import renderizar_home_publica, renderizar_rota_publica


PREFIXOS_REJEICAO_DEFINITIVA = (
    "Partida PvM ignorada:",
    "Partida rejeitada pela validação de integridade:",
)

_PESOS_PADRAO_DASHBOARD = {
    "dano": 0.8,
    "cura": 0.8,
    "armadura_aliado": 0.6,
    "armadura_sobrevivencia": 0.4,
    "cura_sobrevivencia": 0.4,
    "tanque": 0.5,
    "papm": 15,
    "res": 0.5,
}


def _navegar_para_inicio():
    st.query_params.clear()
    st.session_state["combate_historico_aberto"] = None
    st.session_state["pagina_atual"] = "inicio"
    st.session_state["aba_principal_selecionada"] = "📊 Placar Interativo & Análise"
    st.rerun(scope="app")


def _navegar_para_perfil():
    st.query_params.clear()
    st.session_state["combate_historico_aberto"] = None
    st.session_state["pagina_atual"] = "perfil"
    st.session_state["aba_principal_selecionada"] = "👤 Meu Perfil & Histórico (tiktatics.gg)"
    st.rerun(scope="app")


def _executar_busca_rapida_navbar(termo_raw: str, servidor_sel: str):
    termo = (termo_raw or "").strip()
    if not termo:
        return
    st.query_params.clear()
    eh_match_id = len(termo) in (32, 36, 64) and all(c in "0123456789abcdefABCDEF-" for c in termo)
    if eh_match_id:
        st.query_params["match"] = termo
    else:
        st.query_params["player"] = termo
        st.query_params["server"] = servidor_sel or "Ogrest"
    st.rerun(scope="app")


def renderizar_botao_companion():
    url = obter_url_download_companion()
    if url:
        st.link_button(
            "⬇️ Baixar Companion Agent",
            url,
            use_container_width=True,
            help="Instale o Companion Agent no Windows para monitorar o wakfu_chat.log.",
        )
        return

    agente = carregar_companion_agent()
    if agente:
        st.download_button(
            "⬇️ Baixar Companion Agent para Windows",
            data=agente,
            file_name="WakfuCombatSync.exe",
            mime="application/vnd.microsoft.portable-executable",
            use_container_width=True,
            help="Instale o Companion Agent para monitorar e sincronizar lutas.",
        )
    else:
        st.button("⬇️ Instalador indisponível neste servidor", use_container_width=True, disabled=True)
        st.caption("O instalador não está disponível nesta versão publicada.")


def renderizar_card_destaque(titulo, valor_str, subtitulo, nome_magia=None, icone_custom_b64=None):
    img_b64 = icone_custom_b64 or (obter_icone_magia_b64(nome_magia) if nome_magia else None)
    if img_b64:
        elemento_icone = f'<img src="{img_b64}" width="52" height="52" style="border-radius: 50%; border: 2px solid #C8AA6E; object-fit: cover;">'
    else:
        elemento_icone = '<div style="width:52px; height:52px; border-radius:50%; border:2px solid #C8AA6E; background:#010A13; display:flex; align-items:center; justify-content:center; font-size:24px;">👑</div>'

    html = (
        f'<div class="destaque-card">{elemento_icone}'
        f'<div><div class="destaque-titulo">{titulo}</div>'
        f'<div class="destaque-valor">{valor_str}</div>'
        f'<div class="destaque-sub">{subtitulo}</div></div></div>'
    )
    st.markdown(html, unsafe_allow_html=True)


def _renderizar_menu_usuario_logado(user: dict):
    nick_plat = user.get("nickname_wakfu") or "Jogador"
    tag_ankama = user.get("ankama_tag") or ""
    st.success(f"Conectado: **{nick_plat}** ({user['servidor']})")
    if tag_ankama:
        st.caption(f"Conta Ankama: **{tag_ankama}**")
    chars = user.get("personagens") or []
    if chars:
        nomes_str = ", ".join(c["nome"] for c in chars)
        st.caption(f"Personagens ({user['servidor']}): **{nomes_str}**")

    if st.button("Ver perfil", use_container_width=True):
        _navegar_para_perfil()

    with st.expander("Privacidade da Conta Ankama", expanded=False):
        ankama_publica = st.toggle(
            "Mostrar minha Conta Ankama no Perfil",
            value=bool(user.get("ankama_tag_publica", True)),
            key="privacidade_ankama_publica",
        )
        st.caption(
            "Essa opção controla apenas se a sua Conta Ankama aparece no perfil. "
            "Perfis, personagens e partidas são públicos e pesquisáveis por padrão."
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

    if st.button("Sair", use_container_width=True):
        st.session_state["user_session"] = None
        st.session_state["combates_sincronizados_sessao"] = set()
        _navegar_para_inicio()


def _renderizar_formulario_login():
    st.subheader("Entrar")
    email_in = st.text_input("E-mail:", key="login_email")
    senha_in = st.text_input("Senha:", type="password", key="login_senha")
    if st.button("🔐 Entrar", use_container_width=True):
        ok, msg, dados_u = login_usuario(email_in, senha_in)
        if ok:
            st.session_state["user_session"] = dados_u
            _navegar_para_perfil()
        else:
            st.error(msg)

    st.divider()
    st.markdown("**Criar uma conta nova**")
    st.caption(
        "Baixe e abra o Companion Agent para cadastrar seu e-mail, senha e Conta Ankama. "
        "A busca de personagens será feita no seu computador."
    )
    renderizar_botao_companion()
    st.caption(
        "1. Instale e abra o Companion Agent. 2. Selecione **Criar conta**. "
        "3. Informe seus dados e busque os personagens. 4. Use o mesmo e-mail e senha para entrar aqui."
    )


def renderizar_bloco_conta_sidebar():
    st.session_state.setdefault("user_session", None)
    st.session_state.setdefault("chars_encontrados_reg", [])

    if not get_supabase_client():
        return

    user = st.session_state["user_session"]
    rotulo_conta = "👤 Entrar / Criar Conta" if not user else f"👤 {user.get('nickname_wakfu') or 'Minha Conta'}"
    with st.popover(rotulo_conta, use_container_width=True):
        if user:
            _renderizar_menu_usuario_logado(user)
        else:
            _renderizar_formulario_login()


def _renderizar_barra_navegacao():
    st.markdown("#### ⚔️ Wakfu Combat Analytics · Versão Alfa")
    user = st.session_state.get("user_session")
    servidor_padrao = (user or {}).get("servidor") or "Ogrest"
    idx_srv = SERVIDORES_DISPONIVEIS.index(servidor_padrao) if servidor_padrao in SERVIDORES_DISPONIVEIS else 0

    col_inicio, col_conta, col_busca = st.columns([0.8, 1.35, 2.55], vertical_alignment="top")
    with col_inicio:
        st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)
        if st.button("Início", use_container_width=True):
            _navegar_para_inicio()
    with col_conta:
        st.markdown('<div style="height:24px;"></div>', unsafe_allow_html=True)
        renderizar_bloco_conta_sidebar()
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
                    placeholder="Ex.: Aria, Tag#0000 ou ID da partida...",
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


def renderizar_sidebar():
    _renderizar_barra_navegacao()
    return (
        "🌐 Todos",
        DEFAULT_LOG_PATH,
        False,
        False,
        dict(_PESOS_PADRAO_DASHBOARD or DEFAULT_SCORE_TT_WEIGHTS),
    )


def _sincronizar_combates_automaticamente(combates_brutos: list, pesos_mvp: dict, user_session: dict) -> set:
    if not user_session or not combates_brutos:
        return set()

    sincronizados = st.session_state.setdefault("combates_sincronizados_sessao", set())
    resolvidos_chamada = set()
    novos_salvos = 0

    for comb in combates_brutos:
        df = comb.df
        parts = comb.participantes
        if df.empty or len(parts) < 2:
            continue

        h_luta = comb.match_id or gerar_hash_luta(df, parts)
        if h_luta in sincronizados:
            resolvidos_chamada.add(h_luta)
            continue

        classes_c = {p: comb.classes.get(p, "Desconhecida") for p in parts}
        tipo_c = classificar_tipo_combate(comb.classes, comb.mode)
        if tipo_c == "PvM":
            times_c = times_padrao_pvm(parts)
        else:
            times_c = {p: ("Azul" if i % 2 == 0 else "Vermelho") for i, p in enumerate(parts)}

        sc_mvp, det_papel = calcular_pontuacao_mvp(df, parts, comb.nocauteados, pesos_mvp, times_c)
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
    if not user_session:
        return []
    pendentes_nuvem = buscar_logs_pendentes_usuario(user_session)
    if not pendentes_nuvem:
        return []

    combates_fila = []
    itens_com_hashes = []

    for item in pendentes_nuvem:
        extraidos = extrair_combates_do_log(item.get("linhas_combate") or [])
        hashes_item = []
        for comb in extraidos:
            if not comb.df.empty and len(comb.participantes) >= 2:
                h_luta = comb.match_id or gerar_hash_luta(comb.df, comb.participantes)
                hashes_item.append(h_luta)
        combates_fila.extend(extraidos)
        itens_com_hashes.append((item["id"], hashes_item))

    resolvidos = (
        _sincronizar_combates_automaticamente(combates_fila, pesos_mvp, user_session)
        if combates_fila
        else set()
    )

    for item_id, hashes_item in itens_com_hashes:
        if all(h in resolvidos for h in hashes_item):
            marcar_log_pendente_processado(item_id, user_session)

    return combates_fila


def _sincronizar_combates_usuario(user_session: dict, caminho_log: str, pesos_mvp: dict):
    linhas = ler_ultimas_linhas_log(caminho_log)
    combates_todos = extrair_combates_do_log(linhas)

    combates_agente = _processar_fila_agente_local(pesos_mvp, user_session)
    if combates_agente:
        ids_existentes = {
            c.match_id or gerar_hash_luta(c.df, c.participantes)
            for c in combates_todos
        }
        for c_ag in combates_agente:
            match_id = c_ag.match_id or gerar_hash_luta(c_ag.df, c_ag.participantes)
            if match_id not in ids_existentes:
                combates_todos.append(c_ag)
                ids_existentes.add(match_id)

    if combates_todos:
        _sincronizar_combates_automaticamente(combates_todos, pesos_mvp, user_session)


def _renderizar_conteudo_dashboard(modo_jogo: str, caminho_log: str, modo_transmissao: bool, pesos_mvp: dict):
    user_session = st.session_state.get("user_session")
    rota_publica = resolve_public_route(st.query_params)
    if rota_publica:
        renderizar_rota_publica(rota_publica)
        return

    if not user_session or st.session_state.get("pagina_atual") == "inicio":
        renderizar_home_publica()
        return

    _sincronizar_combates_usuario(user_session, caminho_log, pesos_mvp)
    renderizar_perfil_pessoal_opgg(user_session)


def iniciar_aplicacao():
    st.set_page_config(page_title="Wakfu Combat Analytics · Versão Alfa", page_icon="⚔️", layout="wide")
    st.markdown(f"<style>{ler_css('estilo_app.css')}</style>", unsafe_allow_html=True)
    st.markdown(
        """
        <style>
        section[data-testid="stSidebar"] { display: none !important; }
        [data-testid="stHeader"] { background: transparent; }
        .block-container { padding-top: 1.25rem; }
        div[data-baseweb="input"]:has(input[aria-label="Tag:"]) {
            position: relative !important;
        }
        div[data-baseweb="input"]:has(input[aria-label="Tag:"])::before {
            content: "#";
            position: absolute;
            left: 12px;
            top: 50%;
            transform: translateY(-50%);
            color: #C8AA6E;
            font-weight: 800;
            font-size: 15px;
            pointer-events: none;
            z-index: 5;
        }
        input[aria-label="Tag:"] {
            padding-left: 26px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if not st.session_state.get("user_session") and st.query_params.get("uid"):
        sessao_restaurada = restaurar_sessao_por_user_id(st.query_params.get("uid"))
        if sessao_restaurada:
            st.session_state["user_session"] = sessao_restaurada

    modo_jogo, caminho_log, auto_refresh, modo_transmissao, pesos_mvp = renderizar_sidebar()

    aba_ativa = st.session_state.get("aba_principal_selecionada", "")
    pagina_atual = st.session_state.get("pagina_atual", "perfil" if st.session_state.get("user_session") else "inicio")
    usar_refresh_vivo = (
        bool(st.session_state.get("user_session"))
        and auto_refresh
        and not resolve_public_route(st.query_params)
        and pagina_atual not in ("inicio", "perfil")
        and aba_ativa != "👤 Meu Perfil & Histórico (tiktatics.gg)"
    )

    @st.fragment(run_every=3 if usar_refresh_vivo else None)
    def fragmento_dashboard():
        _renderizar_conteudo_dashboard(modo_jogo, caminho_log, modo_transmissao, pesos_mvp)

    fragmento_dashboard()