from datetime import datetime
from html import escape

from services.supabase_client import get_supabase_client

TEMPORADA_ATUAL = {
    "id": "T0",
    "nome": "Temporada 0 (Beta)",
    "inicio": "2026-11-01",
    "fim": "2027-02-01",
}

BADGES_PERMANENTES_CATALOGO = {
    "fundador_era_zero": {
        "icone": "💠",
        "nome": "Fundador da Era Zero",
        "tooltip": "Membro fundador da fase de testes fechados. Presente desde o primeiro log sincronizado.",
        "cor_texto": "#0AC8B9",
        "cor_borda": "rgba(10, 200, 185, 0.55)",
        "bg": "linear-gradient(135deg, rgba(10, 200, 185, 0.16) 0%, rgba(168, 85, 247, 0.16) 100%)",
    },
}

TIERS_ELO_PVM = [
    {"nome": "Divindade do Inglorium", "icone": "👑", "pontos_min": 320, "supremos_min": 15, "supremos_141_min": 10, "estase_5_min": 2, "cor": "#C8AA6E", "borda": "#C8AA6E"},
    {"nome": "Semideus", "icone": "⚡", "pontos_min": 260, "supremos_min": 11, "supremos_141_min": 7, "estase_5_min": 2, "cor": "#0AC8B9", "borda": "rgba(10,200,185,0.55)"},
    {"nome": "Mestre dos Doze", "icone": "📜", "pontos_min": 205, "supremos_min": 8, "supremos_141_min": 4, "estase_5_min": 2, "cor": "#A855F7", "borda": "rgba(168,85,247,0.5)"},
    {"nome": "Diamante Polido", "icone": "💎", "pontos_min": 150, "supremos_min": 5, "supremos_141_min": 2, "estase_5_min": 2, "cor": "#38BDF8", "borda": "rgba(56,189,248,0.5)"},
    {"nome": "Esmeralda Polida", "icone": "💚", "pontos_min": 100, "supremos_min": 3, "supremos_141_min": 0, "estase_5_min": 2, "cor": "#10B981", "borda": "rgba(16,185,129,0.5)"},
    {"nome": "Ouro de Kama", "icone": "🪙", "pontos_min": 60, "supremos_min": 1, "supremos_141_min": 0, "estase_5_min": 2, "cor": "#EAB308", "borda": "rgba(234,179,8,0.5)"},
    {"nome": "Prata Astral", "icone": "✨", "pontos_min": 35, "supremos_min": 0, "supremos_141_min": 0, "estase_5_min": 1, "cor": "#CBD5E1", "borda": "rgba(148,163,184,0.45)"},
    {"nome": "Bronze Rúnico", "icone": "🛡️", "pontos_min": 20, "supremos_min": 0, "supremos_141_min": 0, "estase_4_min": 1, "cor": "#D97706", "borda": "rgba(217,119,6,0.45)"},
    {"nome": "Ferro de Incarnam", "icone": "⛏️", "pontos_min": 8, "supremos_min": 0, "supremos_141_min": 0, "estase_3_min": 1, "cor": "#94A3B8", "borda": "rgba(148,163,184,0.35)"},
    {"nome": "Madeira de Freixo", "icone": "🪵", "pontos_min": 1, "supremos_min": 0, "supremos_141_min": 0, "cor": "#A16207", "borda": "rgba(161,98,7,0.45)"},
]

_TIER_SEM_ELO = {
    "nome": "Sem Elo",
    "icone": "⚔️",
    "cor": "#9BA8B5",
    "borda": "#3C3C41",
    "pontos_min": 0,
    "supremos_min": 0,
    "supremos_141_min": 0,
}

ORDEM_ELOS = {tier["nome"]: idx for idx, tier in enumerate(reversed(TIERS_ELO_PVM), start=1)}


def calcular_pontos_vitoria_pvm(
    content_type: str,
    adjusted_level: int = 0,
    stasis_level: int = 0,
) -> int:
    """Calcula os pontos de uma vitória PvM ponderando nível modulado e estase."""
    tipo = str(content_type or "").strip()
    nivel = int(adjusted_level or 0)
    estase = int(stasis_level or 0)

    if tipo == "ultimate_boss":
        pontos = 8 if nivel >= 201 else (5 if nivel >= 141 else 3)
    else:
        pontos = 3 if nivel >= 186 else (2 if nivel >= 111 else 1)

    return pontos + (1 if estase >= 5 else 0)


