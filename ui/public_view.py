"""Views públicas do Wakfu Combat Analytics: Home, Busca, Perfil Público, Rankings, FAQ e Relatório."""

from html import escape
from typing import Callable

import pandas as pd
import streamlit as st

from analytics.competitive_meta import MIN_PARTIDAS_RANKING
from analytics.event_normalizer import normalizar_eventos
from analytics.match_insights import generate_match_insights
from config.constants import (
    DISCORD_CONTATO_URL,
    MAX_PLAYERS_PER_TEAM,
    SERVIDORES_DISPONIVEIS,
    SERVIDORES_EM_BREVE,
)
from services.badges import calcular_badges_partida
from services.class_detector import (
    classificar_tipo_combate,
    deduzir_vencedor_por_eliminacao,
    inferir_classes_por_eventos,
    times_padrao_pvm,
)
from services.database import (
    buscar_partidas_publicas,
    buscar_perfis_publicos,
    carregar_partida_publica,
    carregar_perfil_publico,
)
from services.icon_cache import carregar_icone_local
from services.mvp import calcular_pontuacao_mvp, identificar_mvp_e_svp
from services.score_tt import DEFAULT_SCORE_TT_WEIGHTS, SCORE_TT_VERSION
from ui.changelog_view import renderizar_pagina_novidades, renderizar_resumo_novidades_home
from ui.placar import renderizar_placar_interativo
from ui.profile_view import renderizar_perfil_publico_opgg
from ui.rankings_view import (
    renderizar_pagina_rankings_e_meta,
    renderizar_painel_rankings_e_meta,
)
from ui.shared_ui import (
    avatar_classe_html,
    formatar_badges_ranked_pvm,
    navegar_query,
    render_html,
    renderizar_botao_copiar_link,
    renderizar_cta_companion,
)
from ui.team_analysis import renderizar_analise_equipes
from ui.timeline_view import renderizar_linha_do_tempo


def _html_publico(conteudo: str) -> None:
    render_html(conteudo)


def _formatar_timestamp(valor) -> str:
    return str(valor or "")[:16].replace("T", " ").strip() or "Recente"


def _renderizar_estado_vazio_publico(titulo: str, mensagem: str):
    st.title(titulo)
    st.info(mensagem)
    if st.button("Voltar à página inicial"):
        navegar_query(pagina="inicio")
    renderizar_rodape_publico()


# ---------------------------------------------------------------------------
# Popover de Login & Criação de Conta (Cabeçalho em 2 Colunas)
# ---------------------------------------------------------------------------

