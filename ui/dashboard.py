import os
from urllib.parse import quote
import pandas as pd
import streamlit as st
from analytics.public_routes import resolve_public_route
from config.constants import CLASSES_WAKFU, DEFAULT_LOG_PATH, SERVIDORES_DISPONIVEIS
from models.combat import Combat
from parser.log_reader import ler_ultimas_linhas_log
from parser.combat_parser import extrair_combates_do_log
from services.icon_cache import ler_css, carregar_icone_local, obter_icone_magia_b64
from services.companion_download import carregar_companion_agent, obter_url_download_companion
from services.mvp import detectar_time_vencedor, calcular_pontuacao_mvp, identificar_mvp_e_svp
from services.class_detector import classificar_tipo_combate
from services.badges import calcular_badges_partida
from services.ankama_profile import buscar_personagens_ankama
from services.database import (
    get_supabase_client, registrar_usuario, login_usuario,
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


def renderizar_botao_companion():
    url = obter_url_download_companion()
    if url:
        st.link_button(
            "⬇️ Baixar Companion Agent",
            url,
            use_container_width=True,
            help="Instale o Companion Agent no Windows para monitorar o wakfu_chat.log.",
        )
    else:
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


def renderizar_bloco_conta_sidebar():
    if "user_session" not in st.session_state:
        st.session_state["user_session"] = None
    if "chars_encontrados_reg" not in st.session_state:
        st.session_state["chars_encontrados_reg"] = []

    sb = get_supabase_client()
    if not sb:
        return

    user = st.session_state["user_session"]
    rotulo_conta = "👤 Entrar / Criar Conta" if not user else f"👤 {user.get('nickname_wakfu') or 'Minha Conta'}"
    with st.popover(rotulo_conta, use_container_width=True):
        if not sb:
            st.warning("Supabase não configurado. Login e sincronização estão indisponíveis.")

        if user:
            nick_plat = user.get("nickname_wakfu") or "Jogador"
            tag_ankama = user.get("ankama_tag") or ""
            st.success(f"Conectado: **{nick_plat}** ({user['servidor']})")
            if tag_ankama:
                st.caption(f"Conta Ankama: **{tag_ankama}**")
            chars = user.get("personagens") or []
            if chars:
                nomes_str = ", ".join(c["nome"] for c in chars)
                st.caption(f"Personagens ({user['servidor']}): **{nomes_str}**")
            st.caption(f"ELO PvP: **{user.get('elo_pvp', 1000)}**")

            if st.button("Ver perfil", use_container_width=True):
                st.query_params.clear()
                st.session_state["combate_historico_aberto"] = None
                st.session_state["pagina_atual"] = "perfil"
                st.session_state["aba_principal_selecionada"] = "👤 Meu Perfil & Histórico (tiktatics.gg)"
                st.rerun(scope="app")

            with st.expander("Privacidade da Conta Ankama", expanded=True):
                ankama_publica = st.toggle(
                    "Mostrar minha Conta Ankama no Perfil",
                    value=bool(user.get("ankama_tag_publica", False)),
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
                st.session_state["combate_historico_aberto"] = None
                st.session_state["pagina_atual"] = "inicio"
                st.session_state["aba_principal_selecionada"] = "📊 Placar Interativo & Análise"
                st.rerun(scope="app")
        else:
            aba_login, aba_reg = st.tabs(["Entrar", "Criar Conta"])
            with aba_login:
                email_in = st.text_input("E-mail:", key="login_email")
                senha_in = st.text_input("Senha:", type="password", key="login_senha")
                if st.button("🔐 Entrar", use_container_width=True):
                    ok, msg, dados_u = login_usuario(email_in, senha_in)
                    if ok:
                        st.session_state["user_session"] = dados_u
                        st.session_state["pagina_atual"] = "perfil"
                        st.session_state["aba_principal_selecionada"] = "👤 Meu Perfil & Histórico (tiktatics.gg)"
                        st.rerun(scope="app")
                    else:
                        st.error(msg)

            with aba_reg:
                nick_plat = st.text_input(
                    "Seu Nickname na Plataforma:",
                    placeholder="Ex: Caius Vinius",
                    key="reg_nick_plat"
                )

                st.caption("Conta Ankama (para vincular seus personagens):")
                col_nome_acc, col_num_acc = st.columns([1.8, 1.3])
                with col_nome_acc:
                    acc_nome = st.text_input(
                        "Conta:",
                        placeholder="Daarc",
                        label_visibility="collapsed",
                        key="reg_acc_nome"
                    )
                with col_num_acc:
                    acc_num_raw = st.text_input(
                        "Tag:",
                        placeholder="7516",
                        max_chars=6,
                        label_visibility="collapsed",
                        key="reg_acc_num"
                    )
                    acc_num = "".join(ch for ch in acc_num_raw if ch.isdigit())
                    if acc_num != acc_num_raw:
                        st.caption("⚠️ Apenas números (0-9).")

                tag_in = f"{acc_nome.strip()}#{acc_num}" if (acc_nome.strip() or acc_num) else ""
                srv_in = SERVIDORES_DISPONIVEIS[0]
                st.caption(f"Servidor: {srv_in}")

                if acc_nome.strip() and acc_num:
                    slug_nome = acc_nome.strip().replace(" ", "-")
                    slug_seguro = quote(slug_nome, safe="-")
                    url_perfil_ankama = f"https://account.ankama.com/en/ankama-profile/{slug_seguro}-{acc_num}/Wakfu"
                    st.link_button("🔗 Conferir perfil Ankama", url_perfil_ankama, use_container_width=True)

                if st.button("🔍 Buscar Personagens", use_container_width=True):
                    ok_b, msg_b, lista_p = buscar_personagens_ankama(tag_in, srv_in)
                    st.session_state["chars_encontrados_reg"] = lista_p
                    if ok_b:
                        st.success(msg_b)
                    else:
                        st.warning(msg_b)

                chars_reg = st.session_state["chars_encontrados_reg"]
                if chars_reg:
                    resumo_chars = ", ".join(
                        f"{c['nome']} ({c['classe']}{' • Nvl ' + str(c['nivel']) if c.get('nivel') else ''})"
                        for c in chars_reg
                    )
                    st.caption(f"Personagens vinculados: **{resumo_chars}**")

                email_reg = st.text_input("E-mail:", key="reg_email")
                senha_reg = st.text_input("Senha (mín. 6 caracteres):", type="password", key="reg_senha")
                if st.button("✨ Registrar", use_container_width=True):
                    if not nick_plat.strip():
                        st.warning("Escolha seu Nickname na Plataforma.")
                    elif not acc_nome.strip() or not acc_num:
                        st.warning("Informe sua Conta Ankama e os números após o # (ex: Daarc #7516).")
                    else:
                        ok, msg = registrar_usuario(
                            email_reg, senha_reg, nick_plat, tag_in, chars_reg,
                            srv_in, consentimento_compartilhamento=False
                        )
                        if ok:
                            st.session_state["chars_encontrados_reg"] = []
                            st.success(msg)
                        else:
                            st.error(msg)


def renderizar_sidebar():
    st.markdown("#### ⚔️ Wakfu Combat Analytics · Versão Alfa")
    usuario_logado = bool(st.session_state.get("user_session"))
    colunas_nav = st.columns([1, 2.2, 1.2] if usuario_logado else [1, 3.2], vertical_alignment="center")
    col_inicio, col_conta = colunas_nav[:2]
    with col_inicio:
        if st.button("Início", use_container_width=True):
            st.query_params.clear()
            st.session_state["combate_historico_aberto"] = None
            st.session_state["pagina_atual"] = "inicio"
            st.session_state["aba_principal_selecionada"] = "📊 Placar Interativo & Análise"
            st.rerun(scope="app")
    with col_conta:
        renderizar_bloco_conta_sidebar()

    if not usuario_logado:
        st.divider()
        return "⚔️ PvP (Jogadores)", DEFAULT_LOG_PATH, False, False, {
            "dano": 0.8, "cura": 0.8, "armadura_aliado": 0.6,
            "armadura_sobrevivencia": 0.4, "cura_sobrevivencia": 0.4,
            "tanque": 0.5, "papm": 15, "res": 0.5,
        }

    with colunas_nav[2]:
        with st.popover("⚙️ Configurar painel", use_container_width=True):
            modo_jogo = st.radio(
                "Modo de Relatório:",
                ["⚔️ PvP (Jogadores)", "🐉 PvM (Chefes / Calabouço)", "🌐 Todos"],
                index=0,
                key="modo_relatorio_nav",
            )
            auto_refresh = st.toggle("Monitorar lutas ao vivo (3s)", value=True)
            modo_transmissao = st.toggle("Modo Transmissão", value=False)
            with st.expander("Pasta do Instalador Wakfu"):
                caminho_log = st.text_input("Caminho wakfu_chat.log:", value=DEFAULT_LOG_PATH)
                if os.path.exists(caminho_log):
                    st.caption("Log do jogo conectado.")
                else:
                    st.warning("Log não encontrado neste caminho.")
            with st.expander("Pesos do Score TT"):
                pesos_mvp = {
                    "dano": st.slider("Dano em inimigos (pts / 100 PV)", 0.2, 2.0, 0.8, 0.1),
                    "cura": st.slider("Cura em aliados (pts / 100 PV)", 0.2, 2.0, 0.8, 0.1),
                    "armadura_aliado": st.slider("Armadura em aliados (pts / 100 Arm.)", 0.0, 2.0, 0.6, 0.1),
                    "armadura_sobrevivencia": st.slider("Armadura própria para sobrevivência (pts / 100 Arm.)", 0.0, 1.0, 0.4, 0.1),
                    "cura_sobrevivencia": st.slider("Cura própria para sobrevivência (pts / 100 PV)", 0.0, 1.0, 0.4, 0.1),
                    "tanque": st.slider("Dano sofrido e escudo absorvido (pts / 100 PV)", 0.0, 2.0, 0.5, 0.1),
                    "papm": st.slider("PA/PM removido de inimigos (pts / unid.)", 5, 30, 15, 1),
                    "res": st.slider("RES removida de inimigos (pts / ponto)", 0.1, 1.5, 0.5, 0.1),
                }

    st.divider()
    return modo_jogo, caminho_log, auto_refresh, modo_transmissao, pesos_mvp


def _sincronizar_combates_automaticamente(combates_brutos: list, pesos_mvp: dict, user_session: dict):
    if not user_session or not combates_brutos:
        return

    if "combates_sincronizados_sessao" not in st.session_state:
        st.session_state["combates_sincronizados_sessao"] = set()

    sincronizados = st.session_state["combates_sincronizados_sessao"]
    novos_salvos = 0

    for comb in combates_brutos:
        df = comb.df
        parts = comb.participantes
        if df.empty or len(parts) < 2:
            continue

        h_luta = comb.match_id or gerar_hash_luta(df, parts)
        if h_luta in sincronizados:
            continue

        classes_c = {p: comb.classes.get(p, "Desconhecida") for p in parts}
        tipo_c = classificar_tipo_combate(comb.classes, comb.mode)
        if tipo_c == "PvM":
            times_c = {p: ("Vermelho" if classes_c[p] == "Desconhecida" else "Azul") for p in parts}
        else:
            times_c = {p: ("Azul" if i % 2 == 0 else "Vermelho") for i, p in enumerate(parts)}

        sc_mvp, det_papel = calcular_pontuacao_mvp(df, parts, comb.nocauteados, pesos_mvp, times_c)
        vencedor_c = detectar_time_vencedor(parts, times_c, comb.nocauteados, "Auto (Detectar por K.O.)")
        mvp_j, svp_j = identificar_mvp_e_svp(parts, times_c, sc_mvp, vencedor_c, comb.nocauteados)

        ok, _ = salvar_combate_nuvem(
            comb, tipo_c, times_c, classes_c, sc_mvp, det_papel,
            mvp_j, svp_j, vencedor_c, user_session
        )
        if ok:
            sincronizados.add(h_luta)
            novos_salvos += 1

    if novos_salvos > 0:
        st.toast(f"☁️ {novos_salvos} partida(s) sincronizada(s) automaticamente no histórico!", icon="✅")


def _processar_fila_agente_local(pesos_mvp: dict, user_session: dict) -> list:
    if not user_session:
        return []
    pendentes_nuvem = buscar_logs_pendentes_usuario(user_session)
    if not pendentes_nuvem:
        return []

    combates_fila = []
    for item in pendentes_nuvem:
        extraidos = extrair_combates_do_log(item.get("linhas_combate") or [])
        combates_fila.extend(extraidos)
        marcar_log_pendente_processado(item["id"], user_session)

    if combates_fila:
        _sincronizar_combates_automaticamente(combates_fila, pesos_mvp, user_session)

    return combates_fila


def _renderizar_conteudo_dashboard(modo_jogo: str, caminho_log: str, modo_transmissao: bool, pesos_mvp: dict):
    user_session = st.session_state.get("user_session")
    rota_publica = resolve_public_route(st.query_params)
    if rota_publica:
        renderizar_rota_publica(rota_publica)
        return
    if not user_session or st.session_state.get("pagina_atual") == "inicio":
        renderizar_home_publica()
        return

    titulo_app = "⚔️ RELATÓRIO DE COMBATE PVP" if "PvP" in modo_jogo else (
        "🐉 RELATÓRIO DE COMBATE PVM" if "PvM" in modo_jogo else "⚔️ RELATÓRIO DE COMBATE WAKFU"
    )
    st.title(titulo_app)

    linhas = ler_ultimas_linhas_log(caminho_log)
    combates_todos = extrair_combates_do_log(linhas)

    if user_session:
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

        renderizar_perfil_pessoal_opgg(user_session)
        return

    if modo_jogo == "⚔️ PvP (Jogadores)":
        combates = [c for c in combates_todos if classificar_tipo_combate(c.classes, c.mode) == "PvP"]
    elif modo_jogo == "🐉 PvM (Chefes / Calabouço)":
        combates = [c for c in combates_todos if classificar_tipo_combate(c.classes, c.mode) == "PvM"]
    else:
        combates = combates_todos

    # Verifica se o usuário clicou em um card de partida (?combate_id=...)
    combate_id_param = st.query_params.get("combate_id")
    if combate_id_param:
        try:
            dados_comb = carregar_combate_por_id(str(combate_id_param))
            if dados_comb and dados_comb.get("eventos_json"):
                df_hist = pd.DataFrame(dados_comb["eventos_json"])
                classes_hist = dados_comb.get("classes_json") or {}
                nocautes_hist = dados_comb.get("nocautes_json") or {}

                st.session_state["combate_historico_aberto"] = Combat(
                    titulo=dados_comb.get("titulo", "Partida Histórica"),
                    df=df_hist,
                    classes=classes_hist,
                    nocauteados=set(nocautes_hist.keys()),
                    nocautes_turnos=nocautes_hist
                )
                st.session_state["aba_principal_selecionada"] = "📊 Placar Interativo & Análise"
            else:
                st.warning("Os detalhes de eventos desta partida não estão disponíveis no banco.")
        except Exception as e:
            st.error(f"Não foi possível carregar o relatório da partida: {e}")
        finally:
            st.query_params.clear()

    combate_hist = st.session_state.get("combate_historico_aberto")
    if combate_hist:
        col_aviso, col_voltar = st.columns([4, 1.2])
        col_aviso.info(f"📂 Visualizando partida salva no histórico: **{combate_hist.titulo}**")
        if col_voltar.button("↩️ Voltar ao Meu Perfil", use_container_width=True):
            st.session_state["combate_historico_aberto"] = None
            if user_session:
                st.session_state["aba_principal_selecionada"] = "👤 Meu Perfil & Histórico (tiktatics.gg)"
            st.rerun(scope="app")
        combates = [combate_hist]

    if not combates and not user_session:
        if not os.path.exists(caminho_log):
            st.warning(
                f"⚠️ Arquivo de log do Wakfu não encontrado em `{caminho_log}`. "
                "Abra o jogo ou ajuste o caminho em **⚙️ Pasta do Instalador Wakfu** na barra lateral."
            )
        else:
            st.info(f"Aguardando partidas no modo **{modo_jogo}** no log do Wakfu...")
        return

    if user_session:
        abas_principais = [
            "👤 Meu Perfil & Histórico (tiktatics.gg)",
            "📊 Placar Interativo & Análise",
            "📸 Card Resumo para Transmissão / Discord"
        ]
    else:
        abas_principais = [
            "📊 Placar Interativo & Análise",
            "📸 Card Resumo para Transmissão / Discord"
        ]

    if "aba_principal_selecionada" not in st.session_state or st.session_state["aba_principal_selecionada"] not in abas_principais:
        st.session_state["aba_principal_selecionada"] = abas_principais[0]

    aba_view = st.radio(
        "Modo de Exibição:",
        abas_principais,
        horizontal=True,
        label_visibility="collapsed",
        key="aba_principal_selecionada"
    )

    if aba_view == "👤 Meu Perfil & Histórico (tiktatics.gg)" and user_session:
        st.write("")
        renderizar_perfil_pessoal_opgg(user_session)
        return

    if not combates:
        st.info(f"Aguardando partidas no modo **{modo_jogo}** no log do Wakfu...")
        return

    opcoes_combates = [c.titulo for c in combates]
    escolha = st.selectbox(
        "Partida:",
        opcoes_combates,
        index=len(opcoes_combates) - 1,
        label_visibility="collapsed" if modo_transmissao else "visible"
    )
    combate_atual = next(c for c in combates if c.titulo == escolha)

    df = combate_atual.df
    participantes = combate_atual.participantes
    config_classes = {p: combate_atual.classes.get(p, "Desconhecida") for p in participantes}

    tipo_partida = classificar_tipo_combate(combate_atual.classes, combate_atual.mode)
    if tipo_partida == "PvM":
        config_times = {
            p: ("Vermelho" if config_classes[p] == "Desconhecida" else "Azul")
            for p in participantes
        }
    else:
        config_times = {p: ("Azul" if i % 2 == 0 else "Vermelho") for i, p in enumerate(participantes)}

    vencedor_manual = "Auto (Detectar por K.O.)"

    if not modo_transmissao:
        with st.expander("👥 Ajustar Times (Azul vs Vermelho), Classes e Vencedor", expanded=False):
            vencedor_manual = st.radio(
                "Equipe Vencedora (Define quem leva a Coroa MVP):",
                ["Auto (Detectar por K.O.)", "Azul", "Vermelho"],
                horizontal=True,
                key=f"vencedor_{escolha}"
            )
            st.divider()
            cols = st.columns(min(len(participantes), 4))
            lista_classes = list(CLASSES_WAKFU.keys())
            for idx, jogador in enumerate(participantes):
                with cols[idx % len(cols)]:
                    st.markdown(f"**{jogador}**")
                    config_times[jogador] = st.radio(
                        "Time:", ["Azul", "Vermelho"],
                        index=0 if config_times[jogador] == "Azul" else 1,
                        key=f"time_{escolha}_{jogador}", horizontal=True
                    )
                    cls_atual = config_classes[jogador]
                    idx_cls = lista_classes.index(cls_atual) if cls_atual in lista_classes else len(lista_classes) - 1
                    config_classes[jogador] = st.selectbox(
                        "Classe:", lista_classes, index=idx_cls, key=f"cls_{escolha}_{jogador}"
                    )

    scores_mvp, detalhes_papel = calcular_pontuacao_mvp(df, participantes, combate_atual.nocauteados, pesos_mvp, config_times)
    time_vencedor = detectar_time_vencedor(participantes, config_times, combate_atual.nocauteados, vencedor_manual)
    mvp_jogador, svp_jogador = identificar_mvp_e_svp(participantes, config_times, scores_mvp, time_vencedor, combate_atual.nocauteados)
    badges_jogadores = calcular_badges_partida(
        df, participantes, config_times, config_classes, combate_atual.nocautes_turnos
    )

    df_danos = df[df["Tipo"] == "Dano"]
    df_curas = df[df["Tipo"] == "Cura"]

    c_dest1, c_dest2, c_dest3 = st.columns(3)
    with c_dest1:
        if not df_danos.empty:
            maior_hit = df_danos.loc[df_danos["Valor"].idxmax()]
            renderizar_card_destaque(
                "💥 Maior Golpe da Luta",
                f"{int(maior_hit['Valor']):,} PV".replace(",", "."),
                f"<b>{maior_hit['Atacante']}</b> ({maior_hit['Magia']} • T{maior_hit['Turno']})",
                nome_magia=maior_hit["Magia"]
            )
    with c_dest2:
        if not df_curas.empty:
            maior_cura = df_curas.loc[df_curas["Valor"].idxmax()]
            renderizar_card_destaque(
                "💚 Maior Cura da Luta",
                f"{int(maior_cura['Valor']):,} PV".replace(",", "."),
                f"<b>{maior_cura['Atacante']}</b> ({maior_cura['Magia']} • T{maior_cura['Turno']})",
                nome_magia=maior_cura["Magia"]
            )
    with c_dest3:
        if mvp_jogador:
            mvp_pts_fmt = f"{scores_mvp[mvp_jogador]:.2f}".replace(".", ",") + " pts"
            papel_mvp = detalhes_papel.get(mvp_jogador, "Destaque")
            classe_mvp = config_classes.get(mvp_jogador, "Desconhecida")
            linha_svp = ""
            if svp_jogador:
                svp_pts_fmt = f"{scores_mvp[svp_jogador]:.2f}".replace(".", ",") + " pts"
                linha_svp = f"<br><span style='color:#A09B8C; font-size:12px;'>🛡️ SVP: <b>{svp_jogador}</b> ({svp_pts_fmt})</span>"

            renderizar_card_destaque(
                "👑 MVP da Partida",
                mvp_pts_fmt,
                f"<b>{mvp_jogador}</b> ({classe_mvp} • {papel_mvp}){linha_svp}",
                icone_custom_b64=carregar_icone_local(classe_mvp)
            )

    st.divider()

    if aba_view == "📊 Placar Interativo & Análise":
        st.write("")
        renderizar_placar_interativo(
            df, participantes, config_times, config_classes,
            scores_mvp, detalhes_papel, mvp_jogador, svp_jogador,
            badges_jogadores=badges_jogadores,
            pesos_mvp=pesos_mvp,
            nocautes_turnos=combate_atual.nocautes_turnos
        )
        st.divider()
        st.subheader("📊 Análise Comparativa por Equipe")
        renderizar_analise_equipes(
            df, participantes, config_times, config_classes,
            scores_mvp, mvp_jogador, svp_jogador
        )
        st.divider()
        st.subheader("⏱️ Linha do Tempo — Evolução & Momentos-Chave")
        renderizar_linha_do_tempo(
            df, participantes, config_times,
            combate_atual.nocautes_turnos, combate_atual.nocauteados, pesos_mvp
        )
    elif aba_view == "📸 Card Resumo para Transmissão / Discord":
        st.write("")
        renderizar_card_exportacao(
            escolha, df, participantes, config_times, config_classes,
            scores_mvp, detalhes_papel, mvp_jogador, svp_jogador, time_vencedor,
            badges_jogadores=badges_jogadores
        )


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
        unsafe_allow_html=True
    )

    if not st.session_state.get("user_session") and st.query_params.get("uid"):
        sessao_restaurada = restaurar_sessao_por_user_id(st.query_params.get("uid"))
        if sessao_restaurada:
            st.session_state["user_session"] = sessao_restaurada

    modo_jogo, caminho_log, auto_refresh, modo_transmissao, pesos_mvp = renderizar_sidebar()

    # Só ativa o auto-refresh de 3s quando estiver na aba de placar ao vivo (evita tela branca no login/perfil/busca)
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