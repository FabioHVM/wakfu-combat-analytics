from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import pandas as pd
from supabase import Client

from analytics.event_normalizer import normalizar_nome_personagem
from services.class_detector import (
    classificar_tipo_combate,
    deduzir_vencedor_por_eliminacao,
    eh_chefe_pvm,
    eh_monstro_comum,
    eh_monstro_ou_invocacao,
    times_padrao_pvm,
)
from services.repositories._shared import get_supabase_client
from services.stasis_detector import StasisDetectionResult, avaliar_combate_estase
from services.statistics import soma_jogador


def gerar_hash_luta(df: pd.DataFrame, participantes: List[str]) -> str:
    """Compatibilidade temporária: delega ao match_id canônico do contrato 1.0."""
    from services.telemetry import gerar_match_id
    return gerar_match_id(df, participantes)


def _mapear_donos_participantes(
    sb: Client,
    participantes: List[str],
    user_session: dict,
) -> Dict[str, Optional[str]]:
    """Mapeia cada participante ao user_id da conta proprietária do personagem."""
    mapa_donos: Dict[str, Optional[str]] = {p: None for p in participantes}
    uid_atual = user_session.get("id") or user_session.get("user_id")

    nomes_proprios = {
        normalizar_nome_personagem(p_obj["nome"])
        for p_obj in (user_session.get("personagens") or [])
        if p_obj.get("nome")
    }
    if user_session.get("nickname_wakfu"):
        nomes_proprios.add(normalizar_nome_personagem(user_session["nickname_wakfu"]))

    for p in participantes:
        if normalizar_nome_personagem(p) in nomes_proprios:
            mapa_donos[p] = uid_atual

    pendentes = [p for p, dono in mapa_donos.items() if dono is None]
    if not pendentes:
        return mapa_donos

    res_perfis = sb.table("profiles").select("id, nickname_wakfu, personagens").execute()
    indice_global: Dict[str, str] = {}

    for prof in (res_perfis.data or []):
        pid = prof.get("id")
        if not pid:
            continue
        nick = normalizar_nome_personagem(prof.get("nickname_wakfu"))
        if nick:
            indice_global[nick] = pid
        for char_obj in (prof.get("personagens") or []):
            c_nome = normalizar_nome_personagem(char_obj.get("nome"))
            if c_nome:
                indice_global[c_nome] = pid

    for p in pendentes:
        dono_encontrado = indice_global.get(normalizar_nome_personagem(p))
        if dono_encontrado:
            mapa_donos[p] = dono_encontrado

    return mapa_donos


def _inferir_classes_comunitarias(
    sb,
    participantes: List[str],
    classes: Dict[str, str],
    mapa_donos: Dict[str, Optional[str]],
) -> Dict[str, str]:
    from analytics.class_inference_community import inferir_classe_de_historico
    from services.class_detector import normalizar_classe

    resultado = dict(classes)
    pendentes = [
        nome for nome in participantes
        if normalizar_classe(resultado.get(nome, "Desconhecida")) == "Desconhecida"
        and mapa_donos.get(nome)
    ]
    if not pendentes:
        return resultado

    profile_ids = list({mapa_donos[nome] for nome in pendentes if mapa_donos.get(nome)})
    try:
        profiles = (
            sb.table("profiles")
            .select("id, servidor")
            .in_("id", profile_ids)
            .execute()
            .data or []
        )
    except Exception:
        return resultado

    servers = {str(row["id"]): row.get("servidor") for row in profiles if row.get("id")}
    referencia = datetime.now(timezone.utc)
    for nome in pendentes:
        servidor = servers.get(str(mapa_donos.get(nome)))
        historico = _carregar_historico_classe_comunitaria(
            sb, nome, servidor or "", referencia
        )
        classe = inferir_classe_de_historico(historico, referencia=referencia)
        if classe != "Desconhecida":
            resultado[nome] = classe
    return resultado