def renderizar_conteudo_popover_conta(
    autenticar_fn: Callable[[str, str], dict | None] | None = None,
    *,
    session_user_key: str = "user_session",
):
    """Renderiza o conteúdo em 2 colunas do popover 'Entrar / Criar Conta' no cabeçalho."""
    _html_publico("""
    <style>
    div[data-testid="stPopoverBody"] {
        width: min(720px, 94vw) !important;
        max-width: 94vw !important;
    }
    </style>
    """)

    col_login, col_criar = st.columns([1.0, 1.25], gap="large")

    with col_login:
        st.markdown("#### 🔐 Já Possui Conta?")
        st.caption("Entre com o e-mail e a senha cadastrados no Companion Agent.")
        email = st.text_input("E-mail:", placeholder="seu@email.com", key="header_popover_login_email")
        senha = st.text_input("Senha:", type="password", placeholder="••••••••", key="header_popover_login_senha")
        if st.button("🔓 Entrar", type="primary", use_container_width=True, key="header_popover_btn_entrar"):
            if not email.strip() or not senha:
                st.warning("Informe seu e-mail e senha para entrar.")
            elif autenticar_fn is None:
                st.error("Serviço de autenticação não configurado no cabeçalho.")
            else:
                usuario = autenticar_fn(email.strip(), senha)
                if usuario:
                    st.session_state[session_user_key] = usuario
                    st.rerun()
                else:
                    st.error("E-mail ou senha inválidos.")

    with col_criar:
        st.markdown("#### 🚀 Criar Conta & Ganhar Badge Fundador")
        _html_publico("""
        <div style="background:rgba(10,200,185,0.09);border:1px solid rgba(10,200,185,0.35);
        border-left:3px solid #0AC8B9;border-radius:7px;padding:9px 11px;margin-bottom:10px;
        font-size:12px;color:#F0E6D2;line-height:1.45;">
            <b style="color:#0AC8B9;">🏅 Participe do projeto desde o início!</b><br>
            Baixe o <b>Companion Agent</b> para criar sua conta, sincronizar suas DGs moduladas (Estase 2+)
            e garantir a <b>badge exclusiva de Fundador</b> no seu perfil.
        </div>
        """)
        renderizar_cta_companion("⬇️ Baixar Companion Agent (Windows)")
        _html_publico("""
        <div style="font-size:11.5px;color:#C8C5BD;line-height:1.55;margin-top:8px;">
            <b>Como criar sua conta:</b><br>
            1. Instale e abra o <b>WakfuCombatSync.exe</b> no Windows.<br>
            2. Selecione <b>Criar conta</b> e cadastre seu e-mail, senha e personagens.<br>
            3. Vença DGs moduladas (Estase 2+) para conquistar o elo <b>🪵 Madeira de Freixo</b> e subir no Ranking.<br>
            4. Use o mesmo e-mail e senha ao lado para acessar por aqui.
        </div>
        """)


# ---------------------------------------------------------------------------
# Normalização unificada de partidas públicas
# ---------------------------------------------------------------------------

def _analisar_estrutura_combate(partida: dict) -> dict:
    jogadores = [dict(p) for p in (partida.get("participants") or []) if p.get("character_name")]
    participantes = [str(p["character_name"]) for p in jogadores]
    classes_json = partida.get("classes_json") or {}
    classes = {
        nome: str(classes_json.get(nome, p.get("class_name") or "Desconhecida") or "Desconhecida")
        for p, nome in zip(jogadores, participantes)
    }

    eventos = normalizar_eventos(partida.get("telemetry_json"), jogadores)
    classes = inferir_classes_por_eventos(classes, eventos)
    tipo_bruto = classificar_tipo_combate(classes, partida.get("match_type"))

    if tipo_bruto in {"PvM", "Ignorado"}:
        times = times_padrao_pvm(participantes, classes, eventos)
        tipo_normalizado = "PvM"
    else:
        times = {str(p["character_name"]): str(p.get("team") or "Azul") for p in jogadores}
        tipo_normalizado = tipo_bruto

    knockouts = {str(nome): int(turno) for nome, turno in (partida.get("knockouts_json") or {}).items()}
    vencedor = deduzir_vencedor_por_eliminacao(participantes, times, knockouts, partida.get("winner_team"))

    for jogador in jogadores:
        nome = str(jogador["character_name"])
        jogador["class_name"] = classes.get(nome, "Desconhecida")
        jogador["team"] = times.get(nome, jogador.get("team") or "Azul")

    return {
        "jogadores": jogadores,
        "participantes": participantes,
        "classes": classes,
        "times": times,
        "eventos": eventos,
        "knockouts": knockouts,
        "tipo_bruto": tipo_bruto,
        "tipo_normalizado": tipo_normalizado,
        "vencedor": vencedor,
    }


def _normalizar_partida_para_exibicao(partida: dict) -> dict:
    analise = _analisar_estrutura_combate(partida)
    partida["_is_mob_comum_ignorado"] = analise["tipo_bruto"] == "Ignorado"
    partida["_is_unranked_pvm_ignorado"] = analise["tipo_bruto"] == "PvM" and not bool(partida.get("is_ranked_pvm", False))
    partida["match_type"] = analise["tipo_normalizado"]
    if analise["vencedor"]:
        partida["winner_team"] = analise["vencedor"]
    partida["participants"] = analise["jogadores"]
    partida["classes_json"] = analise["classes"]
    return partida


