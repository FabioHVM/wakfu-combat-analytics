import os
from pathlib import Path

import streamlit as st

URL_DOWNLOAD_COMPANION = (
    "https://github.com/FabioHVM/wakfu-combat-analytics/releases/"
    "download/v1.0.0/WakfuCombatSync.exe"
)


@st.cache_data(show_spinner=False)
def carregar_companion_agent():
    caminho = Path(__file__).resolve().parents[1] / "dist" / "WakfuCombatSync.exe"
    try:
        return caminho.read_bytes() if caminho.is_file() else None
    except OSError:
        return None


def obter_url_download_companion() -> str:
    try:
        url = str(st.secrets.get("COMPANION_DOWNLOAD_URL", "")).strip()
    except Exception:
        url = ""
    return (
        url
        or os.environ.get("COMPANION_DOWNLOAD_URL", "").strip()
        or URL_DOWNLOAD_COMPANION
    )