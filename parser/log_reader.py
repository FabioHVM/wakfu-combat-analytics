import os
from typing import List


LOG_DEMO_EXEMPLO = """19:10:01,000 - [Registro de Lutas] Daarc lança Punhalada.
19:10:01,120 - [Registro de Lutas] Kaelen: -2.450 PV (Ar)
19:10:02,050 - [Registro de Lutas] Daarc lança Engano.
19:10:02,180 - [Registro de Lutas] Kaelen: -1.890 PV (Água)
19:10:03,000 - [Registro de Lutas] 12 segundos adiados para o turno seguinte.
19:10:05,100 - [Registro de Lutas] Kaelen lança Escudo Feca.
19:10:05,210 - [Registro de Lutas] Kaelen: +1.600 Armadura
19:10:06,400 - [Registro de Lutas] Kaelen lança Ataque Natural.
19:10:06,520 - [Registro de Lutas] Daarc: -1.420 PV (Fogo)
19:10:07,000 - [Registro de Lutas] 15 segundos adiados para o turno seguinte.
19:10:09,300 - [Registro de Lutas] Daarc lança Execução. (Crítico)
19:10:09,410 - [Registro de Lutas] Kaelen: -1.600 Armadura
19:10:09,450 - [Registro de Lutas] Kaelen: -4.980 PV (Ar)
19:10:09,500 - [Registro de Lutas] Kaelen foi nocauteado!
19:10:10,000 - [Registro de Lutas] O combate terminou."""


def ler_ultimas_linhas_log(caminho_arquivo: str, max_linhas: int = 4000) -> List[str]:
    if not caminho_arquivo or not os.path.exists(caminho_arquivo):
        return []
    with open(caminho_arquivo, "r", encoding="utf-8", errors="ignore") as f:
        linhas = f.readlines()
    return linhas[-max_linhas:]


def ler_linhas_de_upload(uploaded_file, max_linhas: int = 4000) -> List[str]:
    if uploaded_file is None:
        return []
    conteudo = uploaded_file.getvalue().decode("utf-8", errors="ignore")
    return conteudo.splitlines()[-max_linhas:]


def obter_linhas_demo() -> List[str]:
    return LOG_DEMO_EXEMPLO.splitlines()