def _filtrar_partidas_publicas_visiveis(partidas: list) -> list:
    visiveis = []
    for partida in partidas:
        norm = _normalizar_partida_para_exibicao(dict(partida))
        if not norm.get("_is_mob_comum_ignorado") and not norm.get("_is_unranked_pvm_ignorado"):
            visiveis.append(norm)
    return visiveis


# ---------------------------------------------------------------------------
# Cards de busca e feed público
# ---------------------------------------------------------------------------

def _selecionar_personagem_destaque(chars: list, termo_buscado: str) -> dict | None:
    termo_cf = termo_buscado.strip().casefold()
    return (
        next((c for c in chars if str(c.get("nome") or "").strip().casefold() == termo_cf), None)
        or next((c for c in chars if termo_cf and termo_cf in str(c.get("nome") or "").casefold()), None)
        or (chars[0] if chars else None)
    )


def _renderizar_card_perfil_busca(
    perfil: dict,
    indice: int,
    key_prefix: str,
    servidor_padrao: str,
    termo_buscado: str = "",
):
    chars = perfil.get("personagens") or []
    nome_conta = str(perfil.get("nickname_wakfu") or "").strip()
    servidor_exibir = str(perfil.get("servidor") or servidor_padrao or "Ogrest")
    eh_registrado = bool(perfil.get("is_registrado", True))

    char_envolvido = _selecionar_personagem_destaque(chars, termo_buscado)
    nome_char = str((char_envolvido or {}).get("nome") or nome_conta or termo_buscado or "Jogador")
    classe_principal = str((char_envolvido or {}).get("classe") or "Desconhecida")
    nivel_char = (char_envolvido or {}).get("nivel")
    nivel_txt = f" · Nv.{nivel_char}" if nivel_char else ""

    borda_cor = "#C8AA6E" if eh_registrado else "#F59E0B"
    avatar_html = avatar_classe_html(
        classe_principal, 48, borda=f"2px solid {borda_cor}", raio="10px", fallback_emoji="⚔️"
    )

    chip_envolvido = (
        f'<span style="display:inline-flex;align-items:center;gap:4px;background:#010A13;border:1px solid #1E2328;'
        f'border-radius:5px;padding:2px 7px;font-size:11px;color:#F0E6D2;">'
        f'{avatar_classe_html(classe_principal, 14, estilo_extra="vertical-align:middle;")} '
        f'{escape(nome_char)} <span style="color:#A09B8C;">{escape(classe_principal)}{nivel_txt}</span></span>'
    )
    chip_conta = (
        f'<span style="display:inline-flex;align-items:center;gap:4px;background:rgba(10,200,185,0.12);'
        f'border:1px solid rgba(10,200,185,0.4);border-radius:5px;padding:2px 7px;font-size:11px;color:#0AC8B9;font-weight:700;">'
        f'🔗 Conta TickTatics: {escape(nome_conta)}</span>'
        if eh_registrado and nome_conta else ""
    )
    badge_conta = (
        '<span style="background:rgba(10,200,185,0.16);color:#0AC8B9;border:1px solid rgba(10,200,185,0.4);'
        'font-size:10px;font-weight:700;padding:1px 6px;border-radius:4px;">✅ Conta Vinculada · Elegível ao Ranking</span>'
        if eh_registrado else
        '<span style="background:rgba(245,158,11,0.14);color:#FBBF24;border:1px solid rgba(245,158,11,0.4);'
        'font-size:10px;font-weight:700;padding:1px 6px;border-radius:4px;">⚠️ Sem Conta · Crie e ganhe a badge Fundador</span>'
    )

    c_card, c_btn = st.columns([5.2, 1], vertical_alignment="center")
    with c_card:
        _html_publico(f"""
        <div style="display:flex;align-items:center;gap:14px;background:linear-gradient(135deg,#0A1428 0%,#091428 100%);
        border:1px solid #1E2328;border-left:4px solid {borda_cor};border-radius:8px;padding:11px 14px;">
            {avatar_html}
            <div style="min-width:0;flex:1;">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span style="font-size:16px;font-weight:800;color:#F0E6D2;">{escape(nome_char)}</span>
                    {badge_conta}
                    <span style="font-size:12px;color:#A09B8C;">🌐 {escape(servidor_exibir)}</span>
                </div>
                <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px;">{chip_envolvido}{chip_conta}</div>
            </div>
        </div>
        """)
    with c_btn:
        if st.button("Ver Perfil", key=f"{key_prefix}_search_profile_{indice}_{perfil.get('id')}", use_container_width=True):
            navegar_query({"player": nome_char, "server": servidor_exibir})


