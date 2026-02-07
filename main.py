# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import os
import configparser
import shutil
import queue
import threading
import time
from datetime import datetime
from table_widget import TableWidget
from values_widget import ValuesWidget, ValuesPanel
from comm_controller import CommController
from PIL import Image, ImageTk
from icon_manager import IconManager
from udp_telemetry import UdpTelemetry
import webbrowser
import locale
from collections import deque
APP_NAME = "v-tune"
PROJECT_EXT = ".v-tune"

DEFS_PATH = "defs"
PROJECTS_PATH = "projects"


class VTuneApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.geometry("1000x560")
        self.configure(bg="#1e1e1e")
      

        self.project_name = None
        self.definition = None
        self.main_content = None
        self.connection_status = "DISCONNECTED"
        self._status_poller_started = False
        self._dash_value_labels = {}
        self._dash_minmax_labels = {}
        self._scope_canvas = None
        self._scope_history = {}
        self._scope_colors = {}
        self._scope_minmax = {}
        self._ttk_styled = False
        self._comm = CommController(self, on_status=self._apply_comm_status, on_dash_update=self._on_dash_update)
        self._udp = UdpTelemetry()
        self._udp_preview_label = None
        
        # Ícone da janela principal
        try:
            app_icon = IconManager.load_icon("logo1.ico", 32)
            if app_icon:
                self.iconphoto(False, app_icon)
                self._app_icon = app_icon
        except Exception:
            pass
        try:
            self._modal_icon = IconManager.load_icon("logo1.ico", 32)
        except Exception:
            self._modal_icon = None
        self._sync_checked = False
        self._pending_sync_check = False

        self.show_lobby()

    def _is_pt_locale(self):
        try:
            loc = locale.getdefaultlocale()[0] or ""
        except Exception:
            loc = ""
        if not loc:
            try:
                loc = locale.getlocale()[0] or ""
            except Exception:
                loc = ""
        loc = str(loc).lower()
        return loc.startswith("pt")

    def _tr(self, pt_text, en_text):
        return pt_text if self._is_pt_locale() else en_text

    # ================= UTIL =================
    def clear(self):
        for w in self.winfo_children():
            w.destroy()

    def _apply_modal_icon(self, win):
        try:
            if self._modal_icon:
                win.iconphoto(False, self._modal_icon)
                win._modal_icon_ref = self._modal_icon
        except Exception:
            pass

    # ================= LOBBY =================
    def show_lobby(self):
        self.clear()
        self.config(menu=None)
        self.title(f"{APP_NAME} - Lobby")
        

        root = tk.Frame(self, bg="#1e1e1e")
        root.pack(fill="both", expand=True, padx=20, pady=20)

        left = tk.Frame(root, bg="#1e1e1e")
        left.pack(side="left", fill="y", padx=20)

        left_inner = tk.Frame(left, bg="#1e1e1e")
        left_inner.pack(side="left", fill="y")

        right = tk.Frame(root, bg="#1e1e1e")
        right.pack(side="right", fill="both", expand=True)

        tk.Label(
            left_inner, text=APP_NAME,
            fg="#00ffcc", bg="#1e1e1e",
            font=("Arial", 28, "bold")
        ).pack(anchor="w", pady=(0, 5))

        tk.Label(
            left_inner, text="Gerenciador de Projetos",
            fg="#888888", bg="#1e1e1e",
            font=("Arial", 11)
        ).pack(anchor="w", pady=(0, 30))

        self.lobby_button(left_inner, "Criar Projeto", self.create_project)
        self.lobby_button(left_inner, "Importar Projeto", self.import_project)
        self.lobby_button(left_inner, "Gerenciar Definicoes", self.manage_definitions)
        self.lobby_button(left_inner, "About", self.show_lobby_about)

        tk.Label(
            right, text="Projetos",
            fg="#00ffcc", bg="#1e1e1e",
            font=("Arial", 14, "bold")
        ).pack(anchor="w", pady=(0, 10))

        self.render_projects(right)

    def lobby_button(self, parent, text, cmd):
        tk.Button(
            parent, text=text,
            width=24, height=2,
            bg="#0d7377", fg="white",
            relief="flat", font=("Arial", 10, "bold"),
            command=cmd,
            activebackground="#0a5a61"
        ).pack(pady=8, anchor="w")

    def render_projects(self, parent):
        files = []
        for f in os.listdir(PROJECTS_PATH):
            if not f.endswith(PROJECT_EXT):
                continue
            path = os.path.join(PROJECTS_PATH, f)
            try:
                mtime = os.path.getmtime(path)
            except Exception:
                mtime = 0
            files.append((f, mtime))

        for f, _mtime in sorted(files, key=lambda x: x[1], reverse=True):

            name = f.replace(PROJECT_EXT, "")
            
            # Ler descrição do projeto
            cfg = configparser.ConfigParser()
            cfg.read(f"{PROJECTS_PATH}/{name}{PROJECT_EXT}")
            description = cfg.get("PROJECT", "description", fallback="")
            
            card = tk.Frame(parent, bg="#2a2a2a", relief="solid", bd=1)
            card.pack(fill="x", pady=8)

            # Info frame
            info = tk.Frame(card, bg="#2a2a2a")
            info.pack(side="left", fill="both", expand=True, padx=12, pady=10)
            
            tk.Label(
                info, text=name,
                bg="#2a2a2a", fg="#00ffcc",
                font=("Arial", 11, "bold")
            ).pack(anchor="w")
            
            tk.Label(
                info, text=description if description else "Sem descrição",
                bg="#2a2a2a", fg="#888888",
                font=("Arial", 9), wraplength=350, justify="left"
            ).pack(anchor="w", pady=(3, 0))

            # Buttons frame
            buttons = tk.Frame(card, bg="#2a2a2a")
            buttons.pack(side="right", padx=10, pady=10)

            tk.Button(
                buttons, text="Abrir",
                bg="#0d7377", fg="white", relief="flat",
                padx=12, pady=6, font=("Arial", 9, "bold"),
                command=lambda n=name: self.load_project(n)
            ).pack(side="left", padx=4)
            
            tk.Button(
                buttons, text="Sobre",
                bg="#444444", fg="white", relief="flat",
                padx=12, pady=6, font=("Arial", 9),
                command=lambda n=name, d=description: self.show_project_about(n, d)
            ).pack(side="left", padx=4)
            
            tk.Button(
                buttons, text="Exportar",
                bg="#444444", fg="white", relief="flat",
                padx=12, pady=6, font=("Arial", 9),
                command=lambda n=name: self.export_project(n)
            ).pack(side="left", padx=4)
            
            tk.Button(
                buttons, text="Excluir",
                bg="#7d3a3a", fg="white", relief="flat",
                padx=12, pady=6, font=("Arial", 9),
                command=lambda n=name: self.delete_project_confirm(n)
            ).pack(side="left", padx=4)

    def show_project_about(self, name, description):
        """Mostra janela com informações do projeto"""
        win = tk.Toplevel(self)
        self._apply_modal_icon(win)
        self._apply_modal_icon(win)
        win.title(f"Sobre - {name}")
        win.geometry("450x340")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        
        # Title
        tk.Label(
            win, text=name,
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 14, "bold")
        ).pack(pady=(20, 10), padx=20)
        
        # Description
        tk.Label(
            win, text="Descrição:",
            bg="#1e1e1e", fg="#cccccc",
            font=("Arial", 10, "bold")
        ).pack(anchor="w", padx=20, pady=(10, 5))
        
        desc_text = tk.Text(
            win, height=10, width=50,
            bg="#2a2a2a", fg="#cccccc",
            font=("Arial", 10), wrap="word"
        )
        desc_text.pack(fill="both", expand=True, padx=20, pady=10)
        desc_text.insert("end", description if description else "Sem descrição")
        desc_text.config(state="disabled")
        
        # Buttons
        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))
        
        tk.Button(
            btn_frame, text="Fechar",
            bg="#0d7377", fg="white", relief="flat",
            padx=20, pady=8, font=("Arial", 10, "bold"),
            command=win.destroy
        ).pack(side="left")

    def show_lobby_about(self):
        """Modal About da aplicacao"""
        win = tk.Toplevel(self)
        self._apply_modal_icon(win)
        win.title("About")
        win.geometry("540x360")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()

        tk.Label(
            win, text="Sobre o V-Tune",
            fg="#00ffcc", bg="#1e1e1e",
            font=("Arial", 14, "bold")
        ).pack(pady=(20, 10), padx=20)

        tk.Label(
            win,
            text="Calibration and diagnostic tool for custom ECUs. Compatible with .ecu definitions and the vtune binary protocol. This project started in 2023 and stayed archived for a while; I recently finished it and made it public. Use it for combustion engines, robotics, or any embedded control project. The code is open source, so feel free to contribute, fix bugs, or add features via GitHub. It is intentionally simple and easy to modify. I hope it helps the custom ECU community.",
            fg="#cccccc", bg="#1e1e1e", justify="left",
            font=("Arial", 10),
            wraplength=560
        ).pack(anchor="w", padx=20, pady=(0, 15))

        links = [
            ("GitHub", "https://github.com/V-TUNE-BR/V-tune-OFC")
            
        ]
        for label, url in links:
            link = tk.Label(
                win, text=label,
                fg="#66aaff", bg="#1e1e1e", cursor="hand2",
                font=("Arial", 10, "underline")
            )
            link.pack(anchor="w", padx=20, pady=2)
            link.bind("<Button-1>", lambda _e, u=url: webbrowser.open(u))

        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(20, 15))
        tk.Button(
            btn_frame, text="Fechar",
            bg="#0d7377", fg="white", relief="flat",
            padx=20, pady=8, font=("Arial", 10, "bold"),
            command=win.destroy
        ).pack(side="left")

    def open_udp_config(self):
        """Modal para configurar telemetria UDP."""
        win = tk.Toplevel(self)
        self._apply_modal_icon(win)
        win.title("Telemetria UDP")
        win.geometry("520x300")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()

        tk.Label(
            win, text="Telemetria UDP",
            fg="#00ffcc", bg="#1e1e1e",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 10))

        cfg_frame = tk.Frame(win, bg="#1e1e1e")
        cfg_frame.pack(fill="x", padx=20)

        tk.Label(cfg_frame, text="Host", bg="#1e1e1e", fg="#cccccc").grid(row=0, column=0, sticky="w")
        host_entry = tk.Entry(cfg_frame, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc", width=24)
        host_entry.grid(row=0, column=1, padx=8, pady=4, sticky="w")
        host_entry.insert(0, "127.0.0.1")

        tk.Label(cfg_frame, text="Porta", bg="#1e1e1e", fg="#cccccc").grid(row=0, column=2, sticky="w")
        port_entry = tk.Entry(cfg_frame, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc", width=8)
        port_entry.grid(row=0, column=3, padx=8, pady=4, sticky="w")
        port_entry.insert(0, "5005")

        status = tk.Label(cfg_frame, text="OFF", bg="#1e1e1e", fg="#777777")
        status.grid(row=0, column=4, padx=8)

        preview_frame = tk.Frame(win, bg="#1e1e1e")
        preview_frame.pack(fill="both", expand=True, padx=20, pady=(10, 0))
        tk.Label(preview_frame, text="Preview", bg="#1e1e1e", fg="#888888").pack(anchor="w")
        preview = tk.Label(
            preview_frame, text=self._udp.build_preview(self._dash_last_values),
            bg="#111111", fg="#cccccc", justify="left", anchor="nw",
            font=("Courier", 9), height=6
        )
        preview.pack(fill="both", expand=True, pady=(4, 0))
        self._udp_preview_label = preview

        target = self._udp.get_target()
        if target:
            host_entry.delete(0, "end")
            host_entry.insert(0, target[0])
            port_entry.delete(0, "end")
            port_entry.insert(0, str(target[1]))
        if self._udp.enabled:
            status.config(text="ON", fg="#00ffcc")
            btn_text = "Fechar"
        else:
            status.config(text="OFF", fg="#777777")
            btn_text = "Abrir"

        def toggle():
            if self._udp.enabled:
                self._udp.close()
                status.config(text="OFF", fg="#777777")
                btn.config(text="Abrir")
                return
            host = host_entry.get().strip() or "127.0.0.1"
            try:
                port = int(port_entry.get().strip())
            except Exception:
                messagebox.showwarning("Aviso", "Porta UDP inválida.")
                return
            try:
                self._udp.open(host, port)
            except Exception:
                messagebox.showerror("Erro", "Falha ao abrir socket UDP.")
                return
            status.config(text="ON", fg="#00ffcc")
            btn.config(text="Fechar")

        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=15)
        btn = tk.Button(
            btn_frame, text=btn_text,
            bg="#0d7377", fg="white", relief="flat",
            padx=20, pady=8, font=("Arial", 10, "bold"),
            command=toggle
        )
        btn.pack(side="left")
        tk.Button(
            btn_frame, text="Fechar",
            bg="#444444", fg="white", relief="flat",
            padx=20, pady=8, font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=6)

        def _on_close(_event=None):
            if getattr(self, "_udp_preview_label", None) is preview:
                self._udp_preview_label = None

        win.bind("<Destroy>", _on_close)

    # ================= PROJECT =================
    def create_project(self):
        win = tk.Toplevel(self)
        win.title("Novo Projeto")
        win.geometry("400x350")
        win.configure(bg="#1e1e1e")
        self._apply_modal_icon(win)
        
        # Modal
        win.transient(self)
        win.grab_set()

        # Title
        tk.Label(
            win, text="Novo Projeto",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(20, 10), padx=20)

        # Nome input
        tk.Label(
            win, text="Nome do Projeto",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(anchor="w", padx=20, pady=(10, 3))
        
        name_entry = tk.Entry(
            win, font=("Arial", 10),
            bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc"
        )
        name_entry.pack(fill="x", padx=20, pady=(0, 10))

        # Description input
        tk.Label(
            win, text="Descrição",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(anchor="w", padx=20, pady=(0, 3))
        
        desc_entry = tk.Text(
            win, font=("Arial", 9),
            bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc",
            height=4, width=40
        )
        desc_entry.pack(fill="x", padx=20, pady=(0, 10))

        # Definition input
        tk.Label(
            win, text="Definicao ECU",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(anchor="w", padx=20, pady=(0, 3))

        defs = [f for f in os.listdir(DEFS_PATH) if f.endswith(".ecu")]
        if not defs:
            tk.Label(win, text="Nenhuma definição encontrada", bg="#1e1e1e", fg="red").pack()
            return

        var = tk.StringVar(value=defs[0])
        combo = tk.OptionMenu(win, var, *defs)
        combo.configure(bg="#2a2a2a", fg="#cccccc", activebackground="#3a3a3a")
        combo.pack(fill="x", padx=20, pady=(0, 20))

        # Buttons
        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))

        def save():
            name = name_entry.get().strip()
            if not name:
                messagebox.showwarning("Aviso", "Digite um nome para o projeto")
                return
            description = desc_entry.get("1.0", "end").strip()
            self.save_project(name, var.get(), description)
            win.destroy()
            self.show_lobby()
            self.load_project(name)

        tk.Button(
            btn_frame, text="Criar",
            bg="#0d7377", fg="white", relief="flat", padx=20, pady=8,
            font=("Arial", 10, "bold"),
            command=save
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", relief="flat", padx=20, pady=8,
            font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=5)

    def save_project(self, name, definition, description=""):
        cfg = configparser.ConfigParser()
        cfg["PROJECT"] = {
            "definition": definition,
            "description": description
        }

        with open(f"{PROJECTS_PATH}/{name}{PROJECT_EXT}", "w") as f:
            cfg.write(f)

    def load_project(self, name):
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{name}{PROJECT_EXT}")

        def_file = cfg["PROJECT"]["definition"]
        def_path = f"{DEFS_PATH}/{def_file}"

        if not os.path.exists(def_path):
            return

        definition = self.load_definition(def_path)
        if not definition:
            return

        self.project_name = name
        self.definition = definition
        self._comm.set_project_path(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        self._init_project_defaults()
        self.show_ecu()

    def delete_project(self, name):
        os.remove(f"{PROJECTS_PATH}/{name}{PROJECT_EXT}")
        self.show_lobby()

    def delete_project_confirm(self, name):
        result = messagebox.askyesno(
            "Confirmar Exclusao",
            f"Tem certeza que deseja excluir o projeto '{name}'?\n\nEsta acao nao pode ser desfeita!"
        )
        if result:
            self.delete_project(name)

    def export_project(self, name):
        path = filedialog.asksaveasfilename(
            defaultextension=PROJECT_EXT,
            filetypes=[("v-tune project", f"*{PROJECT_EXT}")],
            initialfile=f"{name}{PROJECT_EXT}"
        )
        if not path:
            return
        
        src = f"{PROJECTS_PATH}/{name}{PROJECT_EXT}"
        shutil.copy(src, path)
        messagebox.showinfo("Sucesso", f"Projeto exportado para:\n{path}")

    def import_project(self):
        path = filedialog.askopenfilename(
            filetypes=[("v-tune project", f"*{PROJECT_EXT}")]
        )
        if not path:
            return

        shutil.copy(path, PROJECTS_PATH)
        messagebox.showinfo("Sucesso", "Projeto importado com sucesso!")
        self.show_lobby()

    # ================= ECU =================
    def show_ecu(self):
        self.clear()
        self.title(f"{APP_NAME} - {self.project_name}")
        
        # Menu bar principal
        self._create_menu_bar()
        
        # Main container com menu lateral
        main = tk.Frame(self, bg="#1e1e1e")
        main.pack(fill="both", expand=True)
        
        # Menu lateral esquerdo (calibracoes com scroll)
        left = tk.Frame(main, width=220, bg="#2a2a2a")
        left.pack(side="left", fill="both")
        left.pack_propagate(False)

        # Header
        tk.Label(
            left, text="Calibracoes",
            bg="#2a2a2a", fg="#00ffcc",
            font=("Arial", 11, "bold")
        ).pack(fill="x", padx=10, pady=10)

        # Area com scroll
        menu_frame = tk.Frame(left, bg="#2a2a2a")
        menu_frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        menu_canvas = tk.Canvas(menu_frame, bg="#2a2a2a", highlightthickness=0)
        menu_scroll = ttk.Scrollbar(menu_frame, orient="vertical", command=menu_canvas.yview)
        menu_canvas.configure(yscrollcommand=menu_scroll.set)

        menu_canvas.pack(side="left", fill="both", expand=True)
        menu_scroll.pack(side="right", fill="y")

        menu_inner = tk.Frame(menu_canvas, bg="#2a2a2a")
        menu_id = menu_canvas.create_window((0, 0), window=menu_inner, anchor="nw")

        def _on_menu_config(event):
            menu_canvas.configure(scrollregion=menu_canvas.bbox("all"))

        def _on_menu_canvas(event):
            menu_canvas.itemconfig(menu_id, width=event.width)

        menu_inner.bind("<Configure>", _on_menu_config)
        menu_canvas.bind("<Configure>", _on_menu_canvas)

        def _on_menu_wheel(event):
            try:
                delta = int(-1 * (event.delta / 120))
            except Exception:
                delta = 0
            if delta != 0:
                menu_canvas.yview_scroll(delta, "units")
            return "break"

        def _bind_menu_wheel(_event):
            menu_canvas.bind_all("<MouseWheel>", _on_menu_wheel)

        def _unbind_menu_wheel(_event):
            menu_canvas.unbind_all("<MouseWheel>")

        menu_canvas.bind("<Enter>", _bind_menu_wheel)
        menu_canvas.bind("<Leave>", _unbind_menu_wheel)

        # Menu de calibrações
        self._create_calibration_menu(menu_inner)

        # Espaco inferior livre no menu esquerdo
        tk.Frame(left, bg="#2a2a2a").pack(fill="x", padx=8, pady=(0, 8))
        
        # Content frame (direita)
        self.main_content = tk.Frame(main, bg="#1e1e1e")
        self.main_content.pack(side="right", fill="both", expand=True)
        
        self.show_dashboard()
        self._start_status_poller()
        self._auto_connect_on_open()
    
    def _create_menu_bar(self):
 

        # ================= TOOLBAR =================
        toolbar = tk.Frame(self, bd=1, relief="raised")
        toolbar.pack(side="top", fill="x")

        ICON_SIZE = 28

        # ================= ICON CACHE =================
        self._icons = {
            "project":     IconManager.load_icon("win7/021.png", ICON_SIZE),
            "definition":  IconManager.load_icon("win7/142.png", ICON_SIZE),
            "lobby":       IconManager.load_icon("win7/019.png", ICON_SIZE),
            "exit":        IconManager.load_icon("win7/167.png", ICON_SIZE),

            "comm":        IconManager.load_icon("win7/183.png", ICON_SIZE),
            "serial":      IconManager.load_icon("win7/303.png", ICON_SIZE),
            "monitor":     IconManager.load_icon("win7/211.png", ICON_SIZE),

            "help":        IconManager.load_icon("win7/173.png", ICON_SIZE),
            "about":       IconManager.load_icon("win7/090.png", ICON_SIZE),

            "default":     IconManager.load_icon("win7/001.png", ICON_SIZE),

            "synk1":        IconManager.load_icon("win7/001.png", ICON_SIZE),
            "synk2":      IconManager.load_icon("win7/002.png", ICON_SIZE),
            "synk3":     IconManager.load_icon("win7/179.png", ICON_SIZE)
        }

        # ============================================================
        # ======================= PROJETO ===========================
        # ============================================================
        btn_proj = tk.Menubutton(
            toolbar,
            text=" Projeto",
            image=self._icons["project"],
            compound="left",
            relief="flat"
        )
        btn_proj.pack(side="left", padx=4, pady=2)

        proj_menu = tk.Menu(btn_proj, tearoff=0)

        info = self.definition.get("INFO", {})
        devices = info.get("devices", "")
        help_link = info.get("link", "")
        author = info.get("author", "")
        about_desc = info.get("description", "")

        # -------- Definição --------
        if author or about_desc or help_link or devices:
            def_sub = tk.Menu(proj_menu, tearoff=0)

            if devices:
                def_sub.add_command(
                    label=f"Suporte: {devices}",
                    state="disabled"
                )
                def_sub.add_separator()

            if help_link:
                def_sub.add_command(
                    label="Link de Ajuda",
                    image=self._icons["help"],
                    compound="left",
                    command=lambda: webbrowser.open(help_link)
                )

            if author or about_desc:
                def_sub.add_command(
                    label="Sobre",
                    image=self._icons["about"],
                    compound="left",
                    command=lambda: self._show_definition_about(author, about_desc)
                )

            proj_menu.add_cascade(
                label="Definição",
                image=self._icons["definition"],
                compound="left",
                menu=def_sub
            )
            proj_menu.add_separator()

        # -------- Voltar ao Lobby --------
        proj_menu.add_command(
            label="Voltar ao Lobby",
            image=self._icons["lobby"],
            compound="left",
            command=self.show_lobby
        )

        # -------- Sair --------
        proj_menu.add_command(
            label="Sair",
            image=self._icons["exit"],
            compound="left",
            command=self.quit
        )

        btn_proj.config(menu=proj_menu)

        # ============================================================
        # ===================== COMUNICAÇÃO =========================
        # ============================================================
        btn_comm = tk.Menubutton(
            toolbar,
            text=" Comunicação",
            image=self._icons["comm"],
            compound="left",
            relief="flat"
        )
        btn_comm.pack(side="left", padx=4, pady=2)

        comm_menu = tk.Menu(btn_comm, tearoff=0)

        comm_menu.add_command(
            label="Configurar Conexao",
            image=self._icons["serial"],
            compound="left",
            command=self.open_serial_config
        )

        comm_menu.add_command(
            label="Tipo de Conexao",
            image=self._icons["serial"],
            compound="left",
            command=self.open_connection_type_config
        )

        comm_menu.add_command(
            label="Monitor / Log",
            image=self._icons["monitor"],
            compound="left",
            command=self.open_serial_monitor
        )

        comm_menu.add_command(
            label="Config. Sincronia/Envio",
            image=self._icons["definition"],
            compound="left",
            command=self.open_sync_config
        )

        comm_menu.add_separator()
        comm_menu.add_command(
            label="Puxar Configs",
            image=self._icons["synk1"],
            compound="left",
            command=self._open_pull_modal
        )
        self._comm_pull_index = comm_menu.index("end")
        comm_menu.add_command(
            label="Enviar Configs",
            image=self._icons["synk2"],
            compound="left",
            command=self._open_push_modal
        )
        self._comm_push_index = comm_menu.index("end")
        comm_menu.add_command(
            label="Diferenças",
            image=self._icons["synk3"],
            compound="left",
            command=self._open_diff_modal
        )
        self._comm_diff_index = comm_menu.index("end")
        if self.connection_status != "CONNECTED":
            try:
                comm_menu.entryconfig(self._comm_pull_index, state="disabled")
                comm_menu.entryconfig(self._comm_push_index, state="disabled")
                comm_menu.entryconfig(self._comm_diff_index, state="disabled")
            except Exception:
                pass
        comm_menu.add_separator()

        # Status SEM ícone (conforme solicitado)
        comm_menu.add_command(
            label=f"Status: {self.connection_status}",
            state="disabled"
        )

        btn_comm.config(menu=comm_menu)

        self.comm_menu = comm_menu
        self.comm_status_index = comm_menu.index("end")

        # ============================================================
        # ================== MENUS DINÂMICOS ECU ====================
        # ============================================================
        menus = self.definition.get("MENUS", {})
        

        for menu_name, menu_data in menus.items():
            menu_icon = menu_data.get("icon") if isinstance(menu_data, dict) else None
            btn = tk.Menubutton(
                toolbar,
                text=f" {menu_name}",
                image=IconManager.load_icon(menu_icon, ICON_SIZE),
                compound="left",
                relief="flat"
            )
            btn.pack(side="left", padx=4, pady=2)

            menu = tk.Menu(btn, tearoff=0)
            item_ids = menu_data["items"] if isinstance(menu_data, dict) else menu_data
            items_def = self.definition.get("ITEMS", {})

            for item_id in item_ids:
                label = item_id.replace("_", " ").title()
                
                # Obter ícone específico do item, se existir
                item_icon = None
                if item_id in items_def:
                    item_icon = items_def[item_id].get("icon")
                
                # Usar ícone do item se disponível, caso contrário usar ícone do menu
                icon_to_use = item_icon if item_icon else menu_icon
                
                menu.add_command(
                    label=label,
                    image=IconManager.load_icon(icon_to_use, ICON_SIZE),
                    compound="left",
                    command=lambda n=item_id: self.open_item(n)
                )

            btn.config(menu=menu)



    
    def _add_calibration_menus(self, menubar):
        """Adiciona menus de calibração ao menu bar"""
        menus = self.definition.get("MENUS", {})
        items_def = self.definition.get("ITEMS", {})
        
        for menu_name, menu_data in menus.items():
            menu = tk.Menu(menubar, tearoff=0)
            item_ids = menu_data["items"] if isinstance(menu_data, dict) else menu_data
            
            for item_id in item_ids:
                # Criar label melhor formatado
                label = item_id.replace("_", " ").title()
                menu.add_command(label=label, command=lambda n=item_id: self.open_item(n))
            
            menubar.add_cascade(label=menu_name, menu=menu)
    
    def _show_definition_about(self, author, description):
        """Mostra janela 'Sobre' com informações do definidor"""
        win = tk.Toplevel(self)
        win.title(f"Sobre - {author if author else 'Definição'}")
        win.geometry("500x450")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        
        # Title
        tk.Label(
            win, text=f"Sobre {author if author else 'esta Definição'}",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 14, "bold")
        ).pack(pady=(20, 15), padx=20)
        
        # Autor
        if author:
            tk.Label(
                win, text="Autor/Definidor:",
                bg="#1e1e1e", fg="#cccccc",
                font=("Arial", 10, "bold")
            ).pack(anchor="w", padx=20, pady=(10, 3))
            
            tk.Label(
                win, text=author,
                bg="#1e1e1e", fg="#00ffcc",
                font=("Arial", 10)
            ).pack(anchor="w", padx=20, pady=(0, 10))
        
        # Descrição
        if description:
            tk.Label(
                win, text="Descrição:",
                bg="#1e1e1e", fg="#cccccc",
                font=("Arial", 10, "bold")
            ).pack(anchor="w", padx=20, pady=(10, 5))
            
            desc_text = tk.Text(
                win, height=10, width=55,
                bg="#2a2a2a", fg="#cccccc",
                font=("Arial", 10), wrap="word"
            )
            desc_text.pack(fill="both", expand=True, padx=20, pady=10)
            desc_text.insert("end", description)
            desc_text.config(state="disabled")
        
        # Botões
        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))
        
        tk.Button(
            btn_frame, text="Fechar",
            bg="#0d7377", fg="white", relief="flat",
            padx=20, pady=8, font=("Arial", 10, "bold"),
            command=win.destroy
        ).pack(side="left")
    
    def _create_calibration_menu(self, parent):
        """Cria menu de calibrações lateral com pesquisa e colapse"""

        
        menus = self.definition.get("MENUS", {})
        
        # Frame de pesquisa
        search_frame = tk.Frame(parent, bg="#2a2a2a", height=40)
        search_frame.pack(fill="x", padx=5, pady=5)
        search_frame.pack_propagate(False)
        
        search_var = tk.StringVar()
        search_entry = tk.Entry(
            search_frame,
            textvariable=search_var,
            bg="#3a3a3a",
            fg="#ffffff",
            insertbackground="#00ffcc",
            font=("Arial", 9)
        )
        search_entry.pack(fill="both", expand=True, padx=5, pady=5)
        search_entry.insert(0, "Pesquisar...")
        
        def on_focus_in(event):
            if search_entry.get() == "Pesquisar...":
                search_entry.delete(0, "end")
                search_entry.config(fg="#ffffff")
        
        def on_focus_out(event):
            if search_entry.get() == "":
                search_entry.insert(0, "Pesquisar...")
                search_entry.config(fg="#666666")
        
        search_entry.bind("<FocusIn>", on_focus_in)
        search_entry.bind("<FocusOut>", on_focus_out)
        
        # Frame scrollável para menus
        canvas_frame = tk.Frame(parent, bg="#2a2a2a")
        canvas_frame.pack(fill="both", expand=True)
        
        canvas = tk.Canvas(canvas_frame, bg="#2a2a2a", highlightthickness=0)
        scrollbar = tk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview, bg="#3a3a3a", troughcolor="#2a2a2a", activebackground="#555555")
        try:
            scrollbar.configure(width=12)
        except Exception:
            pass
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Frame interno
        inner_frame = tk.Frame(canvas, bg="#2a2a2a")
        canvas_window = canvas.create_window((0, 0), window=inner_frame, anchor="nw")
        
        def on_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfig(canvas_window, width=parent.winfo_width() - 20)
        
        inner_frame.bind("<Configure>", on_configure)
        
        # Estados de colapse - inicia FECHADO por padrão
        collapsed_state = {}
        
        def create_menu_widgets():
            """Recria widgets baseado em pesquisa"""
            for widget in inner_frame.winfo_children():
                widget.destroy()
            
            search_term = search_var.get().lower()
            if search_term == "pesquisar...":
                search_term = ""
            
            if not menus:
                tk.Label(
                    inner_frame, text="Nenhuma calibracao",
                    bg="#2a2a2a", fg="#666666"
                ).pack(pady=10)
                return
            
            for menu_name, menu_data in menus.items():
                item_ids = menu_data["items"] if isinstance(menu_data, dict) else menu_data
                menu_icon = menu_data.get("icon") if isinstance(menu_data, dict) else None
                
                # Filtrar itens por pesquisa
                filtered_items = [
                    item for item in item_ids
                    if search_term in item.lower() or search_term in menu_name.lower()
                ]
                
                if not filtered_items and search_term:
                    continue
                
                # Container do menu
                menu_frame = tk.Frame(inner_frame, bg="#2a2a2a")
                menu_frame.pack(fill="x", padx=3, pady=3)
                
                # Botão do menu com colapse
                btn_frame = tk.Frame(menu_frame, bg="#2a2a2a")
                btn_frame.pack(fill="x")
                
                # Estado inicial - começa FECHADO
                if menu_name not in collapsed_state:
                    collapsed_state[menu_name] = True
                
                def toggle_menu(name=menu_name):
                    collapsed_state[name] = not collapsed_state[name]
                    create_menu_widgets()
                
                # Botão com ícone e seta
                icon = None
                if menu_icon:
                    icon = IconManager.load_icon(menu_icon, size=16)
                
                arrow = "▶" if collapsed_state[menu_name] else "▼"
                
                btn = tk.Button(
                    btn_frame,
                    text=f"{arrow} {menu_name}",
                    image=icon,
                    compound="left",
                    bg="#3a3a3a",
                    fg="#00ffcc",
                    relief="flat",
                    font=("Arial", 10, "bold"),
                    command=toggle_menu,
                    activebackground="#4a4a4a",
                    anchor="w",
                    padx=10,
                    pady=6
                )
                btn.pack(fill="x", pady=2)
                
                # Guardar foto
                if icon:
                    btn._icon = icon
                
                # Items do menu - mostrar só se NÃO estiver collapsed
                if not collapsed_state[menu_name]:
                    items_def = self.definition.get("ITEMS", {})
                    for item_id in filtered_items:
                        label = item_id.replace("_", " ").title()
                        
                        # Obter ícone específico do item
                        item_icon = None
                        if item_id in items_def:
                            item_icon = items_def[item_id].get("icon")
                        
                        # Usar ícone do item se disponível
                        btn_icon = None
                        if item_icon:
                            btn_icon = IconManager.load_icon(item_icon, size=16)
                        
                        btn = tk.Button(
                            menu_frame,
                            text=f"  {label}",
                            image=btn_icon,
                            compound="left",
                            bg="#3a3a3a",
                            fg="white",
                            relief="flat",
                            font=("Arial", 9),
                            command=lambda n=item_id: self.open_item(n),
                            activebackground="#4a4a4a",
                            anchor="w",
                            padx=20,
                            pady=4
                        )
                        btn.pack(fill="x", pady=1)
                        
                        # Guardar referência ao ícone para evitar garbage collection
                        if btn_icon:
                            btn._icon = btn_icon
        
        def on_search_change(*args):
            create_menu_widgets()
        
        search_var.trace("w", on_search_change)
        create_menu_widgets()
    
    
    def open_item(self, item_id):
        """Abre um item que pode ser TABLE ou VALUES"""
        items_def = self.definition.get("ITEMS", {})
        
        if item_id not in items_def:
            messagebox.showerror("Erro", f"Item '{item_id}' não encontrado")
            return
        
        item = items_def[item_id]
        item_type = item.get("type")
        
        if item_type == "TABLE":
            self.open_table(item_id, item)
        elif item_type == "VALUES":
            self.open_values(item_id, item)
        elif item_type == "WINDOW":
            self.open_window(item_id, item)
        else:
            messagebox.showerror("Erro", f"Tipo desconhecido: {item_type}")
    
    def open_table(self, item_id, table_def):
        """Abre janela de tabela (modal)"""
        from icon_manager import IconManager
        
        win = tk.Toplevel(self)
        self._apply_modal_icon(win)
        
        table_type = table_def.get("table_type", "3D")
        if table_type == "3D":
            win.geometry("900x500")
        else:
            win.geometry("850x400")
        
        win.configure(bg="#1e1e1e")
        
        # Tornar modal
        win.transient(self)
        win.grab_set()
        
        # Icone do item apenas no header
        item_icon_path = table_def.get("icon")
        
        # Frame superior com ícone e título
        header = tk.Frame(win, bg="#2a2a2a", height=50)
        header.pack(fill="x")
        
        header_inner = tk.Frame(header, bg="#2a2a2a")
        header_inner.pack(fill="both", expand=True, padx=15, pady=10)
        
        # Ícone do item (se existir)
        icon = None
        if item_icon_path:
            try:
                icon = IconManager.load_icon(item_icon_path, size=32)
            except:
                icon = None
        
        if icon:
            icon_label = tk.Label(header_inner, image=icon, bg="#2a2a2a")
            icon_label.pack(side="left", padx=(0, 10))
            icon_label._image = icon
        
        title_label = tk.Label(
            header_inner, text=item_id.replace("_", " ").title(),
            bg="#2a2a2a", fg="#00ffcc",
            font=("Arial", 12, "bold")
        )
        title_label.pack(side="left", anchor="w")
        win.title(item_id)
        
        content = tk.Frame(win, bg="#1e1e1e")
        content.pack(fill="both", expand=True)
        
        # Criar estrutura compatível com TableWidget
        table_struct = {
            "name": item_id,
            "type": table_type,
            "rows": table_def.get("rows", 8),
            "cols": table_def.get("cols", 16),
            "help": table_def.get("help", ""),
            "mem": table_def.get("mem"),
            "min": table_def.get("min"),
            "max": table_def.get("max"),
            "axis_lock": table_def.get("axis_lock", False),
            "x_title": table_def.get("x_title"),
            "y_title": table_def.get("y_title"),
            "x_start": table_def.get("x_start"),
            "x_end": table_def.get("x_end"),
            "y_start": table_def.get("y_start"),
            "y_end": table_def.get("y_end"),
            "dash_x": table_def.get("dash_x"),
            "dash_y": table_def.get("dash_y"),
            "dash_2d": table_def.get("dash_2d")
        }
        
        table = TableWidget(win, self.project_name, table_struct, on_save=self._on_table_save, close_on_save=True, dash_values_provider=self._get_dash_values)
        table.show(content)
    
    def open_values(self, item_id, value_def):
        """Abre janela de valores (modal)"""
        from icon_manager import IconManager
        
        project_path = f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}"
        
        # Tentar usar ícone do item na janela
        item_icon_path = value_def.get("icon")
        if item_icon_path:
            try:
                icon_img = Image.open(os.path.join("assets/icons_lib", item_icon_path))
                icon_img = icon_img.resize((32, 32), Image.Resampling.LANCZOS)
                # Não há forma fácil de set window icon para Toplevel diretamente
                # Mas o ícone será mostrado no header da janela criada por ValuesWidget
            except:
                pass
        
        # Converter para estrutura compatível com ValuesWidget
        value_struct = {
            "name": item_id,
            "type": value_def.get("value_type", "text"),
            "options": value_def.get("options", []),
            "option_values": value_def.get("option_values", []),
            "default": value_def.get("default", ""),
            "help": value_def.get("help", ""),
            "icon": value_def.get("icon"),
            "mem": value_def.get("mem"),
            "min": value_def.get("min"),
            "max": value_def.get("max"),
            "formula": value_def.get("formula"),
            "inputs": value_def.get("inputs"),
            "mode": value_def.get("mode"),
            "dash_key": value_def.get("dash_key"),
            "label": value_def.get("label")
        }
        
        ValuesWidget(self, item_id, value_struct, project_path, on_save=self._on_values_save, dash_values_provider=self._get_dash_values)
    
    def open_window(self, item_id, window_def):
        """Abre janela com multiplas configuracoes em lista unica"""
        win = tk.Toplevel(self)
        win.title(window_def.get("title", item_id))
        win.geometry("980x620")
        win.configure(bg="#1e1e1e")
        self._apply_modal_icon(win)
        win.transient(self)
        win.grab_set()

        header = tk.Frame(win, bg="#2a2a2a", height=50)
        header.pack(fill="x")
        header.pack_propagate(False)

        header_inner = tk.Frame(header, bg="#2a2a2a")
        header_inner.pack(fill="both", expand=True, padx=15, pady=10)

        title_left = tk.Frame(header_inner, bg="#2a2a2a")
        title_left.pack(side="left", fill="x", expand=True)

        try:
            icon = IconManager.load_icon(window_def.get("icon") or "win7/245.png", 24)
        except Exception:
            icon = None
        if icon:
            tk.Label(title_left, image=icon, bg="#2a2a2a").pack(side="left", padx=(0, 8))
            win._header_icon = icon

        title_label = tk.Label(
            title_left, text=window_def.get("title", item_id.replace("_", " ").title()),
            bg="#2a2a2a", fg="#00ffcc",
            font=("Arial", 12, "bold")
        )
        title_label.pack(side="left", anchor="w")

        search_var = tk.StringVar()
        search_entry = tk.Entry(
            header_inner, textvariable=search_var,
            bg="#1f1f1f", fg="#cccccc", insertbackground="#00ffcc",
            width=22
        )
        search_entry.pack(side="right")
        search_entry.insert(0, "Pesquisar...")
        search_entry.config(fg="#666666")

        def _search_focus_in(_event):
            if search_entry.get() == "Pesquisar...":
                search_entry.delete(0, "end")
                search_entry.config(fg="#cccccc")

        def _search_focus_out(_event):
            if search_entry.get() == "":
                search_entry.insert(0, "Pesquisar...")
                search_entry.config(fg="#666666")

        search_entry.bind("<FocusIn>", _search_focus_in)
        search_entry.bind("<FocusOut>", _search_focus_out)

        # Conteudo com scroll
        canvas_frame = tk.Frame(win, bg="#1e1e1e")
        canvas_frame.pack(fill="both", expand=True, padx=10, pady=10)

        canvas = tk.Canvas(canvas_frame, bg="#1e1e1e", highlightthickness=0)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        scrollbar.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scrollbar.set)

        content = tk.Frame(canvas, bg="#1e1e1e")
        window_id = canvas.create_window((0, 0), window=content, anchor="nw")

        def _on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event):
            canvas.itemconfig(window_id, width=event.width)

        content.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        # Itens empilhados
        items_def = self.definition.get("ITEMS", {})
        save_actions = []
        has_table = False
        sections = []
        for child_id in window_def.get("items", []):
            child_def = items_def.get(child_id)
            if not child_def:
                continue

            section = tk.Frame(content, bg="#232323", bd=1, relief="solid")
            section.pack(fill="x", padx=8, pady=8)
            inner = tk.Frame(section, bg="#1e1e1e")
            inner.pack(fill="both", expand=True, padx=8, pady=8)

            title_text = child_id.replace("_", " ").title()
            title = tk.Label(
                inner, text=title_text,
                bg="#1e1e1e", fg="#00ffcc",
                font=("Arial", 10, "bold")
            )
            title.pack(anchor="w", pady=(0, 6))
            sections.append((section, child_id.lower(), title_text.lower()))

            body = tk.Frame(inner, bg="#1e1e1e")
            body.pack(fill="both", expand=True)

            if child_def.get("type") == "TABLE":
                has_table = True
                table_struct = {
                    "name": child_id,
                    "type": child_def.get("table_type", "3D"),
                    "rows": child_def.get("rows", 8),
                    "cols": child_def.get("cols", 16),
                    "help": child_def.get("help", ""),
                    "mem": child_def.get("mem"),
                    "min": child_def.get("min"),
                    "max": child_def.get("max"),
                    "axis_lock": child_def.get("axis_lock", False),
                    "x_title": child_def.get("x_title"),
                    "y_title": child_def.get("y_title"),
                    "x_start": child_def.get("x_start"),
                    "x_end": child_def.get("x_end"),
                    "y_start": child_def.get("y_start"),
                    "y_end": child_def.get("y_end"),
                    "dash_x": child_def.get("dash_x"),
                    "dash_y": child_def.get("dash_y"),
                    "dash_2d": child_def.get("dash_2d")
                }
                table = TableWidget(
                    body,
                    self.project_name,
                    table_struct,
                    on_save=self._on_table_save,
                    close_on_save=False,
                    show_header=False,
                    show_buttons=False,
                    show_tools=True,
                    dash_values_provider=self._get_dash_values
                )
                table.show(body)
                save_actions.append(table.save_data)
            elif child_def.get("type") == "VALUES":
                value_struct = {
                    "name": child_id,
                    "type": child_def.get("value_type", "text"),
                    "options": child_def.get("options", []),
                    "option_values": child_def.get("option_values", []),
                    "default": child_def.get("default", ""),
                    "help": child_def.get("help", ""),
                    "icon": child_def.get("icon"),
                    "mem": child_def.get("mem"),
                    "min": child_def.get("min"),
                    "max": child_def.get("max"),
                    "formula": child_def.get("formula"),
                    "inputs": child_def.get("inputs"),
                    "mode": child_def.get("mode"),
                    "dash_key": child_def.get("dash_key"),
                    "label": child_def.get("label")
                }
                panel = ValuesPanel(
                    body,
                    child_id,
                    value_struct,
                    f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}",
                    on_save=self._on_values_save,
                    on_close=None,
                    show_header=False,
                    show_buttons=False,
                    show_scroll=False,
                    dash_values_provider=self._get_dash_values
                )
                panel.pack(fill="both", expand=True)
                save_actions.append(panel.save)
            elif child_def.get("type") == "WINDOW":
                tk.Label(
                    body,
                    text=f"Abrir: {child_id}",
                    bg="#1e1e1e", fg="#cccccc"
                ).pack(anchor="w", pady=(0, 6))
                tk.Button(
                    body, text="Abrir Janela",
                    bg="#0d7377", fg="white", relief="flat",
                    padx=12, pady=6, font=("Arial", 9, "bold"),
                    command=lambda c=child_id: self.open_window(c, items_def.get(c, {}))
                ).pack(anchor="w", pady=(0, 6))
            else:
                tk.Label(body, text="Tipo nao suportado.", bg="#1e1e1e", fg="#cccccc").pack(pady=10)

        if not has_table:
            win.geometry("520x620")

        def _filter_sections(*_):
            query = search_var.get().strip().lower()
            for sec, cid, title in sections:
                try:
                    sec.pack_forget()
                except Exception:
                    pass
            for sec, cid, title in sections:
                if not query or query in cid or query in title:
                    sec.pack(fill="x", padx=8, pady=8)

        search_var.trace_add("write", _filter_sections)

        # Botões da janela
        btn_frame = tk.Frame(win, bg="#2a2a2a", height=50)
        btn_frame.pack(fill="x", side="bottom")
        btn_frame.pack_propagate(False)

        def salvar_tudo():
            for fn in save_actions:
                try:
                    fn()
                except Exception:
                    pass
            try:
                cancel_btn.config(text="Fechar")
            except Exception:
                pass

        tk.Button(
            btn_frame, text="Salvar",
            bg="#0d7377", fg="white", relief="flat",
            padx=20, pady=8, font=("Arial", 10, "bold"),
            command=salvar_tudo
        ).pack(side="left", padx=10, pady=10)

        cancel_btn = tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", relief="flat",
            padx=20, pady=8, font=("Arial", 10),
            command=win.destroy
        )
        cancel_btn.pack(side="left", padx=5, pady=10)

    def _on_values_save(self, item_id, value_def, saved):
        if self._is_auto_push_enabled():
            self._comm.apply_item_save(item_id, value_def, saved)
        self._update_project_memory_from_value(value_def, saved)

    def _on_table_save(self, item_id, table_def, saved):
        if self._is_auto_push_enabled():
            self._comm.apply_table_save(item_id, table_def, saved)
        self._update_project_memory_from_table(table_def, saved)

    def _is_auto_push_enabled(self):
        if not self.project_name:
            return True
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        flag = "true"
        if "COMMUNICATION" in cfg:
            flag = cfg["COMMUNICATION"].get("auto_push_on_save", "true")
        return str(flag).strip().lower() not in ("0", "false", "no", "off")

    def _is_check_sync_enabled(self):
        if not self.project_name:
            return False
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        flag = "false"
        if "COMMUNICATION" in cfg:
            flag = cfg["COMMUNICATION"].get("check_sync_on_connect", "false")
        return str(flag).strip().lower() in ("1", "true", "yes", "on")

    def _is_auto_connect_enabled(self):
        if not self.project_name:
            return False
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        flag = "true"
        if "COMMUNICATION" in cfg:
            flag = cfg["COMMUNICATION"].get("auto_connect", "true")
        return str(flag).strip().lower() not in ("0", "false", "no", "off")
    
    def show_dashboard(self):
        for widget in self.main_content.winfo_children():
            widget.destroy()

        header = tk.Frame(self.main_content, bg="#2a2a2a", height=40)
        header.pack(fill="x")
        tk.Label(
            header, text=self._tr("Painel", "Dashboard"),
            bg="#2a2a2a", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(side="left", padx=15, pady=8)

        self._ensure_ttk_style()
        notebook = ttk.Notebook(self.main_content, style="Dark.TNotebook")
        notebook.pack(fill="both", expand=True, padx=10, pady=10)

        tab_dash = tk.Frame(notebook, bg="#1e1e1e")
        tab_scope = tk.Frame(notebook, bg="#1e1e1e")
        tab_log = tk.Frame(notebook, bg="#1e1e1e")
        notebook.add(tab_dash, text=self._tr("Valores", "Values"))
        notebook.add(tab_scope, text=self._tr("Osciloscópio", "Oscilloscope"))
        notebook.add(tab_log, text=self._tr("Datalog", "Datalogger"))

        content = tk.Frame(tab_dash, bg="#1e1e1e")
        content.pack(fill="both", expand=True, padx=10, pady=10)

        dashboard_items = self.definition.get("DASHBOARD", [])
        self._dash_value_labels = {}
        self._dash_minmax_labels = {}
        self._scope_history = {}
        self._scope_colors = {}
        self._scope_minmax = {}
        self._dash_last_values = {}
        self._dash_recording = False
        self._dash_log = []
        self._dash_log_start = None
        self._dash_record_job = None
        self._reconnect_job = None
        self._udp_preview_label = None

        if not dashboard_items:
            tk.Label(
                content,
                text=self._tr("Nenhum item no painel", "No items on dashboard"),
                bg="#1e1e1e", fg="#666666"
            ).pack(pady=20)
            return

        dashmap = self._get_dash_map()
        colors = ["#00ffcc", "#ffcc00", "#ff6666", "#66aaff", "#aa66ff", "#66ffaa"]
        for i, name in enumerate(dashboard_items):
            box = tk.Frame(content, bg="#111", bd=2, relief="ridge", width=180, height=100)
            box.grid(row=i // 3, column=i % 3, padx=15, pady=15, sticky="nsew")
            box.pack_propagate(False)

            tk.Label(box, text=name, fg="#00ffcc", bg="#111").pack(pady=(6, 2))
            val_label = tk.Label(box, text="---", fg="white", bg="#111", font=("Arial", 18))
            val_label.pack()
            minmax_label = tk.Label(
                box,
                text="min: --  max: --",
                fg="#777777", bg="#111", font=("Arial", 8)
            )
            minmax_label.pack(pady=(2, 0))
            self._dash_value_labels[name] = val_label
            self._dash_minmax_labels[name] = minmax_label
            self._scope_history[name] = deque(maxlen=120)
            self._scope_colors[name] = colors[i % len(colors)]
            self._scope_minmax[name] = {"min": None, "max": None}

        # Gravador (aba Valores)
        recorder = tk.Frame(tab_dash, bg="#1e1e1e")
        recorder.pack(fill="x", padx=10, pady=(0, 10), side="bottom")
        self._dash_recording = False
        self._dash_log = []
        self._dash_log_start = None

        status_label = tk.Label(
            recorder, text=self._tr("Gravação: parada", "Recording: stopped"),
            bg="#1e1e1e", fg="#888888", font=("Arial", 9)
        )
        status_label.pack(side="left", padx=6)

        tk.Button(
            recorder, text="UDP",
            bg="#444444", fg="white", relief="flat",
            padx=12, pady=6, font=("Arial", 9),
            command=self.open_udp_config
        ).pack(side="right", padx=4)

        def record_tick():
            if not self._dash_recording:
                return
            try:
                now = time.time()
                t = now - self._dash_log_start if self._dash_log_start else 0.0
                if t >= 600:
                    stop_record()
                    return
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
                parts = [ts, f"{t:.3f}"]
                for name in dashboard_items:
                    val_tuple = self._dash_last_values.get(name)
                    if not val_tuple:
                        parts.append("")
                    else:
                        v, _, mem_type = val_tuple
                        if mem_type in ("U16", "S16", "U8", "S8"):
                            parts.append(str(int(v)))
                        else:
                            parts.append(f"{v:.3f}")
                self._dash_log.append(";".join(parts))
            except Exception:
                pass
            self._dash_record_job = self.after(5, record_tick)

        def start_record():
            self._dash_recording = True
            self._dash_log = []
            self._dash_log_start = time.time()
            status_label.config(text=self._tr("Gravação: rodando", "Recording: running"))
            if self._dash_record_job:
                try:
                    self.after_cancel(self._dash_record_job)
                except Exception:
                    pass
            self._dash_record_job = self.after(5, record_tick)

        def stop_record():
            self._dash_recording = False
            status_label.config(text=self._tr("Gravação: parada", "Recording: stopped"))
            if self._dash_record_job:
                try:
                    self.after_cancel(self._dash_record_job)
                except Exception:
                    pass
            self._dash_record_job = None

        def clear_record():
            self._dash_log = []
            status_label.config(text=self._tr("Gravação: limpa", "Recording: cleared"))

        def save_record():
            if not self._dash_log:
                messagebox.showwarning(self._tr("Aviso", "Warning"), self._tr("Nenhum dado gravado.", "No data recorded."))
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".vlog",
                filetypes=[("VLOG", "*.vlog"), ("TXT", "*.txt")]
            )
            if not path:
                return
            header = "timestamp;t(s);" + ";".join(dashboard_items)
            with open(path, "w", encoding="utf-8") as f:
                f.write(header + "\n")
                for line in self._dash_log:
                    f.write(line + "\n")
            messagebox.showinfo(self._tr("Sucesso", "Success"), self._tr("Datalog salvo.", "Datalog saved."))

        tk.Button(
            recorder, text=self._tr("Gravar", "Record"),
            bg="#0d7377", fg="white", relief="flat",
            padx=12, pady=6, font=("Arial", 9, "bold"),
            command=start_record
        ).pack(side="right", padx=4)
        tk.Button(
            recorder, text=self._tr("Parar", "Stop"),
            bg="#444444", fg="white", relief="flat",
            padx=12, pady=6, font=("Arial", 9),
            command=stop_record
        ).pack(side="right", padx=4)
        tk.Button(
            recorder, text=self._tr("Salvar", "Save"),
            bg="#444444", fg="white", relief="flat",
            padx=12, pady=6, font=("Arial", 9),
            command=save_record
        ).pack(side="right", padx=4)
        tk.Button(
            recorder, text=self._tr("Limpar", "Clear"),
            bg="#444444", fg="white", relief="flat",
            padx=12, pady=6, font=("Arial", 9),
            command=clear_record
        ).pack(side="right", padx=4)

        # Osciloscópio: um grafico por valor (com scroll unico)
        scope_frame = tk.Frame(tab_scope, bg="#1e1e1e")
        scope_frame.pack(fill="both", expand=True, padx=10, pady=10)

        canvas = tk.Canvas(scope_frame, bg="#1e1e1e", highlightthickness=0)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(scope_frame, orient="vertical", command=canvas.yview)
        scrollbar.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scrollbar.set)

        inner = tk.Frame(canvas, bg="#1e1e1e")
        window_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def _on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event):
            canvas.itemconfig(window_id, width=event.width)

        inner.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        self._scope_canvas = {}
        for name in dashboard_items:
            box = tk.Frame(inner, bg="#111111", bd=1, relief="solid")
            box.pack(fill="x", pady=8)
            tk.Label(box, text=name, bg="#111111", fg="#00ffcc", font=("Arial", 9, "bold")).pack(anchor="w", padx=8, pady=(6, 2))
            c = tk.Canvas(box, bg="#0e0e0e", height=120, highlightthickness=0)
            c.pack(fill="x", padx=8, pady=(0, 8))
            self._scope_canvas[name] = c

        # Aba Datalog
        log_header = tk.Frame(tab_log, bg="#1e1e1e")
        log_header.pack(fill="x", padx=10, pady=10)
        tk.Label(
            log_header, text=self._tr("Datalog", "Datalogger"),
            bg="#1e1e1e", fg="#00ffcc", font=("Arial", 11, "bold")
        ).pack(side="left")

        log_body = tk.Frame(tab_log, bg="#1e1e1e")
        log_body.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        left_panel = tk.Frame(log_body, bg="#1e1e1e")
        left_panel.pack(side="left", fill="both", expand=True)

        right_panel = tk.Frame(log_body, bg="#1e1e1e", width=240)
        right_panel.pack(side="right", fill="y")
        right_panel.pack_propagate(False)

        plot_canvas = tk.Canvas(left_panel, bg="#0e0e0e", height=240, highlightthickness=0)
        plot_canvas.pack(fill="both", expand=True)

        timeline_frame = tk.Frame(left_panel, bg="#1e1e1e")
        timeline_frame.pack(fill="x", pady=(6, 0))
        tk.Label(timeline_frame, text=self._tr("Janela", "Window"), bg="#1e1e1e", fg="#888888", font=("Arial", 9)).pack(side="left", padx=6)
        timeline = tk.Scale(
            timeline_frame, from_=0, to=0, orient="horizontal",
            bg="#1e1e1e", fg="#cccccc", troughcolor="#333333",
            highlightthickness=0, showvalue=0, length=420
        )
        timeline.pack(side="left", fill="x", expand=True, padx=6)

        cursor_frame = tk.Frame(left_panel, bg="#1e1e1e")
        cursor_frame.pack(fill="x", pady=(6, 0))
        tk.Label(cursor_frame, text=self._tr("Cursor", "Cursor"), bg="#1e1e1e", fg="#888888", font=("Arial", 9)).pack(side="left", padx=6)
        cursor = tk.Scale(
            cursor_frame, from_=0, to=0, orient="horizontal",
            bg="#1e1e1e", fg="#cccccc", troughcolor="#333333",
            highlightthickness=0, showvalue=0, length=420
        )
        cursor.pack(side="left", fill="x", expand=True, padx=6)

        text_frame = tk.Frame(left_panel, bg="#1e1e1e")
        text_frame.pack(fill="x", pady=(8, 0))
        text = tk.Text(text_frame, bg="#111111", fg="#cccccc", insertbackground="#00ffcc", wrap="none", height=8)
        text.pack(side="left", fill="both", expand=True)
        scroll_y = ttk.Scrollbar(text_frame, orient="vertical", command=text.yview)
        scroll_y.pack(side="right", fill="y")
        text.configure(yscrollcommand=scroll_y.set)

        tk.Label(right_panel, text=self._tr("Variáveis", "Variables"), bg="#1e1e1e", fg="#00ffcc", font=("Arial", 9, "bold")).pack(anchor="w", padx=6, pady=(6, 2))
        vars_frame = tk.Frame(right_panel, bg="#111111")
        vars_frame.pack(fill="both", padx=6, pady=(0, 6))
        vars_canvas = tk.Canvas(vars_frame, bg="#111111", highlightthickness=0, height=170)
        vars_scroll = ttk.Scrollbar(vars_frame, orient="vertical", command=vars_canvas.yview)
        vars_canvas.configure(yscrollcommand=vars_scroll.set)
        vars_canvas.pack(side="left", fill="both", expand=True)
        vars_scroll.pack(side="right", fill="y")
        vars_inner = tk.Frame(vars_canvas, bg="#111111")
        vars_window = vars_canvas.create_window((0, 0), window=vars_inner, anchor="nw")

        def _on_vars_configure(event):
            vars_canvas.configure(scrollregion=vars_canvas.bbox("all"))
            vars_canvas.itemconfig(vars_window, width=vars_frame.winfo_width() - 16)

        vars_inner.bind("<Configure>", _on_vars_configure)
        vars_canvas.bind("<Configure>", _on_vars_configure)

        tk.Label(right_panel, text=self._tr("Máx. pontos (tempo)", "Max points (time)"), bg="#1e1e1e", fg="#888888", font=("Arial", 9)).pack(anchor="w", padx=6)
        max_points = tk.Spinbox(right_panel, from_=50, to=5000, increment=50, width=7, bg="#2a2a2a", fg="#cccccc")
        max_points.delete(0, "end")
        max_points.insert(0, "600")
        max_points.pack(anchor="w", padx=6, pady=(0, 8))

        value_box = tk.Frame(right_panel, bg="#111111", bd=1, relief="solid")
        value_box.pack(fill="x", padx=6, pady=(6, 0))
        value_label = tk.Label(value_box, text=self._tr("Valores:", "Values:"), bg="#111111", fg="#cccccc", font=("Arial", 9), justify="left")
        value_label.pack(anchor="w", padx=6, pady=6)

        legend_box = tk.Frame(right_panel, bg="#111111", bd=1, relief="solid")
        legend_box.pack(fill="x", padx=6, pady=(6, 0))
        legend_label = tk.Label(legend_box, text=self._tr("Legenda:", "Legend:"), bg="#111111", fg="#cccccc", font=("Arial", 9), justify="left")
        legend_label.pack(anchor="w", padx=6, pady=6)

        self._datalog_data = {"headers": [], "rows": []}
        vars_state = {}

        def _get_datalog_color(name, idx):
            base_palette = ["#00ffcc", "#ffcc00", "#ff6666", "#66aaff", "#aa66ff", "#66ffaa"]
            if hasattr(self, "_scope_colors") and name in self._scope_colors:
                return self._scope_colors.get(name)
            return base_palette[idx % len(base_palette)]

        def update_value_label():
            idx = int(cursor.get())
            rows = self._datalog_data["rows"]
            headers = self._datalog_data["headers"]
            if idx < 0 or idx >= len(rows):
                value_label.config(text=self._tr("Valores:", "Values:"))
                return
            selected = [name for name, var in vars_state.items() if var.get()]
            if not selected:
                value_label.config(text=self._tr("Valores:", "Values:"))
                return
            lines = []
            for name in selected:
                if name in headers:
                    col = headers.index(name)
                    lines.append(f"{name}: {rows[idx][col]}")
            value_label.config(text=self._tr("Valores:\n", "Values:\n") + "\n".join(lines) if lines else self._tr("Valores:", "Values:"))

        def update_legend():
            for w in legend_box.winfo_children():
                if w is not legend_label:
                    w.destroy()
            selected = [name for name, var in vars_state.items() if var.get()]
            if not selected:
                return
            for i, name in enumerate(selected):
                row = tk.Frame(legend_box, bg="#111111")
                row.pack(anchor="w", padx=6, pady=2)
                color = _get_datalog_color(name, i)
                sw = tk.Frame(row, bg=color, width=10, height=10)
                sw.pack(side="left", padx=(0, 6))
                sw.pack_propagate(False)
                tk.Label(row, text=name, bg="#111111", fg=color, font=("Arial", 9)).pack(side="left")

        plot_state = {"t_min": 0.0, "t_max": 1.0, "start": 0, "end": 0}

        def clamp_cursor_to_window():
            rows = self._datalog_data["rows"]
            if not rows:
                return
            try:
                max_pts = int(max_points.get())
            except Exception:
                max_pts = 600
            max_pts = max(10, max_pts)
            window_end = int(timeline.get())
            start = max(0, window_end - max_pts + 1)
            end = window_end
            cur = int(cursor.get())
            if cur < start:
                cursor.set(start)
            elif cur > end:
                cursor.set(end)

        def draw_plot():
            plot_canvas.delete("all")
            rows = self._datalog_data["rows"]
            headers = self._datalog_data["headers"]
            if not rows or len(headers) < 2:
                return
            try:
                t_idx = headers.index("t(s)")
            except Exception:
                t_idx = 1
            selected = [name for name, var in vars_state.items() if var.get()]
            if not selected:
                return
            try:
                max_pts = int(max_points.get())
            except Exception:
                max_pts = 600
            max_pts = max(10, max_pts)
            w = plot_canvas.winfo_width()
            h = plot_canvas.winfo_height()
            if w < 10 or h < 10:
                return
            window_end = int(timeline.get())
            cursor_idx = int(cursor.get())
            start = max(0, window_end - max_pts + 1)
            end = window_end + 1
            rows_use = rows[start:end]
            t_vals = []
            for r in rows_use:
                try:
                    t_vals.append(float(r[t_idx]))
                except Exception:
                    t_vals.append(len(t_vals))
            t_min, t_max = min(t_vals), max(t_vals)
            if t_max == t_min:
                t_max = t_min + 1.0
            plot_state["t_min"] = t_min
            plot_state["t_max"] = t_max
            plot_state["start"] = start
            plot_state["end"] = end
            all_vals = []
            series = []
            for i, name in enumerate(selected):
                if name not in headers:
                    continue
                col = headers.index(name)
                vals = []
                for r in rows_use:
                    try:
                        vals.append(float(r[col]))
                    except Exception:
                        vals.append(0.0)
                series.append((i, name, vals))
                all_vals.extend(vals)
            if not all_vals:
                return
            global_min = min(all_vals)
            global_max = max(all_vals)
            if global_max == global_min:
                global_max = global_min + 1.0
            for i, name, vals in series:
                color = _get_datalog_color(name, i)
                points = []
                for j, v in enumerate(vals):
                    x = 10 + (t_vals[j] - t_min) / (t_max - t_min) * (w - 20)
                    y = 10 + (1 - (v - global_min) / (global_max - global_min)) * (h - 20)
                    points.append((x, y))
                for j in range(1, len(points)):
                    plot_canvas.create_line(points[j-1][0], points[j-1][1], points[j][0], points[j][1], fill=color, width=2)
            if 0 <= cursor_idx < len(rows) and t_vals:
                # mapeia cursor para o x dentro da janela atual
                rel = 0.0
                if end - start > 1:
                    rel = (cursor_idx - start) / float(end - start - 1)
                rel = max(0.0, min(1.0, rel))
                x = 10 + rel * (w - 20)
                plot_canvas.create_line(x, 8, x, h-8, fill="#ffffff", dash=(2, 2))

        def on_timeline(_=None):
            clamp_cursor_to_window()
            draw_plot()

        def on_cursor(_=None):
            update_value_label()
            draw_plot()

        def _load_datalog_from_path(path):
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
            lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
            if not lines:
                raise ValueError(self._tr("Arquivo vazio ou inválido.", "Empty or invalid file."))
            headers = [h.strip() for h in lines[0].split(";")]
            if "timestamp" not in headers or "t(s)" not in headers:
                raise ValueError(self._tr("Arquivo inválido: cabeçalho não possui 'timestamp' e 't(s)'.",
                                          "Invalid file: header does not contain 'timestamp' and 't(s)'."))
            rows = []
            for ln in lines[1:]:
                cols = [c.strip() for c in ln.split(";")]
                if len(cols) < len(headers):
                    cols += [""] * (len(headers) - len(cols))
                rows.append(cols)
            return headers, rows, content

        def load_datalog():
            path = filedialog.askopenfilename(
                filetypes=[("VLOG", "*.vlog"), ("TXT", "*.txt"), ("Todos", "*.*")]
            )
            if not path:
                return
            try:
                headers, rows, content = _load_datalog_from_path(path)
                text.delete("1.0", "end")
                text.insert("end", content)
                self._datalog_data = {"headers": headers, "rows": rows}
                for w in vars_inner.winfo_children():
                    w.destroy()
                vars_state.clear()
                for h in headers:
                    if h in ("timestamp", "t(s)"):
                        continue
                    var = tk.BooleanVar(value=False)
                    color = _get_datalog_color(h, len(vars_state))
                    chk = tk.Checkbutton(
                        vars_inner, text=h,
                        bg="#111111", fg="#cccccc", selectcolor="#111111",
                        activebackground="#111111", activeforeground="#cccccc",
                        variable=var, command=lambda: (draw_plot(), update_value_label(), update_legend())
                    )
                    chk.config(fg=color)
                    chk.pack(anchor="w", padx=6, pady=2)
                    vars_state[h] = var
                if rows:
                    timeline.configure(to=max(0, len(rows) - 1))
                    cursor.configure(to=max(0, len(rows) - 1))
                    timeline.set(0)
                    cursor.set(0)
                draw_plot()
                update_legend()
            except Exception as exc:
                messagebox.showerror(self._tr("Erro", "Error"), f"{self._tr('Falha ao abrir o arquivo.', 'Failed to open file.')}\n{exc}")

        def merge_datalog():
            path = filedialog.askopenfilename(
                filetypes=[("VLOG", "*.vlog"), ("TXT", "*.txt"), ("Todos", "*.*")]
            )
            if not path:
                return
            try:
                headers, rows, content = _load_datalog_from_path(path)
                if not self._datalog_data["headers"]:
                    self._datalog_data = {"headers": headers, "rows": rows}
                    text.delete("1.0", "end")
                    text.insert("end", content)
                else:
                    if headers != self._datalog_data["headers"]:
                        messagebox.showerror(self._tr("Erro", "Error"), self._tr("Cabeçalhos diferentes. Não é possível mesclar.", "Different headers. Cannot merge."))
                        return
                    self._datalog_data["rows"].extend(rows)
                    text.insert("end", "\n" + content)
                for w in vars_inner.winfo_children():
                    w.destroy()
                vars_state.clear()
                for h in self._datalog_data["headers"]:
                    if h in ("timestamp", "t(s)"):
                        continue
                    var = tk.BooleanVar(value=False)
                    color = _get_datalog_color(h, len(vars_state))
                    chk = tk.Checkbutton(
                        vars_inner, text=h,
                        bg="#111111", fg="#cccccc", selectcolor="#111111",
                        activebackground="#111111", activeforeground="#cccccc",
                        variable=var, command=lambda: (draw_plot(), update_value_label(), update_legend())
                    )
                    chk.config(fg=color)
                    chk.pack(anchor="w", padx=6, pady=2)
                    vars_state[h] = var
                rows_all = self._datalog_data["rows"]
                if rows_all:
                    timeline.configure(to=max(0, len(rows_all) - 1))
                    cursor.configure(to=max(0, len(rows_all) - 1))
                clamp_cursor_to_window()
                draw_plot()
                update_legend()
            except Exception as exc:
                messagebox.showerror(self._tr("Erro", "Error"), f"{self._tr('Falha ao mesclar o arquivo.', 'Failed to merge file.')}\n{exc}")

        tk.Button(
            log_header, text=self._tr("Abrir", "Open"),
            bg="#0d7377", fg="white", relief="flat",
            padx=12, pady=6, font=("Arial", 9, "bold"),
            command=load_datalog
        ).pack(side="right")
        tk.Button(
            log_header, text=self._tr("Mesclar", "Merge"),
            bg="#444444", fg="white", relief="flat",
            padx=12, pady=6, font=("Arial", 9),
            command=merge_datalog
        ).pack(side="right", padx=6)

        timeline.configure(command=on_timeline)
        cursor.configure(command=on_cursor)
        plot_canvas.bind("<Configure>", lambda _e: draw_plot())

        # Atualizar protocolo/itens no controller
        proto_name, fps = self._get_protocol_config()
        self._comm.set_protocol(proto_name, fps, self._get_memory_size())
        self._comm.set_dash_map(self._get_dash_map())
        self._comm.set_items_def(self.definition.get("ITEMS", {}))

    # ================= DEFINITIONS =================
    # ================= DEFINITIONS =================
    def manage_definitions(self):
        win = tk.Toplevel(self)
        win.title("Definicoes ECU")
        win.geometry("400x450")
        win.configure(bg="#1e1e1e")
        self._apply_modal_icon(win)
        
        # Modal
        win.transient(self)
        win.grab_set()

        # Title
        tk.Label(
            win, text="Definicoes ECU",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 15), padx=20)

        # List frame
        list_frame = tk.Frame(win, bg="#1e1e1e")
        list_frame.pack(fill="both", expand=True, padx=20, pady=(0, 15))

        def render_defs():
            for w in list_frame.winfo_children():
                w.destroy()
            for f in sorted(os.listdir(DEFS_PATH)):
                if not f.endswith(".ecu"):
                    continue

                row = tk.Frame(list_frame, bg="#2a2a2a", relief="solid", bd=1)
                row.pack(fill="x", pady=5)

                tk.Label(
                    row, text=f,
                    bg="#2a2a2a", fg="#cccccc",
                    font=("Arial", 10)
                ).pack(side="left", padx=10, pady=8)
                
                tk.Button(
                    row, text="Excluir",
                    bg="#7d3a3a", fg="white", relief="flat",
                    padx=12, pady=6, font=("Arial", 9),
                    command=lambda x=f: self.delete_definition(x, render_defs)
                ).pack(side="right", padx=10, pady=8)

        render_defs()

        # Button frame
        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))

        tk.Button(
            btn_frame, text="Carregar Definicao",
            bg="#0d7377", fg="white", relief="flat", padx=20, pady=8,
            font=("Arial", 10, "bold"),
            command=lambda: (self.import_definition(), render_defs())
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Fechar",
            bg="#444444", fg="white", relief="flat", padx=20, pady=8,
            font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=5)

    def import_definition(self):
        path = filedialog.askopenfilename(
            filetypes=[("ECU definition", "*.ecu")]
        )
        if not path:
            return
        shutil.copy(path, DEFS_PATH)

    def delete_definition(self, name, refresh=None):
        if not messagebox.askyesno(
            "Confirmar Exclusao",
            f"Tem certeza que deseja excluir a definicao '{name}'?\n\nEsta acao nao pode ser desfeita!"
        ):
            return
        try:
            os.remove(f"{DEFS_PATH}/{name}")
        except Exception:
            return
        if refresh:
            refresh()

    # ================= PARSER =================
    def load_definition(self, path):
        """Carrega definicao 100% flexivel do arquivo .ecu"""
        data = {
            "DASHBOARD": [],
            "DASHMAP": {},
            "MENUS": {},
            "ITEMS": {},
            "INFO": {
                "description": "",
                "link": "",
                "author": "",
                "devices": "",
                "help_icon": None,
                "about_icon": None
            },
            "PROTOCOL": {
                "name": "vtune",
                "fps": "1"
            },
            "COMM": {
                "baud_default": "",
                "baud_list": "",
                "vid_pid": ""
            },
            "MEMORY": {
                "size": ""
            }
        }
        
        current_section = None
        current_menu = None
        current_window_id = None
        meta = {
            "items": {},
            "dashmap": {},
            "windows": {}
        }

        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            i += 1
            line_no = i
            
            if not line or line.startswith("#"):
                continue
            
            # Verificar secoes principais
            if line == "[DASHBOARD]":
                current_section = "DASHBOARD"
                continue
            elif line == "[MENUS]":
                current_section = "MENUS"
                continue
            elif line == "[ITEMS]":
                current_section = "ITEMS"
                continue
            elif line.startswith("[ITEMS:") and line.endswith("]"):
                current_section = "ITEMS_WINDOW"
                inner = line[len("[ITEMS:"):-1].strip()
                # Formato: [ITEMS:Titulo;icone;id]
                parts = [p.strip() for p in inner.split(";")]
                window_title = parts[0] if parts else "Janela"
                window_icon = parts[1] if len(parts) > 1 and parts[1] else None
                window_id = parts[2] if len(parts) > 2 and parts[2] else self._slugify(window_title)
                base_id = window_id
                idx = 2
                while window_id in data["ITEMS"]:
                    window_id = f"{base_id}_{idx}"
                    idx += 1
                data["ITEMS"][window_id] = {
                    "type": "WINDOW",
                    "title": window_title,
                    "items": [],
                    "help": "",
                    "icon": window_icon
                }
                meta["windows"][window_id] = line_no
                current_window_id = window_id
                continue
            elif line == "[INFO]":
                current_section = "INFO"
                continue
            elif line == "[COMM]":
                current_section = "COMM"
                continue
            elif line == "[MEMORY]":
                current_section = "MEMORY"
                continue
            elif line == "[DASHMAP]":
                current_section = "DASHMAP"
                continue
            elif line == "[PROTOCOL]":
                current_section = "PROTOCOL"
                continue
            
            # Dentro de INFO - metadados
            if current_section == "INFO" and line and not line.startswith("["):
                if "=" in line:
                    key, value = line.split("=", 1)
                    data["INFO"][key.strip()] = value.strip()
                continue

            # Dentro de COMM - comunicacao serial
            if current_section == "COMM" and line and not line.startswith("["):
                if "=" in line:
                    key, value = line.split("=", 1)
                    data["COMM"][key.strip()] = value.strip()
                continue

            # Dentro de PROTOCOL - protocolo e fps
            if current_section == "PROTOCOL" and line and not line.startswith("["):
                if "=" in line:
                    key, value = line.split("=", 1)
                    data["PROTOCOL"][key.strip()] = value.strip()
                continue

            # Dentro de MEMORY - tamanho da memoria
            if current_section == "MEMORY" and line and not line.startswith("["):
                if "=" in line:
                    key, value = line.split("=", 1)
                    data["MEMORY"][key.strip()] = value.strip()
                continue

            # Dentro de DASHMAP - mapeamento de endereco
            if current_section == "DASHMAP" and line and not line.startswith("["):
                if "=" in line:
                    key, value = line.split("=", 1)
                    name = key.strip()
                    data["DASHMAP"][name] = value.strip()
                    meta["dashmap"][name] = line_no
                continue
            
            # Dentro de MENUS, processar [SUBMENU:...] com ícone opcional
            if current_section == "MENUS":
                if line.startswith("[SUBMENU:") and line.endswith("]"):
                    # Formato: [SUBMENU:name] ou [SUBMENU:name:icon_path]
                    inner = line.split(":", 1)[1].strip("]")
                    parts = inner.rsplit(":", 1)  # Dividir pela última :
                    
                    if len(parts) == 2 and "/" in parts[1]:  # Tem ícone (contém /)
                        menu_name = parts[0]
                        menu_icon = parts[1]
                    else:
                        menu_name = inner
                        menu_icon = None
                    
                    current_menu = menu_name
                    data["MENUS"][menu_name] = {"items": [], "icon": menu_icon}
                elif current_menu and line and not line.startswith("["):
                    data["MENUS"][current_menu]["items"].append(line)
                continue
            
            # Dentro de DASHBOARD
            if current_section == "DASHBOARD" and line and not line.startswith("["):
                data["DASHBOARD"].append(line)
                continue
            
            # Dentro de ITEMS - definir cada item
            if current_section == "ITEMS":
                if "=" in line:
                    # Formato: item_name:icon_path=DEFINITION ou item_name=DEFINITION
                    item_part, item_def = line.split("=", 1)
                    item_part = item_part.strip()
                    item_def = item_def.strip()
                    
                    # Verificar se tem ícone
                    if ":" in item_part:
                        parts = item_part.rsplit(":", 1)
                        item_name = parts[0]
                        item_icon = parts[1] if "/" in parts[1] else None
                    else:
                        item_name = item_part
                        item_icon = None
                    
                    parsed = self._parse_item_definition(item_def)
                    parsed["icon"] = item_icon
                    data["ITEMS"][item_name] = parsed
                    meta["items"][item_name] = line_no
                continue

            if current_section == "ITEMS_WINDOW" and current_window_id:
                if "=" in line:
                    item_part, item_def = line.split("=", 1)
                    item_part = item_part.strip()
                    item_def = item_def.strip()
                    if ":" in item_part:
                        parts = item_part.rsplit(":", 1)
                        item_name = parts[0]
                        item_icon = parts[1] if "/" in parts[1] else None
                    else:
                        item_name = item_part
                        item_icon = None
                    parsed = self._parse_item_definition(item_def)
                    parsed["icon"] = item_icon
                    data["ITEMS"][item_name] = parsed
                    meta["items"][item_name] = line_no
                    try:
                        data["ITEMS"][current_window_id]["items"].append(item_name)
                    except Exception:
                        pass
                continue

        errors = self._validate_definition(data, meta)
        if errors:
            msg = "Erros encontrados na definicao .ecu:\n\n" + "\n".join(errors[:18])
            if len(errors) > 18:
                msg += f"\n... e mais {len(errors) - 18} erro(s)."
            messagebox.showerror("Erro na Definição", msg)
            return None

        return data

    def _validate_definition(self, data, meta):
        errors = []
        allowed_mem_types = {"U8", "S8", "U16", "S16", "U32", "S32"}

        # PROTOCOL
        try:
            fps = int(str(data.get("PROTOCOL", {}).get("fps", "1")).strip())
            if fps < 1:
                errors.append("PROTOCOL: fps deve ser >= 1.")
        except Exception:
            errors.append("PROTOCOL: fps invalido.")

        # MEMORY
        try:
            size_raw = str(data.get("MEMORY", {}).get("size", "")).strip()
            size = int(size_raw) if size_raw else 0
            if size <= 0:
                errors.append("MEMORY: size deve ser > 0.")
        except Exception:
            errors.append("MEMORY: size invalido.")

        # DASHMAP
        for name, raw in data.get("DASHMAP", {}).items():
            mem = self._parse_mem_part(raw)
            if not mem:
                line_no = meta.get("dashmap", {}).get(name)
                errors.append(f"DASHMAP '{name}' invalido (linha {line_no}).")
                continue
            mem_type = mem.get("type")
            if mem_type not in allowed_mem_types:
                line_no = meta.get("dashmap", {}).get(name)
                errors.append(f"DASHMAP '{name}' mem_type invalido (linha {line_no}).")

        # ITEMS
        items = data.get("ITEMS", {})
        for item_id, item_def in items.items():
            line_no = meta.get("items", {}).get(item_id)
            item_type = item_def.get("type")
            if item_type == "UNKNOWN":
                errors.append(f"ITEM '{item_id}' tipo desconhecido (linha {line_no}).")
                continue
            if item_type == "WINDOW":
                for child in item_def.get("items", []):
                    if child not in items:
                        errors.append(f"WINDOW '{item_id}' referencia item inexistente '{child}' (linha {line_no}).")
                continue

            mem = item_def.get("mem")
            if item_type in ("VALUES", "TABLE") and not mem:
                errors.append(f"ITEM '{item_id}' sem mem (@) (linha {line_no}).")
            elif mem:
                mem_type = mem.get("type")
                if mem_type not in allowed_mem_types:
                    errors.append(f"ITEM '{item_id}' mem_type invalido (linha {line_no}).")
                min_val = mem.get("min", None)
                max_val = mem.get("max", None)
                if min_val is not None and max_val is not None:
                    try:
                        if float(min_val) > float(max_val):
                            errors.append(f"ITEM '{item_id}' min > max (linha {line_no}).")
                    except Exception:
                        errors.append(f"ITEM '{item_id}' min/max invalidos (linha {line_no}).")

            if item_type == "VALUES":
                value_type = item_def.get("value_type", "text")
                min_val = item_def.get("min", None)
                max_val = item_def.get("max", None)
                if min_val is not None and max_val is not None:
                    try:
                        if float(min_val) > float(max_val):
                            errors.append(f"ITEM '{item_id}' min > max (linha {line_no}).")
                    except Exception:
                        errors.append(f"ITEM '{item_id}' min/max invalidos (linha {line_no}).")
                default = item_def.get("default", None)
                if value_type in ("spinbox", "slider", "multi_spinbox") and default is not None:
                    try:
                        d = float(default)
                        if min_val is not None and d < float(min_val):
                            errors.append(f"ITEM '{item_id}' default abaixo do min (linha {line_no}).")
                        if max_val is not None and d > float(max_val):
                            errors.append(f"ITEM '{item_id}' default acima do max (linha {line_no}).")
                    except Exception:
                        errors.append(f"ITEM '{item_id}' default invalido (linha {line_no}).")

        return errors

    def _slugify(self, text):
        result = []
        for ch in text.lower():
            if ch.isalnum():
                result.append(ch)
            else:
                result.append("_")
        slug = "".join(result).strip("_")
        while "__" in slug:
            slug = slug.replace("__", "_")
        return slug or "window"
    
    def _parse_item_definition(self, definition):
        """Parse de uma definicao de item"""
        # Formato: tipo:parametro1:parametro2...
        # TABLE:3D:8:16:Help text
        # TABLE:2D:8:Help text
        # VALUES:combobox:opt1:opt2:opt3:default:Help
        # VALUES:checkbox:default:Help
        # VALUES:multi_combobox:opt1:opt2:opt3:default:Help (múltiplas seleções)
        # VALUES:multi_spinbox:min:max:default:Help (múltiplos valores)
        
        mem_part = None
        if "@" in definition:
            definition, mem_part = definition.split("@", 1)

        parts = definition.split(":", 1)
        item_type = parts[0]
        params = parts[1] if len(parts) > 1 else ""
        
        if item_type == "TABLE":
            subparts = definition.split(":")
            table_type = subparts[1] if len(subparts) > 1 else "3D"
            
            # Para TABLE:2D, format é TABLE:2D:cols:help
            # Para TABLE:3D, format é TABLE:3D:rows:cols:help
            if table_type == "2D":
                try:
                    cols = int(subparts[2]) if len(subparts) > 2 else 16
                except ValueError:
                    cols = 16
                help_text = ":".join(subparts[3:]) if len(subparts) > 3 else ""
                x_default = None
                y_default = None
                axis_lock = False
                x_title = None
                y_title = None
                dash_x = None
                x_start = None
                x_end = None
                y_start = None
                y_end = None
                x_min = None
                x_max = None
                y_min = None
                y_max = None
                if "|" in help_text:
                    parts = [p.strip() for p in help_text.split("|") if p.strip()]
                    help_parts = []
                    for part in parts:
                        if part.lower().startswith("x="):
                            raw = part.split("=", 1)[1]
                            x_default = [v.strip() for v in raw.split(",") if v.strip()]
                        elif part.lower().startswith("y="):
                            raw = part.split("=", 1)[1]
                            y_default = [v.strip() for v in raw.split(",") if v.strip()]
                        elif part.lower().startswith("axis_lock"):
                            raw = part.split("=", 1)[1] if "=" in part else "1"
                            axis_lock = raw.strip().lower() in ("1", "true", "yes", "on")
                        elif part.lower().startswith("x_title"):
                            x_title = part.split("=", 1)[1].strip() if "=" in part else None
                        elif part.lower().startswith("y_title"):
                            y_title = part.split("=", 1)[1].strip() if "=" in part else None
                        elif part.lower().startswith("dash_x"):
                            dash_x = part.split("=", 1)[1].strip() if "=" in part else None
                        elif part.lower().startswith("x_start"):
                            try:
                                x_start = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("x_end"):
                            try:
                                x_end = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("y_start"):
                            try:
                                y_start = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("y_end"):
                            try:
                                y_end = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("x_min"):
                            try:
                                x_min = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("x_max"):
                            try:
                                x_max = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("y_min"):
                            try:
                                y_min = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("y_max"):
                            try:
                                y_max = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        else:
                            help_parts.append(part)
                    help_text = " | ".join(help_parts)
                rows = 2  # 2D tables tem 2 linhas (X e Y)
            else:  # 3D
                try:
                    rows = int(subparts[2]) if len(subparts) > 2 else 8
                except ValueError:
                    rows = 8
                try:
                    cols = int(subparts[3]) if len(subparts) > 3 else 16
                except ValueError:
                    cols = 16
                help_text = ":".join(subparts[4:]) if len(subparts) > 4 else ""
                axis_lock = False
                x_title = None
                y_title = None
                dash_x = None
                dash_y = None
                x_start = None
                x_end = None
                y_start = None
                y_end = None
                if "|" in help_text:
                    parts = [p.strip() for p in help_text.split("|") if p.strip()]
                    help_parts = []
                    for part in parts:
                        if part.lower().startswith("axis_lock"):
                            raw = part.split("=", 1)[1] if "=" in part else "1"
                            axis_lock = raw.strip().lower() in ("1", "true", "yes", "on")
                        elif part.lower().startswith("x_title"):
                            x_title = part.split("=", 1)[1].strip() if "=" in part else None
                        elif part.lower().startswith("y_title"):
                            y_title = part.split("=", 1)[1].strip() if "=" in part else None
                        elif part.lower().startswith("dash_x"):
                            dash_x = part.split("=", 1)[1].strip() if "=" in part else None
                        elif part.lower().startswith("dash_y"):
                            dash_y = part.split("=", 1)[1].strip() if "=" in part else None
                        elif part.lower().startswith("x_start"):
                            try:
                                x_start = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("x_end"):
                            try:
                                x_end = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("y_start"):
                            try:
                                y_start = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        elif part.lower().startswith("y_end"):
                            try:
                                y_end = float(part.split("=", 1)[1])
                            except Exception:
                                pass
                        else:
                            help_parts.append(part)
                    help_text = " | ".join(help_parts)
            
            result = {
                "type": "TABLE",
                "table_type": table_type,
                "rows": rows,
                "cols": cols,
                "help": help_text,
                "icon": None
            }
            if table_type == "2D":
                if x_default:
                    result["x_default"] = x_default
                if y_default:
                    result["y_default"] = y_default
                if axis_lock:
                    result["axis_lock"] = True
                if x_title:
                    result["x_title"] = x_title
                if y_title:
                    result["y_title"] = y_title
                if dash_x:
                    result["dash_2d"] = dash_x
                if x_start is not None:
                    result["x_start"] = x_start
                if x_end is not None:
                    result["x_end"] = x_end
                if y_start is not None:
                    result["y_start"] = y_start
                if y_end is not None:
                    result["y_end"] = y_end
                if x_min is not None:
                    result["x_min"] = x_min
                if x_max is not None:
                    result["x_max"] = x_max
                if y_min is not None:
                    result["y_min"] = y_min
                if y_max is not None:
                    result["y_max"] = y_max
            else:
                if axis_lock:
                    result["axis_lock"] = True
                if x_title:
                    result["x_title"] = x_title
                if y_title:
                    result["y_title"] = y_title
                if dash_x:
                    result["dash_x"] = dash_x
                if dash_y:
                    result["dash_y"] = dash_y
                if x_start is not None:
                    result["x_start"] = x_start
                if x_end is not None:
                    result["x_end"] = x_end
                if y_start is not None:
                    result["y_start"] = y_start
                if y_end is not None:
                    result["y_end"] = y_end
            if mem_part:
                result["mem"] = self._parse_mem_part(mem_part)
            return result
        
        elif item_type == "WINDOW":
            # Formato: WINDOW:TITULO:item1,item2,item3:Help
            subparts = definition.split(":")
            title = subparts[1] if len(subparts) > 1 else "Configuracoes"
            items_raw = subparts[2] if len(subparts) > 2 else ""
            items = [v.strip() for v in items_raw.replace(";", ",").split(",") if v.strip()]
            help_text = ":".join(subparts[3:]) if len(subparts) > 3 else ""
            result = {
                "type": "WINDOW",
                "title": title,
                "items": items,
                "help": help_text,
                "icon": None
            }
            return result
        
        elif item_type == "VALUES":
            subparts = definition.split(":")
            value_type = subparts[1] if len(subparts) > 1 else "text"
            
            result = {
                "type": "VALUES",
                "value_type": value_type,
                "options": [],
                "default": "",
                "help": "",
                "icon": None
            }
            
            if value_type == "combobox":
                # Formato: VALUES:combobox:opt1:opt2:opt3:default:Help
                if len(subparts) > 2:
                    raw_opts = subparts[2:-2] if len(subparts) > 4 else []
                    options = []
                    option_values = []
                    for opt in raw_opts:
                        if "=" in opt:
                            label, val = opt.split("=", 1)
                            options.append(label)
                            option_values.append(val)
                        else:
                            options.append(opt)
                            option_values.append(opt)
                    result["options"] = options
                    result["option_values"] = option_values
                    result["default"] = subparts[-2] if len(subparts) > 3 else ""
                    result["help"] = subparts[-1] if len(subparts) > 2 else ""
            
            elif value_type == "multi_combobox":
                # Formato: VALUES:multi_combobox:opt1:opt2:opt3:default:Help
                if len(subparts) > 2:
                    raw_opts = subparts[2:-2] if len(subparts) > 4 else []
                    options = []
                    option_values = []
                    for opt in raw_opts:
                        if "=" in opt:
                            label, val = opt.split("=", 1)
                            options.append(label)
                            option_values.append(val)
                        else:
                            options.append(opt)
                            option_values.append(opt)
                    result["options"] = options
                    result["option_values"] = option_values
                    result["default"] = subparts[-2] if len(subparts) > 3 else ""
                    result["help"] = subparts[-1] if len(subparts) > 2 else ""
            
            elif value_type == "checkbox":
                # Formato: VALUES:checkbox:default:Help
                result["default"] = subparts[2] if len(subparts) > 2 else "false"
                result["help"] = ":".join(subparts[3:]) if len(subparts) > 3 else ""
            
            elif value_type == "spinbox":
                # Formato: VALUES:spinbox:min:max:default:Help
                try:
                    result["min"] = int(subparts[2]) if len(subparts) > 2 else 0
                except ValueError:
                    result["min"] = 0
                try:
                    result["max"] = int(subparts[3]) if len(subparts) > 3 else 100
                except ValueError:
                    result["max"] = 100
                result["default"] = subparts[4] if len(subparts) > 4 else "0"
                result["help"] = ":".join(subparts[5:]) if len(subparts) > 5 else ""
            
            elif value_type == "slider":
                # Formato: VALUES:slider:min:max:default:Help
                try:
                    result["min"] = float(subparts[2]) if len(subparts) > 2 else 0
                except ValueError:
                    result["min"] = 0
                try:
                    result["max"] = float(subparts[3]) if len(subparts) > 3 else 100
                except ValueError:
                    result["max"] = 100
                result["default"] = subparts[4] if len(subparts) > 4 else "0"
                result["help"] = ":".join(subparts[5:]) if len(subparts) > 5 else ""

            elif value_type == "dashbar":
                # Formato: VALUES:dashbar:dash_key:min:max:label:Help
                result["dash_key"] = subparts[2] if len(subparts) > 2 else ""
                try:
                    result["min"] = float(subparts[3]) if len(subparts) > 3 else 0
                except ValueError:
                    result["min"] = 0
                try:
                    result["max"] = float(subparts[4]) if len(subparts) > 4 else 100
                except ValueError:
                    result["max"] = 100
                result["label"] = subparts[5] if len(subparts) > 5 else result["dash_key"]
                result["help"] = ":".join(subparts[6:]) if len(subparts) > 6 else ""
            
            elif value_type == "multi_spinbox":
                # Formato: VALUES:multi_spinbox:min:max:default:Help
                try:
                    result["min"] = int(subparts[2]) if len(subparts) > 2 else 0
                except ValueError:
                    result["min"] = 0
                try:
                    result["max"] = int(subparts[3]) if len(subparts) > 3 else 100
                except ValueError:
                    result["max"] = 100
                result["default"] = subparts[4] if len(subparts) > 4 else "0"
                result["help"] = ":".join(subparts[5:]) if len(subparts) > 5 else ""
            
            elif value_type == "math":
                # Formato: VALUES:math:formula:inputs:default:Help
                result["formula"] = subparts[2] if len(subparts) > 2 else "x"
                inputs_raw = subparts[3] if len(subparts) > 3 else ""
                result["inputs"] = [v.strip() for v in inputs_raw.split(",") if v.strip()]
                result["default"] = subparts[4] if len(subparts) > 4 else "0"
                result["help"] = ":".join(subparts[5:]) if len(subparts) > 5 else ""
            
            elif value_type == "color":
                # Formato: VALUES:color:RGB|RGBA:default:Help
                result["mode"] = subparts[2] if len(subparts) > 2 else "RGB"
                result["default"] = subparts[3] if len(subparts) > 3 else "0,0,0"
                result["help"] = ":".join(subparts[4:]) if len(subparts) > 4 else ""
            
            elif value_type == "rtc":
                # Formato: VALUES:rtc:default:Help
                result["default"] = subparts[2] if len(subparts) > 2 else ""
                result["help"] = ":".join(subparts[3:]) if len(subparts) > 3 else ""
            
            if mem_part:
                result["mem"] = self._parse_mem_part(mem_part)
            return result
        
        result = {"type": "UNKNOWN", "icon": None}
        if mem_part:
            result["mem"] = self._parse_mem_part(mem_part)
        return result

    def _parse_mem_part(self, mem_part):
        parts = mem_part.split(":")
        if len(parts) < 2:
            return None
        addr_str = parts[0].strip()
        mem_type = parts[1].strip().upper()
        scale = 1.0
        offset = 0.0
        unit = ""
        if len(parts) >= 3:
            try:
                scale = float(parts[2])
            except ValueError:
                scale = 1.0
        if len(parts) >= 4:
            try:
                offset = float(parts[3])
            except ValueError:
                offset = 0.0
        if len(parts) >= 5:
            unit = parts[4].strip()
        min_val = None
        max_val = None
        if len(parts) >= 6:
            try:
                min_val = float(parts[5])
            except ValueError:
                min_val = None
        if len(parts) >= 7:
            try:
                max_val = float(parts[6])
            except ValueError:
                max_val = None

        try:
            if addr_str.lower().startswith("0x"):
                addr = int(addr_str, 16)
            else:
                addr = int(addr_str)
        except ValueError:
            return None

        return {
            "addr": addr,
            "type": mem_type,
            "scale": scale,
            "offset": offset,
            "unit": unit,
            "min": min_val,
            "max": max_val
        }
    
    # ================= COMUNICACAO =================
    def _parse_baud_list(self, value):
        if not value:
            return []
        items = [v.strip() for v in value.replace(";", ",").split(",") if v.strip()]
        result = []
        for item in items:
            try:
                result.append(int(item))
            except ValueError:
                pass
        return result

    def _parse_vid_pid_list(self, value):
        if not value:
            return []
        items = [v.strip() for v in value.replace(";", ",").split(",") if v.strip()]
        result = []
        for item in items:
            if ":" not in item:
                continue
            vid_str, pid_str = item.split(":", 1)
            try:
                vid = int(vid_str, 16)
                pid = int(pid_str, 16)
                result.append((vid, pid))
            except ValueError:
                continue
        return result

    def _get_comm_defaults(self):
        comm = self.definition.get("COMM", {}) if self.definition else {}
        baud_list = self._parse_baud_list(comm.get("baud_list", ""))
        baud_default = comm.get("baud_default", "")
        try:
            baud_default = int(baud_default)
        except ValueError:
            baud_default = None
        if not baud_list:
            baud_list = [9600, 19200, 38400, 57600, 115200]
        if baud_default is None:
            baud_default = baud_list[0]
        vid_pid = self._parse_vid_pid_list(comm.get("vid_pid", ""))
        return baud_list, baud_default, vid_pid

    def _get_protocol_config(self):
        proto = self.definition.get("PROTOCOL", {}) if self.definition else {}
        name = proto.get("name", "vtune").strip().lower()
        fps_raw = proto.get("fps", "1").strip()
        try:
            fps = int(fps_raw)
        except ValueError:
            fps = 1
        if fps < 1:
            fps = 1
        return name, fps

    def _get_memory_size(self):
        mem = self.definition.get("MEMORY", {}) if self.definition else {}
        size = mem.get("size", "")
        try:
            return int(size)
        except ValueError:
            return 64

    def _get_dash_map(self):
        dashmap_raw = self.definition.get("DASHMAP", {}) if self.definition else {}
        result = {}
        for name, value in dashmap_raw.items():
            mem = self._parse_mem_part(value)
            if mem:
                result[name] = mem
        return result

    def _get_dash_values(self):
        try:
            return self._dash_last_values or {}
        except Exception:
            return {}

    def _on_dash_update(self, values):
        self._dash_last_values = values
        if self._udp and self._udp.enabled:
            self._udp.send(values)
        if self._udp_preview_label:
            try:
                self._udp_preview_label.config(text=self._udp.build_preview(values))
            except Exception:
                pass
        for name, data in values.items():
            value, unit, mem_type = data
            label = self._dash_value_labels.get(name)
            if not label:
                continue
            if mem_type in ("U16", "S16", "U8", "S8"):
                text = f"{int(value)}"
            else:
                text = f"{value:.2f}"
            if unit:
                text = f"{text} {unit}"
            label.config(text=text)
            if name in self._scope_history:
                self._scope_history[name].append(value)
                mm = self._scope_minmax.get(name, {"min": None, "max": None})
                mm_min = mm.get("min")
                mm_max = mm.get("max")
                if mm_min is None or value < mm_min:
                    mm_min = value
                if mm_max is None or value > mm_max:
                    mm_max = value
                self._scope_minmax[name] = {"min": mm_min, "max": mm_max}
                mm_label = self._dash_minmax_labels.get(name)
                if mm_label and mm_min is not None and mm_max is not None:
                    mm_label.config(text=f"min: {mm_min:.0f}  max: {mm_max:.0f}")
        self._draw_scope()

    def _draw_scope(self):
        if not self._scope_canvas:
            return
        for name, c in self._scope_canvas.items():
            c.delete("all")
            w = c.winfo_width()
            h = c.winfo_height()
            if w <= 10 or h <= 10:
                continue
            pad = 12
            for i in range(1, 4):
                y = pad + i * (h - 2 * pad) / 4
                c.create_line(pad, y, w - pad, y, fill="#222222")
            hist = self._scope_history.get(name, [])
            if len(hist) < 2:
                continue
            color = self._scope_colors.get(name, "#00ffcc")
            mm = self._scope_minmax.get(name, {})
            vmin = mm.get("min")
            vmax = mm.get("max")
            if vmin is None or vmax is None:
                vals = list(hist)
                vmin = min(vals)
                vmax = max(vals)
            if vmax == vmin:
                vmax += 1.0
            points = []
            for i, v in enumerate(hist):
                x = pad + (i / max(1, len(hist) - 1)) * (w - 2 * pad)
                y = pad + (1 - (v - vmin) / (vmax - vmin)) * (h - 2 * pad)
                points.append((x, y))
            for i in range(len(points) - 1):
                c.create_line(points[i][0], points[i][1], points[i+1][0], points[i+1][1], fill=color, width=2)

    def _ensure_ttk_style(self):
        if self._ttk_styled:
            return
        try:
            style = ttk.Style()
            try:
                style.theme_use("clam")
            except Exception:
                pass
            style.configure("Dark.TNotebook", background="#1e1e1e", borderwidth=0)
            style.configure("Dark.TNotebook.Tab", background="#2a2a2a", foreground="#cccccc", padding=[10, 4])
            style.map("Dark.TNotebook.Tab", background=[("selected", "#333333")], foreground=[("selected", "#00ffcc")])
        except Exception:
            pass
        self._ttk_styled = True

    def _open_pull_modal(self):
        if not self._comm.is_connected():
            messagebox.showwarning("Aviso", "Conecte a ECU antes de puxar configs.")
            return
        if not messagebox.askyesno("Confirmar", "Deseja puxar as configuracoes? Isso pode sobrescrever os dados locais."):
            return
        win = tk.Toplevel(self)
        win.title("Puxar Configurações")
        win.geometry("420x220")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()

        tk.Label(
            win, text="Puxando configurações...",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 10))

        log = tk.Text(win, height=5, bg="#2a2a2a", fg="#cccccc", font=("Courier", 9))
        log.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        log.insert("end", "Solicitando snapshot...\n")
        log.see("end")

        ok_btn = tk.Button(
            win, text="OK",
            bg="#0d7377", fg="white", relief="flat",
            padx=20, pady=6, font=("Arial", 10, "bold"),
            state="disabled",
            command=win.destroy
        )
        ok_btn.pack(pady=(0, 12))

        def on_pull_update(info):
            def _ui():
                phase = info.get("phase", "")
                if phase == "item":
                    item = info.get("item", "")
                    value = info.get("value", "")
                    log.insert("end", f"Puxado: {item} = {value}\n")
                    log.see("end")
                if phase == "done":
                    log.insert("end", "Snapshot aplicado no projeto.\n")
                    log.see("end")
                    ok_btn.config(state="normal")
            self.after(0, _ui)

        self._comm.on_pull_progress = on_pull_update
        self._comm.pull_all_configs()

    def _open_push_modal(self):
        if not self._comm.is_connected():
            messagebox.showwarning("Aviso", "Conecte a ECU antes de enviar configs.")
            return
        if not messagebox.askyesno("Confirmar", "Deseja enviar as configuracoes? Isso pode sobrescrever os dados da ECU."):
            return
        win = tk.Toplevel(self)
        win.title("Enviar Configurações")
        win.geometry("420x240")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()

        tk.Label(
            win, text="Enviando configurações...",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 10))

        log = tk.Text(win, height=6, bg="#2a2a2a", fg="#cccccc", font=("Courier", 9))
        log.pack(fill="both", expand=True, padx=20, pady=(0, 15))
        log.insert("end", "Iniciando envio...\n")
        log.see("end")

        ok_btn = tk.Button(
            win, text="OK",
            bg="#0d7377", fg="white", relief="flat",
            padx=20, pady=6, font=("Arial", 10, "bold"),
            state="disabled",
            command=win.destroy
        )
        ok_btn.pack(pady=(0, 12))

        def on_push_update(info):
            def _ui():
                phase = info.get("phase", "")
                if phase == "send":
                    item = info.get("item", "")
                    value = info.get("value", "")
                    log.insert("end", f"Enviado: {item} = {value}\n")
                    log.see("end")
                elif phase == "done":
                    log.insert("end", "Envio finalizado.\n")
                    log.see("end")
                    ok_btn.config(state="normal")
            self.after(0, _ui)

        self._comm.on_push_progress = on_push_update

        def _run():
            self._comm.push_all_configs()

        threading.Thread(target=_run, daemon=True).start()

    def _open_diff_modal(self):
        if not self._comm.is_connected():
            messagebox.showwarning("Aviso", "Conecte a ECU antes de comparar.")
            return

        def on_snapshot(_payload):
            try:
                self._comm.on_snapshot = None
                self._show_diff_modal()
            except Exception:
                pass

        self._comm.on_snapshot = on_snapshot
        self._comm.request_snapshot()

    def _show_diff_modal(self):
        diffs = self._comm.diff_configs()
        win = tk.Toplevel(self)
        win.title("Diferenças")
        win.geometry("640x360")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        self._apply_modal_icon(win)

        header = tk.Frame(win, bg="#1e1e1e")
        header.pack(fill="x", padx=10, pady=(10, 5))
        tk.Label(header, text="Item", bg="#1e1e1e", fg="#00ffcc", font=("Arial", 10, "bold")).pack(side="left", padx=10)
        tk.Label(header, text="Local", bg="#1e1e1e", fg="#00ffcc", font=("Arial", 10, "bold")).pack(side="left", padx=120)
        tk.Label(header, text="ECU", bg="#1e1e1e", fg="#00ffcc", font=("Arial", 10, "bold")).pack(side="left", padx=120)

        list_frame = tk.Frame(win, bg="#1e1e1e")
        list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        if not diffs:
            tk.Label(list_frame, text="Nenhuma Diferença encontrada.", bg="#1e1e1e", fg="#cccccc").pack(pady=20)
            return

        for item_id, local_val, ecu_val in diffs:
            row = tk.Frame(list_frame, bg="#2a2a2a")
            row.pack(fill="x", pady=2)
            tk.Label(row, text=item_id, bg="#2a2a2a", fg="#cccccc", width=20, anchor="w").pack(side="left", padx=6)
            tk.Label(row, text=str(local_val), bg="#2a2a2a", fg="#ffcc00", width=20, anchor="w").pack(side="left", padx=6)
            tk.Label(row, text=str(ecu_val), bg="#2a2a2a", fg="#ff6666", width=20, anchor="w").pack(side="left", padx=6)

    def _apply_comm_status(self, status, msg=""):
        self.connection_status = status
        if msg and status == "ERROR":
            self._last_comm_error = msg
            try:
                print(f"[COMM ERROR] {msg}")
            except Exception:
                pass
        if hasattr(self, "comm_menu") and hasattr(self, "comm_status_index"):
            label = f"Status: {status}"
            if msg and status == "ERROR":
                safe = " ".join(str(msg).split())
                if len(safe) > 80:
                    safe = safe[:77] + "..."
                label = f"Status: {status} - {safe}"
            try:
                self.comm_menu.entryconfig(self.comm_status_index, label=label)
            except Exception:
                pass
        if status == "CONNECTED":
            self._comm.start_dash_stream()
            if self._reconnect_job:
                try:
                    self.after_cancel(self._reconnect_job)
                except Exception:
                    pass
                self._reconnect_job = None
            if hasattr(self, "comm_menu"):
                try:
                    self.comm_menu.entryconfig(self._comm_pull_index, state="normal")
                    self.comm_menu.entryconfig(self._comm_push_index, state="normal")
                    self.comm_menu.entryconfig(self._comm_diff_index, state="normal")
                except Exception:
                    pass
            if self._is_check_sync_enabled() and not self._sync_checked:
                self._sync_checked = True
                self._pending_sync_check = False
                self._check_sync_after_snapshot()
        elif status in ("DISCONNECTED", "ERROR"):
            if status == "ERROR":
                try:
                    if self._comm.is_connected():
                        self._comm.disconnect()
                except Exception:
                    pass
            self._comm.stop_dash_stream()
            self._sync_checked = False
            self._comm.on_snapshot = None
            if hasattr(self, "comm_menu"):
                try:
                    self.comm_menu.entryconfig(self._comm_pull_index, state="disabled")
                    self.comm_menu.entryconfig(self._comm_push_index, state="disabled")
                    self.comm_menu.entryconfig(self._comm_diff_index, state="disabled")
                except Exception:
                    pass
            self._schedule_reconnect()

    def _schedule_reconnect(self):
        if not self._is_auto_connect_enabled():
            return
        if self.connection_status == "CONNECTED":
            return
        if self._reconnect_job:
            return
        try:
            if self._comm.is_connected():
                return
            if self._comm.is_connecting():
                return
        except Exception:
            pass
        self._reconnect_job = self.after(2000, self._attempt_reconnect)

    def _attempt_reconnect(self):
        self._reconnect_job = None
        try:
            if self._comm.is_connecting():
                return
            if self._comm.is_connected():
                return
        except Exception:
            pass
        if self.connection_status == "CONNECTED":
            return
        if not self.project_name:
            return
        if not self._is_auto_connect_enabled():
            return
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        if "COMMUNICATION" not in cfg:
            return
        conn_type = cfg["COMMUNICATION"].get("type", "serial").strip().lower()
        if conn_type in ("wireless", "network"):
            host = cfg["COMMUNICATION"].get("host", "").strip()
            try:
                port = int(cfg["COMMUNICATION"].get("net_port", ""))
            except Exception:
                port = None
            if not host or not port:
                return
            self._comm.set_connection_type("wireless")
            self._comm.set_network_target(host, port)
            self._comm.connect_async()
        else:
            port = cfg["COMMUNICATION"].get("port", "").strip()
            try:
                baud = int(cfg["COMMUNICATION"].get("baud", ""))
            except Exception:
                baud = None
            if not port or not baud:
                return
            self._comm.set_connection_type("serial")
            self._comm.set_baud(baud)
            self._comm.set_port(port)
            self._comm.connect_async()
        self._schedule_reconnect()

    def _check_sync_after_snapshot(self):
        if not self._comm.is_connected():
            return
        def on_snapshot(payload):
            self._comm.on_snapshot = None
            diffs = self._comm.diff_configs()
            if diffs:
                self._show_diff_modal()
        self._comm.on_snapshot = on_snapshot
        self._comm.request_snapshot()

    def open_sync_config(self):
        """Abre janela com opcoes de sincronia/envio ao salvar."""
        if not self.project_name:
            messagebox.showwarning("Aviso", "Carregue um projeto primeiro")
            return

        win = tk.Toplevel(self)
        win.title("Sincronia / Envio")
        win.geometry("420x260")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        self._apply_modal_icon(win)

        tk.Label(
            win, text="Sincronia / Envio",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 15), padx=20)

        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")

        auto_push_var = tk.BooleanVar(value=True)
        check_sync_var = tk.BooleanVar(value=False)
        if "COMMUNICATION" in cfg:
            flag_push = cfg["COMMUNICATION"].get("auto_push_on_save", "true").strip().lower()
            auto_push_var.set(flag_push not in ("0", "false", "no", "off"))
            flag_sync = cfg["COMMUNICATION"].get("check_sync_on_connect", "false").strip().lower()
            check_sync_var.set(flag_sync in ("1", "true", "yes", "on"))

        auto_push_icon = IconManager.load_icon("win7/183.png", 16)
        tk.Checkbutton(
            win,
            text="Enviar configs ao salvar (se conectado)",
            bg="#1e1e1e",
            fg="#cccccc",
            variable=auto_push_var,
            image=auto_push_icon,
            compound="left"
        ).pack(anchor="w", padx=20, pady=(0, 10))
        win._auto_push_icon = auto_push_icon

        sync_icon = IconManager.load_icon("win7/173.png", 16)
        tk.Checkbutton(
            win,
            text="Ao conectar, abrir Diferenças automaticamente",
            bg="#1e1e1e",
            fg="#cccccc",
            variable=check_sync_var,
            image=sync_icon,
            compound="left"
        ).pack(anchor="w", padx=20, pady=(0, 15))
        win._sync_icon = sync_icon

        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))

        def salvar():
            if "COMMUNICATION" not in cfg:
                cfg["COMMUNICATION"] = {}
            cfg["COMMUNICATION"]["auto_push_on_save"] = "true" if auto_push_var.get() else "false"
            cfg["COMMUNICATION"]["check_sync_on_connect"] = "true" if check_sync_var.get() else "false"
            with open(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}", "w") as f:
                cfg.write(f)
            messagebox.showinfo("Sucesso", "Configuração salva.")
            win.destroy()

        tk.Button(
            btn_frame, text="Salvar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10, "bold"),
            command=salvar
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=5)

    def _update_project_memory_from_value(self, value_def, saved):
        mem = value_def.get("mem")
        if not mem or "value" not in saved:
            return
        payload = self._comm.encode_value_payload(saved.get("value"), value_def)
        if payload is None:
            return
        self._write_fw_memory(mem.get("addr", 0), payload)

    def _update_project_memory_from_table(self, table_def, saved):
        mem = table_def.get("mem")
        if not mem:
            return
        payload = self._comm.encode_table_payload(saved, table_def)
        if payload is None:
            return
        self._write_fw_memory(mem.get("addr", 0), payload)

    def _write_fw_memory(self, addr, payload):
        if not self.project_name:
            return
        size = self._get_memory_size()
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        if "FW_MEMORY" not in cfg:
            cfg["FW_MEMORY"] = {}
        raw = cfg["FW_MEMORY"].get("data", "")
        if len(raw) != size * 2:
            mem = bytearray([0] * size)
        else:
            try:
                mem = bytearray.fromhex(raw)
            except Exception:
                mem = bytearray([0] * size)
        if addr < 0:
            return
        end = addr + len(payload)
        if end > len(mem):
            # Expande se necessario
            mem.extend([0] * (end - len(mem)))
        mem[addr:end] = payload
        cfg["FW_MEMORY"]["data"] = mem.hex()
        cfg["FW_MEMORY"]["size"] = str(max(size, len(mem)))
        with open(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}", "w") as f:
            cfg.write(f)

    def _init_project_defaults(self):
        if not self.project_name or not self.definition:
            return
        path = f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}"
        cfg = configparser.ConfigParser()
        cfg.read(path, encoding="utf-8")

        items_def = self.definition.get("ITEMS", {})
        changed = False

        for item_id, item_def in items_def.items():
            item_type = item_def.get("type")
            if item_type == "VALUES":
                section_name = f"DATA:{item_id}"
                if cfg.has_section(section_name) and "value" in cfg[section_name]:
                    raw_val = cfg[section_name].get("value", "")
                    value_type = item_def.get("value_type", "text")
                    fixed_val = raw_val
                    if value_type == "combobox":
                        options = item_def.get("options", [])
                        option_values = item_def.get("option_values", [])
                        if option_values and raw_val in options:
                            fixed_val = option_values[options.index(raw_val)]
                        elif option_values and raw_val in option_values:
                            fixed_val = raw_val
                        elif options and raw_val in options:
                            fixed_val = raw_val
                        elif option_values:
                            fixed_val = option_values[0]
                        elif options:
                            fixed_val = options[0]
                    elif value_type in ("spinbox", "slider"):
                        min_val = item_def.get("min")
                        max_val = item_def.get("max")
                        mem = item_def.get("mem") or {}
                        if min_val is None:
                            min_val = mem.get("min")
                        if max_val is None:
                            max_val = mem.get("max")
                        try:
                            num = float(raw_val)
                            if min_val is not None:
                                num = max(num, float(min_val))
                            if max_val is not None:
                                num = min(num, float(max_val))
                            fixed_val = str(int(num)) if value_type == "spinbox" else str(num)
                        except Exception:
                            pass
                    elif value_type == "checkbox":
                        fixed_val = "true" if str(raw_val).lower() in ("true", "1", "sim", "yes") else "false"
                    if str(fixed_val) != str(raw_val):
                        cfg.set(section_name, "value", str(fixed_val))
                        self._update_project_memory_from_value(item_def, {"value": fixed_val})
                        changed = True
                    continue
                default = item_def.get("default", "")
                value_type = item_def.get("value_type", "text")
                if value_type == "combobox":
                    options = item_def.get("options", [])
                    option_values = item_def.get("option_values", [])
                    if option_values and default in options:
                        default = option_values[options.index(default)]
                    elif option_values and default in option_values:
                        default = default
                    elif option_values:
                        default = option_values[0]
                    elif options:
                        default = options[0]
                if not cfg.has_section(section_name):
                    cfg.add_section(section_name)
                cfg.set(section_name, "value", str(default))
                self._update_project_memory_from_value(item_def, {"value": default})
                changed = True
            elif item_type == "TABLE":
                if "CONFIG" in cfg and item_id in cfg["CONFIG"]:
                    continue
                rows = item_def.get("rows", 8)
                cols = item_def.get("cols", 16)
                data = {}
                if item_def.get("table_type") == "2D":
                    x_defaults = item_def.get("x_default")
                    y_defaults = item_def.get("y_default")
                    for c in range(cols):
                        if x_defaults and c < len(x_defaults):
                            try:
                                data[f"0_{c}"] = float(x_defaults[c])
                            except Exception:
                                data[f"0_{c}"] = c
                        else:
                            data[f"0_{c}"] = c
                        if y_defaults and c < len(y_defaults):
                            try:
                                data[f"1_{c}"] = float(y_defaults[c])
                            except Exception:
                                data[f"1_{c}"] = 0
                        else:
                            data[f"1_{c}"] = 0
                else:
                    for r in range(rows):
                        for c in range(cols):
                            data[f"{r}_{c}"] = 0
                if "CONFIG" not in cfg:
                    cfg["CONFIG"] = {}
                try:
                    import json
                    cfg["CONFIG"][item_id] = json.dumps(data)
                except Exception:
                    cfg["CONFIG"][item_id] = "{}"
                self._update_project_memory_from_table(item_def, data)
                changed = True

        if changed:
            with open(path, "w", encoding="utf-8") as f:
                cfg.write(f)

    def _start_status_poller(self):
        if self._status_poller_started:
            return
        self._status_poller_started = True
        self._comm.start()

    def _auto_connect_on_open(self):
        if not self.project_name:
            return
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        baud_list, baud_default, vid_pid = self._get_comm_defaults()

        if "COMMUNICATION" in cfg:
            auto_flag = cfg["COMMUNICATION"].get("auto_connect", "true").strip().lower()
            if auto_flag in ("0", "false", "no", "off"):
                return

        conn_type = "serial"
        if "COMMUNICATION" in cfg:
            conn_type = cfg["COMMUNICATION"].get("type", "serial").strip().lower()
        if conn_type in ("wireless", "network"):
            host = cfg["COMMUNICATION"].get("host", "").strip() if "COMMUNICATION" in cfg else ""
            try:
                net_port = int(cfg["COMMUNICATION"].get("net_port", "").strip()) if "COMMUNICATION" in cfg else None
            except Exception:
                net_port = None
            if not host or not net_port:
                return
            self._comm.set_connection_type("wireless")
            self._comm.set_network_target(host, net_port)
            self._comm.connect_async()
            self._schedule_reconnect()
            return

        port = None
        baud = None
        if "COMMUNICATION" in cfg:
            port = cfg["COMMUNICATION"].get("port", "").strip() or None
            try:
                baud = int(cfg["COMMUNICATION"].get("baud", "").strip())
            except Exception:
                baud = None
        if baud is None:
            baud = baud_default

        if not port:
            ports = self._comm.list_ports(vid_pid)
            if ports:
                port = ports[0]["port"]
        if not port:
            return

        self._comm.set_connection_type("serial")
        self._comm.set_baud(baud)
        self._comm.set_port(port)
        self._comm.connect_async()
        self._schedule_reconnect()
    def open_connection_type_config(self):
        """Modal separado para selecionar o tipo de conexão."""
        if not self.project_name:
            messagebox.showwarning("Aviso", "Carregue um projeto primeiro")
            return

        win = tk.Toplevel(self)
        win.title("Tipo de Conexao")
        win.geometry("360x240")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        self._apply_modal_icon(win)

        tk.Label(
            win, text="Tipo de Conexão",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 20), padx=20)

        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        saved_type = "serial"
        if "COMMUNICATION" in cfg:
            saved_type = cfg["COMMUNICATION"].get("type", "serial").strip().lower()
        if saved_type not in ("serial", "wireless", "network"):
            saved_type = "serial"
        type_var = tk.StringVar(value="wireless" if saved_type in ("wireless", "network") else "serial")

        def _make_choice(parent, text, value):
            btn = tk.Button(
                parent, text=text,
                bg="#2a2a2a", fg="#cccccc",
                activebackground="#0d7377", activeforeground="white",
                relief="flat", padx=16, pady=10, font=("Arial", 10, "bold"),
                command=lambda: _select(value)
            )
            return btn

        def _select(value):
            type_var.set(value)
            if value == "serial":
                btn_serial.config(bg="#0d7377", fg="white")
                btn_wireless.config(bg="#2a2a2a", fg="#cccccc")
            else:
                btn_wireless.config(bg="#0d7377", fg="white")
                btn_serial.config(bg="#2a2a2a", fg="#cccccc")

        btn_row = tk.Frame(win, bg="#1e1e1e")
        btn_row.pack(fill="x", padx=20, pady=(6, 4))

        btn_serial = _make_choice(btn_row, "Serial", "serial")
        btn_serial.pack(side="left", expand=True, fill="x", padx=(0, 6))

        btn_wireless = _make_choice(btn_row, "Wireless (TCP)", "wireless")
        btn_wireless.pack(side="left", expand=True, fill="x", padx=(6, 0))

        _select(type_var.get())

        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(20, 10))

        def salvar():
            cfg = configparser.ConfigParser()
            cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
            if "COMMUNICATION" not in cfg:
                cfg["COMMUNICATION"] = {}
            cfg["COMMUNICATION"]["type"] = type_var.get().strip().lower()
            with open(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}", "w") as f:
                cfg.write(f)
            messagebox.showinfo("Sucesso", "Tipo de conexão salvo")
            win.destroy()

        tk.Button(
            btn_frame, text="Salvar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10, "bold"),
            command=salvar
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=5)

    def open_serial_config(self):
        """Abre a configuração correspondente ao tipo salvo."""
        if not self.project_name:
            messagebox.showwarning("Aviso", "Carregue um projeto primeiro")
            return

        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        saved_type = "serial"
        if "COMMUNICATION" in cfg:
            saved_type = cfg["COMMUNICATION"].get("type", "serial").strip().lower()
        if saved_type in ("wireless", "network"):
            self._open_wireless_config_modal()
        else:
            self._open_serial_config_modal()

    def _open_serial_config_modal(self):
        win = tk.Toplevel(self)
        win.title("Configurar Conexao - Serial")
        win.geometry("450x420")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        self._apply_modal_icon(win)

        tk.Label(
            win, text="Configuração da Conexão (Serial)",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 20), padx=20)

        baud_list, baud_default, vid_pid = self._get_comm_defaults()
        ports = self._comm.list_ports(vid_pid)
        port_list = [p["port"] for p in ports]
        if not port_list:
            port_list = ["COM1", "COM2", "COM3", "/dev/ttyUSB0"]

        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        saved_port = None
        saved_baud = None
        if "COMMUNICATION" in cfg:
            saved_port = cfg["COMMUNICATION"].get("port", "").strip() or None
            try:
                saved_baud = int(cfg["COMMUNICATION"].get("baud", "").strip())
            except Exception:
                saved_baud = None

        default_port = port_list[0]
        if saved_port and saved_port in port_list:
            default_port = saved_port

        tk.Label(
            win, text="Porta Serial",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(anchor="w", padx=20, pady=(0, 5))

        port_var = tk.StringVar(value=default_port)
        port_combo = tk.OptionMenu(win, port_var, *port_list)
        port_combo.configure(bg="#2a2a2a", fg="#cccccc", activebackground="#3a3a3a")
        port_combo.pack(fill="x", padx=20, pady=(0, 15))

        tk.Label(
            win, text="Taxa de Baud",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(anchor="w", padx=20, pady=(0, 5))

        default_baud = baud_default
        if saved_baud in baud_list:
            default_baud = saved_baud
        baud_var = tk.StringVar(value=str(default_baud))
        baud_combo = tk.OptionMenu(win, baud_var, *[str(b) for b in baud_list])
        baud_combo.configure(bg="#2a2a2a", fg="#cccccc", activebackground="#3a3a3a")
        baud_combo.pack(fill="x", padx=20, pady=(0, 20))

        auto_var = tk.BooleanVar(value=True)
        if "COMMUNICATION" in cfg:
            auto_flag = cfg["COMMUNICATION"].get("auto_connect", "true").strip().lower()
            auto_var.set(auto_flag not in ("0", "false", "no", "off"))

        tk.Checkbutton(
            win,
            text="Conectar automaticamente ao abrir o projeto",
            bg="#1e1e1e",
            fg="#cccccc",
            variable=auto_var
        ).pack(anchor="w", padx=20, pady=(0, 10))

        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))

        def procurar():
            self.open_port_scanner(port_var)

        def conectar():
            port = port_var.get()
            try:
                baud = int(baud_var.get())
            except Exception:
                messagebox.showwarning("Aviso", "Baud inválido")
                return
            self._comm.set_connection_type("serial")
            self._comm.set_baud(baud)
            self._comm.set_port(port)
            started = self._comm.connect_async()
            if not started:
                messagebox.showwarning("Aviso", "Conexão já em andamento")
                return

        def salvar():
            cfg = configparser.ConfigParser()
            cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
            if "COMMUNICATION" not in cfg:
                cfg["COMMUNICATION"] = {}
            cfg["COMMUNICATION"]["type"] = "serial"
            cfg["COMMUNICATION"]["port"] = port_var.get()
            cfg["COMMUNICATION"]["baud"] = baud_var.get()
            cfg["COMMUNICATION"]["auto_connect"] = "true" if auto_var.get() else "false"
            with open(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}", "w") as f:
                cfg.write(f)
            messagebox.showinfo("Sucesso", "Configuração salva")
            self._comm.set_project_path(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")

        tk.Button(
            btn_frame, text="Procurar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10, "bold"),
            command=procurar
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Conectar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10, "bold"),
            command=conectar
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Salvar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10, "bold"),
            command=salvar
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=5)

    def _open_wireless_config_modal(self):
        win = tk.Toplevel(self)
        win.title("Configurar Conexao - Wireless (TCP)")
        win.geometry("450x360")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        self._apply_modal_icon(win)

        tk.Label(
            win, text="Configuração da Conexão (Wireless)",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 20), padx=20)

        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")

        tk.Label(
            win, text="Host",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(anchor="w", padx=20, pady=(0, 5))
        host_entry = tk.Entry(win, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc")
        host_entry.pack(fill="x", padx=20, pady=(0, 10))

        tk.Label(
            win, text="Porta",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(anchor="w", padx=20, pady=(0, 5))
        net_port_entry = tk.Entry(win, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc")
        net_port_entry.pack(fill="x", padx=20, pady=(0, 10))

        saved_host = "127.0.0.1"
        saved_net_port = "5000"
        if "COMMUNICATION" in cfg:
            saved_host = cfg["COMMUNICATION"].get("host", saved_host).strip() or saved_host
            saved_net_port = cfg["COMMUNICATION"].get("net_port", saved_net_port).strip() or saved_net_port

        host_entry.insert(0, saved_host)
        net_port_entry.insert(0, saved_net_port)

        auto_var = tk.BooleanVar(value=True)
        if "COMMUNICATION" in cfg:
            auto_flag = cfg["COMMUNICATION"].get("auto_connect", "true").strip().lower()
            auto_var.set(auto_flag not in ("0", "false", "no", "off"))

        tk.Checkbutton(
            win,
            text="Conectar automaticamente ao abrir o projeto",
            bg="#1e1e1e",
            fg="#cccccc",
            variable=auto_var
        ).pack(anchor="w", padx=20, pady=(0, 10))

        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))

        def conectar():
            host = host_entry.get().strip()
            try:
                net_port = int(net_port_entry.get().strip())
            except Exception:
                messagebox.showwarning("Aviso", "Porta da rede inválida")
                return
            if not host:
                messagebox.showwarning("Aviso", "Host inválido")
                return
            self._comm.set_connection_type("wireless")
            self._comm.set_network_target(host, net_port)
            started = self._comm.connect_async()
            if not started:
                messagebox.showwarning("Aviso", "Conexão já em andamento")
                return

        def salvar():
            cfg = configparser.ConfigParser()
            cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
            if "COMMUNICATION" not in cfg:
                cfg["COMMUNICATION"] = {}
            cfg["COMMUNICATION"]["type"] = "wireless"
            cfg["COMMUNICATION"]["host"] = host_entry.get().strip()
            cfg["COMMUNICATION"]["net_port"] = net_port_entry.get().strip()
            cfg["COMMUNICATION"]["auto_connect"] = "true" if auto_var.get() else "false"
            with open(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}", "w") as f:
                cfg.write(f)
            messagebox.showinfo("Sucesso", "Configuração salva")
            self._comm.set_project_path(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")

        tk.Button(
            btn_frame, text="Conectar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10, "bold"),
            command=conectar
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Salvar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10, "bold"),
            command=salvar
        ).pack(side="left", padx=5)

        tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", relief="flat", padx=15, pady=8,
            font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=5)

    def open_port_scanner(self, port_var):
        """Abre janela para escanear portas"""
        win = tk.Toplevel(self)
        win.title("Buscar Porta Serial")
        win.geometry("450x250")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        self._apply_modal_icon(win)
        
        tk.Label(
            win, text="Conecte o controlador ao computador",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 11, "bold")
        ).pack(pady=(20, 30), padx=20)
        
        tk.Label(
            win,
            text=(
                "Rotina recomendada:\n"
                "1) Desconecte o controlador do computador.\n"
                "2) Feche qualquer programa que use a porta serial.\n"
                "3) Clique em Avançar.\n"
                "4) Conecte o controlador e aguarde 2 a 5 segundos.\n"
                "5) Se não encontrar, repita o processo."
            ),
            bg="#1e1e1e",
            fg="#cccccc",
            font=("Arial", 9),
            justify="left",
            wraplength=400
        ).pack(pady=10, padx=20)
        
        def avancar():
            _, _, vid_pid = self._get_comm_defaults()
            ports = self._comm.list_ports(vid_pid)
            if ports:
                port_name = ports[0]["port"]
                port_var.set(port_name)
                messagebox.showinfo("Sucesso", f"Porta encontrada: {port_name}")
            else:
                messagebox.showerror("Erro", "Nenhuma porta encontrada")
            win.destroy()
        
        btn_frame = tk.Frame(win, bg="#1e1e1e")
        btn_frame.pack(fill="x", padx=20, pady=(0, 20))
        
        tk.Button(
            btn_frame, text="Avancar",
            bg="#0d7377", fg="white", relief="flat", padx=20, pady=8,
            font=("Arial", 10, "bold"),
            command=avancar
        ).pack(side="left", padx=5)
        
        tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", relief="flat", padx=20, pady=8,
            font=("Arial", 10),
            command=win.destroy
        ).pack(side="left", padx=5)
    
    def open_serial_monitor(self):
        """Abre janela de monitor/log serial"""
        if not self.project_name:
            messagebox.showwarning("Aviso", "Carregue um projeto primeiro")
            return
        
        win = tk.Toplevel(self)
        win.title("Monitor Serial / Log")
        win.geometry("600x500")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        self._apply_modal_icon(win)
        
        # Title
        tk.Label(
            win, text="Monitor Serial / Log",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(10, 10), padx=20)
        
        # Log area
        log_frame = tk.Frame(win, bg="#1e1e1e")
        log_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        log_text = tk.Text(
            log_frame, height=20, width=70,
            bg="#2a2a2a", fg="#00ff00", font=("Courier", 9),
            insertbackground="#00ffcc"
        )
        log_text.pack(fill="both", expand=True)
        log_text.insert("end", "=== Monitor Serial Inicializado ===\n")
        
        # Input frame
        input_frame = tk.Frame(win, bg="#1e1e1e")
        input_frame.pack(fill="x", padx=10, pady=10)
        
        tk.Label(
            input_frame, text="Enviar:",
            bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
        ).pack(side="left", padx=(0, 10))
        
        input_entry = tk.Entry(
            input_frame,
            bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc"
        )
        input_entry.pack(side="left", fill="both", expand=True, padx=(0, 10))
        
        var_hex = tk.BooleanVar(value=False)
        tk.Checkbutton(
            input_frame, text="HEX",
            bg="#1e1e1e", fg="#cccccc",
            variable=var_hex
        ).pack(side="left", padx=5)
        
        def enviar_dados():
            data = input_entry.get()
            if data:
                self._comm.send_raw(data, var_hex.get())
                log_text.insert("end", f"> {data}\n")
                log_text.see("end")
                input_entry.delete(0, "end")
        
        tk.Button(
            input_frame, text="Enviar",
            bg="#0d7377", fg="white", relief="flat", padx=15, pady=5,
            font=("Arial", 10),
            command=enviar_dados
        ).pack(side="left", padx=5)
        
        # Atualizar log em tempo real
        def update_log():
            if not win.winfo_exists():
                return
            try:
                max_per_tick = 200
                count = 0
                data = self._comm.read_raw_log()
                while data is not None and count < max_per_tick:
                    try:
                        text = data.decode("utf-8")
                    except Exception:
                        text = data.hex()
                    log_text.insert("end", f"< {text}\n")
                    log_text.see("end")
                    count += 1
                    data = self._comm.read_raw_log()
            except Exception as e:
                try:
                    log_text.insert("end", f"[ERRO] {e}\n")
                except Exception:
                    pass
            
            if win.winfo_exists():
                win.after(100, update_log)
        
        update_log()


if __name__ == "__main__":
    for p in (DEFS_PATH, PROJECTS_PATH):
        os.makedirs(p, exist_ok=True)

    VTuneApp().mainloop()














