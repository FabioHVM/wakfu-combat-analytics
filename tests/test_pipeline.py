import json
import os
import tempfile
import unittest
from unittest.mock import patch

from companion_agent import api_client
from parser.combat_parser import extrair_combates_do_log
from services.data_quality import analisar_integridade
from services.score_tt import calcular_score_tt


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_data = api_client.PASTA_DADOS
        self.old_queue = api_client.PASTA_FILA_OFFLINE
        api_client.PASTA_DADOS = self.tmp.name
        api_client.PASTA_FILA_OFFLINE = os.path.join(self.tmp.name, "pending_uploads")
        os.makedirs(api_client.PASTA_FILA_OFFLINE, exist_ok=True)
        self.client = api_client.SupabaseAgentClient()
        self.client.session_data = {"user_id": "user-test", "access_token": "token-test"}

    def tearDown(self):
        api_client.PASTA_DADOS = self.old_data
        api_client.PASTA_FILA_OFFLINE = self.old_queue
        self.tmp.cleanup()

    def test_parser_fixture_e_integridade(self):
        fixture = os.path.join(os.path.dirname(__file__), "fixtures", "combat_anonimizado.txt")
        with open(fixture, "r", encoding="utf-8") as arquivo:
            combates = extrair_combates_do_log(arquivo.readlines())

        self.assertEqual(len(combates), 1)
        qualidade = analisar_integridade(combates[0])
        self.assertTrue(qualidade.valid)

    def test_integracao_mockada_do_envio_supabase(self):
        linhas = [
            "[12:00:01][Registro de Lutas] Jogador Azul lança Espada.",
            "[12:00:02][Registro de Lutas] Jogador Vermelho: -100 PV (Fogo)",
            "[12:00:03][Registro de Lutas] O combate terminou",
        ]

        with patch.object(self.client, "_post_payload", return_value=("ok", "OK")) as post:
            status, mensagem = self.client.enviar_combate_bruto(linhas)

        self.assertEqual(status, "ok")
        self.assertIn("sucesso", mensagem.lower())
        payload = post.call_args.args[0]
        self.assertEqual(payload["user_id"], "user-test")
        self.assertEqual(payload["linhas_combate"], linhas)
        self.assertEqual(len(payload["match_id"]), 64)

    def test_marcador_silencioso_impede_reenvio_da_mesma_conta(self):
        linhas = [
            "[12:00:01][Registro de Lutas] Jogador Azul lança Espada.",
            "[12:00:02][Registro de Lutas] Jogador Vermelho: -100 PV (Fogo)",
            "[12:00:03][Registro de Lutas] O combate terminou",
        ]

        with patch.object(self.client, "_post_payload", return_value=("ok", "OK")) as post:
            primeiro = self.client.enviar_combate_bruto(linhas)
            segundo = self.client.enviar_combate_bruto(linhas)
            self.assertEqual(primeiro[0], "ok")
            self.assertEqual(segundo[0], "duplicado")
            self.assertEqual(post.call_count, 1)

            self.client.session_data = {"user_id": "outro-user", "access_token": "token-outro"}
            terceiro = self.client.enviar_combate_bruto(linhas)
        self.assertEqual(terceiro[0], "ok")
        self.assertEqual(post.call_count, 2)

    def test_fila_recupera_apos_falha_e_retorna_sucesso(self):
        caminho = os.path.join(api_client.PASTA_FILA_OFFLINE, "offline.json")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump({"match_id": "a" * 64, "linhas_combate": []}, arquivo)

        with patch.object(
            self.client,
            "_post_payload",
            side_effect=[("erro", "Offline"), ("ok", "OK")],
        ):
            resultado = self.client.processar_fila_offline(max_tentativas=3)

        self.assertEqual(resultado["enviados"], 1)
        self.assertFalse(os.path.exists(caminho))

    def test_fila_esgota_tentativas_e_preserva_item(self):
        caminho = os.path.join(api_client.PASTA_FILA_OFFLINE, "offline.json")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump({"match_id": "b" * 64, "linhas_combate": []}, arquivo)

        with patch.object(
            self.client,
            "_post_payload",
            return_value=("erro", "Offline"),
        ):
            resultado = self.client.processar_fila_offline(max_tentativas=3)

        self.assertEqual(resultado["falhas"], 1)
        self.assertTrue(os.path.exists(caminho))
        with open(caminho, "r", encoding="utf-8") as arquivo:
            payload = json.load(arquivo)
        self.assertEqual(payload["tentativas_offline"], 3)

    def test_fluxo_completo_partida_simulada(self):
        linhas = [
            "[12:00:01][Registro de Lutas] Azul lança Espada.",
            "[12:00:02][Registro de Lutas] Vermelho: -250 PV (Fogo)",
            "[12:00:03][Registro de Lutas] Azul: +80 PV (Curativo)",
            "[12:00:04][Registro de Lutas] Vermelho foi nocauteado!",
            "[12:00:05][Registro de Lutas] O combate terminou",
        ]

        combates = extrair_combates_do_log(linhas)
        self.assertEqual(len(combates), 1)
        combate = combates[0]

        qualidade = analisar_integridade(combate)
        self.assertTrue(qualidade.valid)

        notas, _, _ = calcular_score_tt(combate.df, combate.participantes, combate.nocauteados)
        self.assertAlmostEqual(sum(notas.values()), 100.0, places=2)

        with patch.object(self.client, "_post_payload", return_value=("ok", "OK")):
            status, _ = self.client.enviar_combate_bruto(linhas)
        self.assertEqual(status, "ok")


if __name__ == "__main__":
    unittest.main()
