import os
import hashlib
import json
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse
import pandas as pd
import streamlit as st
from supabase import create_client, Client
from config.constants import SERVIDORES_DISPONIVEIS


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
    consentimento_compartilhamento: bool = True
) -> Tuple[bool, str]:
    if servidor not in SERVIDORES_DISPONIVEIS:
        return False, f"Servidor indisponível. Atualmente, somente {SERVIDORES_DISPONIVEIS[0]} está liberado."
    sb = get_supabase_client()
    if not sb:
        return False, "Supabase não configurado em secrets.toml."
    try:
        nick_limpo = nickname_plataforma.strip()
        tag_limpa = ankama_tag.strip()
        if not tag_limpa or "#" not in tag_limpa:
            return False, "Informe uma Conta Ankama válida no formato Conta#1234."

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
                    sb.rpc("upsert_own_profile", {
                        "p_expected_user_id": res.user.id,
                        "p_nickname": nick_limpo,
                        "p_ankama_tag": tag_limpa,
                        "p_personagens": personagens,
                        "p_servidor": servidor,
                        "p_is_publico": True,
                        "p_ankama_tag_publica": True,
                        "p_consentimento": True,
                    }).execute()
                    _reivindicar_historico_global(sb, res.user.id, personagens)
                except Exception as e:
                    return False, f"Conta criada no Auth, mas o perfil nao foi salvo: {e}"
            return True, f"Conta '{nick_limpo}' criada com {len(personagens)} personagem(ns) vinculado(s)!"
        return False, "Não foi possível criar a conta."
    except Exception as e:
        return False, f"Erro no cadastro: {e}"