def _carregar_historico_classe_comunitaria(
    sb,
    nome_personagem: str,
    servidor: str,
    referencia: datetime,
) -> List[dict]:
    """Carrega apenas partidas públicas, recentes e validadas para inferência de classe."""
    from analytics.class_inference_community import (
        HISTORY_WINDOW_DAYS,
        MIN_CONFIDENCE_SCORE,
    )

    nome = str(nome_personagem or "").strip()
    server = str(servidor or "").strip()
    if not nome or not server:
        return []

    try:
        characters = (
            sb.table("characters")
            .select("id")
            .eq("name", nome)
            .eq("server", server)
            .execute()
            .data or []
        )
        character_ids = [row["id"] for row in characters if row.get("id")]
        if not character_ids:
            return []

        participants = (
            sb.table("match_participants")
            .select("match_id, class_name, character_id")
            .in_("character_id", character_ids)
            .execute()
            .data or []
        )
        match_ids = list(dict.fromkeys(
            row.get("match_id") for row in participants if row.get("match_id")
        ))
        if not match_ids:
            return []

        cutoff = (referencia - timedelta(days=HISTORY_WINDOW_DAYS)).isoformat()
        matches = (
            sb.table("matches")
            .select("match_id, is_public, confidence_score, match_timestamp")
            .in_("match_id", match_ids)
            .eq("is_public", True)
            .gte("confidence_score", MIN_CONFIDENCE_SCORE)
            .gte("match_timestamp", cutoff)
            .execute()
            .data or []
        )
        valid_matches = {row.get("match_id"): row for row in matches}
        return [
            {**valid_matches[row["match_id"]], "class_name": row.get("class_name")}
            for row in participants
            if row.get("match_id") in valid_matches
        ]
    except Exception:
        return []


def _buscar_amostras_pv_chefe(sb: Client, boss_name: Optional[str]) -> List[dict]:
    """Busca intervalos de PV [pv_piso, pv_teto] já calibrados por baú para o chefe."""
    if not boss_name:
        return []
    try:
        res = (
            sb.table("boss_stasis_hp_samples")
            .select("stasis_level, pv_piso, pv_teto")
            .eq("boss_name", boss_name)
            .execute()
        )
        return res.data or []
    except Exception:
        return []


def _registrar_e_cruzar_estase_nuvem(
    sb: Client,
    boss_name: Optional[str],
    dungeon_name: Optional[str],
    stasis_para_amostra: Optional[int],
    pv_piso: int,
    pv_teto: int,
    match_id: str,
) -> Optional[int]:
    """
    Grava a amostra de PV (quando stasis_para_amostra está entre 2 e 10) e consulta
    se outro Companion do mesmo grupo (match_id) já validou um Estase para esta luta.
    """
    try:
        res = sb.rpc(
            "registrar_amostra_estase_e_cruzar",
            {
                "p_boss_name": boss_name,
                "p_dungeon_name": dungeon_name,
                "p_stasis_level": stasis_para_amostra,
                "p_pv_piso": int(pv_piso or 0),
                "p_pv_teto": int(pv_teto or 0),
                "p_match_id": match_id,
            },
        ).execute()
        dados = res.data if isinstance(res.data, dict) else None
        if dados and dados.get("stasis_level") is not None:
            return int(dados["stasis_level"])
    except Exception:
        pass
    return None


def _buscar_estase_match_existente(sb: Client, match_id: str) -> Tuple[bool, Optional[int]]:
    """Verifica se a partida já foi registrada como PvM ranqueada por outro membro do grupo."""
    try:
        res = (
            sb.table("matches")
            .select("is_ranked_pvm, stasis_level")
            .eq("match_id", match_id)
            .limit(1)
            .execute()
        )
        if res.data:
            row = res.data[0]
            stasis = int(row["stasis_level"]) if row.get("stasis_level") is not None else None
            return bool(row.get("is_ranked_pvm")), stasis
    except Exception:
        pass
    return False, None