def _bloco_destaque_partida(candidatos: list) -> str:
    destaque = next((p for p in candidatos if p.get("is_mvp")), None) or (
        max(candidatos, key=lambda p: float(p.get("score_mvp") or 0.0)) if candidatos else None
    )
    if not destaque:
        return '<div style="font-size:12px;color:#A09B8C;">Sem destaque</div>'

    av_mvp = avatar_classe_html(
        destaque.get("class_name") or "Desconhecida", 34, borda="2px solid #C8AA6E", fallback_emoji="👑"
    )
    nome_dest = escape(str(destaque.get("character_name") or "Jogador"))
    score_dest = float(destaque.get("score_mvp") or 0.0)
    tag_dest = (
        '<span style="background:#C8AA6E;color:#010A13;font-weight:800;font-size:9.5px;padding:1px 5px;border-radius:3px;">👑 MVP</span>'
        if destaque.get("is_mvp") else
        '<span style="color:#A09B8C;font-size:10px;">Destaque</span>'
    )
    return (
        f'<div style="display:flex;align-items:center;gap:9px;min-width:0;">{av_mvp}'
        f'<div style="min-width:0;overflow:hidden;">'
        f'<div style="font-size:13px;font-weight:700;color:#F0E6D2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{nome_dest}</div>'
        f'<div style="font-size:10.5px;color:#A09B8C;">{tag_dest} • <b style="color:#C8AA6E;">{score_dest:.1f} pts</b></div>'
        f'</div></div>'
    )


