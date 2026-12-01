from collections import defaultdict
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from analytics.match_insights import generate_match_insights
from config.constants import SERVIDORES_DISPONIVEIS, SERVIDORES_EM_BREVE
from services.database import (
    buscar_partidas_publicas,
    buscar_perfis_publicos,
    carregar_historico_publico,
    carregar_partida_publica,
    carregar_perfil_publico,
)
from services.companion_download import carregar_companion_agent, obter_url_download_companion
from services.icon_cache import carregar_icone_local
from services.mvp import calcular_pontuacao_mvp, identificar_mvp_e_svp
from services.score_tt import DEFAULT_SCORE_TT_WEIGHTS, SCORE_TT_VERSION
from ui.team_analysis import renderizar_analise_equipes
from ui.timeline_view import renderizar_linha_do_tempo
from ui.placar import renderizar_placar_interativo


def _abrir_match(match_id: str):
    st.query_params.clear()
    st.query_params["match"] = match_id
    st.rerun()


def _abrir_perfil(nome: str, servidor: str):
    st.query_params.clear()
    st.query_params["player"] = nome
    st.query_params["server"] = servidor
    st.rerun()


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


def _renderizar_onboarding():
    with st.container(border=True):
        st.markdown("#### Sincronize suas lutas")
        st.caption("Registre partidas no perfil e compartilhe relatórios quando habilitar a visibilidade pública.")
        url = obter_url_download_companion()
        if url:
            st.link_button("⬇️ Baixar Companion Agent", url, use_container_width=True)
        else:
            agente = carregar_companion_agent()
            if agente:
                st.download_button(
                    "⬇️ Baixar Companion Agent para Windows",
                    data=agente,
                    file_name="WakfuCombatSync.exe",
                    mime="application/vnd.microsoft.portable-executable",
                    use_container_width=True,
                )
            else:
                st.button("⬇️ Instalador indisponível neste servidor", disabled=True, use_container_width=True)
        passo_1, passo_2, passo_3 = st.columns(3)
        passo_1.markdown("**1. Instale**\n\nBaixe e execute o Companion Agent.")
        passo_2.markdown("**2. Entre**\n\nConecte sua conta Wakfu Combat Analytics.")
        passo_3.markdown("**3. Jogue**\n\nAs lutas detectadas são sincronizadas automaticamente.")


def _html_publico(conteudo: str):
    limpo = "\n".join(l.strip() for l in conteudo.strip().splitlines() if l.strip())
    if hasattr(st, "html"):
        st.html(limpo)
    else:
        st.markdown(limpo, unsafe_allow_html=True)


