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
    {"nome": "Semideus", "icone": "👑", "pontos_min": 250, "supremos_min": 30, "cor": "#C8AA6E", "borda": "#C8AA6E"},
    {"nome": "Conquistador do Zinit", "icone": "🐉", "pontos_min": 180, "supremos_min": 20, "cor": "#0AC8B9", "borda": "rgba(10,200,185,0.55)"},
    {"nome": "Lorde Shushu", "icone": "👿", "pontos_min": 120, "supremos_min": 12, "cor": "#A855F7", "borda": "rgba(168,85,247,0.5)"},
    {"nome": "Diamante de Frigost", "icone": "❄️", "pontos_min": 75, "supremos_min": 6, "cor": "#38BDF8", "borda": "rgba(56,189,248,0.5)"},
    {"nome": "Platina de Sufokia", "icone": "🔱", "pontos_min": 45, "supremos_min": 3, "cor": "#0EA5E9", "borda": "rgba(14,165,233,0.5)"},
    {"nome": "Ouro de Brakmar", "icone": "🔥", "pontos_min": 25, "supremos_min": 1, "cor": "#EAB308", "borda": "rgba(234,179,8,0.5)"},
    {"nome": "Prata de Bonta", "icone": "🕊️", "pontos_min": 12, "supremos_min": 0, "cor": "#CBD5E1", "borda": "rgba(148,163,184,0.45)"},
    {"nome": "Bronze de Amakna", "icone": "🌾", "pontos_min": 5, "supremos_min": 0, "cor": "#D97706", "borda": "rgba(217,119,6,0.45)"},
    {"nome": "Ferro de Astrub", "icone": "⛏️", "pontos_min": 1, "supremos_min": 0, "cor": "#94A3B8", "borda": "rgba(148,163,184,0.35)"},
]

ORDEM_ELOS = {tier["nome"]: idx for idx, tier in enumerate(reversed(TIERS_ELO_PVM), start=1)}


def determinar_tier_pvm(vitorias_calabouco: int, vitorias_supremo: int) -> dict:
    pontos = vitorias_calabouco + (vitorias_supremo * 3)
    tier_atual = {
        "nome": "Sem Elo",
        "icone": "⚔️",
        "cor": "#9BA8B5",
        "borda": "#3C3C41",
        "pontos_min": 0,
        "supremos_min": 0,
    }
    proximo_tier = TIERS_ELO_PVM[-1]

    for idx, tier in enumerate(TIERS_ELO_PVM):
        if pontos >= tier["pontos_min"] and vitorias_supremo >= tier["supremos_min"]:
            tier_atual = tier
            proximo_tier = TIERS_ELO_PVM[idx - 1] if idx > 0 else None
            break

    return {
        "elo": tier_atual["nome"],
        "icone": tier_atual["icone"],
        "cor": tier_atual["cor"],
        "borda": tier_atual["borda"],
        "pontos_min_atual": tier_atual["pontos_min"],
        "pontos": pontos,
        "vitorias_calabouco": vitorias_calabouco,
        "vitorias_supremo": vitorias_supremo,
        "proximo_tier": proximo_tier,
    }


