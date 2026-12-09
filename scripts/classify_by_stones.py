import argparse
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.generate_dungeon_stasis_catalog import (
    OUTPUT_PATH,
    calcular_faixas_estase,
    carregar_catalogo_existente,
    salvar_catalogo,
)
from services.class_detector import calcular_faixa_modulada_por_nivel

BASE_URL = "https://www.wakfu.com"

# Links diretos fornecidos para as 4 pedras de calabouço
DIRECT_STONE_SOURCES: list[dict] = [
    {
        "stone": "Pedra da Velocidade",
        "content_type": "2_room",
        "urls": ["https://www.wakfu.com/pt/mmorpg/enciclopedia/recursos/29849-pedra-velocidade"],
    },
    {
        "stone": "Pedra do Equilíbrio",
        "content_type": "3_room",
        "urls": ["https://www.wakfu.com/pt/mmorpg/enciclopedia/recursos/29848-pedra-equilibrio"],
    },
    {
        "stone": "Pedra da Aventura",
        "content_type": "4_room",
        "urls": ["https://www.wakfu.com/pt/mmorpg/enciclopedia/recursos/29847-pedra-aventura"],
    },
    {
        "stone": "Pedra da Amizade",
        "content_type": "3_player",
        "urls": ["https://www.wakfu.com/pt/mmorpg/enciclopedia/recursos/29850-pedra-amizade"],
    },
    {
        "stone": "Pedra Suprema",
        "content_type": "ultimate_boss",
        "urls": [
            "https://www.wakfu.com/pt/mmorpg/enciclopedia/recursos/29851-pedra-suprema",
            "https://www.wakfu.com/pt/mmorpg/enciclopedia/recursos/29846-pedra-suprema",
        ],
    },
]


def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", str(texto))
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def _criar_sessao() -> requests.Session:
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) "
            "Gecko/20100101 Firefox/133.0"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://www.wakfu.com/pt/mmorpg/enciclopedia",
    })
    return sess


def _get_com_retry(sess: requests.Session, url: str, tentativas: int = 3) -> Optional[requests.Response]:
    for tentativa in range(1, tentativas + 1):
        try:
            resp = sess.get(url, timeout=15)
            if resp.status_code == 200:
                return resp
            if resp.status_code in (429, 503):
                time.sleep(2.0 * tentativa)
                continue
            return resp
        except Exception:
            time.sleep(1.5 * tentativa)
    return None


def _descobrir_url_pedra_suprema(sess: requests.Session) -> Optional[str]:
    for secao in ("/pt/mmorpg/enciclopedia/recursos", "/pt/mmorpg/enciclopedia/diversos"):
        resp = _get_com_retry(sess, f"{BASE_URL}{secao}?text={quote_plus('Pedra Suprema')}")
        if not resp or resp.status_code != 200:
            continue
        soup = BeautifulSoup(resp.text, "html.parser")
        for a in soup.select(f"a[href*='{secao}/']"):
            href = a.get("href", "")
            if re.search(rf"{re.escape(secao)}/\d+-", href) and "suprema" in _normalizar(a.get_text()):
                return href if href.startswith("http") else f"{BASE_URL}{href}"
    return None


