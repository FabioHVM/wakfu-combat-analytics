import ctypes
import os
import socket
import sys
import threading
from typing import Any
import webbrowser

if not getattr(sys, "frozen", False):
    raiz_projeto = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if raiz_projeto not in sys.path:
        sys.path.insert(0, raiz_projeto)

import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageDraw, ImageTk
import pystray

from api_client import MIN_NICKNAME_LEN, SupabaseAgentClient
from app_updater import APP_VERSION, verificar_atualizacao_github
from config.constants import SERVIDORES_DISPONIVEIS
from log_watcher import (
    WakfuLogWatcher,
    localizar_log_wakfu,
    salvar_caminho_log,
)
from windows_startup import (
    definir_iniciar_com_windows,
    esta_iniciando_com_windows,
)

PORTA_INSTANCIA_UNICA = 47631


def caminho_recurso(caminho_relativo: str) -> str:
    raiz = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(__file__)))
    return os.path.join(raiz, caminho_relativo)


def tentar_iniciar_servidor_instancia() -> socket.socket | None:
    servidor = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != "nt":
        servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        servidor.bind(("127.0.0.1", PORTA_INSTANCIA_UNICA))
        servidor.listen(5)
        return servidor
    except OSError:
        servidor.close()
        return None


def notificar_instancia_existente() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORTA_INSTANCIA_UNICA), timeout=2.0) as cliente:
            cliente.sendall(b"SHOW")
        return True
    except OSError:
        return False


def exibir_aviso_instancia_unica() -> None:
    root_temp = tk.Tk()
    root_temp.withdraw()
    messagebox.showwarning(
        "Wakfu Combat Sync",
        "Já existe uma instância do Wakfu Combat Sync aberta.",
        parent=root_temp,
    )
    root_temp.destroy()


def _personagem_ativo(sessao: dict) -> dict | None:
    personagens = sessao.get("personagens")
    if not isinstance(personagens, list):
        return None
    validos = [
        p for p in personagens
        if isinstance(p, dict) and p.get("nome") and p.get("classe")
    ]
    if not validos:
        return None

    marcado_ativo = next((
        p for p in validos
        if any(p.get(chave) is True for chave in ("ativo", "active", "is_active"))
    ), None)
    if marcado_ativo:
        return marcado_ativo

    nickname = str(sessao.get("nickname_wakfu") or "").strip().casefold()
    correspondente = next((
        p for p in validos
        if str(p.get("nome", "")).strip().casefold() == nickname
    ), None)
    return correspondente or validos[0]


def _caminho_icone_personagem(sessao: dict) -> str | None:
    personagem = _personagem_ativo(sessao)
    if not personagem:
        return None

    classe = "".join(c for c in str(personagem.get("classe", "")).casefold() if c.isalnum())
    arquivos_por_classe = {
        "cra": "cra", "ecaflip": "ecaflip", "eliotrope": "eliotrop", "eliotrop": "eliotrop",
        "eniripsa": "eniripsa", "enutrof": "enutrof", "feca": "feca",
        "huppermage": "huppermago", "huppermago": "huppermago", "iop": "iop",
        "ouginak": "kilorf", "kilorf": "kilorf", "roublard": "ladino", "ladino": "ladino",
        "osamodas": "osamodas", "pandawa": "pandawa", "sacrier": "sacrier", "sacrieur": "sacrier",
        "sadida": "sadida", "sram": "sram", "foggernaut": "steamer", "steamer": "steamer",
        "xelor": "xelor", "masqueraider": "zobal", "zobal": "zobal",
    }
    nome_icone = arquivos_por_classe.get(classe)
    if not nome_icone:
        return None
    caminho = caminho_recurso(os.path.join("assets", "icones", f"{nome_icone}.png"))
    return caminho if os.path.isfile(caminho) else None


def criar_icone_bandeja() -> Image.Image:
    caminho_icone = caminho_recurso(os.path.join("assets", "icones", "iop.png"))
    if os.path.isfile(caminho_icone):
        try:
            return Image.open(caminho_icone).convert("RGBA").resize((64, 64))
        except OSError:
            pass
    img = Image.new("RGBA", (64, 64), (10, 20, 40, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, 60, 60), outline=(200, 170, 110, 255), width=4)
    draw.polygon([(32, 12), (46, 32), (32, 52), (18, 32)], fill=(10, 200, 185, 255))
    return img