def calcular_elo_temporada_historico(historico: list, temporada: dict = TEMPORADA_ATUAL) -> dict:
    """Calcula o elo da temporada a partir do histórico normalizado (autenticado ou público)."""
    dt_ini = datetime.fromisoformat(temporada["inicio"]).date()
    dt_fim = datetime.fromisoformat(temporada["fim"]).date()

    vitorias_dg = 0
    vitorias_ub = 0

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

        if str(comb.get("content_type") or "").strip() == "ultimate_boss":
            vitorias_ub += 1
        else:
            vitorias_dg += 1

    resultado = determinar_tier_pvm(vitorias_dg, vitorias_ub)
    resultado["season_id"] = temporada["id"]
    resultado["season_nome"] = temporada["nome"]
    return resultado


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
                {
                    "user_id": str(user_id),
                    "badge_slug": "fundador_era_zero",
                    "destaque": True,
                },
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
            badges_permanentes = [
                str(r["badge_slug"]) for r in (resp_b.data or []) if r.get("badge_slug")
            ]
        except Exception:
            badges_permanentes = []

        try:
            resp_r = (
                sb.table("season_ranks")
                .select("season_id, elo_atual, elo_maximo, vitorias_calabouco, vitorias_supremo, pontos_temporada")
                .eq("user_id", str(user_id))
                .execute()
            )
            ranks_salvos = list(resp_r.data or [])
        except Exception:
            ranks_salvos = []

    if sincronizar and user_id:
        badges_permanentes = _garantir_badge_fundador_era_zero(sb, str(user_id), badges_permanentes)

    rank_atual_salvo = next(
        (r for r in ranks_salvos if str(r.get("season_id")) == TEMPORADA_ATUAL["id"]),
        None,
    )

    if historico is not None:
        elo_atual = calcular_elo_temporada_historico(historico, TEMPORADA_ATUAL)
        if rank_atual_salvo and int(rank_atual_salvo.get("pontos_temporada") or 0) > elo_atual["pontos"]:
            elo_atual = determinar_tier_pvm(
                int(rank_atual_salvo.get("vitorias_calabouco") or 0),
                int(rank_atual_salvo.get("vitorias_supremo") or 0),
            )
            elo_atual["season_id"] = TEMPORADA_ATUAL["id"]
            elo_atual["season_nome"] = TEMPORADA_ATUAL["nome"]
        elif sincronizar and sb and user_id:
            _sincronizar_rank_temporada(sb, str(user_id), elo_atual, rank_atual_salvo)
    elif rank_atual_salvo:
        elo_atual = determinar_tier_pvm(
            int(rank_atual_salvo.get("vitorias_calabouco") or 0),
            int(rank_atual_salvo.get("vitorias_supremo") or 0),
        )
        elo_atual["season_id"] = TEMPORADA_ATUAL["id"]
        elo_atual["season_nome"] = TEMPORADA_ATUAL["nome"]
    else:
        elo_atual = calcular_elo_temporada_historico([], TEMPORADA_ATUAL)

    historico_temporadas = [
        r for r in ranks_salvos if str(r.get("season_id")) != TEMPORADA_ATUAL["id"]
    ]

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

    for reg_ant in historico_temporadas or []:
        sid = str(reg_ant.get("season_id") or "")
        elo_max = str(reg_ant.get("elo_maximo") or "")
        if not sid or not elo_max or elo_max == "Sem Elo":
            continue
        tier_ref = next((t for t in TIERS_ELO_PVM if t["nome"] == elo_max), None)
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
        faixa = max(alvo - piso, 1)
        pct = min(100, max(0, round(((pontos - piso) / faixa) * 100)))
        faltam_pts = max(0, alvo - pontos)
        faltam_ub = max(0, int(prox["supremos_min"]) - v_ub)

        requisitos = []
        if faltam_pts > 0:
            requisitos.append(f"{faltam_pts} pt{'s' if faltam_pts > 1 else ''}")
        if faltam_ub > 0:
            requisitos.append(f"{faltam_ub} Chefe{'s' if faltam_ub > 1 else ''} Supremo{'s' if faltam_ub > 1 else ''}")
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
        f'🏰 <b>{v_dg}</b> calabouços &nbsp;•&nbsp; 🐉 <b>{v_ub}</b> Chefes Supremos <span style="color:#78716C;">(3 pts)</span></div>'
        f'<div style="height:6px;background:#1E2328;border-radius:4px;overflow:hidden;margin-bottom:5px;">'
        f'<div style="width:{pct}%;height:100%;background:{cor};border-radius:4px;"></div></div>'
        f'<div style="font-size:10.5px;color:#A09B8C;">{txt_prox}</div>'
        f'</div>'
    )