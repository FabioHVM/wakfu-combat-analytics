import os
import json
import streamlit.components.v1 as components
from config.constants import CLASSES_WAKFU
from services.icon_cache import ler_css, carregar_icone_local, obter_icone_magia_b64
from services.score_tt import (
    DEFAULT_SCORE_TT_WEIGHTS,
    _curva_controle_sublinear,
    _fator_escala_combate,
)
from services.statistics import (
    soma_jogador, formatar_milhar_py, calcular_relatorio_magias_jogador
)

ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


def _ler_asset(subpasta: str, nome_arquivo: str) -> str:
    caminho = os.path.join(ASSETS_DIR, subpasta, nome_arquivo)
    if os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def _calcular_kp_e_dpt(df, participantes, config_times, nocautes_turnos, dano_causado):
    max_turno = int(df["Turno"].max()) if not df.empty else 1
    kp_pct = {p: 0 for p in participantes}
    dpt_vivo = {p: 0 for p in participantes}

    for p in participantes:
        turno_morte = nocautes_turnos.get(p)
        turnos_vivos = max(1, int(turno_morte) if turno_morte else max_turno)
        dpt_vivo[p] = int(round(dano_causado[p] / turnos_vivos))

        meu_time = config_times.get(p)
        abates_do_meu_time = [
            (vitima, int(t_ko))
            for vitima, t_ko in nocautes_turnos.items()
            if vitima in participantes and config_times.get(vitima) != meu_time
        ]
        if not abates_do_meu_time:
            kp_pct[p] = 0
            continue

        participacoes = 0
        for vitima, t_ko in abates_do_meu_time:
            janela = df[(df["Turno"] >= max(1, t_ko - 1)) & (df["Turno"] <= t_ko)]
            bateu_vitima = not janela[(janela["Tipo"] == "Dano") & (janela["Atacante"] == p) & (janela["Alvo"] == vitima)].empty
            apoiou_aliado = not janela[
                (janela["Tipo"].isin(["Cura", "Armadura", "PA_PM_Concedido"]))
                & (janela["Atacante"] == p)
                & (janela["Alvo"] != p)
                & (janela["Alvo"].isin([m for m in participantes if config_times.get(m) == meu_time]))
            ].empty
            if bateu_vitima or apoiou_aliado:
                participacoes += 1

        kp_pct[p] = int(round((participacoes / len(abates_do_meu_time)) * 100))

    return kp_pct, dpt_vivo


def _gerar_coach_insights(df, participantes, dano_causado, cura_feita, armadura_gerada, dano_sofrido, papm_removido, magias_ranqueadas, dpt_vivo):
    insights = {}
    for p in participantes:
        lista_m = magias_ranqueadas.get(p, [])
        df_p_dano = df[(df["Tipo"] == "Dano") & (df["Atacante"] == p)]
        dicas = []

        # Insight positivo (Ponto Forte)
        if lista_m and lista_m[0].get("pct_mvp", 0) >= 30:
            top_m = lista_m[0]
            dicas.append({
                "tipo": "pos",
                "texto": f"<b>{top_m['nome']}</b> concentrou <b>{str(top_m['pct_mvp']).replace('.', ',')}%</b> do seu impacto total na partida."
            })
        elif not df_p_dano.empty:
            por_turno = df_p_dano.groupby("Turno")["Valor"].sum()
            t_pico = int(por_turno.idxmax())
            dicas.append({
                "tipo": "pos",
                "texto": f"Pico ofensivo no <b>Turno {t_pico}</b> com <b>{formatar_milhar_py(por_turno[t_pico])} PV</b> (média de <b>{formatar_milhar_py(dpt_vivo[p])} DPT</b>)."
            })
        elif (cura_feita[p] + armadura_gerada[p]) > 0:
            dicas.append({
                "tipo": "pos",
                "texto": f"Sustentou a equipe com <b>+{formatar_milhar_py(cura_feita[p] + armadura_gerada[p])}</b> entre curas e armadura."
            })
        else:
            dicas.append({
                "tipo": "pos",
                "texto": f"Contribuiu com <b>{papm_removido[p]} PA/PM</b> drenados e presença tática."
            })

        # Insight tático / alerta
        cura_rec = int(df[(df["Tipo"] == "Cura") & (df["Alvo"] == p)]["Valor"].sum())
        arm_rec = int(df[(df["Tipo"] == "Armadura") & (df["Alvo"] == p)]["Valor"].sum())
        if dano_sofrido[p] >= 2500 and (cura_rec + arm_rec) < dano_sofrido[p] * 0.25:
            dicas.append({
                "tipo": "warn",
                "texto": f"Recebeu <b>{formatar_milhar_py(dano_sofrido[p])} PV</b> de dano com baixa cobertura de cura/escudo ({formatar_milhar_py(cura_rec + arm_rec)})."
            })
        elif not df_p_dano.empty:
            por_turno = df_p_dano.groupby("Turno")["Valor"].sum()
            t_pico = int(por_turno.idxmax())
            dicas.append({
                "tipo": "info",
                "texto": f"Seu maior turno de pressão foi o <b>T{t_pico}</b> ({formatar_milhar_py(por_turno[t_pico])} PV causados)."
            })
        else:
            dicas.append({
                "tipo": "info",
                "texto": "Atuação focada em utilidade, posicionamento e suporte direto."
            })

        insights[p] = dicas[:2]
    return insights