def _lista_mini_time(lista: list) -> str:
    itens = [
        f'<div style="display:flex;align-items:center;font-size:11px;color:#C8C5BD;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:110px;">'
        f'{avatar_classe_html(p.get("class_name") or "Desconhecida", 13, estilo_extra="vertical-align:middle;margin-right:3px;")}'
        f'<span style="overflow:hidden;text-overflow:ellipsis;">{escape(str(p.get("character_name") or "?"))}</span></div>'
        for p in lista[:MAX_PLAYERS_PER_TEAM]
    ]
    return "".join(itens) or '<div style="font-size:11px;color:#78716C;">—</div>'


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
        stasis_str = f" • Estase {int(partida['stasis_level'])}" if partida.get("stasis_level") else ""
        dungeon_name = str(partida.get("dungeon_name") or "").strip()
        dg_str = (
            f"<div style='font-size:10px;color:#93C5FD;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
            f"🏰 {escape(dungeon_name)}</div>"
            if dungeon_name else ""
        )
        ranked_info_html = (
            f"<div style='font-size:10px;font-weight:800;color:#0AC8B9;margin-top:2px;'>"
            f"🏅 Rankeado{lvl_str}{stasis_str}</div>{dg_str}"
        )

    candidatos_destaque = azuis if partida.get("match_type") == "PvM" and azuis else jogadores
    bloco_destaque = _bloco_destaque_partida(candidatos_destaque)
    timestamp = _formatar_timestamp(partida.get("match_timestamp"))
    modo = escape(str(partida.get("match_type") or "Partida"))
    turnos = partida.get("turn_count") or "?"

    c_card, c_btn = st.columns([5.3, 1.0], vertical_alignment="center")
    with c_card:
        _html_publico(f"""
        <div style="display:grid;grid-template-columns:136px 158px 1fr 1fr;align-items:center;gap:10px;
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
                {_lista_mini_time(azuis)}
            </div>
            <div style="display:flex;flex-direction:column;gap:1px;">
                <div style="font-size:9.5px;font-weight:800;color:#ef4444;text-transform:uppercase;margin-bottom:2px;">Vermelho</div>
                {_lista_mini_time(vermelhos)}
            </div>
        </div>
        """)
    with c_btn:
        if st.button("Abrir", key=f"{key_prefix}_match_{indice}_{partida.get('match_id')}", use_container_width=True):
            navegar_query({"match": str(partida.get("match_id"))})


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
            placeholder="Ex.: Caius Vinius, personagem ou ID da partida",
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
            navegar_query({"match": str(match["match_id"])})
        st.session_state[chave_exec] = termo.strip()
        st.session_state[chave_srv] = servidor

    busca = st.session_state.get(chave_exec, "")
    if busca:
        st.markdown("#### Resultados da busca")
        servidor_alvo = st.session_state.get(chave_srv, servidor)
        perfis = buscar_perfis_publicos(busca, servidor_alvo, limite=10)
        partidas = _filtrar_partidas_publicas_visiveis(buscar_partidas_publicas(100))
        busca_cf = busca.casefold()
        partidas_encontradas = [
            partida for partida in partidas
            if busca_cf in str(partida.get("match_id", "")).casefold()
            or any(busca_cf in str(p.get("character_name", "")).casefold() for p in partida.get("participants", []))
        ]
        for indice, perfil in enumerate(perfis):
            _renderizar_card_perfil_busca(perfil, indice, key_prefix, servidor_alvo, termo_buscado=busca)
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
        Nesta temporada, o **Ranking de Jogadores**, os **Elos PvM** e o **Meta de Classes** avaliam **exclusivamente partidas PvM em Calabouços (DGs) e Chefes Supremos com nível modulado (Estase 2+)**.

        > *Partidas PvP continuam visíveis no feed recente e no seu perfil, mas o modo PvP rankeado ficará para temporadas futuras.*

        - **🏰 O que entra na conta:** Runs válidas em calabouços modulados sincronizadas pela comunidade a partir do **Estase 2+** (com bônus de pontos a partir do **Estase 5+**). Para entrar na tabela oficial de classificação da temporada, é necessário ter uma **conta vinculada** e completar no mínimo **{MIN_PARTIDAS_RANKING} partidas válidas** no servidor.
        - **🪵 Escada de Elos PvM (Temporada 0):** Ao vencer sua primeira DG rankeada (**Estase 2+**), você conquista o elo **🪵 Madeira de Freixo** (1 pt). A evolução exige pontos e marcos de dificuldade:
          - **⛏️ Ferro de Incarnam** (8 pts + 1 DG **Estase 3+**) → **🛡️ Bronze Rúnico** (20 pts + 1 DG **Estase 4+**) → **✨ Prata Astral** (35 pts + 1 DG **Estase 5+**) → **🪙 Ouro de Kama** (60 pts + 2 DGs **Estase 5+** e 1 Chefe Supremo) → **💚 Esmeralda Polida** → **💎 Diamante Polido** → **📜 Mestre dos Doze** → **⚡ Semideus** → **👑 Divindade do Inglorium**.
        - **⭐ Score TT (Desempenho na DG):** Mede o seu impacto real dentro do calabouço — dano causado aos monstros e chefes, cura em aliados, geração de armadura/escudo, controle de PA/PM, remoção de resistência e sobrevivência.
        - **👑 Índice de Ranking & MVPs:** Combina o seu Score TT médio com a taxa de vitória e conquistas de **MVP** nas DGs moduladas para definir sua posição.
        - **📊 Meta de Classes (PvM):** Coleta dados de **todas** as partidas moduladas válidas (incluindo personagens sem conta vinculada) para calcular taxa de vitória, popularidade e Score TT médio de cada classe.

        ---

        ### 🚀 Participe e ajude a construir o Meta do servidor!
        O Wakfu salva o histórico de lutas apenas localmente no seu computador (`wakfu_chat.log`).
        Por isso, **baixar o nosso app de sincronização (Companion Agent) é fundamental**:

        1. **Sincronização automática:** Lê suas DGs em segundo plano com total segurança, sem interferir no jogo.
        2. **Seu perfil sempre atualizado:** Cada run modulada sobe direto para o seu histórico público e atualiza seu elo e posição no ranking.
        3. **Dados reais para toda a comunidade:** Quanto mais jogadores sincronizando, mais preciso fica o Meta de classes e calabouços.
        """
    )
    renderizar_cta_companion("⬇️ Baixar Companion Agent (Windows)")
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
# FAQ & Rodapé Institucional Compartilhado
# ---------------------------------------------------------------------------

def _renderizar_faq_publico():
    st.divider()
    st.markdown("### ❓ Perguntas Frequentes (FAQ)")
    st.caption("Tire suas dúvidas sobre o TikTatics, o Companion Agent e o funcionamento do Ranking.")

    perguntas = [
        (
            "Como funciona o Companion Agent (WakfuCombatSync.exe)?",
            "O Wakfu registra automaticamente os eventos de combate em um arquivo de texto local no seu computador "
            "(`wakfu_chat.log`). O **Companion Agent** roda em segundo plano no Windows monitorando apenas novas linhas "
            "desse arquivo. Assim que um combate termina, ele processa as estatísticas da luta e envia os dados para o "
            "seu perfil no **TikTatics** em tempo real, sem precisar enviar arquivos manualmente.",
        ),
        (
            "O Companion Agent é seguro? Existe algum risco de punição no Wakfu?",
            "**Sim, é 100% seguro.** O aplicativo realiza apenas a leitura passiva do arquivo de log de texto gerado "
            "pelo próprio cliente do jogo. Ele **não** injeta código, não lê nem altera a memória do processo, não modifica "
            "arquivos do Wakfu e não automatiza cliques ou comandos — funcionando no mesmo padrão de leitores de log "
            "amplamente utilizados pela comunidade.",
        ),
        (
            "Como faço para criar minha conta e ganhar a badge de Fundador?",
            "Clique em **Entrar / Criar Conta** no topo da página, baixe o **WakfuCombatSync.exe** e selecione "
            "**Criar conta** diretamente no aplicativo. Ao cadastrar sua conta e sincronizar suas partidas durante a "
            "**Temporada 0 (Alfa/Beta)**, você ajuda a construir o banco de dados inicial do servidor e recebe "
            "automaticamente a **badge exclusiva e permanente de Fundador** no seu perfil.",
        ),
        (
            "Como funciona o Ranking & Meta na Temporada 0 (Beta)?",
            f"Na Temporada 0, o ranking individual e o Meta de classes avaliam **exclusivamente partidas PvM em "
            f"Calabouços (DGs) e Chefes Supremos com nível modulado a partir do Estase 2+** (com bônus de pontuação no "
            f"Estase 5+). Para entrar na tabela oficial do servidor, é necessário ter uma conta vinculada e "
            f"completar pelo menos **{MIN_PARTIDAS_RANKING} partidas válidas**.",
        ),
        (
            "Como funcionam os Elos PvM e o elo Madeira de Freixo?",
            "Ao vencer sua primeira DG rankeada (**Estase 2+**), você desbloqueia o elo inicial **🪵 Madeira de Freixo** (1 pt). "
            "Para subir pelos próximos tiers, você acumula pontos e cumpre marcos de dificuldade: **⛏️ Ferro de Incarnam** "
            "(8 pts + Estase 3+), **🛡️ Bronze Rúnico** (20 pts + Estase 4+), **✨ Prata Astral** (35 pts + Estase 5+) e "
            "**🪙 Ouro de Kama** (60 pts + 2 DGs Estase 5+ e 1 Chefe Supremo), avançando até **👑 Divindade do Inglorium**.",
        ),
        (
            "O que é o Score TT e como são definidos o MVP e o SVP?",
            "O **Score TT** calcula o impacto tático real de cada jogador na luta considerando dano causado, cura "
            "em aliados, geração de armadura/escudo, controle de PA/PM, remoção de resistência e sobrevivência. "
            "O jogador com maior Score TT da equipe vencedora recebe o título de **MVP**, enquanto o destaque da equipe "
            "perdedora recebe o **SVP**.",
        ),
        (
            "Os outros personagens da minha conta ficam visíveis para todos?",
            "**Não.** Por privacidade, tanto nas buscas quanto nos perfis públicos, exibimos apenas o personagem "
            "envolvido na consulta ou na partida, acompanhado do link para a conta principal no TikTatics quando houver.",
        ),
    ]

    col_faq_esq, col_faq_dir = st.columns(2, gap="medium")
    for idx, (pergunta, resposta) in enumerate(perguntas):
        with (col_faq_esq if idx % 2 == 0 else col_faq_dir):
            with st.expander(pergunta, expanded=False):
                st.markdown(resposta)


def renderizar_rodape_publico():
    """Rodapé institucional compartilhado entre todas as telas do TikTatics."""
    url_discord = escape(DISCORD_CONTATO_URL, quote=True)
    _html_publico(f"""
    <footer style="margin-top:32px;padding:20px 12px 12px;border-top:1px solid #1E2328;text-align:center;">
        <div style="margin-bottom:12px;">
            <a href="{url_discord}" target="_blank" rel="noopener noreferrer"
               style="display:inline-flex;align-items:center;gap:8px;background:#5865F2;color:#FFFFFF;
               text-decoration:none;font-size:12.5px;font-weight:700;padding:7px 14px;border-radius:6px;
               box-shadow:0 2px 8px rgba(88,101,242,0.35);">
                💬 Falar com o Desenvolvedor no Discord
            </a>
        </div>
        <div style="font-size:12px;color:#A09B8C;line-height:1.5;">
            WAKFU é um MMORPG publicado pela Ankama. &ldquo;<b style="color:#F0E6D2;">TikTatics</b>&rdquo; é um site não oficial sem qualquer vínculo com a Ankama.
        </div>
    </footer>
    """)


# ---------------------------------------------------------------------------
# Páginas: Rankings, Home, Perfil e Relatório de Partida
# ---------------------------------------------------------------------------

def renderizar_pagina_dedicada_rankings():
    partidas = _filtrar_partidas_publicas_visiveis(buscar_partidas_publicas(500))
    renderizar_pagina_rankings_e_meta(
        partidas,
        on_voltar_inicio=lambda: navegar_query(pagina="inicio"),
        on_abrir_como_funciona=_abrir_popup_ranking_meta,
    )
    renderizar_rodape_publico()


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
        col_tit_rk, col_acesse_rk = st.columns([2.35, 1.0], vertical_alignment="center")
        with col_tit_rk:
            _html_publico("""
            <a href="?page=rankings" target="_self" title="Abrir página dedicada de Rankings & Meta"
               style="text-decoration:none;color:#F0E6D2;font-size:18px;font-weight:800;display:inline-flex;align-items:center;gap:6px;">
                🏆 <span style="border-bottom:1px dashed rgba(200,170,110,0.7);">Rankings &amp; Meta · T0 (Beta)</span>
            </a>
            """)
        with col_acesse_rk:
            if st.button("Acesse ↗", key="btn_acesse_ranking_completo", type="primary", use_container_width=True):
                navegar_query({"page": "rankings"}, pagina="rankings")

        if st.button("ℹ️ Como funciona o Ranking & Meta?", key="btn_como_funciona_ranking", use_container_width=True):
            _abrir_popup_ranking_meta()

        renderizar_painel_rankings_e_meta(feed)

    renderizar_resumo_novidades_home()
    _renderizar_faq_publico()
    renderizar_rodape_publico()


def _renderizar_perfil_publico(nome: str, servidor: str):
    perfil = carregar_perfil_publico(nome, servidor)
    if not perfil:
        _renderizar_estado_vazio_publico(
            "Perfil não encontrado",
            "Este perfil não existe ou não autorizou a exibição pública.",
        )
        return

    renderizar_perfil_publico_opgg(perfil, nome_buscado=nome, servidor=servidor)
    renderizar_rodape_publico()


def _renderizar_relatorio_publico(match_id: str):
    partida = carregar_partida_publica(match_id)
    if not partida:
        _renderizar_estado_vazio_publico(
            "Partida indisponível",
            "A partida não existe, está privada ou não possui consentimento público válido.",
        )
        return

    analise = _analisar_estrutura_combate(partida)
    participantes = analise["participantes"]
    config_times = analise["times"]
    config_classes = analise["classes"]
    knockouts = analise["knockouts"]
    eventos = analise["eventos"]
    vencedor = analise["vencedor"]

    df = pd.DataFrame(eventos, columns=["Turno", "Atacante", "Alvo", "Tipo", "Valor", "Magia", "Detalhe"])
    nocauteados = set(knockouts)
    scores, papeis = calcular_pontuacao_mvp(df, participantes, nocauteados, DEFAULT_SCORE_TT_WEIGHTS, config_times)
    mvp, svp = identificar_mvp_e_svp(participantes, config_times, scores, vencedor, nocauteados)
    badges = calcular_badges_partida(df, participantes, config_times, config_classes, knockouts) if not df.empty else {}

    resultado_txt = "AZUL VENCEU" if vencedor == "Azul" else ("VERMELHO VENCEU" if vencedor == "Vermelho" else "INDEFINIDO")
    titulo = f"{analise['tipo_normalizado'] or partida.get('match_type') or 'Partida'} · {resultado_txt} · {match_id}"
    total_turnos = partida.get("turn_count") or (int(df["Turno"].max()) if not df.empty else 0)

    col_tit, col_btn = st.columns([4.5, 1.2], vertical_alignment="center")
    with col_tit:
        st.title("Relatório da partida")
        st.caption(
            f"{titulo} · {_formatar_timestamp(partida.get('match_timestamp'))} · "
            f"{total_turnos} turnos · Score TT {SCORE_TT_VERSION}"
        )
        badges_ranked = formatar_badges_ranked_pvm(
            is_ranked_pvm=bool(partida.get("is_ranked_pvm", False)),
            stasis_level=partida.get("stasis_level"),
            adjusted_level=partida.get("adjusted_level"),
            dungeon_name=str(partida.get("dungeon_name") or ""),
        )
        if badges_ranked:
            _html_publico(f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:2px;">{badges_ranked}</div>')
    with col_btn:
        renderizar_botao_copiar_link("🔗 Copiar Link da Partida")

    if not eventos:
        st.warning("A partida contém apenas estatísticas agregadas; eventos detalhados não estão disponíveis para gráficos ou timeline.")
        st.dataframe(pd.DataFrame(analise["jogadores"]), use_container_width=True, hide_index=True)
        renderizar_rodape_publico()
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

    renderizar_rodape_publico()


def renderizar_rota_publica(route: dict):
    if route["type"] == "match":
        _renderizar_relatorio_publico(route["match_id"])
    else:
        _renderizar_perfil_publico(route["player"], route.get("server", ""))