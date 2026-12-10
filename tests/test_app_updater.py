import sys
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

COMPANION_DIR = Path(__file__).resolve().parents[1] / "companion_agent"
if str(COMPANION_DIR) not in sys.path:
    sys.path.insert(0, str(COMPANION_DIR))

import app_updater  # noqa: E402


class AppUpdaterTests(unittest.TestCase):
    def test_comparacao_versoes_semanticas(self):
        self.assertTrue(app_updater.eh_versao_mais_recente("v1.2.0", "1.1.0"))
        self.assertTrue(app_updater.eh_versao_mais_recente("1.1.1", "1.1.0"))
        self.assertFalse(app_updater.eh_versao_mais_recente("v1.1.0", "1.1.0"))
        self.assertFalse(app_updater.eh_versao_mais_recente("v1.0.9", "1.1.0"))

    @patch("app_updater.requests.get")
    def test_retorna_info_quando_existe_release_mais_nova_com_exe(self, mock_get):
        resposta = MagicMock()
        resposta.status_code = 200
        resposta.json.return_value = {
            "tag_name": "v1.2.0",
            "html_url": "https://github.com/FabioHVM/wakfu-combat-analytics/releases/tag/v1.2.0",
            "body": "- Novo ranking de Estase\n- Correções no parser",
            "assets": [
                {
                    "name": "WakfuCombatSync.exe",
                    "browser_download_url": "https://github.com/FabioHVM/wakfu-combat-analytics/releases/download/v1.2.0/WakfuCombatSync.exe",
                }
            ],
        }
        mock_get.return_value = resposta

        info = app_updater.verificar_atualizacao_github(
            repo="FabioHVM/wakfu-combat-analytics",
            versao_atual="1.1.0",
        )
        self.assertIsNotNone(info)
        self.assertEqual(info["versao"], "1.2.0")
        self.assertTrue(info["url"].endswith("WakfuCombatSync.exe"))
        self.assertEqual(info["resumo"], "Novo ranking de Estase")

    @patch("app_updater.requests.get")
    def test_retorna_none_quando_ja_esta_na_ultima_versao(self, mock_get):
        resposta = MagicMock()
        resposta.status_code = 200
        resposta.json.return_value = {"tag_name": "v1.1.0", "assets": []}
        mock_get.return_value = resposta

        info = app_updater.verificar_atualizacao_github(
            repo="FabioHVM/wakfu-combat-analytics",
            versao_atual="1.1.0",
        )
        self.assertIsNone(info)

    @patch("app_updater.requests.get", side_effect=OSError("Sem internet"))
    def test_falha_silenciosa_quando_offline(self, _mock_get):
        info = app_updater.verificar_atualizacao_github(
            repo="FabioHVM/wakfu-combat-analytics",
            versao_atual="1.1.0",
        )
        self.assertIsNone(info)


if __name__ == "__main__":
    unittest.main()