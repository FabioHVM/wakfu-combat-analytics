from typing import Dict, List, Optional

from analytics.event_normalizer import normalizar_nome_personagem
from services.repositories._shared import get_supabase_client


def _filtrar_partidas_com_visibilidade_publica(sb, partidas: List[dict]) -> List[dict]:
    return [
        partida for partida in partidas
        if partida.get("is_public") is True
    ]


def _partida_eh_ignorada(
    participantes: List[dict],
    partida: Optional[dict] = None,
    somente_ranked_pvm: bool = True,
) -> bool:
    from services.class_detector import classificar_tipo_combate
    classes = {
        normalizar_nome_personagem(p.get("character_name")): str(p.get("class_name") or "Desconhecida")
        for p in (participantes or [])
        if p.get("character_name")
    }
    if not classes:
        return False

    modo_partida = (partida or {}).get("match_type")
    tipo = classificar_tipo_combate(classes, modo_partida)
    if tipo == "Ignorado":
        return True

    if somente_ranked_pvm and tipo == "PvM":
        if not bool((partida or {}).get("is_ranked_pvm", False)):
            return True

    return False


def _reconciliar_partida_salva(partida: dict) -> dict:
    from services.class_detector import (
        deduzir_vencedor_por_eliminacao,
        eh_chefe_pvm,
        eh_monstro_comum,
        eh_monstro_ou_invocacao,
        inferir_classes_por_eventos,
        times_padrao_pvm,
    )
    from services.mvp import identificar_mvp_e_svp

    parts = partida.get("participants") or []
    if not parts:
        return partida

    nomes = [p.get("character_name") for p in parts if p.get("character_name")]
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

    for p in parts:
        nome = p.get("character_name")
        if nome in classes:
            p["class_name"] = classes[nome]

    tem_pvm = (
        str(partida.get("match_type") or "").strip().lower() == "pvm"
        or any(eh_chefe_pvm(n) or eh_monstro_ou_invocacao(n) or eh_monstro_comum(n) for n in nomes)
    )

    if tem_pvm:
        partida["match_type"] = "PvM"
        times = times_padrao_pvm(nomes, classes, eventos or None)
        for p in parts:
            nome = p.get("character_name")
            if nome in times:
                p["team"] = times[nome]
    else:
        times = {
            p["character_name"]: (p.get("team") or "Azul")
            for p in parts
            if p.get("character_name")
        }

    knockouts_raw = partida.get("knockouts_json")
    if isinstance(knockouts_raw, dict):
        nocauteados = set(knockouts_raw.keys())
    elif isinstance(knockouts_raw, list):
        nocauteados = set(knockouts_raw)
    else:
        nocauteados = set()

    winner_atual = partida.get("winner_team")
    winner_resolvido = deduzir_vencedor_por_eliminacao(nomes, times, nocauteados, winner_atual)
    if winner_resolvido in {"Azul", "Vermelho"}:
        partida["winner_team"] = winner_resolvido
        if not any(p.get("is_mvp") for p in parts):
            scores = {
                p["character_name"]: float(p.get("score_mvp") or 0.0)
                for p in parts
                if p.get("character_name")
            }
            mvp, svp = identificar_mvp_e_svp(nomes, times, scores, winner_resolvido, nocauteados)
            for p in parts:
                nome = p.get("character_name")
                p["is_mvp"] = bool(mvp and nome == mvp)
                p["is_svp"] = bool(svp and nome == svp)

    return partida


def buscar_partidas_publicas(limite: int = 12, somente_ranked_pvm: bool = True) -> List[dict]:
    sb = get_supabase_client()
    if not sb:
        return []
    try:
        partidas = (
            sb.table("matches")
            .select(
                "match_id, match_type, winner_team, turn_count, match_timestamp, "
                "is_ranked_pvm, adjusted_level, dungeon_name, "
                "telemetry_json, classes_json, knockouts_json, is_public, sent_by"
            )
            .order("match_timestamp", desc=True)
            .limit(max(1, min(int(limite) * 4, 300)))
            .execute()
            .data or []
        )
        partidas = _filtrar_partidas_com_visibilidade_publica(sb, partidas)
        match_ids = [partida["match_id"] for partida in partidas if partida.get("match_id")]
        if not match_ids:
            return partidas[:limite]
        participantes = (
            sb.table("match_participants")
            .select("match_id, character_name, team, class_name, score_mvp, is_mvp, is_svp")
            .in_("match_id", match_ids)
            .execute()
            .data or []
        )
        por_partida = {}
        for participante in participantes:
            por_partida.setdefault(participante.get("match_id"), []).append(participante)

        partidas_validas = []
        for partida in partidas:
            parts = por_partida.get(partida.get("match_id"), [])
            partida["participants"] = parts
            partida = _reconciliar_partida_salva(partida)
            if _partida_eh_ignorada(parts, partida, somente_ranked_pvm=somente_ranked_pvm):
                continue
            partidas_validas.append(partida)
            if len(partidas_validas) >= limite:
                break
        return partidas_validas
    except Exception:
        return []