def _cumpre_requisitos_tier(
    tier: dict,
    *,
    pontos: int,
    supremos: int,
    supremos_141: int,
    estase_3: int,
    estase_4: int,
    estase_5: int,
) -> bool:
    return (
        pontos >= tier["pontos_min"]
        and supremos >= tier.get("supremos_min", 0)
        and supremos_141 >= tier.get("supremos_141_min", 0)
        and estase_3 >= tier.get("estase_3_min", 0)
        and estase_4 >= tier.get("estase_4_min", 0)
        and estase_5 >= tier.get("estase_5_min", 0)
    )


def determinar_tier_pvm(
    vitorias_calabouco: int,
    vitorias_supremo: int,
    pontos: int | None = None,
    vitorias_supremo_141: int | None = None,
    *,
    vitorias_estase_3: int | None = None,
    vitorias_estase_4: int | None = None,
    vitorias_estase_5: int | None = None,
) -> dict:
    total_vitorias = int(vitorias_calabouco) + int(vitorias_supremo)
    pontos_totais = int(pontos) if pontos is not None else (vitorias_calabouco + (vitorias_supremo * 3))
    ub_141 = int(vitorias_supremo_141) if vitorias_supremo_141 is not None else int(vitorias_supremo)
    e3 = int(vitorias_estase_3) if vitorias_estase_3 is not None else total_vitorias
    e4 = int(vitorias_estase_4) if vitorias_estase_4 is not None else total_vitorias
    e5 = int(vitorias_estase_5) if vitorias_estase_5 is not None else total_vitorias

    tier_atual = _TIER_SEM_ELO
    proximo_tier = TIERS_ELO_PVM[-1]

    for idx, tier in enumerate(TIERS_ELO_PVM):
        if _cumpre_requisitos_tier(
            tier,
            pontos=pontos_totais,
            supremos=int(vitorias_supremo),
            supremos_141=ub_141,
            estase_3=e3,
            estase_4=e4,
            estase_5=e5,
        ):
            tier_atual = tier
            proximo_tier = TIERS_ELO_PVM[idx - 1] if idx > 0 else None
            break

    return {
        "elo": tier_atual["nome"],
        "icone": tier_atual["icone"],
        "cor": tier_atual["cor"],
        "borda": tier_atual["borda"],
        "pontos_min_atual": tier_atual["pontos_min"],
        "pontos": pontos_totais,
        "vitorias_calabouco": int(vitorias_calabouco),
        "vitorias_supremo": int(vitorias_supremo),
        "vitorias_supremo_141": ub_141,
        "vitorias_estase_3": e3,
        "vitorias_estase_4": e4,
        "vitorias_estase_5": e5,
        "proximo_tier": proximo_tier,
    }


def calcular_elo_temporada_historico(historico: list, temporada: dict = TEMPORADA_ATUAL) -> dict:
    """Calcula o elo da temporada a partir do histórico normalizado (autenticado ou público)."""
    dt_ini = datetime.fromisoformat(temporada["inicio"]).date()
    dt_fim = datetime.fromisoformat(temporada["fim"]).date()

    vitorias_dg = vitorias_ub = vitorias_ub_141 = 0
    e3 = e4 = e5 = pontos_acumulados = 0

    for item in historico or []:
        comb = item.get("combates") or item.get("match") or {}
        modo = str(comb.get("modo") or comb.get("match_type") or "").strip().casefold()
        if modo != "pvm" or not bool(comb.get("is_ranked_pvm", False)):
            continue

        vencedor = comb.get("time_vencedor") or comb.get("winner_team")
        time_jogador = item.get("time") or item.get("team")
        if not vencedor or time_jogador != vencedor:
            continue

        ts_raw = str(comb.get("criado_em") or comb.get("match_timestamp") or "")[:10]
        if ts_raw:
            try:
                data_luta = datetime.fromisoformat(ts_raw).date()
                if not (dt_ini <= data_luta <= dt_fim):
                    continue
            except ValueError:
                pass

        content_type = str(comb.get("content_type") or "").strip()
        adjusted_level = int(comb.get("adjusted_level") or 0)
        stasis_level = int(comb.get("stasis_level") or 0)

        pontos_acumulados += calcular_pontos_vitoria_pvm(
            content_type=content_type,
            adjusted_level=adjusted_level,
            stasis_level=stasis_level,
        )

        if stasis_level >= 3:
            e3 += 1
        if stasis_level >= 4:
            e4 += 1
        if stasis_level >= 5:
            e5 += 1

        if content_type == "ultimate_boss":
            vitorias_ub += 1
            if adjusted_level >= 141:
                vitorias_ub_141 += 1
        else:
            vitorias_dg += 1

    resultado = determinar_tier_pvm(
        vitorias_calabouco=vitorias_dg,
        vitorias_supremo=vitorias_ub,
        pontos=pontos_acumulados,
        vitorias_supremo_141=vitorias_ub_141,
        vitorias_estase_3=e3,
        vitorias_estase_4=e4,
        vitorias_estase_5=e5,
    )
    resultado["season_id"] = temporada["id"]
    resultado["season_nome"] = temporada["nome"]
    return resultado


