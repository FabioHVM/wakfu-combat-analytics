import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from services.class_detector import (
        FAIXAS_MODULADAS_WAKFU,
        calcular_faixa_modulada_por_nivel,
    )
except Exception:
    FAIXAS_MODULADAS_WAKFU = (20, 35, 50, 65, 80, 95, 110, 125, 140, 155, 170, 185, 200, 215, 230, 245)

    def calcular_faixa_modulada_por_nivel(nivel: int) -> int:
        for faixa in FAIXAS_MODULADAS_WAKFU:
            if nivel <= faixa:
                return faixa
        return FAIXAS_MODULADAS_WAKFU[-1]


BOSSES_SOURCE_PATH = ROOT_DIR / "data" / "wakfu_bosses_pt.json"
OUTPUT_PATH = ROOT_DIR / "config" / "dungeon_stasis_catalog.json"
BASE_URL = "https://www.wakfu.com"

VALID_CONTENT_TYPES = ("2_room", "3_room", "4_room", "3_player", "ultimate_boss")

# Multiplicadores exatos de % HP por tipo de conteúdo (1.00 = Estase 2 / Bestiário)
STASIS_HP_CURVES: dict[str, dict[int, float]] = {
    "2_room": {
        1: 0.70, 2: 1.00, 3: 1.60, 4: 2.40,
        5: 4.00, 6: 5.50, 7: 8.00, 8: 9.00, 9: 11.50, 10: 14.00,
    },
    "3_player": {
        1: 0.70, 2: 1.00, 3: 1.60, 4: 2.40,
        5: 4.00, 6: 5.50, 7: 8.00, 8: 9.00, 9: 11.50, 10: 14.00,
    },
    "3_room": {
        1: 0.70, 2: 1.00, 3: 1.40, 4: 2.10,
        5: 3.10, 6: 4.40, 7: 6.00, 8: 6.60, 9: 8.80, 10: 11.00,
    },
    "4_room": {
        1: 0.70, 2: 1.00, 3: 1.40, 4: 2.10,
        5: 3.10, 6: 4.40, 7: 6.00, 8: 6.60, 9: 8.80, 10: 11.00,
    },
    "ultimate_boss": {
        1: 0.70, 2: 1.00, 3: 1.60, 4: 2.40,
        5: 3.60, 6: 5.20, 7: 7.40, 8: 8.00, 9: 10.00, 10: 13.00,
    },
}

ULTIMATE_BOSSES_PT = {
    "excarnus",
    "milkar",
    "corvo negro",
    "magmog",
    "dragao-porco",
    "dragao porco",
    "garra de aco",
    "nogord, o alado",
    "nogord",
    "ogrest",
    "rushu",
    "sombra",
    "dark vlad",
    "sor'hon",
    "tal kasha",
    "conde trasgu",
    "conde harebourg",
    "erazal",
    "shadofang",
}

THREE_PLAYER_DUNGEONS_PT = {
    "papatudo celestial",
    "tofu celestial",
    "castelo de wagnar",
    "conde vampyro",
    "asa da embaixatriz",
    "embaixatriz",
    "fabrica mecanica",
    "megathon",
    "torre mineral",
    "fantomar",
    "tumba de pandala",
}

TWO_ROOM_DUNGEONS_PT = {
    "papatudo real",
    "calabouco dos papatudos",
    "tofu real",
    "calabouco dos tofus",
    "shin larva",
    "calabouco das larvas",
}


