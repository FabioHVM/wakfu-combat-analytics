from typing import Dict, List, Optional

from analytics.event_normalizer import normalizar_nome_personagem
from services.class_detector import (
    classificar_tipo_combate,
    deduzir_vencedor_por_eliminacao,
    eh_chefe_pvm,
    eh_monstro_comum,
    eh_monstro_ou_invocacao,
    inferir_classes_por_eventos,
    times_padrao_pvm,
)
from services.mvp import identificar_mvp_e_svp
from services.repositories._shared import get_supabase_client

MATCH_SELECT_COLUMNS = (
    "match_id, match_type, winner_team, turn_count, match_timestamp, "
    "is_ranked_pvm, adjusted_level, stasis_level, dungeon_name, "
    "telemetry_json, classes_json, knockouts_json, is_public, sent_by"
)
PUBLIC_PROFILE_COLUMNS = "id, nickname_wakfu, ankama_tag, personagens, servidor, elo_pvp"
PARTICIPANT_SUMMARY_COLS = "match_id, character_name, team, class_name, score_mvp, is_mvp, is_svp"
PARTICIPANT_FULL_COLS = f"{PARTICIPANT_SUMMARY_COLS}, damage, healing, armor"


def _filtrar_partidas_com_visibilidade_publica(sb, partidas: List[dict]) -> List[dict]:
    return [partida for partida in partidas if partida.get("is_public") is True]


def _partida_eh_ignorada(
    participantes: List[dict],
    partida: Optional[dict] = None,
    somente_ranked_pvm: bool = True,
) -> bool:
    classes = {
        normalizar_nome_personagem(p.get("character_name")): str(p.get("class_name") or "Desconhecida")
        for p in (participantes or [])
        if p.get("character_name")
    }
    if not classes:
        return False

    tipo = classificar_tipo_combate(classes, (partida or {}).get("match_type"))
    if tipo == "Ignorado":
        return True
    return bool(somente_ranked_pvm and tipo == "PvM" and not (partida or {}).get("is_ranked_pvm"))


def _reconciliar_partida_salva(partida: dict) -> dict:
    parts = partida.get("participants") or []
    nomes = [p["character_name"] for p in parts if p.get("character_name")]
    if not nomes:
        return partida

    classes_json = partida.get("classes_json") if isinstance(partida.get("classes_json"), dict) else {}
    classes = {
        p["character_name"]: str(classes_json.get(p["character_name"]) or p.get("class_name") or "Desconhecida")
        for p in parts
        if p.get("character_name")
    }
    eventos = partida.get("telemetry_json") if isinstance(partida.get("telemetry_json"), list) else []
    if eventos:
        classes = inferir_classes_por_eventos(classes, eventos)

    tem_pvm = (
        str(partida.get("match_type") or "").strip().lower() == "pvm"
        or any(eh_chefe_pvm(n) or eh_monstro_ou_invocacao(n) or eh_monstro_comum(n) for n in nomes)
    )
    if tem_pvm:
        partida["match_type"] = "PvM"
        times = times_padrao_pvm(nomes, classes, eventos or None)
    else:
        times = {p["character_name"]: (p.get("team") or "Azul") for p in parts if p.get("character_name")}

    for p in parts:
        nome = p.get("character_name")
        if nome in classes:
            p["class_name"] = classes[nome]
        if nome in times:
            p["team"] = times[nome]

    ko_raw = partida.get("knockouts_json")
    nocauteados = set(ko_raw.keys()) if isinstance(ko_raw, dict) else set(ko_raw or [])

    winner = deduzir_vencedor_por_eliminacao(nomes, times, nocauteados, partida.get("winner_team"))
    if winner in {"Azul", "Vermelho"}:
        partida["winner_team"] = winner
        if not any(p.get("is_mvp") for p in parts):
            scores = {p["character_name"]: float(p.get("score_mvp") or 0.0) for p in parts if p.get("character_name")}
            mvp, svp = identificar_mvp_e_svp(nomes, times, scores, winner, nocauteados)
            for p in parts:
                nome = p.get("character_name")
                p["is_mvp"] = bool(mvp and nome == mvp)
                p["is_svp"] = bool(svp and nome == svp)

    return partida


