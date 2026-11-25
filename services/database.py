import os
import hashlib
import json
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse
import pandas as pd
import streamlit as st
from supabase import create_client, Client


@st.cache_resource
def get_supabase_client() -> Optional[Client]:
    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_KEY", "") or os.environ.get("SUPABASE_ANON_KEY", "")

    if not url or not key:
        try:
            url = st.secrets.get("SUPABASE_URL", "")
            key = st.secrets.get("SUPABASE_KEY", "") or st.secrets.get("SUPABASE_ANON_KEY", "")
        except Exception:
            pass

    if not url or not key:
        caminhos_secrets = [
            os.path.join(os.path.dirname(__file__), "..", ".streamlit", "secrets.toml"),
            os.path.join(os.getcwd(), ".streamlit", "secrets.toml"),
            os.path.join(os.getcwd(), "wakfu_report", ".streamlit", "secrets.toml"),
        ]
        for c in caminhos_secrets:
            if os.path.exists(c):
                try:
                    with open(c, "r", encoding="utf-8") as f:
                        for linha in f:
                            linha_limpa = linha.strip()
                            if linha_limpa.startswith("SUPABASE_URL") and not url:
                                url = linha_limpa.split("=", 1)[1].strip().strip('"').strip("'")
                            elif (linha_limpa.startswith("SUPABASE_KEY") or linha_limpa.startswith("SUPABASE_ANON_KEY")) and not key:
                                key = linha_limpa.split("=", 1)[1].strip().strip('"').strip("'")
                except Exception:
                    pass
                if url and key:
                    break

    url = url or "https://pogdlzbgjiweimwsosxy.supabase.co"
    key = key or "sb_publishable_qdgsBomDjcY6-_iejkmnkQ_grRuGaJl"

    url = (url or "").strip()
    key = (key or "").strip()

    if url:
        parsed = urlparse(url)
        if parsed.scheme and parsed.netloc:
            url = f"{parsed.scheme}://{parsed.netloc}"

    if not url or not key:
        return None
    return create_client(url, key)


def gerar_hash_luta(df: pd.DataFrame, participantes: List[str]) -> str:
    """Compatibilidade temporária: delega ao match_id canonico do contrato 1.0."""
    from services.telemetry import gerar_match_id
    return gerar_match_id(df, participantes)


# =========================================================
# AUTENTICAÇÃO & PERFIL
# =========================================================

def registrar_usuario(
    email: str,
    password: str,
    nickname_plataforma: str,
    ankama_tag: str,
    personagens: List[dict],
    servidor: str = "Ogrest",
    consentimento_compartilhamento: bool = False
) -> Tuple[bool, str]:
    sb = get_supabase_client()
    if not sb:
        return False, "Supabase não configurado em secrets.toml."
    try:
        nick_limpo = nickname_plataforma.strip()
        tag_limpa = ankama_tag.strip()

        res = sb.auth.sign_up({
            "email": email.strip(),
            "password": password,
            "options": {
                "data": {
                    "nickname_wakfu": nick_limpo,
                    "ankama_tag": tag_limpa,
                    "personagens": personagens,
                    "servidor": servidor,
                    "consentimento_compartilhamento": consentimento_compartilhamento
                }
            }
        })
        if res.user:
            if res.session and res.session.access_token:
                sb.postgrest.auth(res.session.access_token)
                try:
                    sb.table("profiles").upsert({
                        "id": res.user.id,
                        "nickname_wakfu": nick_limpo,
                        "ankama_tag": tag_limpa,
                        "personagens": personagens,
                        "servidor": servidor,
                        "is_publico": False,
                        "consentimento_compartilhamento": bool(consentimento_compartilhamento)
                    }).execute()
                except Exception:
                    pass
            return True, f"Conta '{nick_limpo}' criada com {len(personagens)} personagem(ns) vinculado(s)!"
        return False, "Não foi possível criar a conta."
    except Exception as e:
        return False, f"Erro no cadastro: {e}"


