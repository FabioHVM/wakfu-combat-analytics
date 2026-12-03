#!/usr/bin/env python
"""Opt-in destructive end-to-end checks for a dedicated Supabase staging project."""

import argparse
import hashlib
import os
import sys
from pathlib import Path
from typing import Dict, Tuple

try:
    import tomllib
except ImportError:
    tomllib = None

from supabase import Client, create_client


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class E2EFailure(RuntimeError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise E2EFailure(message)


def env_required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    require(bool(value), f"Variavel obrigatoria ausente: {name}")
    return value


def load_local_supabase_secrets() -> None:
    secrets_path = ROOT / ".streamlit" / "secrets.toml"
    if not tomllib or not secrets_path.exists():
        return
    try:
        data = tomllib.loads(secrets_path.read_text(encoding="utf-8"))
    except Exception:
        return

    url = str(data.get("SUPABASE_URL", "")).strip()
    key = str(data.get("SUPABASE_KEY", "") or data.get("SUPABASE_ANON_KEY", "")).strip()
    if url and not os.environ.get("SUPABASE_URL"):
        os.environ["SUPABASE_URL"] = url
    if key:
        if not os.environ.get("SUPABASE_ANON_KEY"):
            os.environ["SUPABASE_ANON_KEY"] = key
        if not os.environ.get("SUPABASE_KEY"):
            os.environ["SUPABASE_KEY"] = key


def query_rows(client: Client, table: str, columns: str, **filters) -> list:
    query = client.table(table).select(columns)
    for column, value in filters.items():
        query = query.eq(column, value)
    response = query.execute()
    return response.data or []


def register_and_login(
    app_db,
    email: str,
    password: str,
    nickname: str,
    character: str,
    consent: bool,
    resume_existing: bool = False,
) -> Dict:
    created, message = app_db.registrar_usuario(
        email=email,
        password=password,
        nickname_plataforma=nickname,
        ankama_tag=f"{nickname}#STAGING",
        personagens=[{"nome": character, "classe": "Iop"}],
        servidor="Ogrest",
        consentimento_compartilhamento=consent,
    )
    if not created:
        require(
            resume_existing,
            f"Cadastro de {nickname} falhou: {message}. Para retomar contas deste teste, use --resume-existing-test-accounts.",
        )

    logged_in, login_message, user = app_db.login_usuario(email, password)
    require(
        logged_in and user,
        f"Login de {nickname} falhou: {login_message}"
        if created
        else f"Cadastro de {nickname} falhou ({message}) e o login de retomada tambem falhou: {login_message}",
    )
    require(user.get("id") and user.get("access_token"), f"Sessao incompleta para {nickname}.")

    app_db.get_supabase_client.clear()
    session_db = app_db.get_supabase_client()
    require(session_db is not None, f"Nao foi possivel preparar a sessao local de {nickname}.")
    session_db.postgrest.auth(user["access_token"])
    try:
        session_db.rpc("upsert_own_profile", {
            "p_expected_user_id": user["id"],
            "p_nickname": nickname,
            "p_ankama_tag": f"{nickname}#STAGING",
            "p_personagens": [{"nome": character, "classe": "Iop", "servidor": "Ogrest"}],
            "p_servidor": "Ogrest",
            "p_is_publico": True,
            "p_ankama_tag_publica": True,
            "p_consentimento": consent,
        }).execute()
        session_db.table("characters").upsert({
            "profile_id": user["id"],
            "name": character,
            "class_name": "Iop",
            "server": "Ogrest",
        }, on_conflict="profile_id,name,server").select(
            "profile_id,name,class_name,server"
        ).execute()
    except Exception as error:
        require(False, f"Nao foi possivel preparar perfil/personagem de {nickname}: {error}")

    user["ankama_tag"] = f"{nickname}#STAGING"
    return user


def sign_in_client(url: str, anon_key: str, user: Dict) -> Client:
    client = create_client(url, anon_key)
    client.postgrest.auth(user["access_token"])
    return client


def make_test_combat(account_a_character: str, account_b_character: str) -> Tuple[object, Dict, Dict]:
    from parser.combat_parser import extrair_combates_do_log

    fixture_path = ROOT / "tests" / "fixtures" / "combat_anonimizado.txt"
    lines = fixture_path.read_text(encoding="utf-8").splitlines()
    fixture_names = ("Jogador Azul", "Jogador Vermelho")
    require(all(any(name in line for line in lines) for name in fixture_names), "Fixture de combate mudou.")

    lines = [
        line.replace(fixture_names[0], account_a_character).replace(fixture_names[1], account_b_character)
        for line in lines
    ]
    combats = extrair_combates_do_log(lines)
    require(len(combats) == 1, "Nao foi possivel gerar a partida simulada a partir do fixture.")

    combat = combats[0]
    require(len(combat.participantes) == 2, "A partida simulada deve ter exatamente dois participantes.")
    combat.match_id = hashlib.sha256(
        f"staging-e2e:{combat.match_id}:{account_a_character}:{account_b_character}".encode("utf-8")
    ).hexdigest()
    teams = {account_a_character: "Azul", account_b_character: "Vermelho"}
    classes = {name: combat.classes.get(name, "Desconhecida") for name in combat.participantes}
    return combat, teams, classes


def assert_private_match(client: Client, match_id: str, table: str, key: str) -> None:
    rows = query_rows(client, table, key, **{key: match_id})
    require(not rows, f"{table} revelou partida privada {match_id}.")


def assert_ankama_tag_hidden(client: Client, profile_id: str) -> None:
    try:
        rows = query_rows(client, "profiles", "ankama_tag", id=profile_id)
    except Exception as error:
        require(
            "permission" in str(error).lower() or "privilege" in str(error).lower(),
            f"Falha inesperada ao verificar ankama_tag na tabela base: {error}",
        )
        return
    require(
        not rows or all(row.get("ankama_tag") is None for row in rows),
        "profiles revelou ankama_tag pela tabela base.",
    )


def run() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--confirm-staging",
        action="store_true",
        help="Confirma que o projeto apontado e staging dedicado; a Conta A sera apagada.",
    )
    parser.add_argument(
        "--resume-existing-test-accounts",
        action="store_true",
        help="Retoma uma execucao interrompida usando as contas de teste ja cadastradas.",
    )
    args = parser.parse_args()
    require(args.confirm_staging, "Use --confirm-staging somente em um projeto de staging descartavel.")

    load_local_supabase_secrets()
    url = env_required("SUPABASE_URL").rstrip("/")
    anon_key = os.environ.get("SUPABASE_ANON_KEY", "").strip() or env_required("SUPABASE_KEY")
    service_key = env_required("SUPABASE_SERVICE_ROLE_KEY")
    email_a = env_required("SUPABASE_E2E_ACCOUNT_A_EMAIL")
    password_a = env_required("SUPABASE_E2E_ACCOUNT_A_PASSWORD")
    email_b = env_required("SUPABASE_E2E_ACCOUNT_B_EMAIL")
    password_b = env_required("SUPABASE_E2E_ACCOUNT_B_PASSWORD")
    require(email_a.lower() != email_b.lower(), "As contas A e B devem usar e-mails diferentes.")
    require(".supabase.co" in url.lower(), "SUPABASE_URL nao parece ser um projeto Supabase hospedado.")

    os.environ["SUPABASE_URL"] = url
    os.environ["SUPABASE_ANON_KEY"] = anon_key
    os.environ["SUPABASE_KEY"] = anon_key

    from services import database as app_db

    app_db.get_supabase_client.clear()
    admin = create_client(url, service_key)
    anonymous = create_client(url, anon_key)

    nickname_a = "E2E A " + hashlib.sha256(email_a.lower().encode("utf-8")).hexdigest()[:8]
    nickname_b = "E2E B " + hashlib.sha256(email_b.lower().encode("utf-8")).hexdigest()[:8]
    character_a = nickname_a + " Iop"
    character_b = nickname_b + " Iop"

    user_a = register_and_login(
        app_db, email_a, password_a, nickname_a, character_a, True,
        resume_existing=args.resume_existing_test_accounts,
    )
    user_b = register_and_login(
        app_db, email_b, password_b, nickname_b, character_b, True,
        resume_existing=args.resume_existing_test_accounts,
    )
    require(user_a["id"] != user_b["id"], "Cadastro retornou o mesmo usuario para as duas contas.")

    session_a = sign_in_client(url, anon_key, user_a)
    session_b = sign_in_client(url, anon_key, user_b)
    privacy_ok_a, privacy_message_a = app_db.atualizar_privacidade_usuario(
        user_a, is_publico=False, consentimento=False
    )
    require(
        privacy_ok_a,
        f"Nao foi possivel ocultar a Conta Ankama da Conta A: {privacy_message_a}",
    )
    privacy_ok_b, privacy_message_b = app_db.atualizar_privacidade_usuario(
        user_b, is_publico=True, consentimento=True
    )
    require(
        privacy_ok_b,
        f"Nao foi possivel publicar a Conta Ankama da Conta B: {privacy_message_b}",
    )

    profile_a = query_rows(
        session_a,
        "profiles",
        "id,is_publico,ankama_tag_publica,consentimento_compartilhamento",
        id=user_a["id"],
    )
    profile_b = query_rows(
        session_b,
        "profiles",
        "id,is_publico,ankama_tag_publica,consentimento_compartilhamento",
        id=user_b["id"],
    )
    require(
        len(profile_a) == 1
        and profile_a[0]["is_publico"] is True
        and profile_a[0]["consentimento_compartilhamento"] is True
        and profile_a[0]["ankama_tag_publica"] is False,
        f"Perfil A nao ficou publico e privado na tag: {profile_a}",
    )
    require(
        len(profile_b) == 1
        and profile_b[0]["is_publico"] is True
        and profile_b[0]["consentimento_compartilhamento"] is True
        and profile_b[0]["ankama_tag_publica"] is True,
        f"Perfil B nao ficou publico e publico na tag: {profile_b}",
    )
    for client, label in ((session_b, "authenticated"), (anonymous, "anon")):
        for profile_id in (user_a["id"], user_b["id"]):
            require(
                query_rows(client, "public_profiles", "id", id=profile_id),
                f"{label} nao leu o perfil publico {profile_id}.",
            )
            assert_ankama_tag_hidden(client, profile_id)
        tag_a = query_rows(client, "public_profiles", "id,ankama_tag", id=user_a["id"])
        tag_b = query_rows(client, "public_profiles", "id,ankama_tag", id=user_b["id"])
        require(len(tag_a) == 1 and tag_a[0]["ankama_tag"] is None, f"{label} leu a Ankama tag privada de A.")
        require(
            len(tag_b) == 1 and tag_b[0]["ankama_tag"] == f"{nickname_b}#STAGING",
            f"{label} nao leu a Ankama tag publica de B. view_rows={tag_b}",
        )
    print("PASS: perfis publicos e ankama_tag mascarada conforme a preferencia")

    combat, teams, classes = make_test_combat(character_a, character_b)
    scores = {participant: 0.0 for participant in combat.participantes}
    roles = {participant: "E2E" for participant in combat.participantes}
    success, message = app_db.salvar_combate_nuvem(
        combate=combat,
        modo="PVP",
        config_times=teams,
        config_classes=classes,
        scores_mvp=scores,
        detalhes_papel=roles,
        mvp_jogador=character_a,
        svp_jogador=character_b,
        time_vencedor="Azul",
        user_session=user_a,
    )
    require(success, f"Gravacao da partida falhou: {message}")

    legacy_matches = query_rows(admin, "combates", "id,match_id", match_id=combat.match_id)
    canonical_matches = query_rows(admin, "matches", "id,match_id", match_id=combat.match_id)
    require(len(legacy_matches) == 1 and len(canonical_matches) == 1, "Partida nao foi replicada nos dois modelos.")
    legacy_participants = query_rows(admin, "combate_participantes", "id,nome_personagem", combate_id=legacy_matches[0]["id"])
    canonical_participants = query_rows(admin, "match_participants", "id,character_name", match_id=combat.match_id)
    require(len(legacy_participants) == 2 and len(canonical_participants) == 2, "Participantes nao foram replicados.")
    print("PASS: gravacao consistente nos modelos legado e canonico")

    success, message = app_db.salvar_combate_nuvem(
        combate=combat,
        modo="PVP",
        config_times=teams,
        config_classes=classes,
        scores_mvp=scores,
        detalhes_papel=roles,
        mvp_jogador=character_a,
        svp_jogador=character_b,
        time_vencedor="Azul",
        user_session=user_a,
    )
    require(success, f"Reenvio idempotente falhou: {message}")
    require(len(query_rows(admin, "combates", "id", match_id=combat.match_id)) == 1, "Duplicou combates.")
    require(len(query_rows(admin, "matches", "id", match_id=combat.match_id)) == 1, "Duplicou matches.")
    require(len(query_rows(admin, "combate_participantes", "id", combate_id=legacy_matches[0]["id"])) == 2, "Duplicou participantes legados.")
    require(len(query_rows(admin, "match_participants", "id", match_id=combat.match_id)) == 2, "Duplicou participantes canonicos.")
    print("PASS: reenvio sem duplicacao")

    session_a.table("matches").update({"is_public": False}).eq("match_id", combat.match_id).execute()
    for client, label in ((session_b, "authenticated"), (anonymous, "anon")):
        assert_private_match(client, combat.match_id, "matches", "match_id")
        assert_private_match(client, combat.match_id, "match_participants", "match_id")
    print("PASS: partidas privadas nao vazam partidas ou participantes")

    pending_match_id = hashlib.sha256((combat.match_id + ":pending").encode("utf-8")).hexdigest()
    pending_lines = ["staging-only pending combat"]
    session_a.table("logs_pendentes").insert({
        "user_id": user_a["id"],
        "match_id": pending_match_id,
        "hash_bruto": pending_match_id,
        "parser_version": "1.0",
        "schema_version": "1.0",
        "linhas_combate": pending_lines,
        "processado": False,
    }).execute()
    require(
        app_db.registrar_evento_telemetria(
            user_a,
            event_type="staging_e2e",
            outcome="ok",
            match_id=combat.match_id,
            detail="staging e2e deletion probe",
        ),
        "Falha ao criar evento de telemetria pessoal.",
    )

    for client, label in ((session_b, "Conta B"), (anonymous, "anon")):
        require(query_rows(client, "profiles", "id", id=user_a["id"]), f"{label} nao leu perfil publico A.")
        require(query_rows(client, "public_profiles", "id", id=user_a["id"]), f"{label} nao leu view publica de A.")
        require(query_rows(client, "profiles", "id", id=user_b["id"]), f"{label} nao leu perfil publico B.")
        require(query_rows(client, "public_profiles", "id", id=user_b["id"]), f"{label} nao leu view publica B.")
        assert_ankama_tag_hidden(client, user_a["id"])
        for character in (character_a, character_b):
            visible_characters = query_rows(client, "characters", "name", name=character)
            require(visible_characters, f"{label} nao leu personagem publico {character}.")
    print("PASS: perfis e personagens publicos para Conta B e anon; tag privada protegida")

    deleted, message = app_db.excluir_dados_usuario(user_a)
    require(deleted, f"Exclusao dos dados de A falhou: {message}")

    require(not query_rows(admin, "profiles", "id", id=user_a["id"]), "Perfil A permaneceu apos a exclusao.")
    require(not query_rows(admin, "characters", "id", profile_id=user_a["id"]), "Personagens pessoais permaneceram.")
    require(not query_rows(admin, "logs_pendentes", "id", user_id=user_a["id"]), "Logs pendentes pessoais permaneceram.")
    require(not query_rows(admin, "telemetry_events", "id", user_id=user_a["id"]), "Telemetria pessoal permaneceu.")

    remaining_legacy = query_rows(
        admin, "combate_participantes", "user_id,nome_personagem", combate_id=legacy_matches[0]["id"]
    )
    remaining_canonical = query_rows(
        admin, "match_participants", "profile_id,character_id,character_name", match_id=combat.match_id
    )
    legacy_preserved = query_rows(admin, "combates", "id,enviado_por,is_publico", match_id=combat.match_id)
    canonical_preserved = query_rows(admin, "matches", "id,sent_by,is_public", match_id=combat.match_id)
    require(len(legacy_preserved) == 1 and len(canonical_preserved) == 1, "A partida nao foi preservada.")
    require(legacy_preserved[0]["enviado_por"] is None and legacy_preserved[0]["is_publico"] is False, "Partida legada nao foi anonimizada.")
    require(canonical_preserved[0]["sent_by"] is None and canonical_preserved[0]["is_public"] is False, "Partida canonica nao foi anonimizada.")
    require(len(remaining_legacy) == 2 and len(remaining_canonical) == 2, "Participantes da partida foram perdidos.")
    require(
        any(row["nome_personagem"] == character_a and row["user_id"] is None for row in remaining_legacy)
        and any(row["nome_personagem"] == character_b and row["user_id"] == user_b["id"] for row in remaining_legacy),
        "Vinculos legados nao foram anonimizados corretamente ou B foi removido.",
    )
    require(
        any(row["character_name"] == character_a and row["profile_id"] is None and row["character_id"] is None for row in remaining_canonical)
        and any(row["character_name"] == character_b and row["profile_id"] == user_b["id"] for row in remaining_canonical),
        "Vinculos canonicos nao foram anonimizados corretamente ou B foi removido.",
    )

    admin.auth.admin.delete_user(user_a["id"])
    print("PASS: exclusao ponta a ponta de A; partida preservada e participante B intacto")
    print("Homologacao E2E de staging concluida.")


if __name__ == "__main__":
    try:
        run()
    except E2EFailure as error:
        print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)
