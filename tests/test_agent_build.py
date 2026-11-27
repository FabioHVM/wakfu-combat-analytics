import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from companion_agent import build_agent


class AgentBuildSecurityTest(unittest.TestCase):
    def test_prebuild_bloqueia_arquivos_sensiveis(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / ".env").write_text("SECRET=value", encoding="utf-8")
            secrets = root / ".streamlit"
            secrets.mkdir()
            (secrets / "secrets.toml").write_text("SUPABASE_KEY='secret'", encoding="utf-8")
            (root / "session.json").write_text('{"access_token":"secret"}', encoding="utf-8")
            (root / "agent.log").write_text("local log", encoding="utf-8")
            (root / "telemetry_events.jsonl").write_text("{}", encoding="utf-8")
            queue = root / "pending_uploads"
            queue.mkdir()
            (queue / "payload.json").write_text('{"match_id":"private"}', encoding="utf-8")
            with patch.object(build_agent, "ROOT", root), patch.object(build_agent.subprocess, "run") as run:
                with contextlib.redirect_stdout(io.StringIO()):
                    resultado = build_agent.main()
                encontrados = {caminho.name for caminho in build_agent.arquivos_sensiveis()}

        self.assertEqual(resultado, 2)
        self.assertTrue({".env", "secrets.toml", "session.json", "agent.log", "telemetry_events.jsonl", "payload.json"}.issubset(encontrados))
        run.assert_not_called()

    def test_prebuild_exclui_caches_e_builds_existentes(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cache = root / "__pycache__"
            cache.mkdir()
            (cache / "debug.log").write_text("ignored", encoding="utf-8")
            with patch.object(build_agent, "ROOT", root):
                self.assertEqual(list(build_agent.arquivos_sensiveis()), [])


if __name__ == "__main__":
    unittest.main()