def _normalizar_texto(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", str(texto))
        if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


def inferir_tipo_conteudo(boss_name: str, dungeon_name: str = "") -> str:
    b_norm = _normalizar_texto(boss_name)
    d_norm = _normalizar_texto(dungeon_name)

    if b_norm in ULTIMATE_BOSSES_PT or d_norm in ULTIMATE_BOSSES_PT:
        return "ultimate_boss"
    if b_norm in THREE_PLAYER_DUNGEONS_PT or d_norm in THREE_PLAYER_DUNGEONS_PT:
        return "3_player"
    if b_norm in TWO_ROOM_DUNGEONS_PT or d_norm in TWO_ROOM_DUNGEONS_PT:
        return "2_room"
    return "3_room"


def calcular_faixas_estase(
    base_hp: int,
    content_type: str = "3_room",
    minimo_estase: int = 5,
) -> dict[str, int]:
    tipo = content_type if content_type in STASIS_HP_CURVES else "3_room"
    curva = STASIS_HP_CURVES[tipo]
    return {
        str(nivel): int(round(base_hp * mult))
        for nivel, mult in curva.items()
        if nivel >= minimo_estase
    }


def _extrair_primeiro_valor(registro: dict, chaves: tuple[str, ...], padrao: Any = None) -> Any:
    for chave in chaves:
        if chave in registro and registro[chave] not in (None, ""):
            return registro[chave]
    return padrao


def carregar_chefes_do_projeto(caminho: Path = BOSSES_SOURCE_PATH) -> list[dict]:
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de chefes não encontrado: {caminho}")

    dados_brutos = json.loads(caminho.read_text(encoding="utf-8"))
    itens_normalizados: list[dict] = []

    if isinstance(dados_brutos, dict):
        iteravel = []
        for chave, val in dados_brutos.items():
            if isinstance(val, dict):
                item = dict(val)
                item.setdefault("name", chave)
                iteravel.append(item)
            else:
                iteravel.append({"name": str(chave), "level": val})
    elif isinstance(dados_brutos, list):
        iteravel = [x for x in dados_brutos if isinstance(x, dict)]
    else:
        raise ValueError("Formato inesperado em data/wakfu_bosses_pt.json")

    vistos: set[str] = set()
    for reg in iteravel:
        boss_name = str(
            _extrair_primeiro_valor(reg, ("boss", "boss_name", "name", "nome", "title"), "")
        ).strip()
        if not boss_name:
            continue

        dungeon_name = str(
            _extrair_primeiro_valor(reg, ("dungeon", "dungeon_name", "calabouco", "zona"), "")
        ).strip()
        chave_catalogo = dungeon_name or boss_name

        if chave_catalogo in vistos:
            continue
        vistos.add(chave_catalogo)

        nivel_raw = _extrair_primeiro_valor(reg, ("level", "nivel", "lvl", "boss_level"), 0)
        try:
            boss_level = int(nivel_raw)
        except (TypeError, ValueError):
            boss_level = 0

        mod_raw = _extrair_primeiro_valor(reg, ("modulated_level", "faixa_modulada"), 0)
        try:
            modulated_level = int(mod_raw) if mod_raw else (
                calcular_faixa_modulada_por_nivel(boss_level) if boss_level > 0 else 20
            )
        except (TypeError, ValueError):
            modulated_level = 20

        hp_raw = _extrair_primeiro_valor(reg, ("base_hp", "hp", "pv", "life", "vida"), 0)
        try:
            base_hp = int(hp_raw) if hp_raw else 0
        except (TypeError, ValueError):
            base_hp = 0

        enc_id = _extrair_primeiro_valor(reg, ("encyclopedia_id", "monster_id", "id"), None)
        tipo_raw = str(_extrair_primeiro_valor(reg, ("content_type", "dungeon_type", "tipo"), "")).strip()
        content_type = tipo_raw if tipo_raw in VALID_CONTENT_TYPES else inferir_tipo_conteudo(boss_name, dungeon_name)

        itens_normalizados.append({
            "catalog_key": chave_catalogo,
            "dungeon": dungeon_name or boss_name,
            "boss": boss_name,
            "boss_level": boss_level,
            "modulated_level": modulated_level,
            "encyclopedia_id": enc_id,
            "content_type": content_type,
            "base_hp": base_hp,
        })

    return itens_normalizados


def _criar_sessao_http() -> requests.Session:
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
        "Referer": "https://www.wakfu.com/pt/mmorpg/enciclopedia/monstros",
    })
    return sess


def _extrair_hp_da_pagina_monstro(
    soup: BeautifulSoup,
    nivel_esperado: int,
    hp_minimo_valido: int,
) -> Optional[int]:
    """Lê o PV pelo ícone .ak-hp da ficha do monstro e valida o nível exibido."""
    # Valida o nível exibido no cabeçalho da ficha para descartar NPCs de missão
    bloco_nivel = soup.select_one(".ak-encyclo-detail-level")
    texto_nivel = bloco_nivel.get_text(" ", strip=True) if bloco_nivel else soup.get_text(" ", strip=True)
    niveis_encontrados = [int(n) for n in re.findall(r"N[ií]vel\s*[:\-]?\s*(\d+)", texto_nivel, flags=re.IGNORECASE)]
    if niveis_encontrados and nivel_esperado > 0:
        if all(abs(lvl - nivel_esperado) > 15 for lvl in niveis_encontrados):
            return None

    # 1. Busca direta pelo ícone oficial de PV (.ak-hp) na ficha de características
    for icone_hp in soup.select(".ak-hp"):
        container = icone_hp.find_parent(class_="ak-list-element") or icone_hp.parent
        if not container:
            continue
        titulo = container.select_one(".ak-title")
        texto_hp = titulo.get_text(" ", strip=True) if titulo else container.get_text(" ", strip=True)
        # Caso haja faixa (ex: "12 000 - 15 000"), pega o maior valor (nível máximo do chefe)
        partes_num = re.findall(r"\d[\d\s\.]*\d|\d+", texto_hp)
        valores = [int(re.sub(r"[^\d]", "", p)) for p in partes_num if re.sub(r"[^\d]", "", p)]
        for val in reversed(valores):
            if hp_minimo_valido <= val <= 5_000_000:
                return val

    return None