def carregar_partida_publica(match_id: str) -> Optional[dict]:
    sb = get_supabase_client()
    if not sb or not match_id:
        return None
    try:
        resposta = (
            sb.table("matches")
            .select(
                "match_id, match_type, winner_team, turn_count, match_timestamp, "
                "is_ranked_pvm, adjusted_level, dungeon_name, "
                "telemetry_json, classes_json, knockouts_json, schema_version, is_public, sent_by"
            )
            .eq("match_id", str(match_id).strip())
            .limit(1)
            .execute()
        )
        if not resposta.data:
            return None
        partida = resposta.data[0]
        if not _filtrar_partidas_com_visibilidade_publica(sb, [partida]):
            return None
        partida["participants"] = (
            sb.table("match_participants")
            .select("profile_id, character_name, team, class_name, score_mvp, role, is_mvp, is_svp, damage, healing, armor")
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
    colunas = "id, nickname_wakfu, ankama_tag, personagens, servidor, elo_pvp"
    termo_like = f"%{termo.strip()}%"
    perfis = {}
    nomes_cobertos = set()

    def _registrar_perfil(perfil: dict):
        pid = perfil.get("id")
        if not pid:
            return
        perfil_copia = dict(perfil)
        perfil_copia.setdefault("is_registrado", True)
        perfis[pid] = perfil_copia
        if perfil_copia.get("nickname_wakfu"):
            nomes_cobertos.add(normalizar_nome_personagem(perfil_copia["nickname_wakfu"]))
        for c in (perfil_copia.get("personagens") or []):
            if c.get("nome"):
                nomes_cobertos.add(normalizar_nome_personagem(c["nome"]))

    try:
        consulta_nick = sb.table("public_profiles").select(colunas).ilike("nickname_wakfu", termo_like)
        if servidor:
            consulta_nick = consulta_nick.eq("servidor", servidor)
        for perfil in (consulta_nick.limit(limite).execute().data or []):
            _registrar_perfil(perfil)

        consulta_tag = sb.table("public_profiles").select(colunas).ilike("ankama_tag", termo_like)
        if servidor:
            consulta_tag = consulta_tag.eq("servidor", servidor)
        for perfil in (consulta_tag.limit(limite).execute().data or []):
            _registrar_perfil(perfil)

        consulta_personagem = (
            sb.table("characters")
            .select("profile_id")
            .ilike("name", termo_like)
        )
        if servidor:
            consulta_personagem = consulta_personagem.eq("server", servidor)
        ids = list({
            row.get("profile_id")
            for row in (consulta_personagem.limit(limite).execute().data or [])
            if row.get("profile_id")
        })
        if ids:
            consulta_perfis = sb.table("public_profiles").select(colunas).in_("id", ids)
            if servidor:
                consulta_perfis = consulta_perfis.eq("servidor", servidor)
            for perfil in (consulta_perfis.limit(limite).execute().data or []):
                _registrar_perfil(perfil)
    except Exception:
        pass

    try:
        mp_rows = (
            sb.table("match_participants")
            .select("character_name, class_name, profile_id")
            .ilike("character_name", termo_like)
            .limit(60)
            .execute()
            .data or []
        )
        agrupado = {}
        for row in mp_rows:
            c_nome = str(row.get("character_name") or "").strip()
            if not c_nome or normalizar_nome_personagem(c_nome) in nomes_cobertos:
                continue
            chave = normalizar_nome_personagem(c_nome)
            if chave not in agrupado:
                agrupado[chave] = {"nome": c_nome, "classe": row.get("class_name") or "Desconhecida"}
            elif agrupado[chave]["classe"] == "Desconhecida" and row.get("class_name"):
                agrupado[chave]["classe"] = row.get("class_name")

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
    perfis = buscar_perfis_publicos(nome, servidor, limite=50)
    alvo = normalizar_nome_personagem(nome)
    perfis_ordenados = sorted(perfis, key=lambda p: 0 if p.get("is_registrado", True) else 1)
    for perfil in perfis_ordenados:
        nomes_chars = {
            normalizar_nome_personagem(personagem.get("nome", ""))
            for personagem in (perfil.get("personagens") or [])
        }
        if normalizar_nome_personagem(perfil.get("nickname_wakfu")) == alvo or alvo in nomes_chars:
            return perfil
    return None


def carregar_historico_publico(
    profile_id: str,
    limite: int = 40,
    somente_ranked_pvm: bool = True,
) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not profile_id:
        return []
    try:
        consulta = (
            sb.table("match_participants")
            .select("match_id, character_name, team, class_name, score_mvp, is_mvp, is_svp, damage, healing, armor, created_at")
        )
        if str(profile_id).startswith("char:"):
            char_nome = str(profile_id)[5:].strip()
            consulta = consulta.ilike("character_name", char_nome)
        else:
            consulta = consulta.eq("profile_id", profile_id)

        participantes = (
            consulta
            .limit(max(1, min(int(limite), 100)))
            .execute()
            .data or []
        )
        match_ids = list(dict.fromkeys(row.get("match_id") for row in participantes if row.get("match_id")))
        if not match_ids:
            return []
        partidas = (
            sb.table("matches")
            .select(
                "match_id, match_type, winner_team, turn_count, match_timestamp, "
                "is_ranked_pvm, adjusted_level, dungeon_name, "
                "telemetry_json, classes_json, knockouts_json, is_public, sent_by"
            )
            .in_("match_id", match_ids)
            .execute()
            .data or []
        )
        partidas = _filtrar_partidas_com_visibilidade_publica(sb, partidas)
        todos_participantes = (
            sb.table("match_participants")
            .select("match_id, character_name, team, class_name, score_mvp, is_mvp, is_svp, damage, healing, armor")
            .in_("match_id", match_ids)
            .execute()
            .data or []
        )
        por_match = {}
        for p in todos_participantes:
            por_match.setdefault(p.get("match_id"), []).append(p)
        por_id = {partida["match_id"]: partida for partida in partidas}
        historico = []
        for participante in participantes:
            mid = participante.get("match_id")
            partida = por_id.get(mid)
            if not partida:
                continue
            parts_partida = por_match.get(mid, [])
            partida_copia = dict(partida)
            partida_copia["participants"] = [dict(p) for p in parts_partida]
            partida_copia = _reconciliar_partida_salva(partida_copia)
            if _partida_eh_ignorada(parts_partida, partida_copia, somente_ranked_pvm=somente_ranked_pvm):
                continue

            participante_atualizado = dict(participante)
            nome_prop = str(participante_atualizado.get("character_name") or "").casefold()
            for p_rec in partida_copia["participants"]:
                if str(p_rec.get("character_name") or "").casefold() == nome_prop:
                    participante_atualizado["team"] = p_rec.get("team", participante_atualizado.get("team"))
                    participante_atualizado["class_name"] = p_rec.get("class_name", participante_atualizado.get("class_name"))
                    participante_atualizado["is_mvp"] = p_rec.get("is_mvp", participante_atualizado.get("is_mvp"))
                    participante_atualizado["is_svp"] = p_rec.get("is_svp", participante_atualizado.get("is_svp"))
                    break

            historico.append({**participante_atualizado, "match": partida_copia})
        historico.sort(
            key=lambda item: str((item.get("match") or {}).get("match_timestamp") or ""),
            reverse=True,
        )
        return historico[:max(1, min(int(limite), 100))]
    except Exception:
        return []


def obter_perfil_publico(identificador: str, servidor: str = "Ogrest") -> Optional[dict]:
    sb = get_supabase_client()
    if not sb or not identificador:
        return None
    ident = identificador.strip()

    try:
        res_p = (
            sb.table("profiles")
            .select("*")
            .or_(f"nickname_wakfu.ilike.{ident},id.eq.{ident}")
            .limit(1)
            .execute()
        )
        if res_p.data:
            p = res_p.data[0]
            chars = p.get("personagens") or []
            return {
                "id": p.get("id"),
                "nickname_wakfu": p.get("nickname_wakfu", ident),
                "ankama_tag": p.get("ankama_tag", ""),
                "servidor": p.get("servidor", servidor),
                "elo_pvp": p.get("elo_pvp", 1000),
                "personagens": chars,
                "is_publico": True,
                "is_registrado": True,
            }
    except Exception:
        pass

    try:
        res_c = (
            sb.table("combate_participantes")
            .select("nome_personagem, classe, user_id")
            .ilike("nome_personagem", ident)
            .limit(20)
            .execute()
        )
        if res_c.data:
            classes_cont: Dict[str, int] = {}
            uid_vinculado = None
            nome_real = res_c.data[0]["nome_personagem"]
            for r in res_c.data:
                cls = r.get("classe", "Desconhecida")
                if cls != "Desconhecida":
                    classes_cont[cls] = classes_cont.get(cls, 0) + 1
                if r.get("user_id"):
                    uid_vinculado = r["user_id"]
            principal_cls = max(classes_cont, key=classes_cont.get) if classes_cont else "Desconhecida"
            return {
                "id": uid_vinculado or f"char_{nome_real}",
                "nickname_wakfu": nome_real,
                "ankama_tag": "",
                "servidor": servidor,
                "elo_pvp": 1000,
                "personagens": [{"nome": nome_real, "classe": principal_cls}],
                "is_publico": True,
                "is_registrado": bool(uid_vinculado),
            }
    except Exception:
        pass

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