import os
import re
import json
import base64
import unicodedata
from functools import lru_cache
from typing import Optional
from config.constants import ICONS_DIR, CSS_DIR, CATALOG_JSON_PATH

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPELLS_DIR = os.path.join(ROOT_DIR, "assets", "spells")


def _normalizar_chave_texto(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", sem_acento).strip().casefold()


def _slugify_magia(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "_", sem_acento.strip().lower()).strip("_")


def _arquivo_para_data_uri(caminho: str) -> Optional[str]:
    if not caminho or not os.path.exists(caminho) or os.path.getsize(caminho) <= 0:
        return None
    ext = os.path.splitext(caminho)[1].lower()
    mime_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    mime = mime_map.get(ext, "image/png")
    with open(caminho, "rb") as img_file:
        b64 = base64.b64encode(img_file.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


@lru_cache(maxsize=1)
def _indice_catalogo_magias() -> dict:
    if not os.path.exists(CATALOG_JSON_PATH):
        return {}
    try:
        with open(CATALOG_JSON_PATH, "r", encoding="utf-8") as f:
            dados = json.load(f)
    except Exception:
        return {}
    if not isinstance(dados, dict):
        return {}

    indice = {}
    for nome, info in dados.items():
        if not isinstance(info, dict):
            continue
        indice[nome.strip().casefold()] = info
        indice[_normalizar_chave_texto(nome)] = info
    return indice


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


@lru_cache(maxsize=512)
def obter_icone_magia_b64(nome_magia: str) -> Optional[str]:
    if not nome_magia:
        return None

    indice = _indice_catalogo_magias()
    info = indice.get(nome_magia.strip().casefold()) or indice.get(_normalizar_chave_texto(nome_magia))

    if info:
        icone_local = str(info.get("icone_local") or "").strip()
        if icone_local:
            candidato = os.path.join(ROOT_DIR, icone_local.replace("/", os.sep))
            data_uri = _arquivo_para_data_uri(candidato)
            if data_uri:
                return data_uri
            data_uri = _arquivo_para_data_uri(os.path.join(SPELLS_DIR, os.path.basename(icone_local)))
            if data_uri:
                return data_uri

        icone_url = str(info.get("icone_url") or "").strip()
        if icone_url:
            return icone_url

    slug = _slugify_magia(nome_magia)
    if slug and os.path.isdir(SPELLS_DIR):
        for arquivo in os.listdir(SPELLS_DIR):
            nome_sem_ext, _ = os.path.splitext(arquivo)
            if nome_sem_ext == slug or nome_sem_ext.endswith(f"_{slug}"):
                data_uri = _arquivo_para_data_uri(os.path.join(SPELLS_DIR, arquivo))
                if data_uri:
                    return data_uri

    return None