def buscar_pv_chefe_enciclopedia(
    sess: requests.Session,
    boss_name: str,
    boss_level: int,
    modulated_level: int,
    encyclopedia_id: Any = None,
) -> Optional[int]:
    nivel_esperado = boss_level if boss_level > 0 else modulated_level
    hp_minimo_valido = max(300, modulated_level * 20)
    alvo_norm = _normalizar_texto(boss_name)

    links_candidatos: list[str] = []
    if encyclopedia_id:
        links_candidatos.append(f"{BASE_URL}/pt/mmorpg/enciclopedia/monstros/{encyclopedia_id}-boss")

    search_url = f"{BASE_URL}/pt/mmorpg/enciclopedia/monstros?text={quote_plus(boss_name)}"
    try:
        resp_busca = sess.get(search_url, timeout=15)
        if resp_busca.status_code == 200:
            soup_busca = BeautifulSoup(resp_busca.text, "html.parser")
            for a in soup_busca.select("a[href*='/pt/mmorpg/enciclopedia/monstros/']"):
                href = a.get("href", "")
                if not re.search(r"/monstros/\d+-", href):
                    continue
                full_url = href if href.startswith("http") else f"{BASE_URL}{href}"
                nome_link = _normalizar_texto(a.get_text(" ", strip=True))
                if nome_link == alvo_norm and full_url not in links_candidatos:
                    links_candidatos.insert(0, full_url)
                elif alvo_norm in nome_link and full_url not in links_candidatos:
                    links_candidatos.append(full_url)

        for url_monstro in links_candidatos[:4]:
            time.sleep(0.5)
            resp_det = sess.get(url_monstro, timeout=15)
            if resp_det.status_code != 200:
                continue

            soup_det = BeautifulSoup(resp_det.text, "html.parser")
            h1 = soup_det.select_one("h1.ak-return-link, h1")
            if h1:
                titulo_pagina = _normalizar_texto(h1.get_text(" ", strip=True))
                if alvo_norm not in titulo_pagina and titulo_pagina not in alvo_norm:
                    continue

            hp = _extrair_hp_da_pagina_monstro(soup_det, nivel_esperado, hp_minimo_valido)
            if hp:
                return hp

        return None
    except Exception as exc:
        print(f"[ERRO] Falha ao consultar '{boss_name}': {exc}")
        return None


def carregar_catalogo_existente(caminho: Path = OUTPUT_PATH) -> dict:
    if not caminho.exists():
        return {}
    return json.loads(caminho.read_text(encoding="utf-8"))


