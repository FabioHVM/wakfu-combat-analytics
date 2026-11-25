import os
import time
from typing import Callable, List, Optional

PREFIXOS_COMBATE = (
    "[Registro de Lutas]",
    "[Information (combat)]",
    "[Information (combat) ]",
    "[Información (combate)]",
)

GATILHOS_FIM_COMBATE = (
    "O combate terminou",
    "Fim do combate",
    "ganhou o combate",
    "perdeu o combate",
    "The fight is over",
    "End of fight",
    "Le combat est terminé",
    "Fin du combat",
    "El combate ha terminado",
    "Fin del combate",
)


def localizar_log_wakfu() -> Optional[str]:
    candidatos = [
        os.path.expandvars(r"%APPDATA%\zaap\gamesLogs\wakfu\logs\wakfu_chat.log"),
        os.path.expanduser("~/.config/zaap/gamesLogs/wakfu/logs/wakfu_chat.log"),
        os.path.expanduser("~/Library/Logs/zaap/wakfu/logs/wakfu_chat.log"),
    ]
    for caminho in candidatos:
        if os.path.exists(caminho):
            return caminho
    return None


def extrair_ultimo_combate_do_arquivo(caminho_log: str, max_linhas: int = 10000) -> List[str]:
    """Lê o final do arquivo e retorna as linhas do último combate encerrado."""
    if not caminho_log or not os.path.exists(caminho_log):
        return []

    try:
        with open(caminho_log, "r", encoding="utf-8", errors="ignore") as f:
            linhas = f.readlines()[-max_linhas:]
    except Exception:
        return []

    linhas_combate = [
        l.strip() for l in linhas
        if any(pref in l for pref in PREFIXOS_COMBATE)
    ]
    if not linhas_combate:
        return []

    # Encontra o índice do último encerramento de combate
    idx_fim = -1
    for i in range(len(linhas_combate) - 1, -1, -1):
        if any(g.lower() in linhas_combate[i].lower() for g in GATILHOS_FIM_COMBATE):
            idx_fim = i
            break

    if idx_fim == -1:
        return []

    # Recua quaisquer gatilhos consecutivos que pertençam ao mesmo encerramento
    idx_cursor = idx_fim
    while idx_cursor > 0 and any(g.lower() in linhas_combate[idx_cursor - 1].lower() for g in GATILHOS_FIM_COMBATE):
        idx_cursor -= 1

    # Volta até encontrar o encerramento da luta anterior (ou início do recorte)
    idx_inicio = 0
    for i in range(idx_cursor - 1, -1, -1):
        if any(g.lower() in linhas_combate[i].lower() for g in GATILHOS_FIM_COMBATE):
            idx_inicio = i + 1
            break

    bloco = linhas_combate[idx_inicio:idx_fim + 1]
    return bloco if len(bloco) >= 3 else []


class WakfuLogWatcher:
    def __init__(self, caminho_log: str, ao_finalizar_combate: Callable[[List[str]], None]):
        self.caminho_log = caminho_log
        self.ao_finalizar_combate = ao_finalizar_combate
        self.buffer_combate: List[str] = []
        self._rodando = False

    def iniciar(self):
        self._rodando = True
        posicao_atual = 0
        if os.path.exists(self.caminho_log):
            try:
                with open(self.caminho_log, "r", encoding="utf-8", errors="ignore") as f:
                    f.seek(0, os.SEEK_END)
                    posicao_atual = f.tell()
            except Exception:
                posicao_atual = 0

        while self._rodando:
            if not os.path.exists(self.caminho_log):
                time.sleep(2)
                continue

            try:
                with open(self.caminho_log, "r", encoding="utf-8", errors="ignore") as f:
                    f.seek(0, os.SEEK_END)
                    tamanho_real = f.tell()

                    if tamanho_real < posicao_atual:
                        posicao_atual = 0
                        self.buffer_combate.clear()

                    if tamanho_real > posicao_atual:
                        f.seek(posicao_atual)
                        novas_linhas = f.readlines()
                        if novas_linhas and not novas_linhas[-1].endswith("\n"):
                            linha_incompleta = novas_linhas.pop()
                            posicao_atual = f.tell() - len(linha_incompleta.encode("utf-8", errors="ignore"))
                        else:
                            posicao_atual = f.tell()

                        if novas_linhas:
                            self._processar_linhas(novas_linhas)
            except Exception:
                pass

            time.sleep(1.0)

    def parar(self):
        self._rodando = False

    def _processar_linhas(self, linhas: List[str]):
        for linha in linhas:
            if not any(pref in linha for pref in PREFIXOS_COMBATE):
                continue

            linha_limpa = linha.strip()
            self.buffer_combate.append(linha_limpa)

            if any(gatilho.lower() in linha_limpa.lower() for gatilho in GATILHOS_FIM_COMBATE):
                if len(self.buffer_combate) >= 3:
                    bloco_finalizado = list(self.buffer_combate)
                    self.buffer_combate.clear()
                    self.ao_finalizar_combate(bloco_finalizado)
                else:
                    self.buffer_combate.clear()