def _elo_do_registro_salvo(registro: dict, temporada: dict = TEMPORADA_ATUAL) -> dict:
    elo = determinar_tier_pvm(
        vitorias_calabouco=int(registro.get("vitorias_calabouco") or 0),
        vitorias_supremo=int(registro.get("vitorias_supremo") or 0),
        pontos=int(registro.get("pontos_temporada") or 0),
    )
    elo["season_id"] = temporada["id"]
    elo["season_nome"] = temporada["nome"]
    return elo


def _garantir_badge_fundador_era_zero(client, user_id: str, badges_atuais: list[str]) -> list[str]:
    """Concede automaticamente a badge Fundador da Era Zero para contas ativas durante a Temporada 0."""
    if "fundador_era_zero" in badges_atuais:
        return badges_atuais

    hoje = datetime.now().date()
    dt_ini = datetime.fromisoformat(TEMPORADA_ATUAL["inicio"]).date()
    dt_fim = datetime.fromisoformat(TEMPORADA_ATUAL["fim"]).date()
    if not (dt_ini <= hoje <= dt_fim):
        return badges_atuais

    if client and user_id:
        try:
            client.table("user_badges").upsert(
                {"user_id": str(user_id), "badge_slug": "fundador_era_zero", "destaque": True},
                on_conflict="user_id,badge_slug",
            ).execute()
        except Exception:
            pass

    return ["fundador_era_zero", *badges_atuais]


def _sincronizar_rank_temporada(client, user_id: str, elo_info: dict, registro_existente: dict | None):
    """Atualiza o progresso da temporada atual preservando o pico máximo atingido."""
    elo_novo = elo_info.get("elo", "Sem Elo")
    elo_ant_max = (registro_existente or {}).get("elo_maximo") or "Sem Elo"
    elo_maximo = (
        elo_novo
        if ORDEM_ELOS.get(elo_novo, 0) >= ORDEM_ELOS.get(elo_ant_max, 0)
        else elo_ant_max
    )

    payload = {
        "user_id": user_id,
        "season_id": elo_info["season_id"],
        "elo_atual": elo_novo,
        "elo_maximo": elo_maximo,
        "vitorias_calabouco": int(elo_info.get("vitorias_calabouco", 0)),
        "vitorias_supremo": int(elo_info.get("vitorias_supremo", 0)),
        "pontos_temporada": int(elo_info.get("pontos", 0)),
    }
    try:
        client.table("season_ranks").upsert(payload, on_conflict="user_id,season_id").execute()
    except Exception:
        pass