def _calcular_radar_gpi(
    df, participantes, dano_causado, cura_feita, armadura_gerada,
    dano_sofrido, escudo_absorvido, papm_concedido, papm_gerado, papm_removido, res_removida,
    kp_pct, dpt_vivo
):
    maior_hit = {}
    for p in participantes:
        df_p = df[(df["Tipo"] == "Dano") & (df["Atacante"] == p)]
        maior_hit[p] = float(df_p["Valor"].max()) if not df_p.empty else 0.0

    max_dano = max(list(dano_causado.values()) + [1.0])
    max_burst = max(list(maior_hit.values()) + [1.0])
    max_cura = max([cura_feita[p] + armadura_gerada[p] * 0.5 for p in participantes] + [1.0])
    max_suporte = max([papm_concedido[p] + papm_gerado[p] for p in participantes] + [1.0])
    max_controle = max([papm_removido[p] + res_removida[p] for p in participantes] + [1.0])
    max_tanque = max([dano_sofrido[p] + escudo_absorvido[p] + armadura_gerada[p] for p in participantes] + [1.0])

    radar = {}
    for p in participantes:
        tanque_total = dano_sofrido[p] + escudo_absorvido[p] + armadura_gerada[p]
        cura_efetiva = cura_feita[p] + armadura_gerada[p] * 0.5
        radar[p] = {
            "dano": round((dano_causado[p] / max_dano) * 100, 1),
            "burst": round((maior_hit[p] / max_burst) * 100, 1),
            "cura": round((cura_efetiva / max_cura) * 100, 1),
            "suporte": round(((papm_concedido[p] + papm_gerado[p]) / max_suporte) * 100, 1),
            "controle": round(((papm_removido[p] + res_removida[p]) / max_controle) * 100, 1),
            "tanque": round((tanque_total / max_tanque) * 100, 1),
            "bruto": {
                "dano": int(dano_causado[p]),
                "dpt": int(dpt_vivo[p]),
                "kp": int(kp_pct[p]),
                "burst": int(maior_hit[p]),
                "cura": int(cura_feita[p]),
                "armadura": int(armadura_gerada[p]),
                "suporte": int(papm_concedido[p] + papm_gerado[p]),
                "controle": int(papm_removido[p] + res_removida[p]),
                "tanque": int(tanque_total),
            }
        }
    return radar


