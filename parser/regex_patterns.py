import re

RE_BASE = re.compile(
    r"^\[?(\d{2}:\d{2}:\d{2})(?:,\d+)?\]?\s*(?:-\s*)?\[(?:Registro de Lutas|Information \(combat\)\s*|Información \(combate\)|Information \(combat\))\]\s(.*)$"
)
RE_JOGO_BASE = re.compile(
    r"^\[?(\d{2}:\d{2}:\d{2})(?:,\d+)?\]?\s*(?:-\s*)?\[(?:Registro de Jogo|Information \(game\)\s*|Información \(juego\)|Information \(jeu\))\]\s(.*)$"
)

# Padrões de modulação e estado competitivo ([Registro de Jogo])
RE_NIVEL_AJUSTADO = re.compile(
    r"^(.+?)\s+(?:agora está no nível ajustado|is now adjusted to level|está ahora en el nivel ajustado|est maintenant au niveau modulé)\s+(\d+)\s*$",
    re.IGNORECASE,
)
RE_NIVEL_REAL = re.compile(
    r"^(.+?)\s+(?:agora está em seu nível real|is now at their real level|está ahora en su nivel real|est maintenant à son niveau réel)\s+(\d+)\s*$",
    re.IGNORECASE,
)
RE_BAU_CALABOUCO = re.compile(
    r"^(?:Você pegou|You picked up|Has recogido|Vous avez ramassé)\s+\d+x\s+(?:Baú do Calabouço|Dungeon Chest|Cofre de mazmorra|Coffre de donjon)\s+(.+?)\s*\.?\s*$",
    re.IGNORECASE,
)
RE_SAIU_GRUPO = re.compile(
    r"^(.+?)\s+(?:saiu do grupo|left the group|ha abandonado el grupo|a quitté le groupe)\s*\.?\s*$",
    re.IGNORECASE,
)

# Padrões de combate ([Registro de Lutas])
RE_INVOCA = re.compile(r"^(.*?):\s+Invoca\s+(?:um|uma)\s+(.*)$")
RE_LANCA = re.compile(r"^(.*?)\s+lança\s+(.*?)\.(?:\s*\((Crítico)\))?$")
RE_DANO = re.compile(r"^(.*?):\s+-([\d\.]+)\s+PV\s+\((.*?)\)(?:\s+\((.*?)\))?(?:\s+\((.*?)\))?$")
RE_CURA = re.compile(r"^(.*?):\s+\+([\d\.]+)\s+PV(?:\s+\((.*?)\))?(?:\s+\((.*?)\))?(?:\s+\((.*?)\))?$")
RE_ARMADURA_GANHO = re.compile(
    r"^(.*?):\s+(?:\+|ganha\s+)([\d\.]+)\s+(?:de\s+)?Armadura(?:\s+\((.*?)\))?(?:\s+\((.*?)\))?$",
    re.IGNORECASE
)
RE_ARMADURA_DANO = re.compile(
    r"^(.*?):\s+-([\d\.]+)\s+(?:de\s+)?Armadura(?:\s+\((.*?)\))?(?:\s+\((.*?)\))?$",
    re.IGNORECASE
)
RE_RECURSO = re.compile(r"^(.*?):\s+(-?\d+)\s+(PA|PM|PW)(?:\s+\((.*?)\))?$")
RE_RESIST = re.compile(r"^(.*?):\s+(-?\d+)\s+Resistência elementar")
RE_APLICA_ESTADO = re.compile(r"^(.*?):\s+(Gangrena|Hemorragia|Hemofilia)\s+\(")
RE_KO = re.compile(
    r"^(.*?)\s+(?:foi nocauteado|abandonou a batalha|left the fight|ha abandonado el combate|a quitté le combat)!",
    re.IGNORECASE,
)