def carregar_badges_e_elos_perfil(
    user_id: str,
    historico: list | None = None,
    *,
    sincronizar: bool = False,
    client=None,
) -> dict:
    """Carrega badges permanentes, calcula/atualiza elo da temporada atual e lista temporadas anteriores."""
    sb = client or get_supabase_client()
    badges_permanentes: list[str] = []
    ranks_salvos: list[dict] = []

    if sb and user_id:
        try:
            resp_b = (
                sb.table("user_badges")
                .select("badge_slug")
                .eq("user_id", str(user_id))
                .eq("destaque", True)
                .order("concedida_em")
                .execute()
            )
            badges_permanentes = [str(r["badge_slug"]) for r in (resp_b.data or []) if r.get("badge_slug")]
        except Exception:
            pass

        try:
            resp_r = (
                sb.table("season_ranks")
                .select("season_id, elo_atual, elo_maximo, vitorias_calabouco, vitorias_supremo, pontos_temporada")
                .eq("user_id", str(user_id))
                .execute()
            )
            ranks_salvos = list(resp_r.data or [])
        except Exception:
            pass

    if sincronizar and user_id:
        badges_permanentes = _garantir_badge_fundador_era_zero(sb, str(user_id), badges_permanentes)

    rank_atual_salvo = next(
        (r for r in ranks_salvos if str(r.get("season_id")) == TEMPORADA_ATUAL["id"]),
        None,
    )

    if historico is not None:
        elo_atual = calcular_elo_temporada_historico(historico, TEMPORADA_ATUAL)
        if rank_atual_salvo and int(rank_atual_salvo.get("pontos_temporada") or 0) > elo_atual["pontos"]:
            elo_atual = _elo_do_registro_salvo(rank_atual_salvo, TEMPORADA_ATUAL)
        elif sincronizar and sb and user_id:
            _sincronizar_rank_temporada(sb, str(user_id), elo_atual, rank_atual_salvo)
    elif rank_atual_salvo:
        elo_atual = _elo_do_registro_salvo(rank_atual_salvo, TEMPORADA_ATUAL)
    else:
        elo_atual = calcular_elo_temporada_historico([], TEMPORADA_ATUAL)

    historico_temporadas = [r for r in ranks_salvos if str(r.get("season_id")) != TEMPORADA_ATUAL["id"]]

    return {
        "badges_permanentes": badges_permanentes,
        "elo_atual": elo_atual,
        "historico_temporadas": historico_temporadas,
    }


def renderizar_badges_cabecalho_html(
    badges_permanentes_slugs: list[str],
    elo_temporada_atual: dict | None = None,
    historico_temporadas: list[dict] | None = None,
) -> str:
    """Gera as pílulas de badges permanentes e sazonais para o cabeçalho do perfil."""
    pilulas = []

    for slug in badges_permanentes_slugs or []:
        meta = BADGES_PERMANENTES_CATALOGO.get(slug)
        if not meta:
            continue
        pilulas.append(
            f'<span title="{escape(meta["tooltip"])}" style="display:inline-flex;align-items:center;gap:5px;'
            f'background:{meta["bg"]};color:{meta["cor_texto"]};border:1px solid {meta["cor_borda"]};'
            f'border-radius:5px;padding:3px 9px;font-size:11.5px;font-weight:800;cursor:help;">'
            f'{meta["icone"]} {escape(meta["nome"])}</span>'
        )

    if elo_temporada_atual and elo_temporada_atual.get("elo") != "Sem Elo":
        tip = (
            f"{elo_temporada_atual['season_nome']}: "
            f"{elo_temporada_atual['vitorias_calabouco']} calabouços e "
            f"{elo_temporada_atual['vitorias_supremo']} Chefes Supremos vencidos "
            f"({elo_temporada_atual['pontos']} pts)"
        )
        pilulas.append(
            f'<span title="{escape(tip)}" style="display:inline-flex;align-items:center;gap:5px;'
            f'background:rgba(15,23,42,0.85);color:{elo_temporada_atual["cor"]};'
            f'border:1px solid {elo_temporada_atual["borda"]};'
            f'border-radius:5px;padding:3px 9px;font-size:11.5px;font-weight:800;cursor:help;">'
            f'{elo_temporada_atual["icone"]} {escape(elo_temporada_atual["season_id"])} · {escape(elo_temporada_atual["elo"])}</span>'
        )

    tiers_por_nome = {t["nome"]: t for t in TIERS_ELO_PVM}
    for reg_ant in historico_temporadas or []:
        sid = str(reg_ant.get("season_id") or "")
        elo_max = str(reg_ant.get("elo_maximo") or "")
        if not sid or not elo_max or elo_max == "Sem Elo":
            continue
        tier_ref = tiers_por_nome.get(elo_max)
        cor = tier_ref["cor"] if tier_ref else "#A09B8C"
        icone = tier_ref["icone"] if tier_ref else "🏅"
        pilulas.append(
            f'<span title="Pico alcançado na {escape(sid)}: {escape(elo_max)}" '
            f'style="display:inline-flex;align-items:center;gap:4px;background:rgba(15,23,42,0.55);'
            f'color:{cor};border:1px solid rgba(255,255,255,0.14);border-radius:5px;'
            f'padding:2px 7px;font-size:11px;font-weight:700;opacity:0.9;cursor:help;">'
            f'{icone} {escape(sid)} · {escape(elo_max)}</span>'
        )

    if not pilulas:
        return ""
    return f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">{"".join(pilulas)}</div>'