def _ranquear_magias_por_mvp(relatorio_magias, participantes, pesos, fator_escala: float = 1.0):
    peso_dano = pesos.get("dano", DEFAULT_SCORE_TT_WEIGHTS["dano"])
    peso_cura = pesos.get("cura", DEFAULT_SCORE_TT_WEIGHTS["cura"])
    peso_armadura_aliado = pesos.get("armadura_aliado", DEFAULT_SCORE_TT_WEIGHTS["armadura_aliado"])
    peso_papm = pesos.get("papm", DEFAULT_SCORE_TT_WEIGHTS["papm"])
    peso_res = pesos.get("res", DEFAULT_SCORE_TT_WEIGHTS["res"])

    ranqueadas = {}
    for p in participantes:
        lista_m = relatorio_magias.get(p, [])
        enriquecidas = []
        total_pts = 0.0

        for m in lista_m:
            papm_efetivo = _curva_controle_sublinear(int(m.get("papm_rem", 0)))
            pts_m = (
                (m.get("dano_tot", 0) / 100.0) * peso_dano
                + (m.get("cura_tot", 0) / 100.0) * peso_cura
                + (m.get("armadura_tot", 0) / 100.0) * peso_armadura_aliado
                + papm_efetivo * peso_papm * fator_escala
                + (m.get("res_rem", 0)) * peso_res * fator_escala
            )
            item = dict(m)
            item["pts_mvp"] = round(pts_m, 2)
            item["icone"] = obter_icone_magia_b64(item.get("nome", "")) or ""
            total_pts += pts_m
            enriquecidas.append(item)

        enriquecidas.sort(
            key=lambda x: (x["pts_mvp"], x.get("dano_tot", 0) + x.get("cura_tot", 0) + x.get("armadura_tot", 0)),
            reverse=True
        )
        for item in enriquecidas:
            item["pct_mvp"] = round((item["pts_mvp"] / total_pts) * 100, 1) if total_pts > 0 else 0.0
        ranqueadas[p] = enriquecidas
    return ranqueadas