def _resolver_metadados_pvm(
    sb: Client,
    combate,
    modo: str,
    df: pd.DataFrame,
    nocautes_dict: dict,
    hash_luta: str,
) -> Tuple[bool, str, Optional[int], Optional[str], Optional[int], Optional[int], Optional[str]]:
    """
    Valida lutas PvM ranqueadas, calibra faixas de PV quando há Baú do Calabouço e
    cruza dados entre múltiplos Companions via match_id.
    """
    is_ranked_local = bool(getattr(combate, "is_ranked_pvm", False))
    adjusted_level = getattr(combate, "adjusted_level", None)
    dungeon_name = getattr(combate, "dungeon_name", None)
    chest_count = int(getattr(combate, "chest_count", 0) or 0)
    token_count = int(getattr(combate, "dungeon_token_count", 0) or 0)

    # Avaliação inicial para localizar o chefe e calcular [pv_piso, pv_teto]
    res_estase: StasisDetectionResult = avaliar_combate_estase(
        modo=modo,
        df_eventos=df,
        nocautes_json=nocautes_dict,
        dungeon_name=dungeon_name,
        chest_count=chest_count,
        dungeon_token_count=token_count,
    )
    if not res_estase.accepted:
        return False, f"Partida PvM ignorada: {res_estase.reason}", None, dungeon_name, None, None, None

    # Sem bau: consulta amostras ja calibradas no banco para identificar o Estase exato pelo PV
    inferido_por_calibracao = False
    if chest_count <= 0 and res_estase.boss_name:
        amostras_db = _buscar_amostras_pv_chefe(sb, res_estase.boss_name)
        if amostras_db:
            res_estase = avaliar_combate_estase(
                modo=modo,
                df_eventos=df,
                nocautes_json=nocautes_dict,
                dungeon_name=dungeon_name,
                chest_count=0,
                dungeon_token_count=token_count,
                amostras_db=amostras_db,
            )
            mod_lvl = res_estase.modulated_level or adjusted_level or 0
            if res_estase.stasis_level and res_estase.stasis_level >= 2 and mod_lvl > 0 and not df.empty:
                jogadores_humanos = [
                    p for p in getattr(combate, "participantes", [])
                    if not eh_chefe_pvm(p) and not eh_monstro_comum(p) and not eh_monstro_ou_invocacao(p)
                ]
                danos_jogadores = df[(df["Tipo"] == "Dano") & (df["Atacante"].isin(jogadores_humanos))]["Valor"]
                maior_golpe = int(danos_jogadores.max()) if not danos_jogadores.empty else 0
                teto_golpe_modulado = max(650, int(mod_lvl) * 22)
                if 0 < maior_golpe <= teto_golpe_modulado:
                    inferido_por_calibracao = True

    dungeon_final = res_estase.dungeon_name or dungeon_name
    adjusted_final = adjusted_level or res_estase.modulated_level
    stasis_final = res_estase.stasis_level

    # Grava amostra apenas quando há Baú do Calabouço (Estase 2..10 confirmado)
    # e sempre cruza match_id para aproveitar validações de outros Companions do grupo.
    stasis_amostra = stasis_final if (chest_count >= 2 and stasis_final and 2 <= stasis_final <= 10) else None
    estase_cruzado = _registrar_e_cruzar_estase_nuvem(
        sb=sb,
        boss_name=res_estase.boss_name,
        dungeon_name=dungeon_final,
        stasis_para_amostra=stasis_amostra,
        pv_piso=res_estase.pv_piso,
        pv_teto=res_estase.pv_teto,
        match_id=hash_luta,
    )

    ranked_existente, estase_existente = _buscar_estase_match_existente(sb, hash_luta)
    is_ranked_final = is_ranked_local or inferido_por_calibracao or (estase_cruzado is not None) or ranked_existente

    if not is_ranked_final:
        return (
            False,
            "Partida PvM ignorada: personagem sem modulação confirmada e sem outro Companion validado no grupo.",
            adjusted_final,
            dungeon_final,
            None,
            res_estase.boss_max_hp,
            res_estase.content_type,
        )

    if estase_cruzado is not None and (chest_count <= 0 or estase_cruzado > (stasis_final or 0)):
        stasis_final = estase_cruzado
    elif estase_existente is not None and (chest_count <= 0 or estase_existente > (stasis_final or 0)):
        stasis_final = estase_existente

    return (
        True,
        "OK",
        adjusted_final,
        dungeon_final,
        stasis_final,
        res_estase.boss_max_hp,
        res_estase.content_type,
    )


