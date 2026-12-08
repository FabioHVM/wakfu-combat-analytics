import json
import os
import re
import sys
import time
import unicodedata
from urllib.parse import urljoin

import cloudscraper
from bs4 import BeautifulSoup

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from config.constants import CATALOG_JSON_PATH
from services.class_detector import normalizar_classe

CLASSES_INDEX_URL = "https://www.wakfu.com/pt/mmorpg/enciclopedia/classes"
CLASSES_JSON_PATH = os.path.join(os.path.dirname(CATALOG_JSON_PATH), "wakfu_classes_pt.json")
SPELL_ICONS_DIR = os.path.join(ROOT_DIR, "assets", "spells")
CLASS_ICONS_DIR = os.path.join(ROOT_DIR, "assets", "classes")
REQUEST_DELAY_SECONDS = 1.2

SPELL_IMG_PATTERN = re.compile(r"/spells?/", re.IGNORECASE)
CUSTO_OU_NIVEL_PATTERN = re.compile(r"^(?:\d+\s*(?:pa|pm|pw|pdv)?|n[ií]vel\s*\d+)$", re.IGNORECASE)


def _slugify(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", sem_acento.strip().lower()).strip("_")
    return slug or "item"


def _salvar_json_atomico(caminho: str, dados) -> None:
    pasta_saida = os.path.dirname(caminho)
    if pasta_saida:
        os.makedirs(pasta_saida, exist_ok=True)
    caminho_temporario = caminho + ".tmp"
    try:
        with open(caminho_temporario, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        os.replace(caminho_temporario, caminho)
    finally:
        if os.path.exists(caminho_temporario):
            os.remove(caminho_temporario)


def _resolver_url_imagem(img_tag, base_url: str) -> str:
    if img_tag is None:
        return ""
    for attr in ("data-src", "data-original", "src"):
        val = (img_tag.get(attr) or "").strip()
        if val and not val.startswith("data:"):
            if val.startswith("//"):
                return "https:" + val
            return urljoin(base_url, val)
    return ""


def _limpar_nome_magia(texto: str) -> str:
    limpo = re.sub(r"\s+", " ", (texto or "")).strip()
    if not limpo or len(limpo) < 2:
        return ""
    if CUSTO_OU_NIVEL_PATTERN.match(limpo):
        return ""
    if limpo.casefold() in {"feitiço", "feitico", "spell", "ícone", "icone", "passivo", "ativo"}:
        return ""
    return limpo


def _extrair_nome_magia_do_bloco(img_tag) -> str:
    for attr in ("alt", "title"):
        candidato = _limpar_nome_magia(img_tag.get(attr) or "")
        if candidato:
            return candidato

    atual = img_tag.parent
    for _ in range(3):
        if atual is None:
            break
        for seletor in (".ak-spell-name", ".ak-title", "strong", "b", "h3", "h4", "a", "span"):
            for el in atual.select(seletor):
                candidato = _limpar_nome_magia(el.get_text(" ", strip=True))
                if candidato:
                    return candidato
        atual = atual.parent
    return ""


def parse_classes_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    classes_por_id: dict[int, dict] = {}

    for link in soup.select("a[href*='/enciclopedia/classes/']"):
        href = link.get("href", "")
        match = re.search(r"/enciclopedia/classes/(\d+)-([a-z0-9-]+)", href, re.IGNORECASE)
        if not match:
            continue

        class_id = int(match.group(1))
        slug = match.group(2)
        img = link.select_one("img")
        nome_slug = slug.replace("-", " ").title()
        nome_norm = normalizar_classe(nome_slug)
        icone_url = _resolver_url_imagem(img, CLASSES_INDEX_URL)

        existente = classes_por_id.get(class_id)
        if not existente:
            classes_por_id[class_id] = {
                "id": class_id,
                "slug": slug,
                "name": nome_norm,
                "url": urljoin(CLASSES_INDEX_URL, href),
                "icon_url": icone_url,
            }
        elif not existente["icon_url"] and icone_url:
            existente["icon_url"] = icone_url

    return sorted(classes_por_id.values(), key=lambda c: c["id"])


def parse_class_details(html: str, class_info: dict) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    h1 = soup.select_one("h1")
    titulo_lore = h1.get_text(" ", strip=True) if h1 else ""
    titulo_lore = re.sub(r"^Enciclop[eé]dia\s*", "", titulo_lore, flags=re.IGNORECASE).strip()
    classe_nome = normalizar_classe(class_info.get("slug", "").replace("-", " ") or class_info["name"])

    emblema_img = (
        soup.select_one(".ak-encyclo-detail-illu img")
        or soup.select_one(".ak-entity-illu img")
        or soup.select_one("img[src*='/classes/']")
    )
    icon_url = _resolver_url_imagem(emblema_img, class_info["url"]) or class_info.get("icon_url", "")

    feiticos_por_nome: dict[str, dict] = {}
    for img in soup.select("img"):
        img_url = _resolver_url_imagem(img, class_info["url"])
        if not img_url or not SPELL_IMG_PATTERN.search(img_url):
            continue

        nome_magia = _extrair_nome_magia_do_bloco(img)
        if not nome_magia:
            continue

        spell_id_match = re.search(r"/spells?/(\d+)", img_url, re.IGNORECASE)
        spell_id = int(spell_id_match.group(1)) if spell_id_match else None

        chave = nome_magia.casefold()
        if chave not in feiticos_por_nome:
            feiticos_por_nome[chave] = {
                "id": spell_id,
                "name": nome_magia,
                "icon_url": img_url,
            }

    feiticos = sorted(feiticos_por_nome.values(), key=lambda s: s["name"].casefold())
    return {
        "id": class_info["id"],
        "slug": class_info["slug"],
        "name": classe_nome,
        "lore_title": titulo_lore,
        "url": class_info["url"],
        "icon_url": icon_url,
        "spells": feiticos,
    }


def _baixar_icone(scraper, url: str, destino: str) -> bool:
    if not url:
        return False
    if os.path.exists(destino) and os.path.getsize(destino) > 0:
        return True

    os.makedirs(os.path.dirname(destino), exist_ok=True)
    time.sleep(0.35)
    resp = scraper.get(url, timeout=15)
    resp.raise_for_status()
    tmp = destino + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(resp.content)
        os.replace(tmp, destino)
        return True
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def limpar_nomes_catalogos_locais() -> None:
    """Normaliza nomes de classes nos JSONs locais ja gerados sem precisar re-raspar."""
    if os.path.exists(CATALOG_JSON_PATH):
        with open(CATALOG_JSON_PATH, "r", encoding="utf-8") as f:
            catalogo = json.load(f)
        if isinstance(catalogo, dict):
            for info in catalogo.values():
                if isinstance(info, dict):
                    if info.get("classe") and info["classe"] != "Desconhecida":
                        info["classe"] = normalizar_classe(info["classe"])
                    if isinstance(info.get("classes_compartilhadas"), list):
                        info["classes_compartilhadas"] = sorted({
                            normalizar_classe(c) for c in info["classes_compartilhadas"]
                        })
            _salvar_json_atomico(CATALOG_JSON_PATH, catalogo)

    if os.path.exists(CLASSES_JSON_PATH):
        with open(CLASSES_JSON_PATH, "r", encoding="utf-8") as f:
            classes = json.load(f)
        if isinstance(classes, list):
            for item in classes:
                if isinstance(item, dict) and item.get("name"):
                    item["name"] = normalizar_classe(item["name"])
            _salvar_json_atomico(CLASSES_JSON_PATH, classes)


def sincronizar_classes_e_magias(baixar_icones: bool = True):
    scraper = cloudscraper.create_scraper(
        browser={"browser": "chrome", "platform": "windows", "desktop": True}
    )
    requisicoes = 0

    def buscar_html(url: str) -> str:
        nonlocal requisicoes
        if requisicoes:
            time.sleep(REQUEST_DELAY_SECONDS)
        requisicoes += 1
        resposta = scraper.get(url, timeout=15)
        resposta.raise_for_status()
        return resposta.text

    print("1. Buscando lista oficial de classes na Enciclopédia Wakfu...")
    html_index = buscar_html(CLASSES_INDEX_URL)
    classes_base = parse_classes_page(html_index)
    if not classes_base:
        raise RuntimeError("Nenhuma classe encontrada na página inicial da Enciclopédia.")
    print(f"   {len(classes_base)} classes encontradas.")

    classes_completas = []
    ocorrencias_magia: dict[str, list[dict]] = {}

    print("2. Coletando magias e ícones de cada classe...")
    for idx, c_info in enumerate(classes_base, start=1):
        print(f"   [{idx}/{len(classes_base)}] {c_info['name']}...")
        html_classe = buscar_html(c_info["url"])
        detalhes = parse_class_details(html_classe, c_info)

        if baixar_icones and detalhes["icon_url"]:
            nome_arquivo_cls = f"{_slugify(detalhes['name'])}.png"
            caminho_cls = os.path.join(CLASS_ICONS_DIR, nome_arquivo_cls)
            try:
                if _baixar_icone(scraper, detalhes["icon_url"], caminho_cls):
                    detalhes["icon_local"] = f"assets/classes/{nome_arquivo_cls}"
            except Exception as err:
                print(f"      Aviso: falha ao baixar ícone da classe {detalhes['name']}: {err}")

        for spell in detalhes["spells"]:
            if baixar_icones and spell["icon_url"]:
                prefixo_id = f"{spell['id']}_" if spell.get("id") else ""
                nome_arquivo_spell = f"{prefixo_id}{_slugify(spell['name'])}.png"
                caminho_spell = os.path.join(SPELL_ICONS_DIR, nome_arquivo_spell)
                try:
                    if _baixar_icone(scraper, spell["icon_url"], caminho_spell):
                        spell["icon_local"] = f"assets/spells/{nome_arquivo_spell}"
                except Exception as err:
                    print(f"      Aviso: falha ao baixar ícone de '{spell['name']}': {err}")

            ocorrencias_magia.setdefault(spell["name"], []).append({
                "classe": detalhes["name"],
                "spell_id": spell.get("id"),
                "icone_url": spell.get("icon_url", ""),
                "icone_local": spell.get("icon_local", ""),
            })

        classes_completas.append(detalhes)

    catalogo_existente: dict[str, dict] = {}
    if os.path.exists(CATALOG_JSON_PATH):
        try:
            with open(CATALOG_JSON_PATH, "r", encoding="utf-8") as f:
                dados_antigos = json.load(f)
                if isinstance(dados_antigos, dict):
                    catalogo_existente = dados_antigos
        except Exception:
            catalogo_existente = {}

    for nome_magia, entradas in ocorrencias_magia.items():
        classes_unicas = sorted({normalizar_classe(e["classe"]) for e in entradas})
        primeira = entradas[0]
        if len(classes_unicas) == 1:
            catalogo_existente[nome_magia] = {
                "classe": classes_unicas[0],
                "spell_id": primeira["spell_id"],
                "icone_url": primeira["icone_url"],
                "icone_local": primeira["icone_local"],
            }
        else:
            catalogo_existente[nome_magia] = {
                "classe": "Desconhecida",
                "classes_compartilhadas": classes_unicas,
                "spell_id": primeira["spell_id"],
                "icone_url": primeira["icone_url"],
                "icone_local": primeira["icone_local"],
            }

    catalogo_ordenado = dict(sorted(catalogo_existente.items(), key=lambda item: item[0].casefold()))
    _salvar_json_atomico(CATALOG_JSON_PATH, catalogo_ordenado)
    _salvar_json_atomico(CLASSES_JSON_PATH, classes_completas)

    total_magias = sum(len(c["spells"]) for c in classes_completas)
    print(f"Concluído: {len(classes_completas)} classes e {total_magias} feitiços sincronizados.")
    print(f" - Catálogo de detecção salvo em: '{CATALOG_JSON_PATH}'")
    print(f" - Estrutura completa das classes salva em: '{CLASSES_JSON_PATH}'")
    if baixar_icones:
        print(f" - Ícones das magias salvos em: '{SPELL_ICONS_DIR}'")


if __name__ == "__main__":
    if "--limpar" in sys.argv:
        limpar_nomes_catalogos_locais()
        print("Nomes das classes normalizados nos JSONs locais.")
    else:
        sincronizar_classes_e_magias(baixar_icones=True)