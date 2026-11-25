import os
import json
import requests

PASTA_PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAMINHO_SAIDA = os.path.join(PASTA_PROJETO, "data", "dados_wakfu.json")
CAMINHO_SAIDA_MOBS = os.path.join(PASTA_PROJETO, "data", "mobs_wakfu.json")
os.makedirs(os.path.dirname(CAMINHO_SAIDA), exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://www.wakfu.com/",
    "Origin": "https://www.wakfu.com"
}

BREED_IDS_OFICIAIS = {
    1: "Feca", 2: "Osamodas", 3: "Enutrof", 4: "Sram", 5: "Xelor",
    6: "Ecaflip", 7: "Eniripsa", 8: "Iop", 9: "Cra", 10: "Sadida",
    11: "Sacrier", 12: "Pandawa", 13: "Ladino", 14: "Zobal",
    15: "Ouginak", 16: "Steamer", 18: "Eliotrope", 19: "Huppermago"
}

def baixar_json_seguro(urls):
    if isinstance(urls, str):
        urls = [urls]
    for url in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=25)
            if resp.status_code == 200:
                return resp.json()
            print(f"   [Aviso] HTTP {resp.status_code} em {url}")
        except Exception as e:
            print(f"   [Aviso] Falha em {url}: {e}")
    return None

def sincronizar():
    print("1. Obtendo versão atual do Wakfu...")
    cfg = baixar_json_seguro([
        "https://wakfu.cdn.ankama.com/gamedata/config.json",
        "https://vertylo.github.io/wakassets/gamedata/config.json"
    ])
    versao = cfg.get("version") if isinstance(cfg, dict) else None
    print(f"   Versão detectada: {versao}")

    bases = []
    if versao:
        bases.append(f"https://wakfu.cdn.ankama.com/gamedata/{versao}")
        bases.append(f"https://vertylo.github.io/wakassets/gamedata/{versao}")
    bases.append("https://vertylo.github.io/wakassets/gamedata")

    print("2. Baixando catálogo de feitiços (spells.json)...")
    spells = baixar_json_seguro([f"{b}/spells.json" for b in bases])
    dicionario = {}

    if isinstance(spells, list):
        for s in spells:
            defn = s.get("definition", {})
            breed_id = defn.get("breedId")
            gfx_id = defn.get("gfxId")
            nome_pt = s.get("title", {}).get("pt")
            if nome_pt:
                dicionario[nome_pt.strip()] = {
                    "classe": BREED_IDS_OFICIAIS.get(breed_id, "Desconhecida"),
                    "gfxId": gfx_id,
                    "tipo": "spell"
                }

    print("3. Baixando catálogo de estados e passivas (states.json)...")
    states = baixar_json_seguro([f"{b}/states.json" for b in bases])
    if isinstance(states, list):
        for st_item in states:
            defn = st_item.get("definition", {})
            gfx_id = defn.get("gfxId")
            nome_pt = st_item.get("title", {}).get("pt")
            if nome_pt and nome_pt.strip() not in dicionario:
                dicionario[nome_pt.strip()] = {
                    "classe": "Desconhecida",
                    "gfxId": gfx_id,
                    "tipo": "state"
                }

    if dicionario:
        with open(CAMINHO_SAIDA, "w", encoding="utf-8") as f:
            json.dump(dicionario, f, ensure_ascii=False, indent=2)

    print("4. Baixando catálogo de monstros e chefes (monsters.json)...")
    monsters = baixar_json_seguro([f"{b}/monsters.json" for b in bases])
    dicionario_mobs = {}

    if isinstance(monsters, list):
        for m in monsters:
            defn = m.get("definition", {})
            gfx_id = defn.get("gfxId")
            nome_pt = m.get("title", {}).get("pt")
            if nome_pt and gfx_id:
                dicionario_mobs[nome_pt.strip()] = {"gfxId": gfx_id}

    if dicionario_mobs:
        with open(CAMINHO_SAIDA_MOBS, "w", encoding="utf-8") as f:
            json.dump(dicionario_mobs, f, ensure_ascii=False, indent=2)

    print(f"\nResultado final: {len(dicionario)} magias/estados e {len(dicionario_mobs)} monstros catalogados!")

if __name__ == "__main__":
    sincronizar()