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


def _renderizar_cartao_partida(partida: dict, indice: int):
    jogadores = partida.get("participants") or []
    nomes_azuis = [p.get("character_name", "?") for p in jogadores if p.get("team") == "Azul"]
    nomes_vermelhos = [p.get("character_name", "?") for p in jogadores if p.get("team") == "Vermelho"]
    mvp = next((p.get("character_name") for p in jogadores if p.get("is_mvp")), None)
    timestamp = str(partida.get("match_timestamp") or "")[:16].replace("T", " ")
    col_info, col_action = st.columns([5, 1])
    with col_info:
        st.markdown(f"**{partida.get('match_type') or 'Partida'}** · {timestamp or 'Data não disponível'}")
        st.caption(f"🔵 {', '.join(nomes_azuis) or 'Equipe Azul'}  ·  🔴 {', '.join(nomes_vermelhos) or 'Equipe Vermelha'}")
        st.caption(f"Vencedor: **{partida.get('winner_team') or 'Indefinido'}** · {partida.get('turn_count') or '?'} turnos" + (f" · MVP: {mvp}" if mvp else ""))
    with col_action:
        if st.button("Abrir", key=f"public_match_{indice}_{partida.get('match_id')}", use_container_width=True):
            _abrir_match(str(partida.get("match_id")))
    st.divider()