def login_usuario(email: str, password: str) -> Tuple[bool, str, Optional[dict]]:
    sb = get_supabase_client()
    if not sb:
        return False, "Supabase não configurado.", None
    try:
        res = sb.auth.sign_in_with_password({"email": email.strip(), "password": password})
        if res.user and res.session:
            sb.postgrest.auth(res.session.access_token)
            meta = res.user.user_metadata or {}

            perfil = {}
            try:
                perfil_resp = sb.table("profiles").select("*").eq("id", res.user.id).execute()
                perfil = perfil_resp.data[0] if perfil_resp.data else {}
            except Exception:
                perfil = {}

            prefixo_email = email.split("@")[0].strip()
            chars_final = perfil.get("personagens") or meta.get("personagens") or []
            char_principal = chars_final[0]["nome"].strip() if (chars_final and chars_final[0].get("nome")) else ""

            nick_db = (perfil.get("nickname_wakfu") or "").strip()
            nick_meta = (meta.get("nickname_wakfu") or "").strip()

            # Evita exibir o prefixo do e-mail caso haja nickname explícito ou personagem principal
            if nick_db and nick_db.lower() != prefixo_email.lower():
                nick_final = nick_db
            elif nick_meta and nick_meta.lower() != prefixo_email.lower():
                nick_final = nick_meta
            elif char_principal:
                nick_final = char_principal
            else:
                nick_final = nick_db or nick_meta or prefixo_email

            tag_final = perfil.get("ankama_tag") or meta.get("ankama_tag", "")
            srv_final = perfil.get("servidor") or meta.get("servidor", "Ogrest")

            if nick_final != nick_db or tag_final != perfil.get("ankama_tag", ""):
                try:
                    sb.table("profiles").upsert({
                        "id": res.user.id,
                        "nickname_wakfu": nick_final,
                        "ankama_tag": tag_final,
                        "personagens": chars_final,
                        "servidor": srv_final
                    }).execute()
                except Exception:
                    pass

            user_data = {
                "id": res.user.id,
                "email": res.user.email,
                "access_token": res.session.access_token,
                "ankama_tag": tag_final,
                "nickname_wakfu": nick_final,
                "personagens": chars_final,
                "servidor": srv_final,
                "elo_pvp": perfil.get("elo_pvp", 1000),
                "is_publico": bool(perfil.get("is_publico", False)),
                "consentimento_compartilhamento": bool(perfil.get("consentimento_compartilhamento", False))
            }
            return True, "Login realizado!", user_data
        return False, "Credenciais inválidas.", None
    except Exception as e:
        return False, f"Falha no login: {e}", None


# =========================================================
# OBSERVABILIDADE DA TELEMETRIA
# =========================================================

def registrar_evento_telemetria(
    user_session: dict,
    event_type: str,
    outcome: str,
    match_id: Optional[str] = None,
    parser_version: str = "1.0",
    schema_version: str = "1.0",
    detail: Optional[str] = None,
    duration_ms: Optional[int] = None,
) -> bool:
    sb = get_supabase_client()
    if not sb or not user_session:
        return False

    uid = user_session.get("id") or user_session.get("user_id")
    access_token = user_session.get("access_token")
    if not uid:
        return False
    if access_token:
        sb.postgrest.auth(access_token)

    try:
        sb.table("telemetry_events").insert({
            "user_id": uid,
            "match_id": match_id,
            "parser_version": parser_version,
            "schema_version": schema_version,
            "event_type": event_type,
            "outcome": outcome,
            "detail": detail,
            "duration_ms": duration_ms,
        }).execute()
        return True
    except Exception:
        return False


# =========================================================
# PRIVACIDADE & EXCLUSÃO DE DADOS
# =========================================================

def atualizar_privacidade_usuario(user_session: dict, is_publico: bool, consentimento: bool) -> Tuple[bool, str]:
    sb = get_supabase_client()
    if not sb or not user_session:
        return False, "Usuário não autenticado."

    uid = user_session.get("id") or user_session.get("user_id")
    access_token = user_session.get("access_token")
    if not uid:
        return False, "Sessão inválida."
    if access_token:
        sb.postgrest.auth(access_token)

    is_publico = bool(is_publico)
    consentimento = bool(consentimento)
    if is_publico and not consentimento:
        return False, "Consentimento obrigatório antes de tornar o perfil público."

    try:
        sb.table("profiles").update({
            "is_publico": is_publico,
            "consentimento_compartilhamento": consentimento,
        }).eq("id", uid).execute()
        return True, "Preferências de privacidade atualizadas."
    except Exception as e:
        return False, f"Não foi possível atualizar a privacidade: {e}"


