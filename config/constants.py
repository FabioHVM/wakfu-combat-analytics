import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS_DIR = os.path.join(ROOT_DIR, "assets")
ICONS_DIR = os.path.join(ASSETS_DIR, "icones")
SPELL_ICONS_DIR = os.path.join(ICONS_DIR, "magias")
CSS_DIR = os.path.join(ASSETS_DIR, "css")
DATA_DIR = os.path.join(ROOT_DIR, "data")
SERVIDORES_DISPONIVEIS = ("Ogrest",)
SERVIDORES_EM_BREVE = ("Rubilax", "Pandora")
MAX_PLAYERS_PER_TEAM = 6

CATALOG_JSON_PATH = os.path.join(DATA_DIR, "dados_wakfu.json")
BOSSES_JSON_PATH = os.path.join(DATA_DIR, "wakfu_bosses_pt.json")
DEFAULT_LOG_PATH = os.path.expandvars(r"%APPDATA%\zaap\gamesLogs\wakfu\logs\wakfu_chat.log")

CLASSES_WAKFU = {
    "Sram": "🗡️", "Iop": "⚔️", "Cra": "🏹", "Eniripsa": "💉", "Feca": "🛡️",
    "Sacrier": "🩸", "Pandawa": "🍺", "Xelor": "⏳", "Ecaflip": "🎲", "Osamodas": "🐉",
    "Sadida": "🌿", "Enutrof": "💰", "Huppermago": "✨", "Eliotrope": "🌀",
    "Zobal": "🎭", "Ladino": "💣", "Steamer": "⚙️", "Ouginak": "🐺",
    "Belefone": "🔮", "Desconhecida": "❓"
}

FEITICOS_BASE = {
    "Cleptosram": "Sram", "Sangria Mortal": "Sram", "Apunhalador": "Sram", "Execução": "Sram", "Perfídia": "Sram", "Eliminação Sangrenta": "Sram", "Ataque Letal": "Sram",
    "Antinatural": "Eniripsa", "Vivificação": "Eniripsa", "Fogo Guardião": "Eniripsa", "Reconstituição": "Eniripsa",
    "Revitalização": "Eniripsa", "Frasco Infectado": "Eniripsa", "Coli-mador": "Eniripsa", "Torpor": "Eniripsa", "Psicose": "Eniripsa", "Coney": "Eniripsa",
    "Ira de Iop": "Iop", "Super Soco": "Iop", "Salto": "Iop", "Espada Celeste": "Iop", "Fúria": "Iop",
    "Uppercut": "Iop", "Rajada": "Iop", "Espada de Iop": "Iop", "Ventania": "Iop", "Pancada": "Iop", "Sentença": "Iop", "Supersoco de Iop": "Iop", "Rachador": "Iop", "Carga": "Iop",
    "Feixe de Luz": "Huppermago", "Flecha de Luz": "Huppermago", "Ressonância": "Huppermago", "Fogo-fátuo": "Huppermago", "Coração de Luz": "Huppermago", "Luz da Alvorada": "Huppermago", "Orbes Brilhantes": "Huppermago", "Disco Luminescente": "Huppermago", "Aguaceiro": "Huppermago",
    "Punição": "Sacrier", "Fúria Sanguinária": "Sacrier", "Atração": "Sacrier", "Entalhe": "Sacrier", "Coração Sanguíneo": "Sacrier", "Fulgurância": "Sacrier", "Estilhaçar": "Sacrier",
    "Chicote": "Osamodas", "Invocação": "Osamodas", "Fúria Animal": "Osamodas", "Gobgob": "Osamodas", "Corvo Incendiário": "Osamodas",
    "Flecha Explosiva": "Cra", "Flecha Voraz": "Cra", "Baliza": "Cra", "Flecha Destrutiva": "Cra", "Tiro Preciso": "Cra", "Flecha Crivante": "Cra",
    "Armadura da Paz": "Feca", "Glifo": "Feca", "Bastion": "Feca", "Escudo Feca": "Feca",
    "Punição": "Sacrier", "Fúria Sanguinária": "Sacrier", "Atração": "Sacrier",
    "Tonel": "Pandawa", "Karcham": "Pandawa", "Chamrak": "Pandawa", "Explosão Leiteira": "Pandawa",
    "Ampulheta": "Xelor", "Ponteiro": "Xelor", "Sincro": "Xelor", "Devoção": "Xelor", "Sinistro": "Xelor", "Hidruilha": "Xelor", "Quadrante": "Xelor", "Regulador": "Xelor", "Roubo de Tempo": "Xelor",
    "Dado Rebatido": "Ecaflip", "Roleta": "Ecaflip", "Cara ou Coroa": "Ecaflip", "Miaw": "Ecaflip", "Dado Seis": "Ecaflip", "Jogar de Novo": "Ecaflip", "Craps": "Ecaflip", "All In": "Ecaflip", "Topkaj": "Ecaflip", "Dados Adulterados": "Ecaflip", "Tudo ou Nada": "Ecaflip", "Deus Ecaflip": "Ecaflip",
    "Portal": "Eliotrope", "Wakmeha": "Eliotrope", "Tempestade": "Eliotrope", "Cataclismo": "Eliotrope", "Pulsação": "Eliotrope", "Exaltação": "Eliotrope", "Turbilhão": "Eliotrope", "Incandescência": "Eliotrope", "Égide Ardente": "Eliotrope",
    "Presa": "Ouginak", "Mordida": "Ouginak", "Latido": "Ouginak",
    "Hidratada": "Sadida", "Arrepio Súbito": "Sadida", "Inchaço": "Sadida",
    "Ervas Daninhas": "Sadida", "Glutonaria": "Sadida", "Estripador Agitado": "Sadida",
    "Escudo e Entrega": "Sadida", "Proteção de Axe-Nôss": "Sadida", "Adubo": "Sadida",
    "Candela": "Belefone", "Furola": "Belefone", "Pirólise": "Belefone",
    "Aquilão": "Belefone", "Anima": "Belefone", "Zéfiro": "Belefone",
    "Chuvarada": "Belefone", "Laguna": "Belefone", "Hidrólise": "Belefone",
    "Istmo": "Belefone", "Canga": "Belefone", "Xilema": "Belefone",
    "Aurora": "Belefone", "Lúmen": "Belefone", "Nascens": "Belefone",
    "Drosera": "Belefone", "Domoko": "Belefone", "Gãodra": "Belefone",
}

