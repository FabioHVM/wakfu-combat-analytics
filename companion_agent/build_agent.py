from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", "build", "dist", ".pytest_cache"}


def arquivos_sensiveis():
    for caminho in ROOT.rglob("*"):
        if any(parte in EXCLUDED_DIRS for parte in caminho.parts):
            continue
        if not caminho.is_file():
            continue
        nome = caminho.name.lower()
        partes = {parte.lower() for parte in caminho.parts}
        if (
            nome == ".env"
            or nome.startswith(".env.")
            or (".streamlit" in partes and nome == "secrets.toml")
            or nome == "session.json"
            or nome.endswith((".log", ".jsonl"))
            or ("pending_uploads" in partes and nome.endswith(".json"))
        ):
            yield caminho


def main() -> int:
    encontrados = list(arquivos_sensiveis())
    if encontrados:
        print("Build cancelado: arquivos sensíveis encontrados na árvore do projeto:")
        for caminho in encontrados:
            print(f"  {caminho.relative_to(ROOT)}")
        print("Remova-os/mova-os para fora do projeto e execute novamente.")
        return 2

    spec = Path(__file__).with_name("WakfuCombatSync.spec")
    comando = [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", str(spec)]
    return subprocess.run(comando, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())