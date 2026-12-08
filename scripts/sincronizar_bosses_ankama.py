import json
import os
import re
import sys
import time
from urllib.parse import parse_qs, urljoin, urlparse

import cloudscraper
from bs4 import BeautifulSoup

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from config.constants import BOSSES_JSON_PATH

MONSTERS_JSON_PATH = os.path.join(os.path.dirname(BOSSES_JSON_PATH), "wakfu_monsters_pt.json")
BASE_URL = "https://www.wakfu.com/pt/mmorpg/enciclopedia/monstros"
REQUEST_DELAY_SECONDS = 1.5
FICHA_PATTERN = re.compile(r"\bficha\b", re.IGNORECASE)


def _salvar_json_atomico(caminho: str, dados) -> None:
    pasta_saida = os.path.dirname(caminho)
    os.makedirs(pasta_saida, exist_ok=True)
    caminho_temporario = caminho + ".tmp"
    try:
        with open(caminho_temporario, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(caminho_temporario, caminho)
    finally:
        if os.path.exists(caminho_temporario):
            os.remove(caminho_temporario)


def parse_monsters_page(html: str, current_page: int):
    soup = BeautifulSoup(html, "html.parser")
    monsters = []

    for row in soup.select("table.ak-table tbody tr"):
        link = row.select_one("td a[href*='/enciclopedia/monstros/']")
        if link is None:
            continue

        href = link.get("href", "")
        match = re.search(r"/monstros/(\d+)-", href)
        if not match:
            raise ValueError(f"Link de monstro sem ID reconhecível: {href}")

        level_cell = row.select_one("td:last-child")
        monsters.append({
            "id": int(match.group(1)),
            "name": link.get_text(" ", strip=True),
            "level": level_cell.get_text(" ", strip=True) if level_cell else "",
            "url": urljoin(BASE_URL, href),
        })

    paginas = set()
    for link in soup.select("ul.ak-pagination a[href]"):
        page_values = parse_qs(urlparse(link["href"]).query).get("page", [])
        if page_values and page_values[0].isdigit():
            paginas.add(int(page_values[0]))

    next_page = min((page for page in paginas if page > current_page), default=None)
    texto = soup.get_text(" ", strip=True)
    count_match = re.search(r"(\d+)\s+(?:elementos|itens)\s+correspondem", texto, re.IGNORECASE)
    total = int(count_match.group(1)) if count_match else None
    return monsters, next_page, total


def parse_monster_details(html: str):
    soup = BeautifulSoup(html, "html.parser")
    texto = soup.get_text(" ", strip=True)
    family_match = re.search(
        r"Fam[ií]lia\s*:\s*(.*?)\s+N[ií]vel\s*:",
        texto,
        re.IGNORECASE,
    )
    family = family_match.group(1).strip() if family_match else ""

    token_drops = sorted({
        link.get_text(" ", strip=True)
        for link in soup.select("a[href*='/enciclopedia//']")
        if FICHA_PATTERN.search(link.get_text(" ", strip=True))
    })
    return family, token_drops


def classificar_chefe(familia: str, fichas: list) -> str:
    if familia.strip().casefold() == "chefes supremos":
        return "ultimate_boss"
    if fichas:
        return "dungeon_boss"
    return ""


def sincronizar_bosses():
    scraper = cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "windows", "desktop": True}
    )
    requisicoes = 0

    def buscar_html(url: str, params=None) -> str:
        nonlocal requisicoes
        if requisicoes:
            time.sleep(REQUEST_DELAY_SECONDS)
        requisicoes += 1
        resposta = scraper.get(url, params=params, timeout=15)
        resposta.raise_for_status()
        return resposta.text

    print("1. Coletando todos os monstros da Enciclopédia oficial...")
    pagina = 1
    total_esperado = None
    total_linhas = 0
    registros_sem_nome = 0
    monstros_por_id = {}

    while True:
        print(f"   Página {pagina}...")
        html = buscar_html(BASE_URL, params={"page": pagina})
        monstros, proxima_pagina, total = parse_monsters_page(html, pagina)
        if not monstros:
            raise RuntimeError(f"Nenhum monstro encontrado na página {pagina}.")
        if total is not None:
            if total_esperado is not None and total != total_esperado:
                raise RuntimeError("A quantidade de resultados mudou durante a coleta.")
            total_esperado = total

        total_linhas += len(monstros)
        for monstro in monstros:
            if not monstro["name"]:
                registros_sem_nome += 1
                print(f"   Aviso: registro {monstro['id']} sem nome; ignorado.")
                continue

            anterior = monstros_por_id.get(monstro["id"])
            if anterior and anterior["name"] != monstro["name"]:
                raise ValueError(f"ID de monstro duplicado com nomes diferentes: {monstro['id']}")
            monstros_por_id[monstro["id"]] = monstro

        if proxima_pagina is None:
            break
        if proxima_pagina <= pagina:
            raise RuntimeError(f"Paginação inválida após a página {pagina}.")
        pagina = proxima_pagina

    if total_esperado is not None and total_linhas != total_esperado:
        raise RuntimeError(
            f"Catálogo incompleto: a Enciclopédia informa {total_esperado} monstros, "
            f"mas foram coletadas {total_linhas} linhas."
        )

    todos_monstros = [
        {**m, "type": "monster", "family": "", "is_boss": False}
        for m in sorted(monstros_por_id.values(), key=lambda x: (x["name"].casefold(), x["id"]))
    ]
    _salvar_json_atomico(MONSTERS_JSON_PATH, todos_monstros)
    print(f"   Catálogo inicial de {len(todos_monstros)} monstros salvo em '{MONSTERS_JSON_PATH}'.")

    print(f"2. Verificando família e drops de {len(monstros_por_id)} monstros...")
    bosses = []
    monstros_enriquecidos = []
    for indice, monstro in enumerate(monstros_por_id.values(), start=1):
        if indice == 1 or indice % 25 == 0 or indice == len(monstros_por_id):
            print(f"   Detalhes {indice}/{len(monstros_por_id)}...")

        html = buscar_html(monstro["url"])
        familia, fichas = parse_monster_details(html)
        tipo = classificar_chefe(familia, fichas)
        is_boss = bool(tipo)
        monstros_enriquecidos.append({
            **monstro,
            "type": tipo or "monster",
            "family": familia,
            "is_boss": is_boss,
        })
        if is_boss:
            bosses.append({
                **monstro,
                "type": tipo,
                "family": familia,
                "drops": fichas,
            })

    bosses.sort(key=lambda boss: (boss["type"], boss["name"].casefold(), boss["id"]))
    monstros_enriquecidos.sort(key=lambda m: (m["name"].casefold(), m["id"]))

    _salvar_json_atomico(BOSSES_JSON_PATH, bosses)
    _salvar_json_atomico(MONSTERS_JSON_PATH, monstros_enriquecidos)

    print(f"Concluído: {len(bosses)} chefes salvos em '{BOSSES_JSON_PATH}'.")
    print(f"Concluído: {len(monstros_enriquecidos)} monstros totais salvos em '{MONSTERS_JSON_PATH}'.")
    if registros_sem_nome:
        print(f"Aviso: {registros_sem_nome} registro(s) sem nome foram ignorados.")


if __name__ == "__main__":
    sincronizar_bosses()