import json
import os
import tempfile
import unittest

from companion_agent.log_watcher import localizar_log_wakfu, salvar_caminho_log


class LogDetectionTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = self.temporary_directory.name
        self.appdata = os.path.join(self.root, "Roaming")
        self.steam_library = os.path.join(self.root, "SteamLibrary")
        self.config = os.path.join(self.root, "WakfuCombatReport", "config.json")

    def tearDown(self):
        self.temporary_directory.cleanup()

    def _create_log(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as log_file:
            log_file.write("combat log")
        return path

    def test_detecta_caminho_padrao_ankama(self):
        expected = self._create_log(os.path.join(
            self.appdata, "zaap", "gamesLogs", "wakfu", "logs", "wakfu_chat.log"
        ))
        self.assertEqual(localizar_log_wakfu(
            diretorio_appdata=self.appdata, diretorios_steam=[], arquivo_config=self.config
        ), expected)

    def test_detecta_variacao_de_subpasta_ankama(self):
        expected = self._create_log(os.path.join(
            self.appdata, "zaap", "gamesLogs", "wakfu", "region", "logs", "wakfu_chat.log"
        ))
        self.assertEqual(localizar_log_wakfu(
            diretorio_appdata=self.appdata, diretorios_steam=[], arquivo_config=self.config
        ), expected)

    def test_detecta_instalacao_steam_com_subpastas(self):
        expected = self._create_log(os.path.join(
            self.steam_library, "steamapps", "common", "Wakfu", "game", "logs", "wakfu_chat.log"
        ))
        self.assertEqual(localizar_log_wakfu(
            diretorio_appdata=os.path.join(self.root, "sem-ankama"),
            diretorios_steam=[self.steam_library],
            arquivo_config=self.config,
        ), expected)

    def test_descobre_biblioteca_adicional_do_steam(self):
        steam = os.path.join(self.root, "Steam")
        library = os.path.join(self.root, "D", "SteamLibrary")
        os.makedirs(os.path.join(steam, "steamapps"), exist_ok=True)
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as vdf:
            vdf.write('"libraryfolders" { "1" { "path" "' + library.replace("\\", "\\\\") + '" } }')
        expected = self._create_log(os.path.join(
            library, "steamapps", "common", "Wakfu", "logs", "wakfu_chat.log"
        ))
        self.assertEqual(localizar_log_wakfu(
            diretorio_appdata=os.path.join(self.root, "sem-ankama"),
            diretorios_steam=[steam],
            arquivo_config=self.config,
        ), expected)

    def test_persiste_e_prioriza_caminho_manual(self):
        manual = self._create_log(os.path.join(self.root, "selecionado", "wakfu_chat.log"))
        salvar_caminho_log(manual, self.config)
        with open(self.config, "r", encoding="utf-8") as config_file:
            self.assertEqual(json.load(config_file)["caminho_log"], os.path.abspath(manual))
        self.assertEqual(localizar_log_wakfu(
            diretorio_appdata=self.appdata, diretorios_steam=[], arquivo_config=self.config
        ), os.path.abspath(manual))


if __name__ == "__main__":
    unittest.main()