def _agrupar_participantes_por_match(sb, match_ids: List[str], colunas: str) -> Dict[str, List[dict]]:
    if not match_ids:
        return {}
    rows = sb.table("match_participants").select(colunas).in_("match_id", match_ids).execute().data or []
    por_match: Dict[str, List[dict]] = {}
    for row in rows:
        por_match.setdefault(row.get("match_id"), []).append(row)
    return por_match


def buscar_partidas_publicas(limite: int = 12, somente_ranked_pvm: bool = True) -> List[dict]:
    sb = get_supabase_client()
    if not sb:
        return []
    try:
        partidas = (
            sb.table("matches")
            .select(MATCH_SELECT_COLUMNS)
            .order("match_timestamp", desc=True)
            .limit(max(1, min(int(limite) * 4, 300)))
            .execute()
            .data or []
        )
        partidas = _filtrar_partidas_com_visibilidade_publica(sb, partidas)
        match_ids = [p["match_id"] for p in partidas if p.get("match_id")]
        if not match_ids:
            return partidas[:limite]

        por_partida = _agrupar_participantes_por_match(sb, match_ids, PARTICIPANT_SUMMARY_COLS)
        validas = []
        for partida in partidas:
            parts = por_partida.get(partida.get("match_id"), [])
            partida["participants"] = parts
            partida = _reconciliar_partida_salva(partida)
            if _partida_eh_ignorada(parts, partida, somente_ranked_pvm=somente_ranked_pvm):
                continue
            validas.append(partida)
            if len(validas) >= limite:
                break
        return validas
    except Exception:
        return []


def carregar_partida_publica(match_id: str) -> Optional[dict]:
    sb = get_supabase_client()
    if not sb or not match_id:
        return None
    try:
        res = (
            sb.table("matches")
            .select(f"{MATCH_SELECT_COLUMNS}, schema_version")
            .eq("match_id", str(match_id).strip())
            .limit(1)
            .execute()
        )
        if not res.data:
            return None
        partida = res.data[0]
        if not _filtrar_partidas_com_visibilidade_publica(sb, [partida]):
            return None
        partida["participants"] = (
            sb.table("match_participants")
            .select(f"profile_id, role, {PARTICIPANT_FULL_COLS}")
            .eq("match_id", partida["match_id"])
            .execute()
            .data or []
        )
        return _reconciliar_partida_salva(partida)
    except Exception:
        return None


def buscar_perfis_publicos(termo: str, servidor: str = "", limite: int = 20) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not termo.strip():
        return []
    termo_like = f"%{termo.strip()}%"
    perfis: Dict[str, dict] = {}
    nomes_cobertos = set()

    def _registrar_perfil(perfil: dict):
        pid = perfil.get("id")
        if not pid:
            return
        copia = {**perfil, "is_registrado": perfil.get("is_registrado", True)}
        perfis[pid] = copia
        if copia.get("nickname_wakfu"):
            nomes_cobertos.add(normalizar_nome_personagem(copia["nickname_wakfu"]))
        for c in (copia.get("personagens") or []):
            if c.get("nome"):
                nomes_cobertos.add(normalizar_nome_personagem(c["nome"]))

    try:
        for campo in ("nickname_wakfu", "ankama_tag"):
            q = sb.table("public_profiles").select(PUBLIC_PROFILE_COLUMNS).ilike(campo, termo_like)
            if servidor:
                q = q.eq("servidor", servidor)
            for perfil in (q.limit(limite).execute().data or []):
                _registrar_perfil(perfil)

        q_char = sb.table("characters").select("profile_id").ilike("name", termo_like)
        if servidor:
            q_char = q_char.eq("server", servidor)
        ids = list({r["profile_id"] for r in (q_char.limit(limite).execute().data or []) if r.get("profile_id")})
        if ids:
            q_perf = sb.table("public_profiles").select(PUBLIC_PROFILE_COLUMNS).in_("id", ids)
            if servidor:
                q_perf = q_perf.eq("servidor", servidor)
            for perfil in (q_perf.limit(limite).execute().data or []):
                _registrar_perfil(perfil)
    except Exception:
        pass

    try:
        mp_rows = (
            sb.table("match_participants")
            .select("character_name, class_name")
            .ilike("character_name", termo_like)
            .limit(60)
            .execute()
            .data or []
        )
        agrupado: Dict[str, dict] = {}
        for row in mp_rows:
            c_nome = str(row.get("character_name") or "").strip()
            chave = normalizar_nome_personagem(c_nome)
            if not c_nome or chave in nomes_cobertos:
                continue
            atual = agrupado.setdefault(chave, {"nome": c_nome, "classe": "Desconhecida"})
            if atual["classe"] == "Desconhecida" and row.get("class_name"):
                atual["classe"] = row["class_name"]

        for chave, info in agrupado.items():
            if len(perfis) >= limite:
                break
            nomes_cobertos.add(chave)
            perfis[f"char:{info['nome']}"] = {
                "id": f"char:{info['nome']}",
                "nickname_wakfu": info["nome"],
                "ankama_tag": None,
                "personagens": [{"nome": info["nome"], "classe": info["classe"]}],
                "servidor": servidor or "Ogrest",
                "elo_pvp": 1000,
                "is_registrado": False,
            }
    except Exception:
        pass

    return list(perfis.values())[:limite]