def _listar_requisitos_faltantes(elo_info: dict, prox: dict) -> list[str]:
    pontos = int(elo_info.get("pontos", 0))
    v_ub = int(elo_info.get("vitorias_supremo", 0))
    v_ub_141 = int(elo_info.get("vitorias_supremo_141", v_ub))

    requisitos = []
    faltam_pts = max(0, int(prox["pontos_min"]) - pontos)
    if faltam_pts > 0:
        requisitos.append(f"{faltam_pts} pt{'s' if faltam_pts > 1 else ''}")

    for nivel_estase, chave_min, chave_atual in (
        (3, "estase_3_min", "vitorias_estase_3"),
        (4, "estase_4_min", "vitorias_estase_4"),
        (5, "estase_5_min", "vitorias_estase_5"),
    ):
        faltam_estase = max(0, int(prox.get(chave_min, 0)) - int(elo_info.get(chave_atual, 0)))
        if faltam_estase > 0:
            requisitos.append(f"{faltam_estase} DG{'s' if faltam_estase > 1 else ''} Estase {nivel_estase}+")

    faltam_ub = max(0, int(prox.get("supremos_min", 0)) - v_ub)
    faltam_ub_141 = max(0, int(prox.get("supremos_141_min", 0)) - v_ub_141)
    if faltam_ub > 0 and faltam_ub_141 > 0:
        requisitos.append(f"{faltam_ub} Supremo{'s' if faltam_ub > 1 else ''} ({faltam_ub_141} Nvl 141+)")
    elif faltam_ub > 0:
        requisitos.append(f"{faltam_ub} Chefe{'s' if faltam_ub > 1 else ''} Supremo{'s' if faltam_ub > 1 else ''}")
    elif faltam_ub_141 > 0:
        requisitos.append(f"{faltam_ub_141} Supremo{'s' if faltam_ub_141 > 1 else ''} Nvl 141+")

    return requisitos


def renderizar_progresso_elo_html(elo_info: dict) -> str:
    """Card compacto de progresso do Elo PvM da temporada para a coluna lateral do perfil."""
    if not elo_info:
        return ""

    elo = elo_info.get("elo", "Sem Elo")
    icone = elo_info.get("icone", "⚔️")
    cor = elo_info.get("cor", "#9BA8B5")
    pontos = int(elo_info.get("pontos", 0))
    v_dg = int(elo_info.get("vitorias_calabouco", 0))
    v_ub = int(elo_info.get("vitorias_supremo", 0))
    prox = elo_info.get("proximo_tier")

    if prox:
        piso = int(elo_info.get("pontos_min_atual", 0))
        alvo = int(prox["pontos_min"])
        pct = min(100, max(0, round(((pontos - piso) / max(alvo - piso, 1)) * 100)))
        requisitos = _listar_requisitos_faltantes(elo_info, prox)
        txt_prox = (
            f"Faltam <b>{' e '.join(requisitos)}</b> para {prox['icone']} {escape(prox['nome'])}"
            if requisitos else f"Pronto para subir para {prox['icone']} {escape(prox['nome'])}!"
        )
    else:
        pct = 100
        txt_prox = "👑 Tier máximo da temporada alcançado!"

    return (
        f'<div style="background:#091428;border:1px solid #1E2328;border-left:3px solid {cor};'
        f'border-radius:8px;padding:11px 13px;margin-bottom:12px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;">'
        f'<span style="font-size:10.5px;font-weight:700;color:#A09B8C;text-transform:uppercase;">'
        f'Elo PvM · {escape(elo_info.get("season_nome", "Temporada"))}</span>'
        f'<span style="font-size:11px;font-weight:800;color:{cor};">{pontos} pts</span></div>'
        f'<div style="font-size:17px;font-weight:900;color:{cor};margin:4px 0 2px;">{icone} {escape(elo)}</div>'
        f'<div style="font-size:11px;color:#C8C5BD;margin-bottom:7px;">'
        f'🏰 <b>{v_dg}</b> calabouços &nbsp;•&nbsp; 🐉 <b>{v_ub}</b> Chefes Supremos</div>'
        f'<div style="height:6px;background:#1E2328;border-radius:4px;overflow:hidden;margin-bottom:5px;">'
        f'<div style="width:{pct}%;height:100%;background:{cor};border-radius:4px;"></div></div>'
        f'<div style="font-size:10.5px;color:#A09B8C;">{txt_prox}</div>'
        f'</div>'
    )