def renderizar_placar_interativo(
    df, participantes, config_times, config_classes,
    scores_mvp, detalhes_papel, mvp_jogador, svp_jogador,
    badges_jogadores=None, pesos_mvp=None, nocautes_turnos=None,
    servidor: str = "Ogrest"
):
    badges_jogadores = badges_jogadores or {}
    nocautes_turnos = nocautes_turnos or {}
    pesos = dict(DEFAULT_SCORE_TT_WEIGHTS)
    if pesos_mvp:
        pesos.update(pesos_mvp)

    dano_causado = soma_jogador(df, "Dano", "Atacante", participantes)
    dano_sofrido = soma_jogador(df, "Dano", "Alvo", participantes)
    cura_feita = soma_jogador(df, "Cura", "Atacante", participantes)
    cura_recebida = soma_jogador(df, "Cura", "Alvo", participantes)
    armadura_gerada = soma_jogador(df, "Armadura", "Atacante", participantes)
    armadura_recebida = soma_jogador(df, "Armadura", "Alvo", participantes)
    escudo_absorvido = soma_jogador(df, "Armadura_Quebrada", "Alvo", participantes)
    papm_gerado = soma_jogador(df, "PA_PM_Gerado", "Atacante", participantes)
    papm_concedido = soma_jogador(df, "PA_PM_Concedido", "Atacante", participantes)
    papm_removido = soma_jogador(df, "PA_PM_Perdido", "Atacante", participantes)
    papm_perdido = soma_jogador(df, "PA_PM_Perdido", "Alvo", participantes)
    res_removida = soma_jogador(df, "RES_Removida", "Atacante", participantes)

    kp_pct, dpt_vivo = _calcular_kp_e_dpt(df, participantes, config_times, nocautes_turnos, dano_causado)
    relatorio_magias = calcular_relatorio_magias_jogador(df, participantes)
    fator_escala = _fator_escala_combate(df, participantes)
    magias_ranqueadas = _ranquear_magias_por_mvp(relatorio_magias, participantes, pesos, fator_escala)
    radar_jogadores = _calcular_radar_gpi(
        df, participantes, dano_causado, cura_feita, armadura_gerada,
        dano_sofrido, escudo_absorvido, papm_concedido, papm_gerado, papm_removido, res_removida,
        kp_pct, dpt_vivo
    )
    coach_insights = _gerar_coach_insights(
        df, participantes, dano_causado, cura_feita, armadura_gerada,
        dano_sofrido, papm_removido, magias_ranqueadas, dpt_vivo
    )

    metricas = [
        "Ranking MVP", "Dano", "Curas", "Armadura",
        "PA/PM Ganho", "PA/PM Removido", "RES Removida"
    ]

    def tag_mvp_linha(p):
        papel = detalhes_papel.get(p, "Destaque")
        kp_txt = f" • KP {kp_pct[p]}%" if kp_pct[p] > 0 else ""
        if p == mvp_jogador:
            return f"• MVP ({papel}{kp_txt})"
        if p == svp_jogador:
            return f"• SVP ({papel}{kp_txt})"
        return f"({papel}{kp_txt})"

    dados_por_metrica = {
        "Ranking MVP": {p: {"val": scores_mvp.get(p, 0.0), "sub": tag_mvp_linha(p)} for p in participantes},
        "Dano": {p: {"val": dano_causado[p], "sub": f"(DPT: {formatar_milhar_py(dpt_vivo[p])}/t • Sofrido: {formatar_milhar_py(dano_sofrido[p])})"} for p in participantes},
        "Curas": {p: {"val": cura_feita[p], "sub": f"(Recebida: {formatar_milhar_py(cura_recebida[p])})"} for p in participantes},
        "Armadura": {p: {"val": armadura_gerada[p], "sub": f"(Recebida: {formatar_milhar_py(armadura_recebida[p])} • Absorvida: {formatar_milhar_py(escudo_absorvido[p])})"} for p in participantes},
        "PA/PM Ganho": {p: {"val": papm_gerado[p] + papm_concedido[p], "sub": f"(Próprio: {papm_gerado[p]} • Aliados: {papm_concedido[p]})"} for p in participantes},
        "PA/PM Removido": {p: {"val": papm_removido[p], "sub": f"(Perdido: {papm_perdido[p]})"} for p in participantes},
        "RES Removida": {p: {"val": res_removida[p], "sub": ""} for p in participantes}
    }

    participantes_mvp_primeiro = sorted(
        participantes,
        key=lambda x: (
            0 if x == mvp_jogador else (1 if x == svp_jogador else 2),
            -scores_mvp.get(x, 0.0)
        )
    )

    jogadores_info = [
        {
            "nome": p,
            "time": config_times.get(p, "Azul"),
            "classe": config_classes.get(p, "Desconhecida"),
            "papel": detalhes_papel.get(p, "Destaque"),
            "score_mvp": scores_mvp.get(p, 0.0),
            "icone": carregar_icone_local(config_classes.get(p, "Desconhecida"), p) or "",
            "emoji": CLASSES_WAKFU.get(config_classes.get(p, "Desconhecida"), "❓"),
            "badges": badges_jogadores.get(p, [])
        }
        for p in participantes_mvp_primeiro
    ]

    payload_json = json.dumps({
        "metricas": metricas,
        "dados": dados_por_metrica,
        "jogadores": jogadores_info,
        "mvp": (mvp_jogador or "").strip(),
        "svp": (svp_jogador or "").strip(),
        "magias": magias_ranqueadas,
        "radar": radar_jogadores,
        "insights": coach_insights,
        "servidor": servidor
    }, ensure_ascii=False)

    ROW_HEIGHT = 92
    altura_estimada = max(720, len(participantes) * ROW_HEIGHT + 220)

    template_html = _ler_asset("templates", "placar_widget.html")
    html_final = (
        template_html
        .replace("/* __CSS_PLACAR__ */", ler_css("estilo_placar.css"))
        .replace("/* __CSS_PERFIL_GPI__ */", ler_css("perfil_gpi.css"))
        .replace("/* __PAYLOAD_JSON__ */ {}", payload_json)
        .replace("/* __ROW_HEIGHT__ */ 92", str(ROW_HEIGHT))
        .replace("/* __JS_PLACAR__ */", _ler_asset("js", "placar_interativo.js"))
    )

    components.html(html_final, height=altura_estimada)