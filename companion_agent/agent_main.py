import os
import threading
import tkinter as tk
from tkinter import messagebox, filedialog
from PIL import Image, ImageDraw
import pystray

from api_client import SupabaseAgentClient
from log_watcher import (
    WakfuLogWatcher,
    localizar_log_wakfu,
    extrair_ultimo_combate_do_arquivo,
)


def criar_icone_bandeja() -> Image.Image:
    img = Image.new("RGBA", (64, 64), (10, 20, 40, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, 60, 60), outline=(200, 170, 110, 255), width=4)
    draw.polygon([(32, 12), (46, 32), (32, 52), (18, 32)], fill=(10, 200, 185, 255))
    return img


class WakfuCompanionApp:
    def __init__(self):
        self.client = SupabaseAgentClient()
        self.watcher: WakfuLogWatcher | None = None
        self.watcher_thread: threading.Thread | None = None
        self.tray_icon: pystray.Icon | None = None
        self.caminho_log = localizar_log_wakfu() or ""
        self.partidas_enviadas = 0
        self.partidas_processadas = 0

        self.root = tk.Tk()
        self.root.title("Wakfu Combat Report — Sync Agent")
        self.root.geometry("420x420")
        self.root.resizable(False, False)
        self.root.configure(bg="#010A13")
        self.root.protocol("WM_DELETE_WINDOW", self.minimizar_para_bandeja)

        self._construir_interface()
        self._iniciar_bandeja()

        if self.client.session_data:
            self.client.renovar_token()
            self._mostrar_tela_conectado()
            self._iniciar_monitoramento()
        else:
            self._mostrar_tela_login()

    def _construir_interface(self):
        header = tk.Frame(self.root, bg="#0A1428", height=64)
        header.pack(fill="x")
        tk.Label(
            header, text="⚔️ WAKFU COMBAT SYNC", font=("Segoe UI", 14, "bold"),
            fg="#C8AA6E", bg="#0A1428"
        ).pack(pady=(12, 0))
        tk.Label(
            header, text="Sincronização Automática em Segundo Plano", font=("Segoe UI", 9),
            fg="#A09B8C", bg="#0A1428"
        ).pack(pady=(0, 10))

        self.container = tk.Frame(self.root, bg="#010A13", padx=24, pady=16)
        self.container.pack(fill="both", expand=True)

    def _limpar_container(self):
        for w in self.container.winfo_children():
            w.destroy()

    def _mostrar_tela_login(self):
        self._limpar_container()
        tk.Label(self.container, text="E-mail da conta:", fg="#F0E6D2", bg="#010A13", anchor="w").pack(fill="x")
        self.entry_email = tk.Entry(self.container, font=("Segoe UI", 10), bg="#091428", fg="#F0E6D2", insertbackground="#F0E6D2")
        self.entry_email.pack(fill="x", pady=(4, 12), ipady=5)

        tk.Label(self.container, text="Senha:", fg="#F0E6D2", bg="#010A13", anchor="w").pack(fill="x")
        self.entry_senha = tk.Entry(self.container, show="*", font=("Segoe UI", 10), bg="#091428", fg="#F0E6D2", insertbackground="#F0E6D2")
        self.entry_senha.pack(fill="x", pady=(4, 18), ipady=5)

        tk.Button(
            self.container, text="🔐 Conectar e Iniciar Sync", font=("Segoe UI", 10, "bold"),
            bg="#0AC8B9", fg="#010A13", activebackground="#09B3A5", relief="flat",
            cursor="hand2", command=self._acao_login
        ).pack(fill="x", ipady=7)

        tk.Label(
            self.container,
            text="Crie sua conta primeiro no painel web se ainda não tiver.",
            font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13", wraplength=360
        ).pack(pady=(14, 0))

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

    def _mostrar_tela_conectado(self):
        self._limpar_container()
        sessao = self.client.session_data or {}
        nick = sessao.get("nickname_wakfu", "Jogador")
        srv = sessao.get("servidor", "Ogrest")

        tk.Label(
            self.container, text=f"🟢 Conectado: {nick} ({srv})",
            font=("Segoe UI", 11, "bold"), fg="#0AC8B9", bg="#010A13"
        ).pack(anchor="w")

        self.lbl_status = tk.Label(
            self.container, text="Aguardando término de combate no Wakfu...",
            font=("Segoe UI", 10), fg="#F0E6D2", bg="#010A13", wraplength=365, justify="left"
        )
        self.lbl_status.pack(anchor="w", pady=(8, 10))

        self.lbl_contador = tk.Label(
            self.container, text=f"Partidas enviadas nesta sessão: {self.partidas_enviadas}",
            font=("Segoe UI", 9, "bold"), fg="#C8AA6E", bg="#010A13"
        )
        self.lbl_contador.pack(anchor="w", pady=(0, 10))

        status_log = f"Log: ...{self.caminho_log[-36:]}" if self.caminho_log else "⚠️ Log do Wakfu não localizado!"
        self.lbl_log = tk.Label(self.container, text=status_log, font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13")
        self.lbl_log.pack(anchor="w")

        self.lbl_operacional = tk.Label(
            self.container,
            text="Fila offline: 0 | Última sincronização: ainda não registrada",
            font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13", wraplength=365, justify="left"
        )
        self.lbl_operacional.pack(anchor="w", pady=(8, 4))

        self.lbl_parser = tk.Label(
            self.container,
            text="Parser: aguardando combate",
            font=("Segoe UI", 9), fg="#A09B8C", bg="#010A13", wraplength=365, justify="left"
        )
        self.lbl_parser.pack(anchor="w", pady=(0, 8))

        tk.Button(
            self.container, text="⚡ Sincronizar Última Luta do Log",
            font=("Segoe UI", 9, "bold"), bg="#0AC8B9", fg="#010A13", relief="flat",
            cursor="hand2", command=self._sincronizar_ultima_manual
        ).pack(fill="x", pady=(10, 6), ipady=5)

        tk.Button(
            self.container, text="📂 Selecionar wakfu_chat.log manualmente",
            font=("Segoe UI", 9), bg="#1E2328", fg="#F0E6D2", relief="flat",
            command=self._selecionar_log_manual
        ).pack(fill="x", pady=(0, 10), ipady=4)

        tk.Button(
            self.container, text="Exportar logs de diagnóstico",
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

    def _sincronizar_ultima_manual(self):
        if not self.caminho_log or not os.path.exists(self.caminho_log):
            messagebox.showwarning(
                "Log não encontrado",
                "O arquivo wakfu_chat.log não foi encontrado. Clique em 'Selecionar wakfu_chat.log manualmente'."
            )
            return

        try:
            linhas = extrair_ultimo_combate_do_arquivo(self.caminho_log)
        except Exception as e:
            messagebox.showerror("Erro ao ler log", f"Ocorreu um erro ao ler o log do Wakfu:\n\n{e}")
            return

        if not linhas:
            messagebox.showinfo(
                "Nenhuma luta encontrada",
                "Não foi encontrado nenhum combate finalizado recente no arquivo selecionado.\n\n"
                "Certifique-se de que a luta foi concluída no jogo com a aba de chat ativa."
            )
            return

        self._atualizar_labels_status("Enviando última luta encontrada...")

        def _executar_sync():
            try:
                status, msg = self.client.enviar_combate_bruto(linhas)
                if status == "ok":
                    self.partidas_enviadas += 1
                    self.root.after(0, lambda: self._atualizar_labels_status(msg))
                    self.root.after(0, lambda: messagebox.showinfo(
                        "Sucesso",
                        f"Partida sincronizada com sucesso na nuvem!\n\nForam enviadas {len(linhas)} linhas de combate."
                    ))
                elif status == "duplicado":
                    self.root.after(0, lambda: self._atualizar_labels_status(msg))
                    self.root.after(0, lambda: messagebox.showinfo(
                        "Partida já sincronizada",
                        "Esta luta já foi enviada anteriormente para a nuvem."
                    ))
                else:
                    self.root.after(0, lambda: self._atualizar_labels_status(msg))
                    self.root.after(0, lambda: messagebox.showerror(
                        "Falha na Sincronização",
                        f"A sincronização com a nuvem não foi concluída:\n\n{msg}"
                    ))
            except Exception as e:
                err_txt = str(e)
                self.root.after(0, lambda: self._atualizar_labels_status(f"Erro: {err_txt}"))
                self.root.after(0, lambda: messagebox.showerror("Erro Inesperado", f"Exceção ao sincronizar:\n\n{err_txt}"))

        threading.Thread(target=_executar_sync, daemon=True).start()

    def _selecionar_log_manual(self):
        caminho = filedialog.askopenfilename(
            title="Selecione o arquivo wakfu_chat.log",
            filetypes=[("Arquivo de Log", "*.log"), ("Todos os arquivos", "*.*")]
        )
        if caminho:
            self.caminho_log = caminho
            self._iniciar_monitoramento()
            self._mostrar_tela_conectado()

    def _iniciar_monitoramento(self):
        if self.watcher:
            self.watcher.parar()
        if not self.caminho_log:
            return
        self.watcher = WakfuLogWatcher(self.caminho_log, self._ao_detectar_combate)
        self.watcher_thread = threading.Thread(target=self.watcher.iniciar, daemon=True)
        self.watcher_thread.start()

    def _ao_detectar_combate(self, linhas_combate: list):
        self.partidas_processadas += 1
        try:
            status, msg = self.client.enviar_combate_bruto(linhas_combate)
            if status == "ok":
                self.partidas_enviadas += 1
            self.root.after(0, lambda: self._atualizar_labels_status(msg))
        except Exception as e:
            self.root.after(0, lambda: self._atualizar_labels_status(f"Erro no envio: {e}"))

    def _atualizar_labels_status(self, msg: str):
        if hasattr(self, "lbl_status"):
            self.lbl_status.config(text=f"Último evento: {msg}")
        if hasattr(self, "lbl_contador"):
            self.lbl_contador.config(text=f"Enviadas: {self.partidas_enviadas} | Processadas: {self.partidas_processadas}")
        if hasattr(self, "lbl_parser"):
            self.lbl_parser.config(text=f"Parser: processou {self.partidas_processadas} partida(s) nesta sessão")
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
            pystray.MenuItem("Encerrar Sync", self._encerrar_tudo)
        )
        self.tray_icon = pystray.Icon("WakfuSync", criar_icone_bandeja(), "Wakfu Combat Sync", menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def minimizar_para_bandeja(self):
        self.root.withdraw()

    def _restaurar_janela(self):
        self.root.after(0, self.root.deiconify)

    def _encerrar_tudo(self):
        if self.watcher:
            self.watcher.parar()
        if self.tray_icon:
            self.tray_icon.stop()
        self.root.after(0, self.root.destroy)

    def executar(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = WakfuCompanionApp()
    app.executar()