INVOCACOES_CONHECIDAS = {
    "quadrante", "regulador", "engrenagem", "sinistro", "sincro", "hidruilha", "mostrador",
    "miaw", "gato", "árvore de arranhar", "duplo", "clone",
    "gobgob", "papatudo", "tofu", "javali", "prespic", "crackler", "esmagador", "dragão", "chafer", "tiwabbit", "cão",
    "bloqueadora", "louca", "sacrificada", "inflável", "poderosa", "gulosa", "árvore",
    "bomba", "megabomba", "bomba incendiária", "bomba d'água", "bomba de terra",
    "torreta", "microbot", "cybot", "motherfogger",
    "baliza", "baliza de fogo", "baliza de terra", "baliza de ar",
    "tonel", "bambu", "perfuratroz", "gelo", "monte de moedas",
    "coney", "frasco", "fogo-fátuo", "sombra", "armadilha", "estandarte"
}

INVOCACOES_SUBSTRINGS = [
    "quadrante", "regulador", "engrenagem", "sinistro", "sincro", "hidruilha",
    "miaw", "baliza", "bomba", "torreta", "boneca", "bloqueadora", "sacrificada",
    "inflável", "gobgob", "coney", "perfuratroz", "tonel", "mostrador", "fogo-fátuo", "duplo"
]

ENTIDADES_PVM_IGNORADAS = {
    "rolha de poço",
}

CHEFES_PVM_CONHECIDOS = {
    "spectrex, o atormentador",
    "abraknyde ancestral",
    "missiz frizz",
    "miss frizz",
}

MONSTROS_CONHECIDOS = {
    "tofuna", "ventritofu", "tofu bebê", "tofu real", "tofu",
    "mímiko doméstico", "mímiko doce",
    "spectrex, o atormentador", "musclaure", "shushapa", "ocushu",
    "freira", "tiwallieuw wabbit", "abraknyde ancestral", "zespadon",
    "guarda do norte", "rastreador do norte", "arqueiro do norte",
}

MONSTROS_SUBSTRINGS = (
    "tofu", "ventritofu", "mímiko",
    "spectrex", "musclaure", "shushapa", "ocushu",
    "abraknyde", "wabbit", "bawo", "komekom", "piu", "charcoso",
)

DEFAULT_MVP_WEIGHTS = {
    "dano": 0.8,
    "cura": 0.8,
    "armadura_aliado": 0.6,
    "armadura_sobrevivencia": 0.4,
    "cura_sobrevivencia": 0.4,
    "tanque": 0.5,
    "papm": 15.0,
    "res": 0.5,
}