def _renderizar_card_perfil_busca(perfil: dict, indice: int, key_prefix: str, servidor_padrao: str):
    chars = perfil.get("personagens") or []
    nomes = ", ".join(str(c.get("nome", "")) for c in chars if c.get("nome")) or "Sem personagens listados"
    nome_exibir = str(perfil.get("nickname_wakfu") or nomes.split(",")[0] or "Jogador")
    servidor_exibir = str(perfil.get("servidor") or servidor_padrao or "Ogrest")
    elo = perfil.get("elo_pvp", 1000)
    classe_principal = chars[0].get("classe", "Desconhecida") if chars else "Desconhecida"
    ic_avatar = carregar_icone_local(classe_principal)
    avatar_html = (
        f'<img src="{ic_avatar}" width="48" height="48" style="border-radius:10px;border:2px solid #C8AA6E;object-fit:cover;flex-shrink:0;">'
        if ic_avatar else
        '<div style="width:48px;height:48px;border-radius:10px;border:2px solid #C8AA6E;background:#010A13;display:flex;align-items:center;justify-content:center;font-size:22px;flex-shrink:0;">⚔️</div>'
    )

    chips_chars = []
    for c in chars[:6]:
        c_nome = escape(str(c.get("nome", "")))
        c_cls = str(c.get("classe", "Desconhecida"))
        c_ic = carregar_icone_local(c_cls)
        mini_ic = f'<img src="{c_ic}" width="14" height="14" style="border-radius:50%;vertical-align:middle;">' if c_ic else "•"
        chips_chars.append(
            f'<span style="display:inline-flex;align-items:center;gap:4px;background:#010A13;border:1px solid #1E2328;'
            f'border-radius:5px;padding:2px 7px;font-size:11px;color:#F0E6D2;">{mini_ic} {c_nome}</span>'
        )
    if len(chars) > 6:
        chips_chars.append(f'<span style="font-size:11px;color:#A09B8C;">+{len(chars) - 6}</span>')
    chips_html = "".join(chips_chars) if chips_chars else f'<span style="font-size:11.5px;color:#A09B8C;">{escape(nomes)}</span>'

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
    jogadores = partida.get("participants") or []
    azuis = [p for p in jogadores if p.get("team") == "Azul"]
    vermelhos = [p for p in jogadores if p.get("team") == "Vermelho"]
    vencedor = partida.get("winner_team") or "Indefinido"
    if vencedor == "Azul":
        cor_status, bg_card, txt_vencedor = "#3b82f6", "rgba(59, 130, 246, 0.08)", "AZUL VENCEU"
    elif vencedor == "Vermelho":
        cor_status, bg_card, txt_vencedor = "#ef4444", "rgba(239, 68, 68, 0.08)", "VERMELHO VENCEU"
    else:
        cor_status, bg_card, txt_vencedor = "#C8AA6E", "rgba(200, 170, 110, 0.06)", "INDEFINIDO"

    destaque = next((p for p in jogadores if p.get("is_mvp")), None) or (
        max(jogadores, key=lambda p: float(p.get("score_mvp") or 0.0)) if jogadores else None
    )
    if destaque:
        ic_mvp = carregar_icone_local(destaque.get("class_name") or "Desconhecida")
        av_mvp = (
            f'<img src="{ic_mvp}" width="34" height="34" style="border-radius:50%;border:2px solid #C8AA6E;object-fit:cover;flex-shrink:0;">'
            if ic_mvp else '<div style="width:34px;height:34px;border-radius:50%;border:2px solid #C8AA6E;background:#010A13;display:flex;align-items:center;justify-content:center;font-size:15px;">👑</div>'
        )
        nome_dest = escape(str(destaque.get("character_name") or "Jogador"))
        score_dest = float(destaque.get("score_mvp") or 0.0)
        tag_dest = '<span style="background:#C8AA6E;color:#010A13;font-weight:800;font-size:9.5px;padding:1px 5px;border-radius:3px;">👑 MVP</span>' if destaque.get("is_mvp") else '<span style="color:#A09B8C;font-size:10px;">Destaque</span>'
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
        itens = []
        for p in lista[:4]:
            p_nome = escape(str(p.get("character_name") or "?"))
            ic = carregar_icone_local(p.get("class_name") or "Desconhecida")
            av = f'<img src="{ic}" width="13" height="13" style="border-radius:50%;vertical-align:middle;margin-right:3px;">' if ic else '<span style="margin-right:3px;">•</span>'
            itens.append(f'<div style="display:flex;align-items:center;font-size:11px;color:#C8C5BD;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:125px;">{av}<span style="overflow:hidden;text-overflow:ellipsis;">{p_nome}</span></div>')
        return "".join(itens) or '<div style="font-size:11px;color:#78716C;">—</div>'

    timestamp = str(partida.get("match_timestamp") or "")[:16].replace("T", " ")
    modo = escape(str(partida.get("match_type") or "Partida"))
    turnos = partida.get("turn_count") or "?"

    c_card, c_btn = st.columns([5.3, 0.9], vertical_alignment="center")
    with c_card:
        _html_publico(f"""
        <div style="display:grid;grid-template-columns:130px 180px 1fr 1fr;align-items:center;gap:12px;
        background:{bg_card};border:1px solid #1E2328;border-left:4px solid {cor_status};border-radius:6px;padding:9px 14px;min-height:70px;">
            <div>
                <div style="font-size:11px;font-weight:700;color:#A09B8C;">{modo} • {escape(timestamp or 'Recente')}</div>
                <div style="font-size:13px;font-weight:900;color:{cor_status};margin:2px 0;">{txt_vencedor}</div>
                <div style="font-size:10.5px;color:#78716C;">{turnos} Turnos</div>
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
    if chave_limite not in st.session_state:
        st.session_state[chave_limite] = 10
    limite = int(st.session_state[chave_limite])
    exibidas = partidas[:limite]
    st.caption(f"Exibindo {len(exibidas)} de {len(partidas)} partidas.")
    for indice, partida in enumerate(exibidas):
        _renderizar_cartao_partida(partida, indice, key_prefix=key_prefix)
    if len(partidas) > limite:
        if st.button("Carregar mais 5 partidas", key=f"{key_prefix}_carregar_mais"):
            st.session_state[chave_limite] = limite + 5
            st.rerun()


def renderizar_busca_publica(key_prefix: str = "home", servidor_padrao: str = ""):
    st.markdown("### Encontre uma partida ou jogador")
    coluna_busca, coluna_servidor, coluna_acao = st.columns(
        [4, 1.4, 1], vertical_alignment="bottom"
    )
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
        perfis = buscar_perfis_publicos(
            busca,
            st.session_state.get(chave_srv, servidor),
            limite=10,
        )
        partidas = buscar_partidas_publicas(100)
        partidas_encontradas = [
            partida for partida in partidas
            if busca.casefold() in str(partida.get("match_id", "")).casefold()
            or any(busca.casefold() in str(p.get("character_name", "")).casefold() for p in partida.get("participants", []))
        ]
        for indice, perfil in enumerate(perfis):
            _renderizar_card_perfil_busca(perfil, indice, key_prefix, servidor)
        if partidas_encontradas:
            _renderizar_lista_partidas_paginada(partidas_encontradas, key_prefix=f"{key_prefix}_search")
        if not perfis and not partidas_encontradas:
            st.info("Nenhum resultado público encontrado para essa busca e servidor.")


def renderizar_home_publica():
    renderizar_busca_publica(key_prefix="home")

    st.markdown("### Partidas públicas recentes")
    feed = buscar_partidas_publicas(60)
    if not feed:
        st.info("Ainda não há partidas públicas disponíveis. As partidas privadas não aparecem nesta lista.")
    else:
        _renderizar_lista_partidas_paginada(feed, key_prefix="home_feed")

    _renderizar_onboarding()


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

    historico = carregar_historico_publico(str(perfil["id"]), 40)
    total = len(historico)
    vitorias = sum(1 for item in historico if item.get("team") == (item.get("match") or {}).get("winner_team"))
    derrotas = total - vitorias
    win_rate = round(100 * vitorias / total) if total else 0
    media_score = sum(float(item.get("score_mvp") or 0) for item in historico) / total if total else 0
    dano_total = sum(int(item.get("damage") or 0) for item in historico)
    cura_total = sum(int(item.get("healing") or 0) for item in historico)
    armadura_total = sum(int(item.get("armor") or 0) for item in historico)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Partidas", total)
    k2.metric("Win rate", f"{win_rate}%", f"{vitorias}V / {derrotas}D")
    k3.metric("Score TT médio", f"{media_score:.1f}")
    k4.metric("MVP / SVP", f"{sum(bool(i.get('is_mvp')) for i in historico)} / {sum(bool(i.get('is_svp')) for i in historico)}")

    coluna_radar, coluna_ranking = st.columns([1.2, 1])
    with coluna_radar:
        st.subheader("Radar de atributos")
        radar = go.Figure(go.Scatterpolar(
            r=[dano_total, cura_total, armadura_total, media_score, win_rate],
            theta=["Dano", "Cura", "Escudo", "Score TT", "Win rate"],
            fill="toself",
            line_color="#0b9a91",
            fillcolor="rgba(11,154,145,0.22)",
        ))
        radar.update_layout(
            polar=dict(radialaxis=dict(visible=True, gridcolor="#d8e0de")),
            showlegend=False,
            margin=dict(l=25, r=25, t=24, b=24),
            height=330,
        )
        st.plotly_chart(radar, use_container_width=True, config={"displayModeBar": False})

    with coluna_ranking:
        st.subheader("Ranking de personagens")
        ranking = defaultdict(lambda: {"classe": "Desconhecida", "jogos": 0, "vitorias": 0, "mvps": 0, "score": 0.0})
        for item in historico:
            personagem = ranking[item.get("character_name") or "Desconhecido"]
            personagem["classe"] = item.get("class_name") or personagem["classe"]
            personagem["jogos"] += 1
            personagem["vitorias"] += int(item.get("team") == (item.get("match") or {}).get("winner_team"))
            personagem["mvps"] += int(bool(item.get("is_mvp")))
            personagem["score"] += float(item.get("score_mvp") or 0)
        for posicao, (char, stats) in enumerate(sorted(ranking.items(), key=lambda row: (row[1]["mvps"], row[1]["score"]), reverse=True), start=1):
            taxa = round(100 * stats["vitorias"] / stats["jogos"]) if stats["jogos"] else 0
            st.markdown(f"**#{posicao} {char}** · {stats['classe']} · {taxa}% WR · {stats['jogos']} partidas · {stats['mvps']} MVP")

    st.subheader("Histórico recente")
    if not historico:
        st.info("Este perfil ainda não tem partidas públicas vinculadas.")
    else:
        partidas_perfil = [item["match"] for item in historico if item.get("match")]
        _renderizar_lista_partidas_paginada(partidas_perfil, key_prefix=f"perfil_pub_{perfil.get('id')}")


def _normalizar_eventos(payload: object, participantes: list) -> list:
    if isinstance(payload, dict):
        event_rows = payload.get("events") or payload.get("telemetry_json") or []
        participant_map = {
            str(item.get("entity_id")): item.get("display_name")
            for item in payload.get("participants", [])
            if item.get("entity_id") and item.get("display_name")
        }
    else:
        event_rows = payload or []
        participant_map = {}
    type_map = {
        "damage": "Dano", "healing": "Cura", "armor": "Armadura",
        "armor_absorbed": "Armadura_Quebrada", "ap_pm_lost": "PA_PM_Perdido",
        "control": "PA_PM_Perdido", "resistance_removed": "RES_Removida",
    }
    normalizados = []
    for row in event_rows:
        if not isinstance(row, dict):
            continue
        actor = row.get("Atacante", row.get("actor_id"))
        target = row.get("Alvo", row.get("target_id"))
        event_type = row.get("Tipo", row.get("event_type", ""))
        normalizados.append({
            "Turno": int(row.get("Turno", row.get("turn", 1)) or 1),
            "Atacante": participant_map.get(str(actor), actor),
            "Alvo": participant_map.get(str(target), target),
            "Tipo": type_map.get(str(event_type).lower(), event_type),
            "Valor": int(row.get("Valor", row.get("value", 0)) or 0),
            "Magia": row.get("Magia", row.get("action", row.get("detail", ""))),
            "Detalhe": row.get("Detalhe", row.get("detail", "")),
        })
    return normalizados


def _renderizar_relatorio_publico(match_id: str):
    partida = carregar_partida_publica(match_id)
    if not partida:
        st.title("Partida indisponível")
        st.info("A partida não existe, está privada ou não possui consentimento público válido.")
        if st.button("Voltar à página inicial"):
            st.query_params.clear()
            st.rerun()
        return

    jogadores_registros = partida.get("participants") or []
    participantes = [row.get("character_name") for row in jogadores_registros if row.get("character_name")]
    config_times = {row["character_name"]: row.get("team") or "Azul" for row in jogadores_registros if row.get("character_name")}
    config_classes = {row["character_name"]: row.get("class_name") or "Desconhecida" for row in jogadores_registros if row.get("character_name")}
    classes_json = partida.get("classes_json") or {}
    config_classes.update({name: classes_json.get(name, classe) for name, classe in config_classes.items()})
    knockouts = partida.get("knockouts_json") or {}
    knockouts = {str(name): int(turn) for name, turn in knockouts.items()}
    eventos = _normalizar_eventos(partida.get("telemetry_json"), jogadores_registros)
    df = pd.DataFrame(eventos, columns=["Turno", "Atacante", "Alvo", "Tipo", "Valor", "Magia", "Detalhe"])
    if df.empty:
        df = pd.DataFrame(columns=["Turno", "Atacante", "Alvo", "Tipo", "Valor", "Magia", "Detalhe"])
    nocauteados = set(knockouts)
    vencedor = partida.get("winner_team")
    scores, papeis = calcular_pontuacao_mvp(df, participantes, nocauteados, DEFAULT_SCORE_TT_WEIGHTS, config_times)
    mvp, svp = identificar_mvp_e_svp(participantes, config_times, scores, vencedor, nocauteados)
    titulo = f"{partida.get('match_type') or 'Partida'} · {match_id}"
    total_turnos = partida.get("turn_count") or (int(df["Turno"].max()) if not df.empty else 0)

    col_tit, col_btn = st.columns([4.5, 1.2], vertical_alignment="center")
    with col_tit:
        st.title("Relatório da partida")
        st.caption(
            f"{titulo} · {str(partida.get('match_timestamp') or '')[:16].replace('T', ' ')} · "
            f"{total_turnos} turnos · Score TT {SCORE_TT_VERSION}"
        )
    with col_btn:
        _renderizar_botao_copiar_link("🔗 Copiar Link da Partida")

    if not eventos:
        st.warning("A partida contém apenas estatísticas agregadas; eventos detalhados não estão disponíveis para gráficos ou timeline.")
        st.dataframe(pd.DataFrame(jogadores_registros), use_container_width=True, hide_index=True)
        return

    # 1. Placar Interativo (MVP / SVP, Dano, Curas, Armadura, etc.) sempre em primeiro lugar
    renderizar_placar_interativo(
        df, participantes, config_times, config_classes, scores, papeis, mvp, svp,
        pesos_mvp=DEFAULT_SCORE_TT_WEIGHTS, nocautes_turnos=knockouts,
    )

    st.divider()

    # 2. Análise comparativa por equipe
    st.subheader("📊 Análise comparativa por equipe")
    renderizar_analise_equipes(df, participantes, config_times, config_classes, scores, mvp, svp)

    st.divider()

    # 3. Timeline por turno
    st.subheader("⏱️ Timeline por turno")
    renderizar_linha_do_tempo(df, participantes, config_times, knockouts, nocauteados, DEFAULT_SCORE_TT_WEIGHTS)

    # 4. Diagnóstico detalhado recolhido por padrão para manter a leitura limpa estilo OP.GG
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


def renderizar_rota_publica(route: dict):
    if route["type"] == "match":
        _renderizar_relatorio_publico(route["match_id"])
    else:
        _renderizar_perfil_publico(route["player"], route.get("server", ""))