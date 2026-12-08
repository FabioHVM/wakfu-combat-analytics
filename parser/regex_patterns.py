import re

RE_BASE = re.compile(
    r"^\[?(\d{2}:\d{2}:\d{2})(?:,\d+)?\]?\s*(?:-\s*)?\[(?:Registro de Lutas|Information \(combat\)\s*|Información \(combate\))\]\s(.*)$"
)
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