def carregar_perfil_publico(nome: str, servidor: str = "") -> Optional[dict]:
    perfis = sorted(
        buscar_perfis_publicos(nome, servidor, limite=50),
        key=lambda p: 0 if p.get("is_registrado", True) else 1,
    )
    alvo = normalizar_nome_personagem(nome)

    for perfil in perfis:
        nomes_chars = {normalizar_nome_personagem(p.get("nome", "")) for p in (perfil.get("personagens") or [])}
        if alvo in nomes_chars:
            return perfil

    return next(
        (p for p in perfis if normalizar_nome_personagem(p.get("nickname_wakfu")) == alvo),
        None,
    )


def carregar_historico_publico(
    profile_id: str,
    limite: int = 40,
    somente_ranked_pvm: bool = True,
) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not profile_id:
        return []
    try:
        teto = max(1, min(int(limite), 100))
        consulta = sb.table("match_participants").select(f"{PARTICIPANT_FULL_COLS}, created_at")
        if str(profile_id).startswith("char:"):
            consulta = consulta.ilike("character_name", str(profile_id)[5:].strip())
        else:
            consulta = consulta.eq("profile_id", profile_id)

        participantes = consulta.order("created_at", desc=True).limit(teto).execute().data or []
        match_ids = list(dict.fromkeys(r["match_id"] for r in participantes if r.get("match_id")))
        if not match_ids:
            return []

        partidas = sb.table("matches").select(MATCH_SELECT_COLUMNS).in_("match_id", match_ids).execute().data or []
        partidas = _filtrar_partidas_com_visibilidade_publica(sb, partidas)
        por_id = {p["match_id"]: p for p in partidas}
        por_match = _agrupar_participantes_por_match(sb, match_ids, PARTICIPANT_FULL_COLS)

        historico = []
        for participante in participantes:
            mid = participante.get("match_id")
            partida = por_id.get(mid)
            if not partida:
                continue
            parts_partida = por_match.get(mid, [])
            partida_copia = {**partida, "participants": [dict(p) for p in parts_partida]}
            partida_copia = _reconciliar_partida_salva(partida_copia)
            if _partida_eh_ignorada(parts_partida, partida_copia, somente_ranked_pvm=somente_ranked_pvm):
                continue

            part_atualizado = dict(participante)
            nome_prop = str(part_atualizado.get("character_name") or "").casefold()
            for p_rec in partida_copia["participants"]:
                if str(p_rec.get("character_name") or "").casefold() == nome_prop:
                    for campo in ("team", "class_name", "is_mvp", "is_svp"):
                        part_atualizado[campo] = p_rec.get(campo, part_atualizado.get(campo))
                    break

            historico.append({**part_atualizado, "match": partida_copia})

        historico.sort(key=lambda item: str((item.get("match") or {}).get("match_timestamp") or ""), reverse=True)
        return historico[:teto]
    except Exception:
        return []


def obter_perfil_publico(identificador: str, servidor: str = "Ogrest") -> Optional[dict]:
    """Alias retrocompatível que delega para `carregar_perfil_publico`."""
    if not identificador or not identificador.strip():
        return None
    ident = identificador.strip()
    perfil = carregar_perfil_publico(ident, servidor)
    if perfil:
        return {**perfil, "is_publico": True}
    return {
        "id": f"char_{ident}",
        "nickname_wakfu": ident,
        "ankama_tag": "",
        "servidor": servidor,
        "elo_pvp": 1000,
        "personagens": [{"nome": ident, "classe": "Desconhecida"}],
        "is_publico": True,
        "is_registrado": False,
    }