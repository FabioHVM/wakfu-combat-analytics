import os
import re
import json
import unicodedata
from functools import lru_cache
from typing import Dict, Optional
from config.constants import (
    BOSSES_JSON_PATH, CATALOG_JSON_PATH, FEITICOS_BASE, MAX_PLAYERS_PER_TEAM,
    INVOCACOES_CONHECIDAS, INVOCACOES_SUBSTRINGS,
    MONSTROS_CONHECIDOS, MONSTROS_SUBSTRINGS,
    ENTIDADES_PVM_IGNORADAS, CHEFES_PVM_CONHECIDOS,
)

MONSTERS_JSON_PATH = os.path.join(os.path.dirname(BOSSES_JSON_PATH), "wakfu_monsters_pt.json")

FAIXAS_MODULADAS_WAKFU = (
    20, 35, 50, 65, 80, 95, 110, 125,
    140, 155, 170, 185, 200, 215, 230, 245,
)

_MOBS_COMUNS_BUILTIN = frozenset({
    "valili",
    "valili real",
    "valili agressivo",
    "porcolina",
    "kid porquito",
    "mímiko rúnico",
    "mimiko runico",
})

_COMPANHEIROS_CONHECIDOS = frozenset({
    "cavaleiro de astrub",
    "astrub knight",
    "chevalier d'astrub",
    "caballero de astrub",
    "lumino",
    "krosmoglob",
    "protoflex",
    "sombra",
    "shadow",
    "ombre",
    "skale",
    "hipólito",
    "hippolytus",
    "beelzebug",
    "pandawa",
    "trevor",
    "massacre",
    "gottfried",
    "chama",
    "flamme",
    "virgílio",
    "virgile",
    "krobax",
    "mallefisk",
    "ekrin",
    "cavaleiro nuvem",
    "cloud knight",
    "cavaleiro gota",
    "drop knight",
    "cavaleiro folha",
    "leaf knight",
    "cavaleiro chama",
    "flame knight",
    "cavaleiro trevas",
    "darkness knight",
})

_CLASSES_NAO_JOGAVEIS = frozenset({
    "",
    "desconhecida",
    "unknown",
    "mob",
    "chefe",
    "boss",
    "invocacao",
    "invocação",
    "npc",
})

_PADROES_CLASSES_CANONICAS = (
    (re.compile(r"\bbelefone\b"), "Belefone"),
    (re.compile(r"\beli帮?otrop(?:e)?\b|\beliotrop(?:e)?\b"), "Eliotrope"),
    (re.compile(r"\bouginak\b|\bkilorf\b"), "Ouginak"),
    (re.compile(r"\bladino\b|\broublard\b"), "Ladino"),
    (re.compile(r"\bsacri(?:er|eur)\b"), "Sacrier"),
    (re.compile(r"\bhuppermag(?:o|e)\b"), "Huppermago"),
    (re.compile(r"\bsteamer\b|\bfoggernaut\b"), "Steamer"),
    (re.compile(r"\bzobal\b|\bmasqueraider\b"), "Zobal"),
    (re.compile(r"\bfeca\b"), "Feca"),
    (re.compile(r"\bosamodas\b"), "Osamodas"),
    (re.compile(r"\benutrof\b"), "Enutrof"),
    (re.compile(r"\bsram\b"), "Sram"),
    (re.compile(r"\bxelor\b"), "Xelor"),
    (re.compile(r"\becaflip\b"), "Ecaflip"),
    (re.compile(r"\beniripsa\b"), "Eniripsa"),
    (re.compile(r"\biop\b"), "Iop"),
    (re.compile(r"\bcra\b"), "Cra"),
    (re.compile(r"\bsadida\b"), "Sadida"),
    (re.compile(r"\bpandawa\b"), "Pandawa"),
)


def calcular_faixa_modulada_por_nivel(nivel_texto: str) -> Optional[int]:
    """
    Converte o texto de nível do chefe (ex: 'Nív. 53 - 58' ou 'Nív. 203 - 208')
    na faixa modulada competitiva oficial do calabouço no Wakfu.
    """
    if not nivel_texto:
        return None
    numeros = [int(n) for n in re.findall(r"\d+", str(nivel_texto))]
    if not numeros:
        return None
    nivel_min = min(numeros)
    nivel_base_dg = max(20, nivel_min - 3)
    for faixa in FAIXAS_MODULADAS_WAKFU:
        if faixa >= nivel_base_dg:
            return faixa
    return FAIXAS_MODULADAS_WAKFU[-1]