def excluir_dados_usuario(user_session: dict) -> Tuple[bool, str]:
    """Remove perfil, filas privadas e vínculos pessoais; partidas comunitárias são preservadas anonimizadas."""
    sb = get_supabase_client()
    if not sb or not user_session:
        return False, "Usuário não autenticado."

    uid = user_session.get("id") or user_session.get("user_id")
    access_token = user_session.get("access_token")
    if not uid:
        return False, "Sessão inválida."
    if access_token:
        sb.postgrest.auth(access_token)

    try:
        sb.table("logs_pendentes").delete().eq("user_id", uid).execute()
        sb.table("telemetry_events").delete().eq("user_id", uid).execute()
        sb.table("combate_participantes").update({"user_id": None}).eq("user_id", uid).execute()
        sb.table("match_participants").update({"profile_id": None, "character_id": None}).eq("profile_id", uid).execute()
        sb.table("characters").delete().eq("profile_id", uid).execute()
        sb.table("matches").update({"sent_by": None, "is_public": False}).eq("sent_by", uid).execute()
        sb.table("combates").update({"enviado_por": None, "is_publico": False}).eq("enviado_por", uid).execute()
        sb.table("profiles").delete().eq("id", uid).execute()
        return True, "Dados pessoais removidos. O histórico comunitário foi anonimizado."
    except Exception as e:
        return False, f"Não foi possível concluir a exclusão: {e}"


# =========================================================
# PERSISTÊNCIA DE COMBATES & HISTÓRICO
# =========================================================