def renderizar_home_publica():
    st.title("Wakfu Combat Analytics · Versão Alfa")
    st.caption("Partidas, jogadores e personagens da comunidade")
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
            key="busca_publica_termo",
        )
    with coluna_servidor:
        st.caption("Servidor")
        servidor = st.selectbox(
            "Servidor",
            SERVIDORES_DISPONIVEIS,
            key="busca_publica_servidor",
            label_visibility="collapsed",
        )
    with coluna_acao:
        buscar = st.button("Buscar", type="primary", use_container_width=True)
    st.caption("Outros servidores: " + " · ".join(f"{nome} (em breve)" for nome in SERVIDORES_EM_BREVE))

    if buscar and termo.strip():
        match = carregar_partida_publica(termo.strip())
        if match:
            _abrir_match(str(match["match_id"]))
        st.session_state["busca_publica_executada"] = termo.strip()
        st.session_state["busca_publica_servidor_resultado"] = servidor

    busca = st.session_state.get("busca_publica_executada", "")
    if busca:
        st.markdown("#### Resultados da busca")
        perfis = buscar_perfis_publicos(
            busca,
            st.session_state.get("busca_publica_servidor_resultado", servidor),
            limite=10,
        )
        partidas = buscar_partidas_publicas(100)
        partidas_encontradas = [
            partida for partida in partidas
            if busca.casefold() in str(partida.get("match_id", "")).casefold()
            or any(busca.casefold() in str(p.get("character_name", "")).casefold() for p in partida.get("participants", []))
        ][:10]
        for indice, perfil in enumerate(perfis):
            with st.container(border=True):
                chars = perfil.get("personagens") or []
                nomes = ", ".join(str(c.get("nome", "")) for c in chars if c.get("nome")) or "Sem personagens listados"
                c1, c2 = st.columns([5, 1])
                c1.markdown(f"**{perfil.get('nickname_wakfu') or nomes}** · {perfil.get('servidor') or 'Servidor não informado'}")
                c1.caption(nomes)
                if c2.button("Perfil", key=f"search_profile_{indice}_{perfil.get('id')}", use_container_width=True):
                    _abrir_perfil(str(perfil.get("nickname_wakfu") or nomes.split(",")[0]), str(perfil.get("servidor") or servidor))
        for indice, partida in enumerate(partidas_encontradas):
            _renderizar_cartao_partida(partida, indice + 100)
        if not perfis and not partidas_encontradas:
            st.info("Nenhum resultado público encontrado para essa busca e servidor.")

    st.markdown("### Partidas públicas recentes")
    feed = buscar_partidas_publicas(12)
    if not feed:
        st.info("Ainda não há partidas públicas disponíveis. As partidas privadas não aparecem nesta lista.")
    else:
        for indice, partida in enumerate(feed):
            _renderizar_cartao_partida(partida, indice)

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
    st.caption(f"Perfil público · {servidor_perfil} · ELO PvP {perfil.get('elo_pvp', 1000)}")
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
    for indice, item in enumerate(historico[:20]):
        partida = item.get("match") or {}
        data = str(partida.get("match_timestamp") or "")[:16].replace("T", " ")
        col_detalhe, col_abrir = st.columns([5, 1])
        col_detalhe.markdown(f"**{partida.get('match_type') or 'Partida'}** · {data} · {item.get('team') or 'Equipe'} · Score TT {float(item.get('score_mvp') or 0):.1f}")
        if col_abrir.button("Relatório", key=f"profile_match_{indice}_{partida.get('match_id')}"):
            _abrir_match(str(partida.get("match_id")))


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
    df = pd.DataFrame(eventos, columns=["Turno", "Atacante", "Alvo", "Tipo", "Valor", "Magia"])
    if df.empty:
        df = pd.DataFrame(columns=["Turno", "Atacante", "Alvo", "Tipo", "Valor", "Magia"])
    nocauteados = set(knockouts)
    vencedor = partida.get("winner_team")
    scores, papeis = calcular_pontuacao_mvp(df, participantes, nocauteados, DEFAULT_SCORE_TT_WEIGHTS, config_times)
    mvp, svp = identificar_mvp_e_svp(participantes, config_times, scores, vencedor, nocauteados)
    titulo = f"{partida.get('match_type') or 'Partida'} · {match_id}"
    total_turnos = partida.get("turn_count") or (int(df["Turno"].max()) if not df.empty else 0)

    st.title("Relatório da partida")
    st.caption(f"{titulo} · {str(partida.get('match_timestamp') or '')[:16].replace('T', ' ')} · {total_turnos} turnos")
    _renderizar_botao_copiar_link("🔗 Copiar Link da Partida")
    blue, red = st.columns(2)
    for column, team, color in ((blue, "Azul", "🔵"), (red, "Vermelho", "🔴")):
        with column:
            st.markdown(f"#### {color} Equipe {team}" + (" · Vencedora" if vencedor == team else ""))
            membros = [row for row in jogadores_registros if config_times.get(row.get("character_name")) == team]
            if not membros:
                st.caption("Sem participantes públicos nesta equipe.")
            for row in sorted(membros, key=lambda item: float(item.get("score_mvp") or 0), reverse=True):
                nome = row.get("character_name", "Jogador")
                destaque = " · MVP" if nome == mvp else (" · SVP" if nome == svp else "")
                st.write(f"**{nome}** · {config_classes.get(nome, 'Desconhecida')} · Score TT {scores.get(nome, 0):.1f}{destaque}")
    st.caption(f"Score TT {SCORE_TT_VERSION} · MVP: {mvp or '—'} · SVP: {svp or '—'}")

    if not eventos:
        st.warning("A partida contém apenas estatísticas agregadas; eventos detalhados não estão disponíveis para gráficos ou timeline.")
        st.dataframe(pd.DataFrame(jogadores_registros), use_container_width=True, hide_index=True)
        return

    st.subheader("Score TT e comparação por equipe")
    renderizar_analise_equipes(df, participantes, config_times, config_classes, scores, mvp, svp)

    st.subheader("Diagnóstico por jogador")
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

    with st.expander("Placar, dano, cura, escudo e timeline por turno", expanded=True):
        renderizar_placar_interativo(
            df, participantes, config_times, config_classes, scores, papeis, mvp, svp,
            pesos_mvp=DEFAULT_SCORE_TT_WEIGHTS, nocautes_turnos=knockouts,
        )
        st.subheader("Timeline por turno")
        renderizar_linha_do_tempo(df, participantes, config_times, knockouts, nocauteados, DEFAULT_SCORE_TT_WEIGHTS)


def renderizar_rota_publica(route: dict):
    if route["type"] == "match":
        _renderizar_relatorio_publico(route["match_id"])
    else:
        _renderizar_perfil_publico(route["player"], route.get("server", ""))