@lru_cache(maxsize=1)
def carregar_catalogo_ankama() -> Dict[str, dict]:
    if os.path.exists(CATALOG_JSON_PATH):
        with open(CATALOG_JSON_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


@lru_cache(maxsize=4)
def _carregar_catalogo_chefes_por_caminho(caminho: str) -> Dict[str, dict]:
    if not os.path.exists(caminho):
        return {}

    with open(caminho, "r", encoding="utf-8") as f:
        catalogo = json.load(f)

    if not isinstance(catalogo, list):
        raise ValueError(f"Catálogo de chefes inválido: {caminho}")

    detalhes: Dict[str, dict] = {}
    for registro in catalogo:
        if not isinstance(registro, dict) or not isinstance(registro.get("name"), str):
            raise ValueError(f"Registro inválido no catálogo de chefes: {caminho}")
        nome_orig = registro["name"].strip()
        nome_key = nome_orig.casefold()
        familia = str(registro.get("family") or "").strip() or None
        faixa_modulada = calcular_faixa_modulada_por_nivel(str(registro.get("level") or ""))
        detalhes[nome_key] = {
            "boss_name": nome_orig,
            "dungeon_name": familia,
            "expected_modulated_level": faixa_modulada,
        }
    return detalhes


def carregar_catalogo_chefes_detalhado() -> Dict[str, dict]:
    return _carregar_catalogo_chefes_por_caminho(BOSSES_JSON_PATH)


def carregar_nomes_chefes_catalogo() -> frozenset:
    return frozenset(carregar_catalogo_chefes_detalhado().keys())


carregar_catalogo_chefes_detalhado.cache_clear = _carregar_catalogo_chefes_por_caminho.cache_clear
carregar_nomes_chefes_catalogo.cache_clear = _carregar_catalogo_chefes_por_caminho.cache_clear


def obter_info_calabouco_chefe(nome_chefe: str) -> Optional[dict]:
    if not nome_chefe:
        return None
    nome_low = nome_chefe.strip().casefold()
    catalogo = carregar_catalogo_chefes_detalhado()
    if nome_low in catalogo:
        return catalogo[nome_low]
    for key, info in catalogo.items():
        if key in nome_low or nome_low in key:
            return info
    return None


@lru_cache(maxsize=1)
def carregar_nomes_monstros_catalogo() -> frozenset:
    if not os.path.exists(MONSTERS_JSON_PATH):
        return frozenset()

    try:
        with open(MONSTERS_JSON_PATH, "r", encoding="utf-8") as f:
            catalogo = json.load(f)
    except Exception:
        return frozenset()

    if not isinstance(catalogo, list):
        return frozenset()

    nomes = set()
    for registro in catalogo:
        if isinstance(registro, dict) and isinstance(registro.get("name"), str):
            nome = registro["name"].strip().casefold()
            if nome:
                nomes.add(nome)
    return frozenset(nomes)


def descobrir_classe_magia(nome_magia: str) -> Optional[str]:
    catalogo = carregar_catalogo_ankama()
    info = catalogo.get(nome_magia)
    if info and info.get("classe") and info["classe"] != "Desconhecida":
        classe_norm = normalizar_classe(info["classe"])
        if classe_norm != "Desconhecida":
            return classe_norm
    classe_base = FEITICOS_BASE.get(nome_magia)
    return normalizar_classe(classe_base) if classe_base else None


def eh_companheiro(nome: str) -> bool:
    return nome.strip().casefold() in _COMPANHEIROS_CONHECIDOS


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
    nome_low = nome.strip().casefold()
    if (
        nome_low in MONSTROS_CONHECIDOS
        or nome_low in _MOBS_COMUNS_BUILTIN
        or nome_low in carregar_nomes_monstros_catalogo()
    ):
        return True
    return any(p in nome_low for p in MONSTROS_SUBSTRINGS)


def eh_chefe_pvm(nome: str) -> bool:
    nome_low = nome.strip().casefold()
    if nome_low in CHEFES_PVM_CONHECIDOS or nome_low in carregar_nomes_chefes_catalogo():
        return True
    if nome_low in ENTIDADES_PVM_IGNORADAS:
        return False
    if "missiz frizz" in nome_low or "miss frizz" in nome_low:
        return True
    return ", o " in f" {nome_low}" or ", a " in f" {nome_low}"


def eh_monstro_comum(nome: str) -> bool:
    nome_low = nome.strip().casefold()
    if eh_chefe_pvm(nome):
        return False
    if nome_low in ENTIDADES_PVM_IGNORADAS:
        return True
    if (
        nome_low in MONSTROS_CONHECIDOS
        or nome_low in _MOBS_COMUNS_BUILTIN
        or nome_low in carregar_nomes_monstros_catalogo()
    ):
        return True
    return any(substr in nome_low for substr in MONSTROS_SUBSTRINGS)


def eh_monstro_ou_invocacao(nome: str, donos_invocacoes: Optional[Dict[str, str]] = None) -> bool:
    nome_low = nome.strip().casefold()
    if donos_invocacoes and nome in donos_invocacoes:
        return True
    if (
        nome_low in MONSTROS_CONHECIDOS
        or nome_low in _MOBS_COMUNS_BUILTIN
        or nome_low in carregar_nomes_monstros_catalogo()
    ):
        return True
    if eh_invocacao(nome, donos_invocacoes or {}):
        return True
    return any(substr in nome_low for substr in MONSTROS_SUBSTRINGS)


def times_padrao_pvm(
    participantes: list,
    classes: Optional[Dict[str, str]] = None,
    eventos: Optional[list] = None,
) -> Dict[str, str]:
    """
    Em PvM, mantém no Azul apenas jogadores, companheiros ou aliados comprovados (máx. 6)
    e envia automaticamente todos os chefes e mobs não-jogadores para o Vermelho.
    """
    if classes is None:
        return {
            nome: (
                "Vermelho"
                if eh_chefe_pvm(nome) or eh_monstro_ou_invocacao(nome) or eh_monstro_comum(nome)
                else "Azul"
            )
            for nome in participantes
        }

    aliados: list[str] = []
    for nome in participantes:
        if len(aliados) >= MAX_PLAYERS_PER_TEAM:
            break
        if eh_chefe_pvm(nome) or eh_monstro_ou_invocacao(nome) or eh_monstro_comum(nome):
            continue
        classe_norm = str(classes.get(nome) or "Desconhecida").strip().casefold()
        if classe_norm not in _CLASSES_NAO_JOGAVEIS or eh_companheiro(nome):
            aliados.append(nome)

    if aliados and len(aliados) < MAX_PLAYERS_PER_TEAM and eventos:
        aliados_set = set(aliados)
        for nome in participantes:
            if len(aliados) >= MAX_PLAYERS_PER_TEAM:
                break
            if (
                nome in aliados_set
                or eh_chefe_pvm(nome)
                or eh_monstro_ou_invocacao(nome)
                or eh_monstro_comum(nome)
            ):
                continue
            recebeu_ou_deu_suporte = False
            atacou_aliado = False
            for ev in eventos:
                tipo = str(ev.get("Tipo") or "").casefold()
                ator = str(ev.get("Atacante") or "")
                alvo = str(ev.get("Alvo") or "")
                if tipo == "dano" and (
                    (ator == nome and alvo in aliados_set)
                    or (ator in aliados_set and alvo == nome)
                ):
                    atacou_aliado = True
                    break
                if tipo in {"cura", "armadura", "pa_pm_concedido"} and (
                    (ator == nome and alvo in aliados_set)
                    or (ator in aliados_set and alvo == nome)
                ):
                    recebeu_ou_deu_suporte = True
            if recebeu_ou_deu_suporte and not atacou_aliado:
                aliados.append(nome)
                aliados_set.add(nome)

    aliados_finais = set(aliados)
    return {
        nome: ("Azul" if nome in aliados_finais else "Vermelho")
        for nome in participantes
    }


def deduzir_vencedor_por_eliminacao(
    participantes: list,
    times: Dict[str, str],
    knockouts,
    winner_atual: Optional[str] = None,
) -> Optional[str]:
    """Confirma vitória quando 100% de uma equipe sofreu K.O./abandono e a outra sobreviveu."""
    if winner_atual in {"Azul", "Vermelho"}:
        return winner_atual
    if not knockouts:
        return winner_atual

    nocauteados = set(knockouts.keys()) if isinstance(knockouts, dict) else set(knockouts)
    if not nocauteados:
        return winner_atual

    azuis = [p for p in participantes if times.get(p) == "Azul"]
    vermelhos = [p for p in participantes if times.get(p) == "Vermelho"]
    if not azuis or not vermelhos:
        return winner_atual

    azuis_mortos = all(p in nocauteados for p in azuis)
    vermelhos_mortos = all(p in nocauteados for p in vermelhos)

    if vermelhos_mortos and not azuis_mortos:
        return "Azul"
    if azuis_mortos and not vermelhos_mortos:
        return "Vermelho"

    vermelhos_sao_pvm = all(
        eh_chefe_pvm(p) or eh_monstro_ou_invocacao(p) or eh_monstro_comum(p)
        for p in vermelhos
    )
    if vermelhos_sao_pvm and not azuis_mortos:
        vermelhos_nocauteados = sum(1 for p in vermelhos if p in nocauteados)
        if vermelhos_nocauteados >= max(1, len(vermelhos) - 1):
            return "Azul"

    return winner_atual


def classificar_tipo_combate(classes_participantes: Dict[str, str], modo: Optional[str] = None) -> str:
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
    if not nome:
        return "Desconhecida"
    sem_acento = (
        unicodedata.normalize("NFKD", nome)
        .encode("ascii", "ignore")
        .decode("ascii")
        .lower()
    )
    for padrao, canonica in _PADROES_CLASSES_CANONICAS:
        if padrao.search(sem_acento):
            return canonica
    return nome


def inferir_classes_por_eventos(classes_participantes: Dict[str, str], eventos: list) -> Dict[str, str]:
    classes = {
        nome: (
            "Desconhecida"
            if eh_chefe_pvm(nome) or eh_monstro_ou_invocacao(nome) or eh_monstro_comum(nome)
            else normalizar_classe(str(classe or "Desconhecida"))
        )
        for nome, classe in classes_participantes.items()
    }
    for evento in eventos:
        atacante = str(evento.get("Atacante") or "").strip()
        magia = str(evento.get("Magia") or "").strip()
        if (
            not atacante
            or eh_chefe_pvm(atacante)
            or eh_monstro_ou_invocacao(atacante)
            or eh_monstro_comum(atacante)
        ):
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