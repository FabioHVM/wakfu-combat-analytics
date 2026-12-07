from typing import List, Optional, Tuple

from supabase import Client

from analytics.event_normalizer import normalizar_nome_personagem
from config.constants import SERVIDORES_DISPONIVEIS
from services.repositories._shared import get_supabase_client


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
        normalizar_nome_personagem(personagem.get("nome", ""))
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
            if normalizar_nome_personagem(linha.get("nome_personagem", "")) in nomes:
                sb.table("combate_participantes").update({"user_id": user_id}).eq("id", linha["id"]).execute()
    except Exception:
        pass

    try:
        canonico = sb.table("match_participants").select("id, character_name").is_("profile_id", "null").execute()
        for linha in canonico.data or []:
            if normalizar_nome_personagem(linha.get("character_name", "")) in nomes:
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