def _mapear_donos_participantes(sb: Client, participantes: List[str], user_session: dict) -> Dict[str, Optional[str]]:
    """
    Mapeia cada participante da luta ao user_id da conta dona do personagem:
    - Verifica primeiro os personagens da própria conta logada (match exato).
    - Consulta todos os perfis cadastrados na plataforma para vincular lutadores
      pertencentes a outras contas (ex: lutas assistidas como espectador em torneios).
    - Jogadores sem conta cadastrada recebem None (ficam no repositório global).
    """
    mapa_donos: Dict[str, Optional[str]] = {p: None for p in participantes}
    uid_atual = user_session.get("id") or user_session.get("user_id")

    # 1. Nomes da própria conta logada (apenas personagens cadastrados ou nickname explícito)
    nomes_proprios = {
        p_obj["nome"].strip().lower()
        for p_obj in (user_session.get("personagens") or [])
        if p_obj.get("nome")
    }
    if user_session.get("nickname_wakfu"):
        nomes_proprios.add(user_session["nickname_wakfu"].strip().lower())

    for p in participantes:
        if p.strip().lower() in nomes_proprios:
            mapa_donos[p] = uid_atual

    # 2. Para os demais participantes, busca na tabela profiles se pertencem a alguma conta
    pendentes = [p for p, dono in mapa_donos.items() if dono is None]
    if not pendentes:
        return mapa_donos

    try:
        res_perfis = sb.table("profiles").select("id, nickname_wakfu, personagens").execute()
        indice_global: Dict[str, str] = {}

        for prof in (res_perfis.data or []):
            pid = prof.get("id")
            if not pid:
                continue
            nick = (prof.get("nickname_wakfu") or "").strip().lower()
            if nick:
                indice_global[nick] = pid
            for char_obj in (prof.get("personagens") or []):
                c_nome = (char_obj.get("nome") or "").strip().lower()
                if c_nome:
                    indice_global[c_nome] = pid

        for p in pendentes:
            dono_encontrado = indice_global.get(p.strip().lower())
            if dono_encontrado:
                mapa_donos[p] = dono_encontrado
    except Exception:
        pass

    return mapa_donos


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
    qualidade,
) -> None:
    """Replica o envio legado nas entidades canonicas sem bloquear o fluxo antigo."""
    try:
        servidor_por_perfil: Dict[str, str] = {}
        try:
            perfis_ids = list({pid for pid in mapa_donos.values() if pid})
            if perfis_ids:
                resposta = sb.table("profiles").select("id, servidor").in_("id", perfis_ids).execute()
                servidor_por_perfil = {
                    str(perfil["id"]): perfil.get("servidor") or "Ogrest"
                    for perfil in (resposta.data or [])
                }
        except Exception:
            pass

        ids_personagens: Dict[str, str] = {}
        for participante in combate.participantes:
            profile_id = mapa_donos.get(participante)
            if not profile_id:
                continue
            nome = participante.strip()
            classe = config_classes.get(participante, "Desconhecida")
            servidor = servidor_por_perfil.get(str(profile_id), "Ogrest")
            resposta = sb.table("characters").upsert({
                "profile_id": profile_id,
                "name": nome,
                "class_name": classe,
                "server": servidor,
            }, on_conflict="profile_id,name,server").execute()
            if resposta.data:
                ids_personagens[nome] = resposta.data[0]["id"]

        df = combate.df
        turnos_tot = int(df["Turno"].max()) if not df.empty else 1
        sb.table("matches").upsert({
            "match_id": hash_luta,
            "match_type": modo,
            "winner_team": time_vencedor,
            "turn_count": turnos_tot,
            "sent_by": uid,
            "is_public": True,
            "parser_version": getattr(combate, "parser_version", "1.0"),
            "schema_version": "1.0",
            "confidence_score": qualidade.confidence,
            "telemetry_json": df.to_dict(orient="records"),
            "classes_json": config_classes,
            "knockouts_json": {k: int(v) for k, v in combate.nocautes_turnos.items()},
        }, on_conflict="match_id").execute()

        linhas_canonicas = []
        for participante in combate.participantes:
            dano = int(df[(df["Tipo"] == "Dano") & (df["Atacante"] == participante)]["Valor"].sum())
            cura = int(df[(df["Tipo"] == "Cura") & (df["Atacante"] == participante)]["Valor"].sum())
            armadura = int(df[(df["Tipo"] == "Armadura") & (df["Atacante"] == participante)]["Valor"].sum())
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
                "damage": dano,
                "healing": cura,
                "armor": armadura,
            })
        if linhas_canonicas:
            sb.table("match_participants").upsert(
                linhas_canonicas,
                on_conflict="match_id,character_name",
            ).execute()
    except Exception:
        # O modelo canonico pode ainda nao estar aplicado em servidores antigos.
        pass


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
    user_session: dict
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

    from services.data_quality import analisar_integridade
    qualidade = analisar_integridade(
        combate,
        teams=config_times,
        winner_team_id=time_vencedor,
    )
    if not qualidade.valid:
        detalhes = "; ".join(qualidade.errors)
        return False, f"Partida rejeitada pela validação de integridade: {detalhes}"

    mapa_donos = _mapear_donos_participantes(sb, participantes, user_session)
    usuario_participou = any(dono == uid for dono in mapa_donos.values())

    try:
        existente = sb.table("combates").select("id").eq("match_id", hash_luta).execute().data
        if not existente:
            existente = sb.table("combates").select("id").eq("hash_luta", hash_luta).execute().data
        if existente:
            combate_id = existente[0]["id"]
            _sincronizar_modelo_canonico(
                sb, combate, uid, hash_luta, modo, config_times, config_classes,
                scores_mvp, detalhes_papel, mvp_jogador, svp_jogador,
                time_vencedor, mapa_donos, qualidade,
            )
            for p, dono_id in mapa_donos.items():
                if dono_id:
                    try:
                        sb.table("combate_participantes").update({
                            "user_id": dono_id
                        }).eq("combate_id", combate_id).eq("nome_personagem", p).is_("user_id", "null").execute()
                    except Exception:
                        pass
            if usuario_participou:
                return True, "Partida já estava registrada no servidor e foi vinculada à sua conta!"
            return True, "Luta assistida já estava registrada no repositório global!"

        turnos_tot = int(df["Turno"].max()) if not df.empty else 1
        novo_combate = sb.table("combates").insert({
            "hash_luta": hash_luta,
            "match_id": hash_luta,
            "parser_version": getattr(combate, "parser_version", "1.0"),
            "schema_version": "1.0",
            "confidence_score": qualidade.confidence,
            "quality_errors": qualidade.errors,
            "quality_warnings": qualidade.warnings,
            "titulo": combate.titulo,
            "modo": modo,
            "turnos": turnos_tot,
            "time_vencedor": time_vencedor,
            "enviado_por": uid,
            "eventos_json": df.to_dict(orient="records"),
            "classes_json": config_classes,
            "nocautes_json": {k: int(v) for k, v in combate.nocautes_turnos.items()}
        }).execute().data

        combate_id = novo_combate[0]["id"]

        linhas_part = []
        for p in participantes:
            dano_p = int(df[(df["Tipo"] == "Dano") & (df["Atacante"] == p)]["Valor"].sum())
            cura_p = int(df[(df["Tipo"] == "Cura") & (df["Atacante"] == p)]["Valor"].sum())
            arm_p = int(df[(df["Tipo"] == "Armadura") & (df["Atacante"] == p)]["Valor"].sum())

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
                "dano": dano_p,
                "cura": cura_p,
                "armadura": arm_p
            })

        sb.table("combate_participantes").insert(linhas_part).execute()
        _sincronizar_modelo_canonico(
            sb, combate, uid, hash_luta, modo, config_times, config_classes,
            scores_mvp, detalhes_papel, mvp_jogador, svp_jogador,
            time_vencedor, mapa_donos, qualidade,
        )

        if usuario_participou:
            return True, "Partida salva com sucesso no seu histórico!"
        return True, "Luta assistida salva no repositório global e vinculada aos jogadores!"
    except Exception as e:
        return False, f"Erro ao salvar no banco: {e}"


