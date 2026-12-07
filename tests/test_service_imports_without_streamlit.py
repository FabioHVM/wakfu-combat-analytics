import subprocess
import sys
import unittest
from pathlib import Path


class ServiceImportIsolationTests(unittest.TestCase):
    def test_analytics_and_services_import_without_streamlit(self):
        project_root = Path(__file__).resolve().parents[1]
        import_script = """
import importlib
import pkgutil
import sys

sys.modules["streamlit"] = None
for package_name in ("analytics", "services"):
    package = importlib.import_module(package_name)
    for module in pkgutil.iter_modules(package.__path__, package_name + "."):
        importlib.import_module(module.name)
"""
        result = subprocess.run(
            [sys.executable, "-c", import_script],
            cwd=project_root,
            capture_output=True,
            text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()