def _reivindicar_historico_global(sb: Client, user_id: str, personagens: List[dict]) -> None:
    nomes = {
        str(personagem.get("nome", "")).strip().casefold()
        for personagem in (personagens or [])
        if personagem.get("nome")
    }
    if not nomes:
        return

    perfil_resp = sb.table("profiles").select("servidor").eq("id", user_id).limit(1).execute()
    servidor = perfil_resp.data[0].get("servidor", "Ogrest") if perfil_resp.data else "Ogrest"

    for personagem in personagens:
        nome = str(personagem.get("nome", "")).strip()
        if not nome:
            continue
        try:
            sb.table("characters").upsert({
                "profile_id": user_id,
                "name": nome,
                "class_name": str(personagem.get("classe", "Desconhecida")).strip() or "Desconhecida",
                "server": servidor,
            }, on_conflict="profile_id,name,server").execute()
        except Exception:
            pass

    try:
        legado = sb.table("combate_participantes").select("id, nome_personagem").is_("user_id", "null").execute()
        for linha in legado.data or []:
            if str(linha.get("nome_personagem", "")).strip().casefold() in nomes:
                sb.table("combate_participantes").update({"user_id": user_id}).eq("id", linha["id"]).execute()
    except Exception:
        pass

    try:
        canonico = sb.table("match_participants").select("id, character_name").is_("profile_id", "null").execute()
        for linha in canonico.data or []:
            if str(linha.get("character_name", "")).strip().casefold() in nomes:
                sb.table("match_participants").update({"profile_id": user_id}).eq("id", linha["id"]).execute()
    except Exception:
        pass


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
                perfil_resp = (
                    sb.table("profiles")
                    .select("id,nickname_wakfu,personagens,servidor,elo_pvp,is_publico,ankama_tag_publica,consentimento_compartilhamento")
                    .eq("id", res.user.id)
                    .execute()
                )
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

            if nick_final != nick_db:
                try:
                    sb.rpc("upsert_own_profile", {
                        "p_expected_user_id": res.user.id,
                        "p_nickname": nick_final,
                        "p_ankama_tag": tag_final,
                        "p_personagens": chars_final,
                        "p_servidor": srv_final,
                        "p_is_publico": True,
                        "p_ankama_tag_publica": bool(perfil.get("ankama_tag_publica", True)),
                        "p_consentimento": True,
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
                "is_publico": bool(perfil.get("is_publico", True)),
                "ankama_tag_publica": bool(perfil.get("ankama_tag_publica", True)),
                "consentimento_compartilhamento": bool(perfil.get("consentimento_compartilhamento", True))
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

    ankama_tag_publica = bool(is_publico)
    ankama_tag = str(user_session.get("ankama_tag") or "").strip()

    try:
        update_values = {
            "is_publico": True,
            "ankama_tag_publica": ankama_tag_publica,
            "consentimento_compartilhamento": True,
        }
        if ankama_tag:
            update_values["ankama_tag"] = ankama_tag

        response = sb.table("profiles").update(update_values).eq("id", uid).select(
            "id,is_publico,ankama_tag_publica,consentimento_compartilhamento"
        ).execute()
        rows = response.data or []
        if len(rows) != 1:
            return False, f"Nenhuma linha de perfil foi atualizada para o usuario {uid}."
        row = rows[0]
        if not row.get("is_publico") or not row.get("consentimento_compartilhamento"):
            return False, "A atualizacao não confirmou perfil publico e consentimento."
        if bool(row.get("ankama_tag_publica")) != ankama_tag_publica:
            return False, "A atualizacao não confirmou a preferencia da tag Ankama."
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
    if not uid or not access_token:
        return False, "Sessão inválida ou expirada. Faça login novamente."

    try:
        sb.postgrest.auth(access_token)
        sb.rpc(
            "delete_own_user_data",
            {"p_expected_user_id": str(uid)},
        ).execute()
        return True, "Dados pessoais removidos. O histórico comunitário foi anonimizado."
    except Exception as e:
        return False, f"Não foi possível concluir a exclusão: {e}"


# =========================================================
# CONSULTAS PUBLICAS CANONICAS (protegidas pelas policies RLS)
# =========================================================

def _filtrar_partidas_com_visibilidade_publica(sb, partidas: List[dict]) -> List[dict]:
    return [
        partida for partida in partidas
        if partida.get("is_public") is True
    ]


def _partida_eh_ignorada(participantes: List[dict]) -> bool:
    from services.class_detector import classificar_tipo_combate
    classes = {
        str(p.get("character_name") or "").strip(): str(p.get("class_name") or "Desconhecida")
        for p in (participantes or [])
        if p.get("character_name")
    }
    if not classes:
        return False
    return classificar_tipo_combate(classes) == "Ignorado"


def buscar_partidas_publicas(limite: int = 12) -> List[dict]:
    sb = get_supabase_client()
    if not sb:
        return []
    try:
        partidas = (
            sb.table("matches")
            .select("match_id, match_type, winner_team, turn_count, match_timestamp, telemetry_json, classes_json, knockouts_json, is_public, sent_by")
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
            if _partida_eh_ignorada(parts):
                continue
            partida["participants"] = parts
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
            .select("match_id, match_type, winner_team, turn_count, match_timestamp, telemetry_json, classes_json, knockouts_json, schema_version, is_public, sent_by")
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
        return partida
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
            nomes_cobertos.add(str(perfil_copia["nickname_wakfu"]).strip().casefold())
        for c in (perfil_copia.get("personagens") or []):
            if c.get("nome"):
                nomes_cobertos.add(str(c["nome"]).strip().casefold())

    try:
        consulta_nick = sb.table("public_profiles").select(colunas).ilike("nickname_wakfu", termo_like)
        if servidor:
            consulta_nick = consulta_nick.eq("servidor", servidor)
        for perfil in (consulta_nick.limit(limite).execute().data or []):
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

    # Busca também personagens sem conta vinculada no histórico global (match_participants / combate_participantes)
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
            if not c_nome or c_nome.casefold() in nomes_cobertos:
                continue
            chave = c_nome.casefold()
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
    alvo = nome.strip().casefold()
    # Prioriza perfis registrados antes de personagens avulsos
    perfis_ordenados = sorted(perfis, key=lambda p: 0 if p.get("is_registrado", True) else 1)
    for perfil in perfis_ordenados:
        nomes_chars = {
            str(personagem.get("nome", "")).strip().casefold()
            for personagem in (perfil.get("personagens") or [])
        }
        if (perfil.get("nickname_wakfu") or "").strip().casefold() == alvo or alvo in nomes_chars:
            return perfil
    return None


def carregar_historico_publico(profile_id: str, limite: int = 40) -> List[dict]:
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
            .select("match_id, match_type, winner_team, turn_count, match_timestamp, telemetry_json, knockouts_json, is_public, sent_by")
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
            if _partida_eh_ignorada(parts_partida):
                continue
            partida_copia = dict(partida)
            partida_copia["participants"] = parts_partida
            historico.append({**participante, "match": partida_copia})
        historico.sort(
            key=lambda item: str((item.get("match") or {}).get("match_timestamp") or ""),
            reverse=True,
        )
        return historico[:max(1, min(int(limite), 100))]
    except Exception:
        return []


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

    return mapa_donos


def _inferir_classes_comunitarias(
    sb,
    participantes: List[str],
    classes: Dict[str, str],
    mapa_donos: Dict[str, Optional[str]],
) -> Dict[str, str]:
    from analytics.class_inference_community import inferir_classe_comunitaria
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
    for nome in pendentes:
        servidor = servers.get(str(mapa_donos.get(nome)))
        classe = inferir_classe_comunitaria(sb, nome, servidor or "")
        if classe != "Desconhecida":
            resultado[nome] = classe
    return resultado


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
    """Replica a partida no modelo canonico e propaga falhas ao fluxo de ingestao."""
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
            _sincronizar_modelo_canonico(
                sb, combate, uid, hash_luta, modo, config_times, config_classes,
                scores_mvp, detalhes_papel, mvp_jogador, svp_jogador,
                time_vencedor, mapa_donos, qualidade,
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
        }).execute()
        combate_inserido = True
        novo_combate = resultado_insert.data or sb.table("combates").select("id").eq(
            "match_id", hash_luta
        ).eq("enviado_por", uid).execute().data
        if not novo_combate:
            raise RuntimeError("A partida legada foi inserida, mas nao foi possivel recuperar seu id.")
        combate_id = novo_combate[0]["id"]
        combate_id_criado = combate_id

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
            mensagem += " A compensacao da gravacao parcial tambem falhou: " + "; ".join(erros_limpeza)
        return False, mensagem


def carregar_historico_usuario(
    user_id: str,
    limite: int = 40,
    nomes_personagens: Optional[List[str]] = None,
) -> List[dict]:
    sb = get_supabase_client()
    if not sb or not user_id:
        return []
    try:
        consulta = (
            sb.table("combate_participantes")
            .select(
                "*, combates(id, match_id, hash_luta, titulo, modo, turnos, time_vencedor, criado_em, "
                "created_at, eventos_json, classes_json, nocautes_json, "
                "combate_participantes(*))"
            )
            .eq("user_id", user_id)
            .order("id", desc=True)
            .limit(limite)
        )
        if nomes_personagens:
            consulta = consulta.in_("nome_personagem", nomes_personagens)
        res = consulta.execute()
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
        perfil_resp = (
            sb.table("profiles")
            .select("id,nickname_wakfu,personagens,servidor,elo_pvp,is_publico,ankama_tag_publica,consentimento_compartilhamento")
            .eq("id", str(user_id).strip())
            .execute()
        )
        if not perfil_resp.data:
            return None
        perfil = perfil_resp.data[0]
        public_profile = (
            sb.table("public_profiles")
            .select("ankama_tag")
            .eq("id", str(user_id).strip())
            .execute()
            .data or []
        )
        chars = perfil.get("personagens") or []
        char_principal = chars[0]["nome"].strip() if (chars and chars[0].get("nome")) else ""
        nick_db = (perfil.get("nickname_wakfu") or "").strip()
        nick_final = nick_db or char_principal or "Jogador"

        return {
            "id": str(user_id).strip(),
            "email": "",
            "access_token": access_token,
            "ankama_tag": public_profile[0].get("ankama_tag") if public_profile else "",
            "nickname_wakfu": nick_final,
            "personagens": chars,
            "servidor": perfil.get("servidor", "Ogrest"),
            "elo_pvp": perfil.get("elo_pvp", 1000),
            "is_publico": bool(perfil.get("is_publico", True)),
            "ankama_tag_publica": bool(perfil.get("ankama_tag_publica", True)),
            "consentimento_compartilhamento": bool(perfil.get("consentimento_compartilhamento", True))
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
        q = sb.table("public_profiles").select("id, nickname_wakfu, ankama_tag, servidor, personagens, elo_pvp")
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