def carregar_historico_usuario(user_id: str, limite: int = 40) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not user_id:
        return []
    try:
        res = (
            sb.table("combate_participantes")
            .select(
                "*, combates(id, titulo, modo, turnos, time_vencedor, criado_em, "
                "eventos_json, classes_json, nocautes_json, "
                "combate_participantes(*))"
            )
            .eq("user_id", user_id)
            .order("id", desc=True)
            .limit(limite)
            .execute()
        )
        dados = res.data or []
        dados.sort(
            key=lambda r: (
                (r.get("combates") or {}).get("criado_em") or
                (r.get("combates") or {}).get("created_at") or
                str(r.get("id", ""))
            ),
            reverse=True
        )
        return dados
    except Exception:
        return []


def carregar_combate_por_id(combate_id: str) -> Optional[dict]:
    sb = get_supabase_client()
    if not sb or not combate_id:
        return None
    try:
        res = (
            sb.table("combates")
            .select("id, titulo, modo, turnos, time_vencedor, criado_em, eventos_json, classes_json, nocautes_json")
            .eq("id", str(combate_id).strip())
            .execute()
        )
        return res.data[0] if res.data else None
    except Exception:
        return None


def restaurar_sessao_por_user_id(user_id: str, access_token: str = "") -> Optional[dict]:
    sb = get_supabase_client()
    if not sb or not user_id:
        return None
    try:
        if access_token:
            sb.postgrest.auth(access_token)
        perfil_resp = sb.table("profiles").select("*").eq("id", str(user_id).strip()).execute()
        if not perfil_resp.data:
            return None
        perfil = perfil_resp.data[0]
        chars = perfil.get("personagens") or []
        char_principal = chars[0]["nome"].strip() if (chars and chars[0].get("nome")) else ""
        nick_db = (perfil.get("nickname_wakfu") or "").strip()
        nick_final = nick_db or char_principal or "Jogador"

        return {
            "id": str(user_id).strip(),
            "email": "",
            "access_token": access_token,
            "ankama_tag": perfil.get("ankama_tag", ""),
            "nickname_wakfu": nick_final,
            "personagens": chars,
            "servidor": perfil.get("servidor", "Ogrest"),
            "elo_pvp": perfil.get("elo_pvp", 1000),
            "is_publico": bool(perfil.get("is_publico", False)),
            "consentimento_compartilhamento": bool(perfil.get("consentimento_compartilhamento", False))
        }
    except Exception:
        return None


# =========================================================
# FILA DE LOGS ENVIADOS PELO AGENTE LOCAL (.EXE)
# =========================================================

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