def _sincronizar_modelo_canonico(
    sb,
    combate,
    uid: str,
    hash_luta: str,
    modo: str,
    config_times: Dict[str, str],
    config_classes: Dict[str, str],
    scores_mvp: Dict[str, float],
    detalhes_papel: Dict[str, str],
    mvp_jogador: Optional[str],
    svp_jogador: Optional[str],
    time_vencedor: Optional[str],
    mapa_donos: Dict[str, Optional[str]],
    metricas: Dict[str, Dict[str, int]],
    qualidade,
    stasis_level: Optional[int] = None,
    boss_max_hp: Optional[int] = None,
    content_type: Optional[str] = None,
    dungeon_name_override: Optional[str] = None,
    adjusted_level_override: Optional[int] = None,
    is_ranked_pvm_override: Optional[bool] = None,
) -> None:
    """Replica a partida no modelo canônico e propaga falhas ao fluxo de ingestão."""
    servidor_por_perfil: Dict[str, str] = {}
    perfis_ids = list({pid for pid in mapa_donos.values() if pid})
    if perfis_ids:
        resposta = sb.table("profiles").select("id, servidor").in_("id", perfis_ids).execute()
        servidor_por_perfil = {
            str(perfil["id"]): perfil.get("servidor") or "Ogrest"
            for perfil in (resposta.data or [])
        }

    ids_personagens: Dict[str, str] = {}
    for participante in combate.participantes:
        profile_id = mapa_donos.get(participante)
        if not profile_id:
            continue
        nome = participante.strip()
        classe = config_classes.get(participante, "Desconhecida")
        servidor = servidor_por_perfil.get(str(profile_id), "Ogrest")
        if str(profile_id) == str(uid):
            resposta = sb.table("characters").upsert({
                "profile_id": profile_id,
                "name": nome,
                "class_name": classe,
                "server": servidor,
            }, on_conflict="profile_id,name,server").execute()
            if resposta.data:
                ids_personagens[nome] = resposta.data[0]["id"]
        else:
            resposta = (
                sb.table("characters")
                .select("id")
                .eq("profile_id", profile_id)
                .eq("name", nome)
                .eq("server", servidor)
                .limit(1)
                .execute()
            )
            if resposta.data:
                ids_personagens[nome] = resposta.data[0]["id"]

    df = combate.df
    turnos_tot = int(df["Turno"].max()) if not df.empty else 1
    is_ranked_pvm = (
        is_ranked_pvm_override
        if is_ranked_pvm_override is not None
        else bool(getattr(combate, "is_ranked_pvm", False))
    )
    adjusted_level = (
        adjusted_level_override
        if adjusted_level_override is not None
        else getattr(combate, "adjusted_level", None)
    )
    dungeon_name = dungeon_name_override or getattr(combate, "dungeon_name", None)

    sb.table("matches").upsert({
        "match_id": hash_luta,
        "match_type": modo,
        "winner_team": time_vencedor,
        "turn_count": turnos_tot,
        "sent_by": uid,
        "is_public": True,
        "parser_version": getattr(combate, "parser_version", "1.3"),
        "schema_version": "1.0",
        "confidence_score": qualidade.confidence,
        "is_ranked_pvm": is_ranked_pvm,
        "adjusted_level": adjusted_level,
        "dungeon_name": dungeon_name,
        "stasis_level": stasis_level,
        "boss_max_hp": boss_max_hp,
        "content_type": content_type,
        "telemetry_json": df.to_dict(orient="records"),
        "classes_json": config_classes,
        "knockouts_json": {k: int(v) for k, v in combate.nocautes_turnos.items()},
    }, on_conflict="match_id").execute()

    linhas_canonicas = []
    for participante in combate.participantes:
        linhas_canonicas.append({
            "match_id": hash_luta,
            "profile_id": mapa_donos.get(participante),
            "character_id": ids_personagens.get(participante),
            "character_name": participante,
            "team": config_times.get(participante, "Azul"),
            "class_name": config_classes.get(participante, "Desconhecida"),
            "score_mvp": float(scores_mvp.get(participante, 0.0)),
            "role": detalhes_papel.get(participante, "Destaque"),
            "is_mvp": participante == mvp_jogador,
            "is_svp": participante == svp_jogador,
            "damage": metricas["damage"][participante],
            "healing": metricas["healing"][participante],
            "armor": metricas["armor"][participante],
        })
    if linhas_canonicas:
        sb.table("match_participants").upsert(
            linhas_canonicas,
            on_conflict="match_id,character_name",
        ).execute()


