"""Ponto de entrada da aplicação Wakfu Combat Analytics (TikTatics)."""

import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _garantir_runtime_streamlit() -> None:
    """Permite executar diretamente via `python app.py` além de `streamlit run app.py`."""
    from streamlit import runtime

    if not runtime.exists():
        from streamlit.web import cli as stcli

        sys.argv = ["streamlit", "run", os.path.abspath(__file__)]
        sys.exit(stcli.main())


def main() -> None:
    _garantir_runtime_streamlit()
    from ui.dashboard import iniciar_aplicacao

    iniciar_aplicacao()


if __name__ == "__main__":
    main()