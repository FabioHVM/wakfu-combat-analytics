import os
import json
import requests

# Sobe de scripts/ para wakfu_report/
PASTA_PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_ICONES = os.path.join(PASTA_PROJETO, "assets", "icones")
CAMINHO_JSON = os.path.join(PASTA_PROJETO, "data", "dados_wakfu.json")

os.makedirs(PASTA_ICONES, exist_ok=True)
os.makedirs(os.path.dirname(CAMINHO_JSON), exist_ok=True)

# Endpoint oficial de dados estáticos (Gamedata) do Wakfu
URL_CONFIG = "https://wakfu.cdn.ankama.com/gamedata/config.json"

def sincronizar_dados_ankama():
    print("Conectando à CDN oficial da Ankama...")
    resp_cfg = requests.get(URL_CONFIG, timeout=10)
    versao = resp_cfg.json().get("version")
    print(f"Versão atual do Wakfu detectada: {versao}")

    base_url = f"https://wakfu.cdn.ankama.com/gamedata/{versao}"

    # 1. Baixar lista de classes (breeds.json)
    breeds = requests.get(f"{base_url}/breeds.json", timeout=15).json()
    mapa_classes = {}
    for b in breeds:
        breed_id = b["definition"]["id"]
        nome_pt = b["title"]["pt"]
        mapa_classes[breed_id] = nome_pt

    # 2. Baixar todos os feitiços (spells.json) e vincular à classe
    spells = requests.get(f"{base_url}/spells.json", timeout=20).json()
    dicionario_feiticos = {}

    for s in spells:
        defn = s.get("definition", {})
        breed_id = defn.get("breedId")
        gfx_id = defn.get("gfxId")
        nome_pt = s.get("title", {}).get("pt")

        if nome_pt and breed_id in mapa_classes:
            dicionario_feiticos[nome_pt] = {
                "classe": mapa_classes[breed_id],
                "gfxId": gfx_id,
                "url_icone": f"https://static.ankama.com/wakfu/portal/game/spell/{gfx_id}.png"
            }

    # Salva o dicionário completo em wakfu_report/data/dados_wakfu.json
    with open(CAMINHO_JSON, "w", encoding="utf-8") as f:
        json.dump(dicionario_feiticos, f, ensure_ascii=False, indent=2)

    print(f"Sucesso! {len(dicionario_feiticos)} feitiços mapeados em '{CAMINHO_JSON}'.")

if __name__ == "__main__":
    sincronizar_dados_ankama()