# =========================================================
# BUSCA GLOBAL & PERFIS PÚBLICOS (ESTILO OP.GG)
# =========================================================

def carregar_historico_personagem(nome_personagem: str, limite: int = 40) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not nome_personagem:
        return []
    try:
        res = (
            sb.table("combate_participantes")
            .select(
                "*, combates(id, titulo, modo, turnos, time_vencedor, criado_em, "
                "eventos_json, classes_json, nocautes_json, "
                "combate_participantes(*))"
            )
            .ilike("nome_personagem", nome_personagem.strip())
            .order("id", desc=True)
            .limit(limite)
            .execute()
        )
        dados = res.data or []
        dados.sort(
            key=lambda r: (
                (r.get("combates") or {}).get("criado_em") or
                (r.get("combates") or {}).get("created_at") or
                str(r.get("id", ""))
            ),
            reverse=True
        )
        return dados
    except Exception as e:
        print(f"[carregar_historico_personagem] Erro: {e}")
        return []


def buscar_jogadores_global(termo: str, servidor: Optional[str] = None, limite: int = 8) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not termo or len(termo.strip()) < 2:
        return []

    termo_limpo = termo.strip()
    resultados: List[dict] = []
    nomes_vistos: set = set()

    try:
        q = sb.table("profiles").select("id, nickname_wakfu, ankama_tag, servidor, personagens, elo_pvp")
        if servidor and servidor != "Todos":
            q = q.eq("servidor", servidor)
        res_prof = q.or_(
            f"nickname_wakfu.ilike.%{termo_limpo}%,ankama_tag.ilike.%{termo_limpo}%"
        ).limit(limite).execute()

        for p in (res_prof.data or []):
            nick = (p.get("nickname_wakfu") or "Jogador").strip()
            nomes_vistos.add(nick.lower())
            chars = p.get("personagens") or []
            for c in chars:
                if c.get("nome"):
                    nomes_vistos.add(c["nome"].strip().lower())
            classe_p = chars[0]["classe"] if chars else "Desconhecida"
            resultados.append({
                "tipo": "conta",
                "nome": nick,
                "subtitulo": p.get("ankama_tag") or "Conta Registrada",
                "servidor": p.get("servidor", "Ogrest"),
                "classe": classe_p,
                "elo_pvp": p.get("elo_pvp", 1000),
                "user_id": p.get("id"),
                "personagens": chars,
                "is_registrado": True,
            })
    except Exception as e:
        print(f"[buscar_jogadores_global] Erro profiles: {e}")

    try:
        res_parts = (
            sb.table("combate_participantes")
            .select("nome_personagem, classe, user_id")
            .ilike("nome_personagem", f"%{termo_limpo}%")
            .limit(80)
            .execute()
        )
        agrupado: Dict[str, dict] = {}
        for row in (res_parts.data or []):
            nome = (row.get("nome_personagem") or "").strip()
            if not nome:
                continue
            chave = nome.lower()
            if chave not in agrupado:
                agrupado[chave] = {"nome": nome, "classes": {}, "jogos": 0, "user_id": row.get("user_id")}
            agrupado[chave]["jogos"] += 1
            cls = row.get("classe", "Desconhecida")
            if cls and cls != "Desconhecida":
                agrupado[chave]["classes"][cls] = agrupado[chave]["classes"].get(cls, 0) + 1

        for chave, info in agrupado.items():
            if chave in nomes_vistos:
                continue
            nomes_vistos.add(chave)
            melhor_cls = max(info["classes"], key=info["classes"].get) if info["classes"] else "Desconhecida"
            srv_exibir = servidor if (servidor and servidor != "Todos") else "Ogrest"
            resultados.append({
                "tipo": "personagem",
                "nome": info["nome"],
                "subtitulo": f"{info['jogos']} partida(s) no histórico",
                "servidor": srv_exibir,
                "classe": melhor_cls,
                "elo_pvp": 1000,
                "user_id": info.get("user_id"),
                "personagens": [{"nome": info["nome"], "classe": melhor_cls}],
                "is_registrado": False,
            })
            if len(resultados) >= limite:
                break
    except Exception as e:
        print(f"[buscar_jogadores_global] Erro participantes: {e}")

    return resultados[:limite]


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