def salvar_catalogo(catalogo: dict, caminho: Path = OUTPUT_PATH) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    ordenado = dict(
        sorted(
            catalogo.items(),
            key=lambda item: (item[1].get("modulated_level", 0), item[0]),
        )
    )
    caminho.write_text(
        json.dumps(ordenado, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def gerar_catalogo_completo(usar_scrape: bool = True, sobrescrever_calibrados: bool = False) -> dict:
    chefes = carregar_chefes_do_projeto()
    catalogo = carregar_catalogo_existente()
    sess = _criar_sessao_http() if usar_scrape else None

    total = len(chefes)
    encontrados = 0
    nao_encontrados: list[str] = []

    print(f"Processando {total} chefes de {BOSSES_SOURCE_PATH.name}...")

    for idx, item in enumerate(chefes, start=1):
        chave = item["catalog_key"]
        existente = catalogo.get(chave, {})

        tipo_existente = existente.get("content_type")
        content_type = tipo_existente if tipo_existente in VALID_CONTENT_TYPES else item["content_type"]

        if existente.get("calibrated_from_log") and not sobrescrever_calibrados:
            existente["content_type"] = content_type
            existente["stasis_hp"] = calcular_faixas_estase(
                existente.get("base_hp", 0), content_type, minimo_estase=5
            )
            continue

        base_hp = item["base_hp"]
        fonte = "wakfu_bosses_pt"

        if base_hp <= 0 and usar_scrape and sess is not None:
            hp_oficial = buscar_pv_chefe_enciclopedia(
                sess,
                item["boss"],
                item["boss_level"],
                item["modulated_level"],
                item.get("encyclopedia_id"),
            )
            if hp_oficial:
                base_hp = hp_oficial
                fonte = "encyclopedia_bestiary_100pct"
                encontrados += 1
                print(f"[{idx}/{total}] [OK] {chave} ({item['boss']}): PV 100% = {base_hp} ({content_type})")
            else:
                fonte = "pending_calibration"
                nao_encontrados.append(f"{item['boss']} (Nív. {item['boss_level']})")
                print(f"[{idx}/{total}] [PENDENTE] {chave} ({item['boss']})")
            time.sleep(0.4)
        elif base_hp <= 0:
            fonte = "pending_calibration"

        catalogo[chave] = {
            "dungeon": item["dungeon"],
            "boss": item["boss"],
            "boss_level": item["boss_level"],
            "modulated_level": item["modulated_level"],
            "content_type": content_type,
            "base_hp": base_hp,
            "source": fonte,
            "calibrated_from_log": False,
            "stasis_hp": calcular_faixas_estase(base_hp, content_type, minimo_estase=5) if base_hp > 0 else {},
        }

        if idx % 15 == 0:
            salvar_catalogo(catalogo)

    salvar_catalogo(catalogo)
    print(f"\n[RESUMO] {encontrados}/{total} chefes preenchidos com PV real (100%% = Estase 2) da Enciclopédia.")
    if nao_encontrados:
        print(f"[PENDENTES] {len(nao_encontrados)} chefes ficaram sem PV automático (use --calibrate-log quando jogar):")
        for nome in nao_encontrados[:20]:
            print(f"  - {nome}")
    return catalogo


def atualizar_tipo_calabouco(dungeon_name: str, content_type: str) -> None:
    if content_type not in VALID_CONTENT_TYPES:
        raise ValueError(f"Tipo inválido '{content_type}'. Escolha entre: {', '.join(VALID_CONTENT_TYPES)}")

    catalogo = carregar_catalogo_existente()
    if dungeon_name not in catalogo:
        raise KeyError(f"'{dungeon_name}' não encontrado em {OUTPUT_PATH}.")

    registro = catalogo[dungeon_name]
    registro["content_type"] = content_type
    base_hp = int(registro.get("base_hp") or 0)
    if base_hp > 0:
        registro["stasis_hp"] = calcular_faixas_estase(base_hp, content_type, minimo_estase=5)

    salvar_catalogo(catalogo)
    print(f"[ATUALIZADO] {dungeon_name} -> content_type='{content_type}' | Faixas recalculadas: {registro['stasis_hp']}")


def _ler_linhas_log(log_path: Path) -> list[str]:
    for enc in ("utf-8", "latin-1", "cp1252"):
        try:
            return log_path.read_text(encoding=enc).splitlines()
        except UnicodeDecodeError:
            continue
    return []


def calibrar_por_log(
    log_path: Path,
    dungeon_name: str,
    stasis_level: int,
    boss_name: Optional[str] = None,
    modulated_level: Optional[int] = None,
    content_type: Optional[str] = None,
) -> None:
    if stasis_level not in range(1, 11):
        raise ValueError(f"Nível de Estase inválido: {stasis_level}. Use de 1 a 10.")

    catalogo = carregar_catalogo_existente()
    info_atual = catalogo.get(dungeon_name, {})

    chefe = boss_name or info_atual.get("boss")
    if not chefe:
        raise ValueError(f"Chefe não informado para '{dungeon_name}'. Passe --boss \"Nome do Chefe\".")

    tipo = content_type or info_atual.get("content_type") or inferir_tipo_conteudo(chefe, dungeon_name)
    if tipo not in VALID_CONTENT_TYPES:
        raise ValueError(f"Tipo inválido '{tipo}'. Escolha entre: {', '.join(VALID_CONTENT_TYPES)}")

    nivel_mod = modulated_level or info_atual.get("modulated_level") or 0
    linhas = _ler_linhas_log(log_path)
    if not linhas:
        raise FileNotFoundError(f"Log vazio ou ilegível: {log_path}")

    combates: list[list[str]] = []
    bloco_atual: list[str] = []
    for linha in linhas:
        if "Turno 1" in linha and bloco_atual:
            combates.append(bloco_atual)
            bloco_atual = [linha]
        else:
            bloco_atual.append(linha)
    if bloco_atual:
        combates.append(bloco_atual)

    padrao_dano = re.compile(rf"\[Combate\]\s*{re.escape(chefe)}:\s*-([\d\.\s]+)\s*PV", re.IGNORECASE)
    padrao_cura = re.compile(rf"\[Combate\]\s*{re.escape(chefe)}:\s*\+([\d\.\s]+)\s*PV", re.IGNORECASE)
    padrao_ko = re.compile(
        rf"\[Combate\]\s*{re.escape(chefe)}\s+(?:está nocauteado|foi nocauteado|está fora de combate)",
        re.IGNORECASE,
    )

    pv_observado_final = 0
    for bloco in reversed(combates):
        dano_total = 0
        cura_total = 0
        teve_ko = False

        for linha in bloco:
            m_dano = padrao_dano.search(linha)
            if m_dano:
                dano_total += int(re.sub(r"[^\d]", "", m_dano.group(1)))
                continue

            m_cura = padrao_cura.search(linha)
            if m_cura:
                cura_total += int(re.sub(r"[^\d]", "", m_cura.group(1)))
                continue

            if padrao_ko.search(linha):
                teve_ko = True

        if teve_ko and dano_total > 0:
            pv_observado_final = max(0, dano_total - cura_total)
            break

    if pv_observado_final <= 0:
        raise RuntimeError(
            f"Não foi encontrada uma derrota de '{chefe}' com dano registrado em {log_path}."
        )

    mult = STASIS_HP_CURVES[tipo][stasis_level]
    base_hp_recalculado = int(round(pv_observado_final / mult))
    faixas = calcular_faixas_estase(base_hp_recalculado, tipo, minimo_estase=5)
    if stasis_level >= 5:
        faixas[str(stasis_level)] = pv_observado_final

    catalogo[dungeon_name] = {
        "dungeon": dungeon_name,
        "boss": chefe,
        "boss_level": info_atual.get("boss_level", nivel_mod),
        "modulated_level": nivel_mod,
        "content_type": tipo,
        "base_hp": base_hp_recalculado,
        "source": f"log_calibration_stasis_{stasis_level}",
        "calibrated_from_log": True,
        "stasis_hp": faixas,
    }
    salvar_catalogo(catalogo)
    print(
        f"[CALIBRADO] {dungeon_name} ({chefe}) | Tipo: {tipo} | Estase {stasis_level}: "
        f"{pv_observado_final} PV -> Base 100%: {base_hp_recalculado}"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Gerador e calibrador de PV de Chefes por Estase e Tipo de Calabouço"
    )
    parser.add_argument("--seed", action="store_true", help="Gera o JSON inicial sem scraping")
    parser.add_argument("--scrape", action="store_true", help="Busca PV (100%% = Estase 2) na Enciclopédia web")
    parser.add_argument("--force", action="store_true", help="Sobrescreve entradas já calibradas por log")
    parser.add_argument("--set-type", nargs=2, metavar=("DUNGEON", "TYPE"), help="Altera content_type (2_room, 3_room, 4_room, 3_player, ultimate_boss)")
    parser.add_argument("--calibrate-log", type=Path, help="Caminho para wakfu_chat.log para calibração")
    parser.add_argument("--dungeon", type=str, help="Nome do calabouço/chefe no catálogo")
    parser.add_argument("--boss", type=str, help="Nome do chefe (opcional se já existir no catálogo)")
    parser.add_argument("--level", type=int, help="Nível modulado do calabouço")
    parser.add_argument("--stasis", type=int, help="Nível de Estase jogado no log (1 a 10)")
    parser.add_argument("--type", type=str, help="Tipo de conteúdo para calibração")

    args = parser.parse_args()

    if args.set_type:
        atualizar_tipo_calabouco(args.set_type[0], args.set_type[1])
        return

    if args.calibrate_log:
        if not args.dungeon or not args.stasis:
            parser.error("--calibrate-log exige --dungeon e --stasis.")
        calibrar_por_log(
            log_path=args.calibrate_log,
            dungeon_name=args.dungeon,
            stasis_level=args.stasis,
            boss_name=args.boss,
            modulated_level=args.level,
            content_type=args.type,
        )
        return

    if args.scrape or args.seed:
        gerar_catalogo_completo(usar_scrape=args.scrape, sobrescrever_calibrados=args.force)
        print(f"Catálogo atualizado em {OUTPUT_PATH}")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
