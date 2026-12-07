import os
import json
from functools import lru_cache
from typing import Dict, Optional
from config.constants import (
    BOSSES_JSON_PATH, CATALOG_JSON_PATH, FEITICOS_BASE,
    INVOCACOES_CONHECIDAS, INVOCACOES_SUBSTRINGS,
    MONSTROS_CONHECIDOS, MONSTROS_SUBSTRINGS,
    ENTIDADES_PVM_IGNORADAS, CHEFES_PVM_CONHECIDOS,
)


@lru_cache(maxsize=1)
def carregar_catalogo_ankama() -> Dict[str, dict]:
    if os.path.exists(CATALOG_JSON_PATH):
        with open(CATALOG_JSON_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


@lru_cache(maxsize=1)
def carregar_nomes_chefes_catalogo() -> frozenset:
    if not os.path.exists(BOSSES_JSON_PATH):
        return frozenset()

    with open(BOSSES_JSON_PATH, "r", encoding="utf-8") as f:
        catalogo = json.load(f)

    if not isinstance(catalogo, list):
        raise ValueError(f"Catálogo de chefes inválido: {BOSSES_JSON_PATH}")

    nomes = set()
    for registro in catalogo:
        if not isinstance(registro, dict) or not isinstance(registro.get("name"), str):
            raise ValueError(f"Registro inválido no catálogo de chefes: {BOSSES_JSON_PATH}")
        nomes.add(registro["name"].strip().casefold())
    return frozenset(nomes)


def descobrir_classe_magia(nome_magia: str) -> Optional[str]:
    catalogo = carregar_catalogo_ankama()
    info = catalogo.get(nome_magia)
    if info and info.get("classe") and info["classe"] != "Desconhecida":
        return info["classe"]
    return FEITICOS_BASE.get(nome_magia)

def eh_invocacao(nome: str, donos_invocacoes: Dict[str, str]) -> bool:
    if nome in donos_invocacoes:
        return True
    nome_low = nome.lower().strip()
    if nome_low in INVOCACOES_CONHECIDAS:
        return True
    return any(p in nome_low for p in INVOCACOES_SUBSTRINGS)

def eh_monstro(nome: str, donos_monstros: Dict[str, str]) -> bool:
    if nome in donos_monstros:
        return True
    nome_low = nome.lower().strip()
    if nome_low in MONSTROS_CONHECIDOS:
        return True
    return any(p in nome_low for p in MONSTROS_SUBSTRINGS)

def eh_chefe_pvm(nome: str) -> bool:
    nome_low = nome.strip().casefold()
    if nome_low in ENTIDADES_PVM_IGNORADAS:
        return False
    if nome_low in CHEFES_PVM_CONHECIDOS or nome_low in carregar_nomes_chefes_catalogo():
        return True
    if "missiz frizz" in nome_low or "miss frizz" in nome_low:
        return True
    return ", o " in f" {nome_low}" or ", a " in f" {nome_low}"

def eh_monstro_comum(nome: str) -> bool:
    nome_low = nome.lower().strip()
    if nome_low in ENTIDADES_PVM_IGNORADAS:
        return True
    if eh_chefe_pvm(nome):
        return False
    if nome_low in MONSTROS_CONHECIDOS:
        return True
    return any(substr in nome_low for substr in MONSTROS_SUBSTRINGS)

def eh_monstro_ou_invocacao(nome: str, donos_invocacoes: Optional[Dict[str, str]] = None) -> bool:
    nome_low = nome.lower().strip()
    if donos_invocacoes and nome in donos_invocacoes:
        return True
    if nome_low in MONSTROS_CONHECIDOS:
        return True
    if eh_invocacao(nome, donos_invocacoes or {}):
        return True
    return any(substr in nome_low for substr in MONSTROS_SUBSTRINGS)


def times_padrao_pvm(participantes: list) -> Dict[str, str]:
    return {
        nome: (
            "Vermelho"
            if eh_chefe_pvm(nome) or eh_monstro_ou_invocacao(nome)
            else "Azul"
        )
        for nome in participantes
    }


def classificar_tipo_combate(classes_participantes: Dict[str, str], modo: Optional[str] = None) -> str:
    """
    Classifica PvP/PvM com prioridade para entidades conhecidas como
    monstros ou invocações antes de usar classes jogáveis. Quando o log
    informa o modo explicitamente, essa evidência prevalece sobre as classes.
    """
    participantes = {
        p: cls for p, cls in classes_participantes.items()
        if p != "Sistema" and cls != "Sistema"
    }
    if len(participantes) < 2:
        return "PvM"

    chefes_pvm = {p for p in participantes if eh_chefe_pvm(p)}
    if chefes_pvm:
        return "PvM"

    mobs_comuns = {p for p in participantes if eh_monstro_comum(p)}
    if mobs_comuns:
        return "Ignorado"

    modo_normalizado = (modo or "").strip().lower()
    if modo_normalizado == "pvp":
        return "PvP"
    if modo_normalizado == "pvm":
        return "PvM"

    entidades_pvm = {
        p for p in participantes
        if eh_monstro_ou_invocacao(p)
    }

    humanos = {
        p: cls for p, cls in participantes.items()
        if p not in entidades_pvm
    }

    classes_conhecidas = {
        cls for cls in humanos.values()
        if cls and cls != "Desconhecida"
    }

    if entidades_pvm:
        return "PvM"

    if len(humanos) == 2:
        return "PvP" if len(classes_conhecidas) >= 1 else "PvM"

    return "PvP" if len(classes_conhecidas) >= 2 else "PvM"

def normalizar_classe(classe: str) -> str:
    nome = (classe or "Desconhecida").strip()
    aliases = {
        "eliotrop": "Eliotrope",
        "kilorf": "Ouginak",
        "roublard": "Ladino",
        "sacrieur": "Sacrier",
        "huppermage": "Huppermago",
        "foggernaut": "Steamer",
        "masqueraider": "Zobal",
        "belefone": "Belefone",
    }
    chave = nome.lower()
    return aliases.get(chave, nome)


def inferir_classes_por_eventos(classes_participantes: Dict[str, str], eventos: list) -> Dict[str, str]:
    classes = {
        nome: (
            "Desconhecida"
            if eh_chefe_pvm(nome) or eh_monstro_ou_invocacao(nome)
            else normalizar_classe(str(classe or "Desconhecida"))
        )
        for nome, classe in classes_participantes.items()
    }
    for evento in eventos:
        atacante = str(evento.get("Atacante") or "").strip()
        magia = str(evento.get("Magia") or "").strip()
        if not atacante or eh_chefe_pvm(atacante) or eh_monstro_ou_invocacao(atacante):
            continue
        if classes.get(atacante, "Desconhecida") != "Desconhecida":
            continue
        classe = descobrir_classe_magia(magia)
        if classe:
            classes[atacante] = normalizar_classe(classe)
    return classes


def resolver_classe_para_nome(nome_personagem: str, classe_atual: str = "Desconhecida") -> str:
    classe_normalizada = normalizar_classe(classe_atual)
    if classe_normalizada != "Desconhecida":
        return classe_normalizada

    mapa_catalogo = carregar_catalogo_ankama()
    perfil = mapa_catalogo.get(nome_personagem)
    if isinstance(perfil, dict):
        return normalizar_classe(perfil.get("classe", "Desconhecida"))

    return "Desconhecida"