def salvar_combate_nuvem(
    combate,
    modo: str,
    config_times: Dict[str, str],
    config_classes: Dict[str, str],
    scores_mvp: Dict[str, float],
    detalhes_papel: Dict[str, str],
    mvp_jogador: Optional[str],
    svp_jogador: Optional[str],
    time_vencedor: Optional[str],
    user_session: dict,
) -> Tuple[bool, str]:
    """
    Salva o combate no Supabase (requer usuário logado):
    - Se você participou da luta: vincula ao seu perfil e ao dos demais jogadores cadastrados.
    - Se você apenas assistiu (espectador): salva no repositório global e vincula
      diretamente às contas dos jogadores cadastrados que lutaram, sem poluir seu histórico.
    """
    sb = get_supabase_client()
    if not sb or not user_session:
        return False, "Faça login para enviar partidas ao repositório."

    uid = user_session.get("id") or user_session.get("user_id")
    if not uid:
        return False, "Faça login para enviar partidas ao repositório."

    if user_session.get("access_token"):
        sb.postgrest.auth(user_session["access_token"])

    df = combate.df
    participantes = combate.participantes
    hash_luta = combate.match_id or gerar_hash_luta(df, participantes)

    config_classes = {
        p: (
            "Desconhecida"
            if eh_chefe_pvm(p) or eh_monstro_ou_invocacao(p) or eh_monstro_comum(p)
            else config_classes.get(p, "Desconhecida")
        )
        for p in participantes
    }
    tipo_detectado = classificar_tipo_combate(config_classes, modo)
    if tipo_detectado == "PvM" or str(modo or "").strip().casefold() == "pvm":
        modo = "PvM"
        eventos_lista = df.to_dict(orient="records") if not df.empty else []
        times_pvm = times_padrao_pvm(participantes, config_classes, eventos_lista)
        config_times = {
            p: ("Vermelho" if times_pvm.get(p) == "Vermelho" else config_times.get(p, "Azul"))
            for p in participantes
        }

    nocautes_dict = getattr(combate, "nocautes_turnos", {}) or {}
    time_vencedor = deduzir_vencedor_por_eliminacao(
        participantes,
        config_times,
        nocautes_dict,
        time_vencedor,
    )

    metricas = {
        "damage": soma_jogador(df, "Dano", "Atacante", participantes),
        "healing": soma_jogador(df, "Cura", "Atacante", participantes),
        "armor": soma_jogador(df, "Armadura", "Atacante", participantes),
    }

    from services.data_quality import analisar_integridade
    qualidade = analisar_integridade(
        combate,
        teams=config_times,
        winner_team_id=time_vencedor,
    )
    if not qualidade.valid:
        detalhes = "; ".join(qualidade.errors)
        return False, f"Partida rejeitada pela validação de integridade: {detalhes}"

    is_ranked_pvm = bool(getattr(combate, "is_ranked_pvm", False))
    adjusted_level = getattr(combate, "adjusted_level", None)
    dungeon_name = getattr(combate, "dungeon_name", None)
    stasis_level: Optional[int] = None
    boss_max_hp: Optional[int] = None
    content_type: Optional[str] = None

    if modo == "PvM":
        (
            aceito_pvm,
            motivo_pvm,
            adjusted_level,
            dungeon_name,
            stasis_level,
            boss_max_hp,
            content_type,
        ) = _resolver_metadados_pvm(sb, combate, modo, df, nocautes_dict, hash_luta)
        if not aceito_pvm:
            return False, motivo_pvm
        is_ranked_pvm = True

    mapa_donos = _mapear_donos_participantes(sb, participantes, user_session)
    config_classes = _inferir_classes_comunitarias(
        sb, participantes, config_classes, mapa_donos
    )
    usuario_participou = any(dono == uid for dono in mapa_donos.values())

    combate_id_criado = None
    combate_inserido = False
    match_canonico_preexistente = False
    try:
        existente = sb.table("combates").select("id").eq("match_id", hash_luta).execute().data
        if not existente:
            existente = sb.table("combates").select("id").eq("hash_luta", hash_luta).execute().data
        if existente:
            combate_id = existente[0]["id"]
            if is_ranked_pvm:
                campos_atualizacao = {
                    "is_ranked_pvm": True,
                    "adjusted_level": adjusted_level,
                    "dungeon_name": dungeon_name,
                    "boss_max_hp": boss_max_hp,
                    "content_type": content_type,
                }
                if stasis_level is not None:
                    campos_atualizacao["stasis_level"] = stasis_level
                sb.table("combates").update(campos_atualizacao).eq("id", combate_id).execute()

            _sincronizar_modelo_canonico(
                sb, combate, uid, hash_luta, modo, config_times, config_classes,
                scores_mvp, detalhes_papel, mvp_jogador, svp_jogador,
                time_vencedor, mapa_donos, metricas, qualidade,
                stasis_level=stasis_level,
                boss_max_hp=boss_max_hp,
                content_type=content_type,
                dungeon_name_override=dungeon_name,
                adjusted_level_override=adjusted_level,
                is_ranked_pvm_override=is_ranked_pvm,
            )
            for p, dono_id in mapa_donos.items():
                if dono_id:
                    sb.table("combate_participantes").update({
                        "user_id": dono_id
                    }).eq("combate_id", combate_id).eq("nome_personagem", p).is_("user_id", "null").execute()
            if usuario_participou:
                return True, "Partida já estava registrada no servidor e foi vinculada à sua conta!"
            return True, "Luta assistida já estava registrada no repositório global!"

        match_canonico_preexistente = bool(
            sb.table("matches").select("match_id").eq("match_id", hash_luta).execute().data
        )
        turnos_tot = int(df["Turno"].max()) if not df.empty else 1
        resultado_insert = sb.table("combates").insert({
            "hash_luta": hash_luta,
            "match_id": hash_luta,
            "parser_version": getattr(combate, "parser_version", "1.3"),
            "schema_version": "1.0",
            "confidence_score": qualidade.confidence,
            "quality_errors": qualidade.errors,
            "quality_warnings": qualidade.warnings,
            "titulo": combate.titulo,
            "modo": modo,
            "turnos": turnos_tot,
            "time_vencedor": time_vencedor,
            "enviado_por": uid,
            "is_ranked_pvm": is_ranked_pvm,
            "adjusted_level": adjusted_level,
            "dungeon_name": dungeon_name,
            "stasis_level": stasis_level,
            "boss_max_hp": boss_max_hp,
            "content_type": content_type,
            "eventos_json": df.to_dict(orient="records"),
            "classes_json": config_classes,
            "nocautes_json": {k: int(v) for k, v in nocautes_dict.items()},
        }).execute()
        combate_inserido = True
        novo_combate = resultado_insert.data or sb.table("combates").select("id").eq(
            "match_id", hash_luta
        ).eq("enviado_por", uid).execute().data
        if not novo_combate:
            raise RuntimeError("A partida legada foi inserida, mas não foi possível recuperar seu id.")
        combate_id = novo_combate[0]["id"]
        combate_id_criado = combate_id

        linhas_part = []
        for p in participantes:
            linhas_part.append({
                "combate_id": combate_id,
                "user_id": mapa_donos.get(p),
                "nome_personagem": p,
                "classe": config_classes.get(p, "Desconhecida"),
                "time": config_times.get(p, "Azul"),
                "score_mvp": float(scores_mvp.get(p, 0.0)),
                "papel": detalhes_papel.get(p, "Destaque"),
                "is_mvp": p == mvp_jogador,
                "is_svp": p == svp_jogador,
                "dano": metricas["damage"][p],
                "cura": metricas["healing"][p],
                "armadura": metricas["armor"][p],
            })

        sb.table("combate_participantes").insert(linhas_part).execute()
        _sincronizar_modelo_canonico(
            sb, combate, uid, hash_luta, modo, config_times, config_classes,
            scores_mvp, detalhes_papel, mvp_jogador, svp_jogador,
            time_vencedor, mapa_donos, metricas, qualidade,
            stasis_level=stasis_level,
            boss_max_hp=boss_max_hp,
            content_type=content_type,
            dungeon_name_override=dungeon_name,
            adjusted_level_override=adjusted_level,
            is_ranked_pvm_override=is_ranked_pvm,
        )

        if usuario_participou:
            return True, "Partida salva com sucesso no seu histórico!"
        return True, "Luta assistida salva no repositório global e vinculada aos jogadores!"
    except Exception as e:
        erros_limpeza = []
        if combate_inserido:
            if not match_canonico_preexistente:
                for tabela, coluna, valor in (
                    ("match_participants", "match_id", hash_luta),
                    ("matches", "match_id", hash_luta),
                ):
                    try:
                        sb.table(tabela).delete().eq(coluna, valor).execute()
                    except Exception as erro_limpeza:
                        erros_limpeza.append(f"{tabela}: {erro_limpeza}")
            if combate_id_criado:
                try:
                    sb.table("combate_participantes").delete().eq("combate_id", combate_id_criado).execute()
                except Exception as erro_limpeza:
                    erros_limpeza.append(f"combate_participantes: {erro_limpeza}")
                try:
                    sb.table("combates").delete().eq("id", combate_id_criado).execute()
                except Exception as erro_limpeza:
                    erros_limpeza.append(f"combates: {erro_limpeza}")
            else:
                try:
                    sb.table("combates").delete().eq("match_id", hash_luta).eq("enviado_por", uid).execute()
                except Exception as erro_limpeza:
                    erros_limpeza.append(f"combates: {erro_limpeza}")

        mensagem = f"Erro ao salvar no banco: {e}"
        if erros_limpeza:
            mensagem += " A compensação da gravação parcial também falhou: " + "; ".join(erros_limpeza)
        return False, mensagem

def buscar_logs_pendentes_usuario(user_session: dict) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not user_session:
        return []
    if user_session.get("access_token"):
        sb.postgrest.auth(user_session["access_token"])
    uid = user_session.get("id") or user_session.get("user_id")
    if not uid:
        return []
    try:
        res = (
            sb.table("logs_pendentes")
            .select("id, linhas_combate")
            .eq("user_id", uid)
            .eq("processado", False)
            .order("criado_em", desc=False)
            .limit(20)
            .execute()
        )
        return res.data or []
    except Exception:
        return []


def marcar_log_pendente_processado(log_id: str, user_session: dict):
    sb = get_supabase_client()
    if not sb or not user_session:
        return
    if user_session.get("access_token"):
        sb.postgrest.auth(user_session["access_token"])
    try:
        sb.table("logs_pendentes").update({"processado": True}).eq("id", log_id).execute()
    except Exception:
        pass