class WakfuCompanionApp:
    def __init__(self, ipc_socket: socket.socket | None = None, iniciar_minimizado: bool = False):
        self.ipc_socket = ipc_socket
        self.iniciar_minimizado = iniciar_minimizado
        self._aviso_instancia_aberto = False
        self.client = SupabaseAgentClient()
        self.personagens_cadastro = []
        self.watcher: WakfuLogWatcher | None = None
        self.watcher_thread: threading.Thread | None = None
        self.tray_icon: Any = None
        self.caminho_log = localizar_log_wakfu() or ""
        if self.caminho_log:
            salvar_caminho_log(self.caminho_log)
        self.partidas_enviadas = 0
        self.partidas_ignoradas = 0
        self.partidas_processadas = 0
        self._sync_personagens_em_andamento = False
        self._wakfu_detectado = False
        self._info_atualizacao: dict | None = None

        self.root = tk.Tk()
        self.root.title(f"Wakfu Combat Report — Sync Agent v{APP_VERSION}")
        self.root.geometry("420x580")
        self.root.minsize(420, 520)
        self.root.resizable(False, True)
        self.root.configure(bg="#010A13")
        self.root.protocol("WM_DELETE_WINDOW", self.minimizar_para_bandeja)

        self.var_iniciar_windows = tk.BooleanVar(value=esta_iniciando_com_windows())

        self._iniciar_escuta_instancia()
        self._construir_interface()
        self._iniciar_bandeja()
        self._checar_atualizacoes_em_segundo_plano()

        if self.client.session_data:
            self.client.renovar_token()
            self._mostrar_tela_conectado()
            self._iniciar_monitoramento()
            if self.iniciar_minimizado:
                self.root.withdraw()
        else:
            self._mostrar_tela_login()

    def _iniciar_escuta_instancia(self):
        if not self.ipc_socket:
            return

        def _escutar():
            while True:
                try:
                    conn, _ = self.ipc_socket.accept()
                except OSError:
                    break
                with conn:
                    try:
                        comando = conn.recv(64).strip()
                    except OSError:
                        comando = b""
                    if comando == b"SHOW":
                        self.root.after(0, self._ativar_instancia_existente)

        threading.Thread(target=_escutar, daemon=True).start()

    def _trazer_janela_para_frente(self):
        self.root.deiconify()
        self.root.state("normal")
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.focus_force()

        if os.name == "nt":
            try:
                hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
                ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                ctypes.windll.user32.SetForegroundWindow(hwnd)
            except Exception:
                pass

        self.root.after(250, lambda: self.root.attributes("-topmost", False))

    def _ativar_instancia_existente(self):
        self._trazer_janela_para_frente()
        if self._aviso_instancia_aberto:
            return
        self._aviso_instancia_aberto = True
        try:
            messagebox.showinfo(
                "Wakfu Combat Sync",
                "Já existe uma instância do Wakfu Combat Sync aberta.",
                parent=self.root,
            )
        finally:
            self._aviso_instancia_aberto = False

    def _construir_interface(self):
        header = tk.Frame(self.root, bg="#0A1428", height=64)
        header.pack(fill="x")
        tk.Label(
            header, text=f"⚔️ WAKFU COMBAT SYNC  v{APP_VERSION}", font=("Segoe UI", 13, "bold"),
            fg="#C8AA6E", bg="#0A1428"
        ).pack(pady=(12, 0))
        tk.Label(
            header, text="Sincronização Automática em Segundo Plano", font=("Segoe UI", 9),
            fg="#A09B8C", bg="#0A1428"
        ).pack(pady=(0, 10))

        self.banner_update = tk.Frame(self.root, bg="#173836", padx=12, pady=7)
        self.lbl_update = tk.Label(
            self.banner_update,
            text="",
            font=("Segoe UI", 8, "bold"),
            fg="#0AC8B9",
            bg="#173836",
            anchor="w",
            justify="left",
            wraplength=285,
        )
        self.lbl_update.pack(side="left", fill="x", expand=True)
        self.btn_update = tk.Button(
            self.banner_update,
            text="Baixar",
            font=("Segoe UI", 8, "bold"),
            bg="#0AC8B9",
            fg="#010A13",
            relief="flat",
            cursor="hand2",
            padx=10,
            command=self._abrir_link_atualizacao,
        )
        self.btn_update.pack(side="right", padx=(6, 0))

        self.container = tk.Frame(self.root, bg="#010A13", padx=24, pady=14)
        self.container.pack(fill="both", expand=True)

    def _checar_atualizacoes_em_segundo_plano(self):
        def _worker():
            info = verificar_atualizacao_github()
            if info:
                try:
                    self.root.after(0, lambda: self._exibir_aviso_atualizacao(info))
                except RuntimeError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()

    def _exibir_aviso_atualizacao(self, info: dict):
        self._info_atualizacao = info
        texto = f"🆕 Nova versão v{info['versao']} disponível!"
        if info.get("resumo"):
            texto += f"\n{info['resumo']}"
        self.lbl_update.config(text=texto)
        self.banner_update.pack(fill="x", before=self.container)

        if self.tray_icon:
            try:
                self.tray_icon.notify(
                    f"Versão v{info['versao']} disponível. Abra o painel para baixar.",
                    "Wakfu Combat Sync — Atualização",
                )
            except Exception:
                pass

    def _abrir_link_atualizacao(self):
        if self._info_atualizacao and self._info_atualizacao.get("url"):
            webbrowser.open(self._info_atualizacao["url"])

    def _limpar_container(self):
        for widget in self.container.winfo_children():
            widget.destroy()

    def _criar_campo_texto(self, rotulo: str, *, show: str = "", pad_bottom: int = 8) -> tk.Entry:
        tk.Label(self.container, text=rotulo, fg="#F0E6D2", bg="#010A13", anchor="w").pack(fill="x")
        entry = tk.Entry(
            self.container,
            show=show,
            font=("Segoe UI", 10),
            bg="#091428",
            fg="#F0E6D2",
            insertbackground="#F0E6D2",
        )
        entry.pack(fill="x", pady=(3, pad_bottom), ipady=4)
        return entry

    def _mostrar_tela_login(self):
        self._limpar_container()
        self.root.geometry("420x500")
        self.entry_email = self._criar_campo_texto("E-mail da conta:", pad_bottom=12)
        self.entry_senha = self._criar_campo_texto("Senha:", show="*", pad_bottom=18)

        tk.Button(
            self.container, text="🔐 Conectar e Iniciar Sync", font=("Segoe UI", 10, "bold"),
            bg="#0AC8B9", fg="#010A13", activebackground="#09B3A5", relief="flat",
            cursor="hand2", command=self._acao_login
        ).pack(fill="x", ipady=7)

        tk.Button(
            self.container, text="Criar conta",
            font=("Segoe UI", 9), bg="#1E2328", fg="#F0E6D2", relief="flat",
            command=self._mostrar_tela_cadastro
        ).pack(fill="x", pady=(8, 0), ipady=5)

        tk.Label(
            self.container,
            text="Use a mesma conta no painel web para consultar seu histórico de combates. "
                 "As lutas enviadas pelo agente são processadas automaticamente.",
            font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13", wraplength=360
        ).pack(pady=(14, 0))

    def _mostrar_tela_cadastro(self):
        self._limpar_container()
        self.root.geometry("420x610")
        self.personagens_cadastro = []

        tk.Label(
            self.container, text="Criar conta TikTatics (Wakfu Combat Sync)",
            font=("Segoe UI", 11, "bold"), fg="#C8AA6E", bg="#010A13", anchor="w"
        ).pack(fill="x", pady=(0, 10))

        self.entry_cadastro_nickname = self._criar_campo_texto("Nickname da conta TikTatics (único):")
        self.entry_cadastro_ankama = self._criar_campo_texto("Conta Ankama (obrigatório, ex. Nome#1234):", pad_bottom=6)

        tk.Button(
            self.container, text="Buscar personagens na Ankama (opcional)",
            font=("Segoe UI", 9), bg="#1E2328", fg="#F0E6D2", relief="flat",
            command=self._acao_buscar_personagens_cadastro
        ).pack(fill="x", pady=(0, 4), ipady=4)

        self.label_cadastro_busca = tk.Label(
            self.container,
            text="Você pode buscar seus personagens agora ou sincronizá-los após entrar.",
            font=("Segoe UI", 8), fg="#A09B8C", bg="#010A13", wraplength=360, justify="left"
        )
        self.label_cadastro_busca.pack(fill="x", pady=(0, 8))

        tk.Label(
            self.container, text=f"Servidor: {SERVIDORES_DISPONIVEIS[0]}",
            fg="#F0E6D2", bg="#010A13", anchor="w"
        ).pack(fill="x", pady=(0, 8))

        self.entry_cadastro_email = self._criar_campo_texto("E-mail:")
        self.entry_cadastro_senha = self._criar_campo_texto("Senha (mínimo 6 caracteres):", show="*", pad_bottom=12)

        self.btn_criar_conta = tk.Button(
            self.container, text="Criar conta e conectar",
            font=("Segoe UI", 10, "bold"), bg="#0AC8B9", fg="#010A13", relief="flat",
            command=self._acao_cadastro
        )
        self.btn_criar_conta.pack(fill="x", ipady=6)

        tk.Button(
            self.container, text="Voltar para entrar",
            font=("Segoe UI", 9), bg="#1E2328", fg="#F0E6D2", relief="flat",
            command=self._mostrar_tela_login
        ).pack(fill="x", pady=(8, 0), ipady=4)

        tk.Label(
            self.container,
            text="Partidas rankeadas sincronizadas participam do ranking público. "
                 "Você pode ocultar sua Tag Ankama a qualquer momento no painel web.",
            font=("Segoe UI", 8), fg="#A09B8C", bg="#010A13", wraplength=360
        ).pack(pady=(10, 0))

    def _acao_cadastro(self):
        nickname = self.entry_cadastro_nickname.get().strip()
        email = self.entry_cadastro_email.get().strip()
        senha = self.entry_cadastro_senha.get()
        ankama_tag = self.entry_cadastro_ankama.get().strip()
        servidor = SERVIDORES_DISPONIVEIS[0]

        if not nickname or not email or not senha or not ankama_tag:
            messagebox.showwarning("Cadastro", "Preencha nickname, Conta Ankama, e-mail e senha.")
            return
        if len(nickname) < MIN_NICKNAME_LEN:
            messagebox.showwarning("Cadastro", f"O nickname deve ter pelo menos {MIN_NICKNAME_LEN} caracteres.")
            return
        if "#" not in ankama_tag:
            messagebox.showwarning("Cadastro", "Informe uma Conta Ankama válida no formato Conta#1234.")
            return
        if len(senha) < 6:
            messagebox.showwarning("Cadastro", "A senha deve ter pelo menos 6 caracteres.")
            return

        self.btn_criar_conta.config(state="disabled", text="Verificando e criando conta...")
        self.root.update_idletasks()
        try:
            ok, mensagem = self.client.registrar_conta(
                email, senha, nickname, servidor, ankama_tag, self.personagens_cadastro
            )
        finally:
            if hasattr(self, "btn_criar_conta") and self.btn_criar_conta.winfo_exists():
                self.btn_criar_conta.config(state="normal", text="Criar conta e conectar")

        if not ok:
            messagebox.showerror("Não foi possível criar a conta", mensagem)
            return
        if self.client.session_data:
            self._mostrar_tela_conectado()
            self._iniciar_monitoramento()
            self._atualizar_labels_status(mensagem)
            return

        messagebox.showinfo("Cadastro criado", mensagem)
        self._mostrar_tela_login()
        self.entry_email.insert(0, email)

    def _acao_buscar_personagens_cadastro(self):
        ankama_tag = self.entry_cadastro_ankama.get().strip()
        if not ankama_tag or "#" not in ankama_tag:
            messagebox.showwarning("Conta Ankama", "Informe a tag no formato Nome#1234.")
            return

        self.label_cadastro_busca.config(text="Consultando o perfil público da Ankama...")
        self.root.update_idletasks()
        ok, mensagem, personagens = self.client.buscar_personagens_ankama(
            ankama_tag, SERVIDORES_DISPONIVEIS[0]
        )
        self.personagens_cadastro = personagens if ok else []
        if ok:
            nomes = ", ".join(p["nome"] for p in personagens)
            texto = f"{mensagem}\n{nomes}"
            cor = "#0AC8B9"
        else:
            texto = f"{mensagem}\nVocê ainda pode criar a conta sem personagens vinculados."
            cor = "#E6B84A"
        self.label_cadastro_busca.config(text=texto, fg=cor)

    def _acao_login(self):
        email = self.entry_email.get()
        senha = self.entry_senha.get()
        if not email or not senha:
            messagebox.showwarning("Aviso", "Preencha e-mail e senha.")
            return
        ok, msg = self.client.login(email, senha)
        if ok:
            self._mostrar_tela_conectado()
            self._iniciar_monitoramento()
        else:
            messagebox.showerror("Erro no Login", msg)

    def _agendar_sync_personagens_diaria(self):
        sessao = self.client.session_data or {}
        if sessao.get("ankama_tag") and self.client.precisa_sincronizar_personagens_hoje():
            self._iniciar_sync_personagens(automatica=True)

    def _iniciar_sync_personagens(self, automatica: bool = False):
        if self._sync_personagens_em_andamento:
            return
        self._sync_personagens_em_andamento = True
        if hasattr(self, "btn_sync_personagens"):
            self.btn_sync_personagens.config(state="disabled")
        if hasattr(self, "lbl_sync_personagens"):
            self.lbl_sync_personagens.config(text="Consultando a Ankama...", fg="#A09B8C")

        def sincronizar():
            try:
                resultado = self.client.sincronizar_personagens_ankama(forcar=not automatica)
            except Exception as exc:
                resultado = False, f"Falha inesperada na sincronização: {exc}", 0
            try:
                self.root.after(0, lambda: self._finalizar_sync_personagens(*resultado))
            except RuntimeError:
                pass

        threading.Thread(target=sincronizar, daemon=True).start()

    def _finalizar_sync_personagens(self, ok: bool, mensagem: str, quantidade: int):
        self._sync_personagens_em_andamento = False
        if hasattr(self, "btn_sync_personagens") and self.btn_sync_personagens.winfo_exists():
            self.btn_sync_personagens.config(state="normal")
        if hasattr(self, "lbl_sync_personagens") and self.lbl_sync_personagens.winfo_exists():
            texto = f"{mensagem} ({quantidade} personagem(ns))." if ok else mensagem
            self.lbl_sync_personagens.config(text=texto, fg="#0AC8B9" if ok else "#E6B84A")

    def _alternar_iniciar_windows(self):
        desejado = bool(self.var_iniciar_windows.get())
        ok, msg = definir_iniciar_com_windows(desejado)
        if not ok:
            self.var_iniciar_windows.set(not desejado)
            messagebox.showwarning("Inicialização com o Windows", msg, parent=self.root)

    def _ao_mudar_estado_wakfu(self, ativo: bool):
        self._wakfu_detectado = ativo
        try:
            self.root.after(0, self._atualizar_label_estado_jogo)
        except RuntimeError:
            pass

    def _atualizar_label_estado_jogo(self):
        if not hasattr(self, "lbl_estado_jogo") or not self.lbl_estado_jogo.winfo_exists():
            return
        if self._wakfu_detectado:
            self.lbl_estado_jogo.config(
                text="🎮 Wakfu detectado — monitoramento de combate ativo",
                fg="#0AC8B9",
            )
        else:
            self.lbl_estado_jogo.config(
                text="💤 Standby — aguardando o Wakfu abrir para iniciar captura",
                fg="#E6B84A",
            )

    def _mostrar_tela_conectado(self):
        self._limpar_container()
        self.root.geometry("420x610")
        sessao = self.client.session_data or {}
        nick = sessao.get("nickname_wakfu", "Jogador")
        srv = sessao.get("servidor", "Ogrest")

        linha_conta = tk.Frame(self.container, bg="#010A13")
        linha_conta.pack(fill="x")
        caminho_icone = _caminho_icone_personagem(sessao)
        if caminho_icone:
            try:
                imagem = Image.open(caminho_icone).convert("RGBA").resize((36, 36), Image.Resampling.LANCZOS)
                self.icone_personagem = ImageTk.PhotoImage(imagem)
                tk.Label(linha_conta, image=self.icone_personagem, bg="#010A13").pack(side="left", padx=(0, 8))
            except OSError:
                self.icone_personagem = None
        tk.Label(
            linha_conta, text=f"🟢 Conectado: {nick} ({srv})",
            font=("Segoe UI", 11, "bold"), fg="#0AC8B9", bg="#010A13"
        ).pack(side="left", anchor="w")

        self.lbl_estado_jogo = tk.Label(
            self.container,
            text="💤 Standby — aguardando o Wakfu abrir para iniciar captura",
            font=("Segoe UI", 9, "bold"),
            fg="#E6B84A",
            bg="#010A13",
            anchor="w",
        )
        self.lbl_estado_jogo.pack(fill="x", pady=(6, 2))
        self._atualizar_label_estado_jogo()

        self.lbl_status = tk.Label(
            self.container, text="Sincronização automática ativa; aguardando o fim do combate.",
            font=("Segoe UI", 9), fg="#F0E6D2", bg="#010A13", wraplength=365, justify="left"
        )
        self.lbl_status.pack(anchor="w", pady=(4, 8))

        self.lbl_contador = tk.Label(
            self.container, text=f"Rankeadas enviadas: {self.partidas_enviadas} | Ignoradas (salas comuns): {self.partidas_ignoradas}",
            font=("Segoe UI", 9, "bold"), fg="#C8AA6E", bg="#010A13"
        )
        self.lbl_contador.pack(anchor="w", pady=(0, 8))

        status_log = f"Log: ...{self.caminho_log[-36:]}" if self.caminho_log else "⚠️ Log do Wakfu não localizado!"
        self.lbl_log = tk.Label(self.container, text=status_log, font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13")
        self.lbl_log.pack(anchor="w")

        self.lbl_operacional = tk.Label(
            self.container,
            text="Fila offline: 0 | Última sincronização: ainda não registrada",
            font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13", wraplength=365, justify="left"
        )
        self.lbl_operacional.pack(anchor="w", pady=(6, 4))

        self.lbl_parser = tk.Label(
            self.container,
            text="Parser: aguardando combate",
            font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13", wraplength=365, justify="left"
        )
        self.lbl_parser.pack(anchor="w", pady=(0, 8))

        chk_startup = tk.Checkbutton(
            self.container,
            text="Iniciar minimizado na bandeja junto com o Windows",
            variable=self.var_iniciar_windows,
            command=self._alternar_iniciar_windows,
            font=("Segoe UI", 9),
            fg="#F0E6D2",
            bg="#010A13",
            selectcolor="#091428",
            activebackground="#010A13",
            activeforeground="#0AC8B9",
            cursor="hand2",
        )
        chk_startup.pack(anchor="w", pady=(0, 8))

        self.btn_sync_personagens = tk.Button(
            self.container, text="🔄 Sincronizar Personagens Ankama",
            font=("Segoe UI", 9, "bold"), bg="#1E2328", fg="#F0E6D2", relief="flat",
            command=lambda: self._iniciar_sync_personagens(automatica=False)
        )
        self.btn_sync_personagens.pack(fill="x", pady=(0, 2), ipady=5)
        self.lbl_sync_personagens = tk.Label(
            self.container, text="Personagens sincronizados automaticamente uma vez ao dia.",
            font=("Segoe UI", 8), fg="#A09B8C", bg="#010A13", wraplength=365, justify="left"
        )
        self.lbl_sync_personagens.pack(anchor="w", pady=(0, 8))

        tk.Button(
            self.container, text="📂 Selecionar wakfu_chat.log manualmente",
            font=("Segoe UI", 9), bg="#1E2328", fg="#F0E6D2", relief="flat",
            command=self._selecionar_log_manual
        ).pack(fill="x", pady=(0, 6), ipady=4)

        tk.Button(
            self.container, text="Exportar diagnóstico (ZIP)",
            font=("Segoe UI", 9), bg="#1E2328", fg="#F0E6D2", relief="flat",
            command=self._exportar_diagnostico
        ).pack(fill="x", pady=(0, 6), ipady=4)

        self._atualizar_status_operacional()
        self.root.after(10000, self._refresh_status_periodico)

        tk.Button(
            self.container, text="🚪 Desconectar Conta",
            font=("Segoe UI", 9), bg="#3A151E", fg="#E84057", relief="flat",
            command=self._acao_sair
        ).pack(fill="x", ipady=5)
        self._agendar_sync_personagens_diaria()

    def _selecionar_log_manual(self):
        caminho = filedialog.askopenfilename(
            title="Selecione o arquivo wakfu_chat.log",
            filetypes=[("Arquivo de Log", "*.log"), ("Todos os arquivos", "*.*")]
        )
        if caminho:
            self.caminho_log = caminho
            salvar_caminho_log(caminho)
            self._iniciar_monitoramento()
            self._mostrar_tela_conectado()

    def _iniciar_monitoramento(self):
        if self.watcher:
            self.watcher.parar()
        if not self.caminho_log:
            return
        self.watcher = WakfuLogWatcher(
            self.caminho_log,
            self._ao_detectar_combate,
            ao_mudar_estado_jogo=self._ao_mudar_estado_wakfu,
            aguardar_wakfu_aberto=True,
        )
        self.watcher_thread = threading.Thread(target=self.watcher.iniciar, daemon=True)
        self.watcher_thread.start()

    def _ao_detectar_combate(self, linhas_combate: list):
        self.partidas_processadas += 1
        try:
            status, msg = self.client.enviar_combate_bruto(linhas_combate)
            if status == "ok":
                self.partidas_enviadas += 1
            elif status == "ignorado":
                self.partidas_ignoradas += 1
            self.root.after(0, lambda: self._atualizar_labels_status(msg))
        except Exception as exc:
            self.root.after(0, lambda: self._atualizar_labels_status(f"Erro no envio: {exc}"))

    def _atualizar_labels_status(self, msg: str):
        if hasattr(self, "lbl_status"):
            self.lbl_status.config(text=f"Último evento: {msg}")
        if hasattr(self, "lbl_contador"):
            self.lbl_contador.config(text=f"Rankeadas enviadas: {self.partidas_enviadas} | Ignoradas (salas comuns): {self.partidas_ignoradas}")
        if hasattr(self, "lbl_parser"):
            self.lbl_parser.config(text=f"Parser: {self.partidas_processadas} luta(s) lida(s) ({self.partidas_enviadas} rankeada(s), {self.partidas_ignoradas} ignorada(s))")
        self._atualizar_status_operacional()

    def _refresh_status_periodico(self):
        self._atualizar_status_operacional()
        if hasattr(self, "lbl_status"):
            self.root.after(10000, self._refresh_status_periodico)

    def _atualizar_status_operacional(self):
        status = self.client.obter_status_operacional()
        ultima = status.get("ultima_sincronizacao")
        if ultima:
            texto_ultima = f"{ultima.get('timestamp', 'sem horário')} ({ultima.get('outcome', 'desconhecido')})"
        else:
            texto_ultima = "ainda não registrada"
        if hasattr(self, "lbl_operacional"):
            self.lbl_operacional.config(
                text=(
                    f"Fila offline: {status['pendentes']} | Última sincronização: {texto_ultima}\n"
                    f"Ignorados: {status['taxa_eventos_ignorados_pct']}% | "
                    f"Falhas hoje: {status['falhas_sincronizacao_hoje']} | "
                    f"Latência média: {status['latencia_ingestao_ms_media']} ms | "
                    f"Partidas hoje: {status['volume_diario_partidas']}"
                )
            )

    def _exportar_diagnostico(self):
        destino = filedialog.asksaveasfilename(
            title="Salvar diagnóstico",
            defaultextension=".zip",
            filetypes=[("Arquivo ZIP", "*.zip")],
        )
        if not destino:
            return
        ok, resultado = self.client.exportar_diagnostico(destino)
        if ok:
            messagebox.showinfo("Diagnóstico exportado", f"Arquivo salvo em:\n{resultado}")
        else:
            messagebox.showerror("Falha no diagnóstico", resultado)

    def _acao_sair(self):
        if self.watcher:
            self.watcher.parar()
        self.client.sair()
        self._mostrar_tela_login()

    def _iniciar_bandeja(self):
        menu = pystray.Menu(
            pystray.MenuItem("Abrir Painel", self._restaurar_janela, default=True),
            pystray.MenuItem("Encerrar Sync", self._encerrar_tudo),
        )
        self.tray_icon = pystray.Icon("WakfuSync", criar_icone_bandeja(), f"Wakfu Combat Sync v{APP_VERSION}", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def minimizar_para_bandeja(self):
        self.root.withdraw()

    def _restaurar_janela(self):
        self.root.after(0, self._trazer_janela_para_frente)

    def _encerrar_tudo(self):
        if self.ipc_socket:
            try:
                self.ipc_socket.close()
            except OSError:
                pass
        if self.watcher:
            self.watcher.parar()
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.after(0, self.root.destroy)

    def executar(self):
        self.root.mainloop()


if __name__ == "__main__":
    ipc_socket = tentar_iniciar_servidor_instancia()
    if ipc_socket is None:
        if not notificar_instancia_existente():
            exibir_aviso_instancia_unica()
        sys.exit(0)

    iniciar_minimizado = "--minimized" in sys.argv
    app = WakfuCompanionApp(ipc_socket=ipc_socket, iniciar_minimizado=iniciar_minimizado)
    app.executar()