import os
import base64
from functools import lru_cache
from typing import Optional
from config.constants import ICONS_DIR, CSS_DIR


@lru_cache(maxsize=16)
def ler_css(nome_arquivo: str) -> str:
    caminho = os.path.join(CSS_DIR, nome_arquivo)
    if os.path.exists(caminho):
        with open(caminho, "r", encoding="utf-8") as f:
            return f.read()
    return ""


@lru_cache(maxsize=128)
def carregar_icone_local(classe_nome: str, nome_entidade: str = "") -> Optional[str]:
    if not os.path.exists(ICONS_DIR):
        return None

    aliases = {
        "eliotrope": ["eliotrope", "eliotrop"],
        "ouginak": ["ouginak", "kilorf"],
    }
    alvo = classe_nome.lower().strip()
    nomes_validos = aliases.get(alvo, [alvo])

    for raiz, _, arquivos in os.walk(ICONS_DIR):
        if os.path.basename(raiz).lower() in ["magias", "mobs"]:
            continue
        for arquivo in arquivos:
            nome_sem_ext, ext = os.path.splitext(arquivo)
            if nome_sem_ext.lower() in nomes_validos and ext.lower() in [".png", ".jpg", ".jpeg", ".webp"]:
                caminho_completo = os.path.join(raiz, arquivo)
                mime = "image/png" if ext.lower() == ".png" else "image/jpeg"
                with open(caminho_completo, "rb") as img_file:
                    b64 = base64.b64encode(img_file.read()).decode()
                    return f"data:{mime};base64,{b64}"

    return None


@lru_cache(maxsize=1)
def obter_icone_neutro_b64() -> str:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">'
        '<circle cx="16" cy="16" r="15" fill="#17212b" stroke="#718096" stroke-width="1.5"/>'
        '<path d="M16 7l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10v-5z" fill="#9ba8b5"/>'
        '<path d="M13 14h6M16 11v9" stroke="#17212b" stroke-width="1.5" stroke-linecap="round"/>'
        '</svg>'
    )
    return f"data:image/svg+xml;base64,{base64.b64encode(svg.encode('utf-8')).decode('ascii')}"


def obter_icone_mob_b64(nome_mob: str) -> Optional[str]:
    return None


def obter_icone_magia_b64(nome_magia: str) -> Optional[str]:
    return None