def extrair_bosses_da_pagina_pedra(sess: requests.Session, url_pedra: str) -> list[dict]:
    resp = _get_com_retry(sess, url_pedra)
    if not resp or resp.status_code != 200:
        status = resp.status_code if resp else "sem resposta"
        print(f"  [AVISO] HTTP {status} ao acessar {url_pedra}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    bosses: list[dict] = []
    urls_vistas: set[str] = set()

    for a in soup.select("a[href*='/pt/mmorpg/enciclopedia/monstros/']"):
        href = a.get("href", "")
        if not re.search(r"/monstros/\d+-", href):
            continue

        nome = a.get_text(" ", strip=True)
        if not nome:
            continue

        full_url = href if href.startswith("http") else f"{BASE_URL}{href}"
        if full_url in urls_vistas:
            continue
        urls_vistas.add(full_url)

        linha_tr = a.find_parent("tr") or a.find_parent(class_="ak-list-element")
        nivel = 0
        if linha_tr:
            m_lvl = re.search(r"N[ií]vel\s*[:\-]?\s*(\d+)", linha_tr.get_text(" ", strip=True), re.IGNORECASE)
            if m_lvl:
                nivel = int(m_lvl.group(1))

        bosses.append({
            "boss": nome,
            "level": nivel,
            "url": full_url,
        })

    return bosses


def extrair_detalhes_ficha_monstro(sess: requests.Session, url_monstro: str) -> dict:
    """
    Lê a ficha do monstro na Enciclopédia usando a estrutura exata do DOM:
      - div.ak-title -> 'Pontos de vida : <span>8000</span>'
      - 'Família : Chefes Supremos' -> confirma ultimate_boss
      - 'Nível : 80' -> nível oficial do chefe
    """
    resultado: dict = {"base_hp": None, "level": None, "is_ultimate": False}
    resp = _get_com_retry(sess, url_monstro)
    if not resp or resp.status_code != 200:
        return resultado

    soup = BeautifulSoup(resp.text, "html.parser")
    texto_pagina = soup.get_text(" ", strip=True)

    # 1. Verifica família (ex.: Família : Chefes Supremos)
    if re.search(r"Fam[ií]lia\s*:\s*Chefes?\s+Supremos?", texto_pagina, re.IGNORECASE):
        resultado["is_ultimate"] = True

    # 2. Captura nível oficial da ficha (ex.: Nível : 80)
    m_lvl = re.search(r"N[ií]vel\s*:\s*(\d+)", texto_pagina, re.IGNORECASE)
    if m_lvl:
        resultado["level"] = int(m_lvl.group(1))

    # 3. Extrai PV diretamente de div.ak-title -> 'Pontos de vida : <span>8000</span>'
    for div_title in soup.select("div.ak-title"):
        texto_div = div_title.get_text(" ", strip=True)
        if not re.search(r"Pontos\s+de\s+vida", texto_div, re.IGNORECASE):
            continue

        span_val = div_title.find("span")
        alvo_texto = span_val.get_text(" ", strip=True) if span_val else texto_div
        numeros = re.findall(r"\d[\d\s\.]*\d|\d+", alvo_texto)
        valores = [int(re.sub(r"[^\d]", "", n)) for n in numeros if re.sub(r"[^\d]", "", n)]
        if valores:
            # Caso exista faixa min-max, usa o maior valor (nível máximo do chefe)
            resultado["base_hp"] = max(valores)
            break

    return resultado


def classificar_catalogo_pelas_pedras(buscar_hp: bool = True) -> None:
    sess = _criar_sessao()
    catalogo = carregar_catalogo_existente()

    indice_catalogo: dict[str, list[str]] = {}
    for chave, dados in catalogo.items():
        b_norm = _normalizar(dados.get("boss", chave))
        indice_catalogo.setdefault(b_norm, []).append(chave)

    total_classificados = 0
    total_hps = 0

    for fonte in DIRECT_STONE_SOURCES:
        nome_pedra = fonte["stone"]
        content_type = fonte["content_type"]
        print(f"\n=== {nome_pedra} ({content_type}) ===")

        bosses_pedra: list[dict] = []
        for url in fonte["urls"]:
            bosses_pedra = extrair_bosses_da_pagina_pedra(sess, url)
            if bosses_pedra:
                break

        if not bosses_pedra and nome_pedra == "Pedra Suprema":
            url_descoberta = _descobrir_url_pedra_suprema(sess)
            if url_descoberta:
                bosses_pedra = extrair_bosses_da_pagina_pedra(sess, url_descoberta)

        print(f"  Monstros encontrados: {len(bosses_pedra)}")

        for info in bosses_pedra:
            b_nome = info["boss"]
            b_norm = _normalizar(b_nome)
            chaves_alvo = indice_catalogo.get(b_norm)

            if not chaves_alvo:
                lvl_init = info["level"]
                catalogo[b_nome] = {
                    "dungeon": b_nome,
                    "boss": b_nome,
                    "boss_level": lvl_init,
                    "modulated_level": calcular_faixa_modulada_por_nivel(lvl_init) if lvl_init > 0 else 20,
                    "content_type": content_type,
                    "base_hp": 0,
                    "source": f"stone_drop:{nome_pedra}",
                    "calibrated_from_log": False,
                    "stasis_hp": {},
                }
                chaves_alvo = [b_nome]
                indice_catalogo[b_norm] = chaves_alvo

            detalhes = {"base_hp": None, "level": None, "is_ultimate": False}
            if buscar_hp:
                time.sleep(0.4)
                detalhes = extrair_detalhes_ficha_monstro(sess, info["url"])

            tipo_final = "ultimate_boss" if detalhes["is_ultimate"] else content_type

            for chave in chaves_alvo:
                reg = catalogo[chave]
                reg["content_type"] = tipo_final
                total_classificados += 1

                lvl_oficial = detalhes["level"] or info["level"]
                if lvl_oficial and lvl_oficial > 0:
                    reg["boss_level"] = lvl_oficial
                    reg["modulated_level"] = calcular_faixa_modulada_por_nivel(lvl_oficial)

                if detalhes["base_hp"] and not reg.get("calibrated_from_log"):
                    reg["base_hp"] = detalhes["base_hp"]
                    reg["source"] = f"stone_and_bestiary:{nome_pedra}"
                    total_hps += 1
                    print(
                        f"  [OK] {b_nome} (Nív. {reg['boss_level']}) | "
                        f"Tipo: {tipo_final} | PV 100%: {reg['base_hp']}"
                    )

                if reg.get("base_hp", 0) > 0:
                    reg["stasis_hp"] = calcular_faixas_estase(
                        reg["base_hp"], tipo_final, minimo_estase=5
                    )

        salvar_catalogo(catalogo)
        time.sleep(0.6)

    print(f"\n[RESUMO FINAL] {total_classificados} chefes classificados | {total_hps} PVs preenchidos.")
    print(f"Catálogo salvo em: {OUTPUT_PATH}")


def main():
    parser = argparse.ArgumentParser(
        description="Classifica tipos de calabouço e extrai PV 100%% pelas 5 Pedras do Wakfu"
    )
    parser.add_argument(
        "--sem-hp",
        action="store_true",
        help="Atualiza apenas o content_type sem abrir cada ficha de chefe",
    )
    args = parser.parse_args()
    classificar_catalogo_pelas_pedras(buscar_hp=not args.sem_hp)


if __name__ == "__main__":
    main()