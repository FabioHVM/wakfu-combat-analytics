import json
import os
import tempfile
import time
import unittest
import zipfile
from unittest.mock import Mock, patch

from companion_agent import api_client


def _mock_resp(status_code: int = 200, payload=None, text: str = "") -> Mock:
    resp = Mock(status_code=status_code, text=text)
    if payload is not None:
        resp.json.return_value = payload
    return resp


class AgentInstrumentationTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.original_data_folder = api_client.PASTA_DADOS
        self.original_queue_folder = api_client.PASTA_FILA_OFFLINE
        self.original_session_file = api_client.ARQUIVO_SESSAO

        api_client.PASTA_DADOS = self.temporary_directory.name
        api_client.PASTA_FILA_OFFLINE = os.path.join(self.temporary_directory.name, "pending_uploads")
        api_client.ARQUIVO_SESSAO = os.path.join(self.temporary_directory.name, "session.json")
        os.makedirs(api_client.PASTA_FILA_OFFLINE, exist_ok=True)
        self.client = api_client.SupabaseAgentClient()

    def tearDown(self):
        api_client.PASTA_DADOS = self.original_data_folder
        api_client.PASTA_FILA_OFFLINE = self.original_queue_folder
        api_client.ARQUIVO_SESSAO = self.original_session_file
        self.temporary_directory.cleanup()

    def test_status_conta_fila_e_ultima_sincronizacao(self):
        with open(os.path.join(api_client.PASTA_FILA_OFFLINE, "pendente.json"), "w", encoding="utf-8") as arquivo:
            json.dump({"match_id": "a" * 64}, arquivo)

        evento = {
            "timestamp": "2026-11-25T10:00:00Z",
            "event_type": "sync_match",
            "outcome": "ok",
            "match_id": "b" * 64,
        }
        with open(os.path.join(api_client.PASTA_DADOS, "telemetry_events.jsonl"), "w", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps(evento) + "\n")

        status = self.client.obter_status_operacional()
        self.assertEqual(status["pendentes"], 1)
        self.assertEqual(status["ultima_sincronizacao"]["outcome"], "ok")

    def test_metricas_agregadas_de_observabilidade(self):
        hoje = time.strftime("%Y-%m-%d", time.gmtime())
        eventos = [
            {"timestamp": f"{hoje}T10:00:00Z", "event_type": "sync_match", "outcome": "ok", "duration_ms": 100},
            {"timestamp": f"{hoje}T10:01:00Z", "event_type": "sync_match", "outcome": "erro", "duration_ms": 300},
            {"timestamp": f"{hoje}T10:02:00Z", "event_type": "sync_match", "outcome": "duplicado", "duration_ms": 200},
            {"timestamp": f"{hoje}T10:03:00Z", "event_type": "parse_ignored", "outcome": "ignorado"},
        ]
        with open(os.path.join(api_client.PASTA_DADOS, "telemetry_events.jsonl"), "w", encoding="utf-8") as arquivo:
            for evento in eventos:
                arquivo.write(json.dumps(evento) + "\n")

        status = self.client.obter_status_operacional()
        self.assertEqual(status["falhas_sincronizacao_hoje"], 1)
        self.assertEqual(status["latencia_ingestao_ms_media"], 200.0)
        self.assertEqual(status["volume_diario_partidas"], 2)
        self.assertEqual(status["taxa_eventos_ignorados_pct"], 25.0)

    def test_carrega_personagens_do_perfil_autenticado(self):
        resposta = _mock_resp(200, [{"personagens": [{"nome": "Personagem", "classe": "Cra"}]}])
        with patch.object(api_client.requests, "get", return_value=resposta) as get:
            personagens = self.client._carregar_personagens_perfil("user-123", "access-token")

        self.assertEqual(personagens, [{"nome": "Personagem", "classe": "Cra"}])
        self.assertEqual(get.call_args.kwargs["params"]["id"], "eq.user-123")
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer access-token")

    def test_cadastro_cria_perfil_publico_e_inicia_sessao(self):
        personagens = [{"nome": "Personagem", "classe": "Cra", "nivel": 200, "servidor": "Ogrest"}]
        respostas_post = [
            _mock_resp(200, True),  # RPC check_nickname_available
            _mock_resp(200, {
                "access_token": "access-token",
                "refresh_token": "refresh-token",
                "user": {"id": "user-123", "email": "player@example.com"},
            }),  # Auth signup
            _mock_resp(200),  # RPC upsert_own_profile
            _mock_resp(201),  # upsert characters
        ]
        with patch.object(api_client.requests, "post", side_effect=respostas_post) as post:
            ok, mensagem = self.client.registrar_conta(
                "player@example.com", "senha-segura", "Jogador Wakfu", "Ogrest", "Conta#1234", personagens
            )

        self.assertTrue(ok, mensagem)
        self.assertIn("conectada", mensagem)
        self.assertEqual(self.client.session_data["id"], "user-123")
        perfil_enviado = post.call_args_list[2].kwargs["json"]
        self.assertTrue(perfil_enviado["p_is_publico"])
        self.assertTrue(perfil_enviado["p_ankama_tag_publica"])
        self.assertEqual(perfil_enviado["p_ankama_tag"], "Conta#1234")
        self.assertEqual(perfil_enviado["p_personagens"], personagens)

    def test_cadastro_rejeita_nickname_duplicado_antes_do_signup(self):
        with patch.object(api_client.requests, "post", return_value=_mock_resp(200, False)) as post:
            ok, mensagem = self.client.registrar_conta(
                "player@example.com", "senha-segura", "Jogador Wakfu", "Ogrest", "Conta#1234"
            )

        self.assertFalse(ok)
        self.assertIn("uso", mensagem.lower())
        self.assertEqual(post.call_count, 1)

    def test_busca_personagens_ankama_no_cliente_local(self):
        resposta = _mock_resp(200, text=(
            "<table><tr><td>Avatar</td><td>Personagem</td><td>cra</td>"
            "<td>Lvl 200</td><td>Ogrest</td></tr></table>"
        ))
        with patch.object(api_client.requests, "get", return_value=resposta) as get:
            ok, mensagem, personagens = self.client.buscar_personagens_ankama("Conta#1234")

        self.assertTrue(ok, mensagem)
        self.assertEqual(personagens[0]["nome"], "Personagem")
        self.assertEqual(get.call_args.args[0], "https://account.ankama.com/en/ankama-profile/Conta-1234/Wakfu")

    def test_sincroniza_personagens_no_perfil_e_entidade_canonica(self):
        self.client.session_data = {
            "user_id": "user-123",
            "access_token": "access-token",
            "ankama_tag": "Conta#1234",
            "servidor": "Ogrest",
            "personagens": [],
        }
        personagem = {"nome": "Personagem", "classe": "Cra", "nivel": 200, "servidor": "Ogrest"}
        with patch.object(
            self.client, "buscar_personagens_ankama", return_value=(True, "1 personagem encontrado", [personagem])
        ), patch.object(
            api_client.requests, "post", side_effect=[_mock_resp(204), _mock_resp(204)]
        ) as post:
            ok, mensagem, quantidade = self.client.sincronizar_personagens_ankama()

        self.assertTrue(ok, mensagem)
        self.assertEqual(quantidade, 1)
        personagem_enviado = post.call_args_list[0].kwargs["json"][0]
        self.assertEqual(personagem_enviado["profile_id"], "user-123")
        self.assertEqual(personagem_enviado["class_name"], "Cra")
        self.assertEqual(personagem_enviado["level"], 200)
        self.assertEqual(post.call_args_list[1].kwargs["json"]["p_personagens"], [personagem])
        self.assertFalse(self.client.precisa_sincronizar_personagens_hoje())
        self.assertEqual(self.client.session_data["personagens"], [personagem])

    def test_rpc_de_perfil_rejeitado_nao_marca_sincronizacao(self):
        self.client.session_data = {
            "user_id": "user-123",
            "access_token": "access-token",
            "ankama_tag": "Conta#1234",
            "servidor": "Ogrest",
        }
        profile_response = _mock_resp(403, {"message": "permission denied"}, text="permission denied")
        with patch.object(
            self.client,
            "buscar_personagens_ankama",
            return_value=(True, "1 personagem encontrado", [{"nome": "Personagem", "classe": "Cra", "nivel": 200}]),
        ), patch.object(
            api_client.requests, "post", side_effect=[_mock_resp(204), profile_response]
        ):
            ok, mensagem, quantidade = self.client.sincronizar_personagens_ankama()

        self.assertFalse(ok)
        self.assertIn("perfil", mensagem.lower())
        self.assertEqual(quantidade, 0)
        self.assertTrue(self.client.precisa_sincronizar_personagens_hoje())

    def test_nao_repete_sincronizacao_diaria(self):
        self.client.session_data = {
            "ankama_last_sync_date": time.strftime("%Y-%m-%d"),
            "personagens": [{"nome": "Personagem", "classe": "Cra"}],
        }
        with patch.object(self.client, "buscar_personagens_ankama") as buscar:
            ok, mensagem, quantidade = self.client.sincronizar_personagens_ankama()

        self.assertTrue(ok)
        self.assertEqual(quantidade, 1)
        self.assertIn("hoje", mensagem)
        buscar.assert_not_called()

    def test_falha_ankama_nao_registra_sincronizacao_diaria(self):
        self.client.session_data = {
            "user_id": "user-123",
            "access_token": "access-token",
            "ankama_tag": "Conta#1234",
            "servidor": "Ogrest",
        }
        with patch.object(
            self.client, "buscar_personagens_ankama", return_value=(False, "Perfil indisponivel", [])
        ):
            ok, mensagem, quantidade = self.client.sincronizar_personagens_ankama()

        self.assertFalse(ok)
        self.assertEqual(mensagem, "Perfil indisponivel")
        self.assertEqual(quantidade, 0)
        self.assertTrue(self.client.precisa_sincronizar_personagens_hoje())

    def test_cadastro_com_confirmacao_de_email_nao_inicia_sessao(self):
        respostas_post = [
            _mock_resp(200, True),  # RPC check_nickname_available
            _mock_resp(200, {"user": {"id": "user-123", "email": "player@example.com"}}),
        ]
        with patch.object(api_client.requests, "post", side_effect=respostas_post):
            ok, mensagem = self.client.registrar_conta(
                "player@example.com", "senha-segura", "Jogador Wakfu", "Ogrest", "Conta#1234"
            )

        self.assertTrue(ok)
        self.assertIsNone(self.client.session_data)
        self.assertIn("Confira seu e-mail", mensagem)

    def test_cadastro_rejeita_servidor_ainda_nao_disponivel(self):
        with patch.object(api_client.requests, "post"):
            ok, mensagem = self.client.registrar_conta(
                "player@example.com", "senha-segura", "Jogador Wakfu", "Rubilax", "Conta#1234"
            )

        self.assertFalse(ok)

    def test_cadastro_rejeita_conta_ankama_ausente(self):
        with patch.object(api_client.requests, "post") as post:
            ok, mensagem = self.client.registrar_conta(
                "player@example.com", "senha-segura", "Jogador Wakfu", "Ogrest", ""
            )

        self.assertFalse(ok)
        self.assertIn("Conta Ankama", mensagem)
        post.assert_not_called()

    def test_sessao_antiga_carrega_personagens_ao_renovar_token(self):
        self.client.session_data = {"user_id": "user-123", "refresh_token": "old-refresh"}
        refresh = _mock_resp(200, {
            "access_token": "new-access",
            "refresh_token": "new-refresh",
            "user": {"user_metadata": {}},
        })
        perfil = _mock_resp(200, [{"personagens": [{"nome": "Personagem", "classe": "Cra"}]}])
        with patch.object(api_client.requests, "post", return_value=refresh), patch.object(
            api_client.requests, "get", return_value=perfil
        ):
            self.assertTrue(self.client.renovar_token())

        self.assertEqual(self.client.session_data["personagens"][0]["classe"], "Cra")

    def test_export_nao_inclui_sessao_com_token(self):
        with open(os.path.join(api_client.PASTA_DADOS, "session.json"), "w", encoding="utf-8") as arquivo:
            json.dump({"access_token": "token-secreto"}, arquivo)
        with open(os.path.join(api_client.PASTA_DADOS, "telemetry_events.jsonl"), "w", encoding="utf-8") as arquivo:
            arquivo.write(json.dumps({
                "timestamp": "Bearer access_token=valor-secreto",
                "event_type": "sync_match",
                "outcome": "refresh_token=credencial-secreta",
                "detail": "refresh_token=credencial-secreta",
                "match_id": "identificador-privado",
            }) + "\n")
        with open(os.path.join(api_client.PASTA_FILA_OFFLINE, "pendente.json"), "w", encoding="utf-8") as arquivo:
            json.dump({"access_token": "token-na-fila"}, arquivo)

        destino = os.path.join(self.temporary_directory.name, "diagnostico.zip")
        ok, resultado = self.client.exportar_diagnostico(destino)

        self.assertTrue(ok)
        with zipfile.ZipFile(resultado, "r") as zip_file:
            nomes = zip_file.namelist()
            conteudo = "".join(zip_file.read(nome).decode("utf-8") for nome in nomes)
            evento = json.loads(zip_file.read("telemetry_events.jsonl").decode("utf-8"))
        self.assertNotIn("session.json", nomes)
        self.assertNotIn("pendente.json", nomes)
        self.assertNotIn("credencial-secreta", conteudo)
        self.assertNotIn("valor-secreto", conteudo)
        self.assertNotIn("Bearer", conteudo)
        self.assertNotIn("token-na-fila", conteudo)
        self.assertNotIn("identificador-privado", conteudo)
        self.assertEqual(evento["parser_version"], "1.0")
        self.assertEqual(evento["schema_version"], "1.0")
        self.assertIn("pendentes_fila_offline", conteudo)


if __name__ == "__main__":
    unittest.main()