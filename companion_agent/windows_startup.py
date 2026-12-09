"""Integração nativa com Windows: inicialização automática e detecção do processo Wakfu."""

import ctypes
from ctypes import wintypes
import os
import sys
from typing import Tuple

RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_RUN_NAME = "WakfuCombatSync"


def _comando_inicializacao() -> str:
    if getattr(sys, "frozen", False):
        return f'"{os.path.abspath(sys.executable)}" --minimized'
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "agent_main.py"))
    return f'"{os.path.abspath(sys.executable)}" "{script}" --minimized'


def esta_iniciando_com_windows() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as chave:
            valor, _ = winreg.QueryValueEx(chave, APP_RUN_NAME)
            return bool(valor)
    except OSError:
        return False


def definir_iniciar_com_windows(ativar: bool) -> Tuple[bool, str]:
    if os.name != "nt":
        return False, "Disponível apenas no Windows."
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as chave:
            if ativar:
                winreg.SetValueEx(chave, APP_RUN_NAME, 0, winreg.REG_SZ, _comando_inicializacao())
            else:
                try:
                    winreg.DeleteValue(chave, APP_RUN_NAME)
                except FileNotFoundError:
                    pass
        return True, "Configuração de inicialização atualizada."
    except OSError as exc:
        return False, f"Não foi possível alterar o registro do Windows: {exc}"


def wakfu_esta_aberto() -> bool:
    """Detecta se o cliente do Wakfu está em execução no Windows (Ankama Launcher ou Steam)."""
    if os.name != "nt":
        return True

    # 1. Verifica processos via CreateToolhelp32Snapshot (wakfu.exe)
    TH32CS_SNAPPROCESS = 0x00000002

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    snapshot = ctypes.windll.kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot != -1:
        try:
            entry = PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
            if ctypes.windll.kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
                while True:
                    nome_exe = entry.szExeFile.lower()
                    if nome_exe == "wakfu.exe":
                        return True
                    if not ctypes.windll.kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                        break
        finally:
            ctypes.windll.kernel32.CloseHandle(snapshot)

    # 2. Fallback: cliente Java com janela titulada "WAKFU"
    encontrado = False
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd, _lparam):
        nonlocal encontrado
        if not ctypes.windll.user32.IsWindowVisible(hwnd):
            return True
        tamanho = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if tamanho > 0:
            buf = ctypes.create_unicode_buffer(tamanho + 1)
            ctypes.windll.user32.GetWindowTextW(hwnd, buf, tamanho + 1)
            titulo = buf.value.strip().upper()
            if titulo == "WAKFU" or titulo.startswith("WAKFU -"):
                encontrado = True
                return False
        return True

    try:
        ctypes.windll.user32.EnumWindows(WNDENUMPROC(_callback), 0)
    except Exception:
        pass

    return encontrado