import json
import os
import tempfile
import unittest
import zipfile
import time

from companion_agent import api_client


class AgentInstrumentationTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.original_data_folder = api_client.PASTA_DADOS
        self.original_queue_folder = api_client.PASTA_FILA_OFFLINE

        api_client.PASTA_DADOS = self.temporary_directory.name
        api_client.PASTA_FILA_OFFLINE = os.path.join(self.temporary_directory.name, "pending_uploads")
        os.makedirs(api_client.PASTA_FILA_OFFLINE, exist_ok=True)
        self.client = api_client.SupabaseAgentClient()

    def tearDown(self):
        api_client.PASTA_DADOS = self.original_data_folder
        api_client.PASTA_FILA_OFFLINE = self.original_queue_folder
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

    def test_export_nao_inclui_sessao_com_token(self):
        with open(os.path.join(api_client.PASTA_DADOS, "session.json"), "w", encoding="utf-8") as arquivo:
            json.dump({"access_token": "token-secreto"}, arquivo)

        destino = os.path.join(self.temporary_directory.name, "diagnostico.zip")
        ok, resultado = self.client.exportar_diagnostico(destino)

        self.assertTrue(ok)
        with zipfile.ZipFile(resultado, "r") as zip_file:
            nomes = zip_file.namelist()
        self.assertNotIn("session.json", nomes)


if __name__ == "__main__":
    unittest.main()
