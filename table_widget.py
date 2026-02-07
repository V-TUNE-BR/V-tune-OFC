import tkinter as tk
from tkinter import ttk
import json
import configparser
import os
try:
    import numpy as np
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.patches import Rectangle
    from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
    from matplotlib import cm
    _MATPLOTLIB_OK = True
except Exception:
    _MATPLOTLIB_OK = False

PROJECTS_PATH = "projects"
PROJECT_EXT = ".v-tune"


class TableWidget:
    """Widget generico para tabelas 2D e 3D baseado em definicao"""
    
    def __init__(self, parent, project_name, table_def, on_save=None, close_on_save=True, on_cancel=None, show_header=True, show_buttons=True, show_tools=True, dash_values_provider=None):
        self.parent = parent
        self.project_name = project_name
        self.table_def = table_def
        self.on_save = on_save
        self.close_on_save = close_on_save
        self.on_cancel = on_cancel
        self.show_header = show_header
        self.show_buttons = show_buttons
        self.show_tools = show_tools
        
        self.name = table_def.get("name", "Tabela")
        self.table_type = table_def.get("type", "3D")  # 3D ou 2D
        self.rows = table_def.get("rows", 8)
        self.cols = table_def.get("cols", 16)
        self.help_text = table_def.get("help", "")
        self.mem = table_def.get("mem")
        self.min_val = table_def.get("min", None)
        self.max_val = table_def.get("max", None)
        self.axis_lock = table_def.get("axis_lock", False)
        self.axis_x_title = table_def.get("x_title")
        self.axis_y_title = table_def.get("y_title")
        self.axis_x_start = table_def.get("x_start", None)
        self.axis_x_end = table_def.get("x_end", None)
        self.axis_y_start = table_def.get("y_start", None)
        self.axis_y_end = table_def.get("y_end", None)
        self.dash_x_key = table_def.get("dash_x") or table_def.get("dash_2d")
        self.dash_y_key = table_def.get("dash_y")
        self._dash_values_provider = dash_values_provider
        self.x_min = table_def.get("x_min", None)
        self.x_max = table_def.get("x_max", None)
        self.y_min = table_def.get("y_min", None)
        self.y_max = table_def.get("y_max", None)
        if self.mem:
            if self.min_val is None:
                self.min_val = self.mem.get("min", None)
            if self.max_val is None:
                self.max_val = self.mem.get("max", None)
        if self.y_min is None:
            self.y_min = self.min_val
        if self.y_max is None:
            self.y_max = self.max_val
        self.data = {}
        self.entries = {}
        self._selected_entries = set()
        self._selection_anchor = None
        self._last_clicked = None
        self._plot_selection = set()
        self._plot_data = None
        self._plot_redraw = None
        self._plot_im = None
        self._plot_vmin = None
        self._plot_vmax = None
        self._dash_x_line = None
        self._dash_x_text = None
        self._dash_update_job = None
        self._dash_highlight_job = None
        self._dash_highlight_key = None
        self._dash_blink_state = False
        self.axis_x_labels = []
        self.axis_y_labels = []
        self._axis_label_widgets_x = {}
        self._axis_label_widgets_y = {}
        
        self.load_saved_data()
    
    def show(self, main_frame):
        """Renderiza a tabela"""
        self._clear_frame(main_frame)
        
        if self.show_header:
            header = tk.Frame(main_frame, bg="#2a2a2a", height=40)
            header.pack(fill="x")
            tk.Label(
                header, text=self.name,
                bg="#2a2a2a", fg="#00ffcc",
                font=("Arial", 12, "bold")
            ).pack(side="left", padx=15, pady=8)
            
            if self.help_text:
                help_frame = tk.Frame(main_frame, bg="#2a2a2a", pady=5)
                help_frame.pack(fill="x", padx=10)
                tk.Label(
                    help_frame, text=self.help_text,
                    bg="#2a2a2a", fg="#888888",
                    font=("Arial", 9)
                ).pack(anchor="w")
            
            shortcut_frame = tk.Frame(main_frame, bg="#2a2a2a", pady=2)
            shortcut_frame.pack(fill="x", padx=10, pady=(0, 6))
            tk.Label(
                shortcut_frame,
                text="Atalhos: Ctrl+C/Ctrl+V  -  Shift+clique/arraste seleciona faixa  -  Ctrl+clique alterna",
                bg="#2a2a2a",
                fg="#777777",
                font=("Arial", 8)
            ).pack(anchor="w")
        
        # Frame para tabela (com scroll)
        table_frame = tk.Frame(main_frame, bg="#1e1e1e")
        table_frame.pack(fill="both", expand=True, padx=10, pady=(10, 0))

        tools_frame = None
        tools_bottom = self.table_type == "2D"
        if self.show_tools and not tools_bottom:
            tools_frame = tk.Frame(main_frame, bg="#2a2a2a", height=40)
            tools_frame.pack(fill="x", padx=10, pady=(0, 10))
            tools_frame.pack_propagate(False)
            
            tk.Button(
                tools_frame, text="Interp H",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=self._interp_horizontal
            ).pack(side="left", padx=5, pady=6)
            
            tk.Button(
                tools_frame, text="Interp V",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=self._interp_vertical
            ).pack(side="left", padx=5, pady=6)

            tk.Button(
                tools_frame, text="Interp D",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=self._interp_diagonal
            ).pack(side="left", padx=5, pady=6)

            tk.Button(
                tools_frame, text="Copiar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=self._toolbar_copy
            ).pack(side="left", padx=5, pady=6)

            tk.Button(
                tools_frame, text="Colar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=self._toolbar_paste
            ).pack(side="left", padx=5, pady=6)

            tk.Button(
                tools_frame, text="Zerar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=lambda: self._set_selection_value(0)
            ).pack(side="left", padx=5, pady=6)
            
            if self.table_type == "3D":
                tk.Button(
                    tools_frame, text="Eixos",
                    bg="#444444", fg="white", font=("Arial", 9),
                    relief="flat", padx=12, pady=6,
                    command=self._open_axis_config
                ).pack(side="left", padx=5, pady=6)
            
            tk.Button(
                tools_frame, text="Definir",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=lambda: self._apply_selection_operation("set")
            ).pack(side="left", padx=5, pady=6)
            
            tk.Button(
                tools_frame, text="Somar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=lambda: self._apply_selection_operation("add")
            ).pack(side="left", padx=5, pady=6)
            
            tk.Button(
                tools_frame, text="Subtrair",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=6,
                command=lambda: self._apply_selection_operation("sub")
            ).pack(side="left", padx=5, pady=6)
        
        # Layout interno: tabela + mapa
        if self.table_type == "2D":
            paned = tk.PanedWindow(table_frame, orient="vertical", sashwidth=6, bg="#1e1e1e")
        else:
            paned = tk.PanedWindow(table_frame, orient="horizontal", sashwidth=6, bg="#1e1e1e")
        paned.pack(fill="both", expand=True)
        self._paned = paned

        table_side = tk.Frame(paned, bg="#1e1e1e")
        map_side = tk.Frame(paned, bg="#1e1e1e")
        if self.table_type == "2D":
            paned.add(map_side, stretch="always")
            paned.add(table_side, stretch="never")
        else:
            paned.add(table_side, stretch="always")
            paned.add(map_side, stretch="always")

        # Tabela (2D sem scrollbars)
        if self.table_type == "2D":
            table_body = tk.Frame(table_side, bg="#1e1e1e")
            table_body.pack(fill="both", expand=True)
            self._create_table_2d(table_body)
        else:
            # Canvas com scrollbars para tabela 3D
            canvas = tk.Canvas(table_side, bg="#1e1e1e", highlightthickness=0)
            scrollbar_y = ttk.Scrollbar(table_side, orient="vertical", command=canvas.yview)
            scrollbar_x = tk.Scrollbar(table_side, orient="horizontal", command=canvas.xview, troughcolor="#2a2a2a", bg="#444444", activebackground="#555555")
            
            scrollable_frame = tk.Frame(canvas, bg="#1e1e1e")
            canvas_window = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

            def _on_frame_configure(event):
                canvas.configure(scrollregion=canvas.bbox("all"))

            def _on_frame_configure(event):
                canvas.configure(scrollregion=canvas.bbox("all"))
                try:
                    canvas.itemconfig(canvas_window, width=scrollable_frame.winfo_reqwidth())
                except Exception:
                    pass

            scrollable_frame.bind("<Configure>", _on_frame_configure)
            def _on_canvas_configure(event):
                try:
                    canvas.itemconfig(canvas_window, height=event.height)
                except Exception:
                    pass
            canvas.bind("<Configure>", _on_canvas_configure)
            canvas.configure(yscrollcommand=scrollbar_y.set, xscrollcommand=scrollbar_x.set)
            
            # Criar tabela baseada no tipo (sempre com entradas)
            self._create_table_3d(scrollable_frame)
            try:
                scrollable_frame.update_idletasks()
                canvas.configure(scrollregion=canvas.bbox("all"))
                canvas.itemconfig(canvas_window, width=scrollable_frame.winfo_reqwidth())
            except Exception:
                pass
            
            table_side.grid_rowconfigure(0, weight=1)
            table_side.grid_columnconfigure(0, weight=1)
            canvas.grid(row=0, column=0, sticky="nsew")
            scrollbar_y.grid(row=0, column=1, sticky="ns")
            scrollbar_x.grid(row=1, column=0, sticky="ew")
            self._bind_mousewheel(canvas)

        # Garantir altura visível quando o widget está dentro de um canvas/scroll
        def _ensure_visible_height():
            try:
                if table_frame.winfo_height() < 120:
                    table_frame.configure(height=360)
                    table_frame.pack_propagate(False)
                if paned.winfo_height() < 120:
                    paned.configure(height=340)
                if self.table_type == "3D":
                    width = paned.winfo_width()
                    if width > 0:
                        paned.sash_place(0, int(width * 0.75), 0)
            except Exception:
                pass
        try:
            main_frame.after(0, _ensure_visible_height)
        except Exception:
            pass
        if self.table_type == "3D":
            def _on_paned_configure(event):
                try:
                    if event.width > 0:
                        paned.sash_place(0, int(event.width * 0.75), 0)
                except Exception:
                    pass
            paned.bind("<Configure>", _on_paned_configure)

        if self.show_tools and tools_bottom:
            tools_frame = tk.Frame(table_side, bg="#2a2a2a", height=38)
            tools_frame.pack(fill="x", padx=8, pady=(6, 0))
            tools_frame.pack_propagate(False)

            tk.Button(
                tools_frame, text="Interp H",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=self._interp_horizontal
            ).pack(side="left", padx=5, pady=4)
            
            tk.Button(
                tools_frame, text="Interp V",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=self._interp_vertical
            ).pack(side="left", padx=5, pady=4)

            tk.Button(
                tools_frame, text="Interp D",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=self._interp_diagonal
            ).pack(side="left", padx=5, pady=4)

            tk.Button(
                tools_frame, text="Copiar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=self._toolbar_copy
            ).pack(side="left", padx=5, pady=4)

            tk.Button(
                tools_frame, text="Colar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=self._toolbar_paste
            ).pack(side="left", padx=5, pady=4)

            tk.Button(
                tools_frame, text="Zerar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=lambda: self._set_selection_value(0)
            ).pack(side="left", padx=5, pady=4)
            
            tk.Button(
                tools_frame, text="Definir",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=lambda: self._apply_selection_operation("set")
            ).pack(side="left", padx=5, pady=4)
            
            tk.Button(
                tools_frame, text="Somar",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=lambda: self._apply_selection_operation("add")
            ).pack(side="left", padx=5, pady=4)
            
            tk.Button(
                tools_frame, text="Subtrair",
                bg="#444444", fg="white", font=("Arial", 9),
                relief="flat", padx=12, pady=5,
                command=lambda: self._apply_selection_operation("sub")
            ).pack(side="left", padx=5, pady=4)

        # Mapas lado direito
        if _MATPLOTLIB_OK:
            if self.table_type == "3D":
                self._create_3d_surface(map_side)
            else:
                self._create_table_2d_plot(map_side)
        
        # Botoes FIXOS no bottom
        if self.show_buttons:
            self._create_button_frame(main_frame)
    
    def _create_button_frame(self, main_frame):
        """Cria frame fixo de botões no bottom"""
        button_frame = tk.Frame(main_frame, bg="#2a2a2a", height=50)
        button_frame.pack(fill="x", side="bottom")
        button_frame.pack_propagate(False)
        self._button_frame = button_frame
        
        tk.Button(
            button_frame, text="Salvar",
            bg="#0d7377", fg="white", font=("Arial", 10, "bold"),
            relief="flat", padx=20, pady=8,
            command=self.save_data
        ).pack(side="left", padx=10, pady=10)

        
        self._cancel_btn = tk.Button(
            button_frame, text="Cancelar",
            bg="#444444", fg="white", font=("Arial", 10),
            relief="flat", padx=20, pady=8,
            command=self._handle_cancel
        )
        self._cancel_btn.pack(side="left", padx=5, pady=10)
    
    def _create_table_3d(self, parent):
        """Cria tabela 3D (matriz)"""
        cell_width = 7
        row_offset = 0
        if self.axis_x_title:
            title_frame = tk.Frame(parent, bg="#1e1e1e")
            title_frame.grid(row=0, column=0, columnspan=self.cols+1, sticky="ew")
            tk.Label(
                title_frame, text=str(self.axis_x_title),
                bg="#1e1e1e", fg="#aaaaaa", font=("Arial", 9, "bold")
            ).pack(anchor="w", padx=2, pady=(0, 4))
            row_offset = 1

        # Header com numeros das colunas
        header_frame = tk.Frame(parent, bg="#2a2a2a")
        header_frame.grid(row=row_offset, column=0, columnspan=self.cols+1, sticky="ew")
        
        y_title = self.axis_y_title or "Lin"
        tk.Label(header_frame, text=str(y_title), bg="#2a2a2a", fg="white", width=cell_width).pack(side="left", padx=1)
        self._ensure_axis_labels()
        
        for col in range(self.cols):
            label_text = self.axis_x_labels[col] if col < len(self.axis_x_labels) else str(col)
            lbl = tk.Label(
                header_frame, text=str(label_text),
                bg="#3a3a3a", fg="#00ffcc",
                width=cell_width, relief="solid", bd=1
            )
            lbl.pack(side="left", padx=1)
            self._axis_label_widgets_x[col] = lbl
        
        # Linhas
        for row in range(self.rows):
            row_frame = tk.Frame(parent, bg="#1e1e1e")
            row_frame.grid(row=row+1+row_offset, column=0, columnspan=self.cols+1, sticky="ew")
            
            label_text = self.axis_y_labels[row] if row < len(self.axis_y_labels) else str(row)
            lbl = tk.Label(
                row_frame, text=str(label_text),
                bg="#2a2a2a", fg="white",
                width=cell_width, relief="solid", bd=1
            )
            lbl.pack(side="left", padx=1)
            self._axis_label_widgets_y[row] = lbl
            
            for col in range(self.cols):
                key = f"{row}_{col}"
                value = self.data.get(key, "0")
                
                vcmd = (row_frame.register(self._validate_numeric), "%P")
                entry = tk.Entry(
                    row_frame,
                    width=cell_width,
                    bg="#3a3a3a", fg="white",
                    relief="solid", bd=1,
                    selectbackground="#0d7377",
                    validate="key",
                    validatecommand=vcmd
                )
                entry.insert(0, self._format_value_display(value))
                entry.pack(side="left", padx=1)
                
                # Permitir seleção múltipla
                entry.bind("<Control-a>", self._select_all_entries)
                entry.bind("<Control-c>", self._copy_entries)
                entry.bind("<Control-v>", self._paste_entries)
                entry.bind("<Button-1>", lambda e, r=row, c=col: self._on_entry_click(e, r, c))
                entry.bind("<B1-Motion>", lambda e, r=row, c=col: self._on_entry_drag(e, r, c))
                entry.bind("<FocusOut>", lambda e, r=row, c=col: self._on_entry_change(r, c))
                entry.bind("<KeyRelease>", lambda e, r=row, c=col: self._on_entry_change(r, c))
                entry.bind("<KeyRelease>", lambda e, r=row, c=col: self._on_entry_change(r, c))
                
                self.entries[key] = entry

        if self.table_type == "3D":
            self._apply_value_colors()
            self._start_dash_helpers()
        elif self.table_type == "2D":
            self._start_dash_helpers()

    def _create_table_3d_plot(self, parent):
        """Cria tabela 3D com heatmap e valores"""
        data = np.zeros((self.rows, self.cols), dtype=float)
        for r in range(self.rows):
            for c in range(self.cols):
                data[r, c] = float(self.data.get(f"{r}_{c}", 0))
                self.data[f"{r}_{c}"] = data[r, c]

        plot_container = tk.Frame(parent, bg="#1e1e1e")
        plot_container.pack(fill="both", expand=True)
        plot_frame = tk.Frame(plot_container, bg="#1e1e1e")
        plot_frame.pack(side="left", fill="both", expand=True)
        scale_frame = tk.Frame(plot_container, bg="#1e1e1e")
        scale_frame.pack(side="right", fill="y", padx=(6, 2))

        fig = Figure(figsize=(6, 3.8), dpi=100)
        ax = fig.add_subplot(111)
        ax.set_title(self.name, fontsize=10, color="#cccccc")
        ax.set_facecolor("#1e1e1e")
        fig.patch.set_facecolor("#1e1e1e")

        vmin = None
        vmax = None
        if self.min_val is not None or self.max_val is not None:
            vmin = float(self.min_val) if self.min_val is not None else None
            vmax = float(self.max_val) if self.max_val is not None else None
        if vmin is None:
            vmin = float(np.min(data)) if data.size else 0.0
        if vmax is None:
            vmax = float(np.max(data)) if data.size else 1.0
        if vmax == vmin:
            vmax = vmin + 1.0
        im = ax.imshow(data, cmap="turbo", origin="upper", vmin=vmin, vmax=vmax, interpolation="nearest", aspect="auto")
        ax.set_xticks(range(self.cols))
        ax.set_yticks(range(self.rows))
        ax.tick_params(colors="#aaaaaa", labelsize=8)

        # Textos de valores
        texts = []
        for r in range(self.rows):
            for c in range(self.cols):
                t = ax.text(c, r, f"{data[r, c]:.0f}", ha="center", va="center", color="white", fontsize=7)
                texts.append(t)

        # Seleção
        selected = set()
        patches = {}
        drag_state = {"active": False, "start_y": None, "base_values": None}
        key_state = {"shift": False}

        def draw_selection():
            # Limpar patches antigos
            for key, patch in list(patches.items()):
                patch.remove()
                patches.pop(key, None)
            for (r, c) in selected:
                rect = Rectangle((c - 0.5, r - 0.5), 1, 1, fill=False, edgecolor="#ffcc00", linewidth=2)
                ax.add_patch(rect)
                patches[(r, c)] = rect
            fig.canvas.draw_idle()

        def get_cell(event):
            if event.xdata is None or event.ydata is None:
                return None
            c = int(event.xdata + 0.5)
            r = int(event.ydata + 0.5)
            if r < 0 or r >= self.rows or c < 0 or c >= self.cols:
                return None
            return (r, c)

        def on_key_press(event):
            if event.key == "shift":
                key_state["shift"] = True

        def on_key_release(event):
            if event.key == "shift":
                key_state["shift"] = False

        def on_click(event):
            cell = get_cell(event)
            if cell is None:
                return
            canvas.get_tk_widget().focus_set()
            shift = key_state["shift"]
            if shift:
                if cell in selected:
                    selected.remove(cell)
                else:
                    selected.add(cell)
            else:
                selected.clear()
                selected.add(cell)
            draw_selection()
            drag_state["active"] = True
            drag_state["start_y"] = event.ydata
            drag_state["base_values"] = {k: data[k[0], k[1]] for k in selected}

        def on_release(event):
            drag_state["active"] = False
            drag_state["start_y"] = None
            drag_state["base_values"] = None

        def on_motion(event):
            if not drag_state["active"]:
                return
            if event.ydata is None or drag_state["start_y"] is None:
                return
            dy = drag_state["start_y"] - event.ydata
            for (r, c), base in drag_state["base_values"].items():
                data[r, c] = self._clamp_value(base + dy)
                self.data[f"{r}_{c}"] = data[r, c]
            for r in range(self.rows):
                for c in range(self.cols):
                    idx = r * self.cols + c
                    texts[idx].set_text(f"{data[r, c]:.0f}")
            im.set_data(data)
            fig.canvas.draw_idle()

        canvas = FigureCanvasTkAgg(fig, master=plot_frame)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        canvas.mpl_connect("button_press_event", on_click)
        canvas.mpl_connect("button_release_event", on_release)
        canvas.mpl_connect("motion_notify_event", on_motion)
        canvas.mpl_connect("key_press_event", on_key_press)
        canvas.mpl_connect("key_release_event", on_key_release)

        self._plot_ax = ax
        self._plot_fig = fig
        self._plot_im = im
        self._plot_vmin = vmin
        self._plot_vmax = vmax
        self._plot_selection = selected
        self._plot_data = data

        def _redraw():
            for r in range(self.rows):
                for c in range(self.cols):
                    idx = r * self.cols + c
                    texts[idx].set_text(f"{data[r, c]:.0f}")
            im.set_data(data)
            if self._plot_vmin is not None and self._plot_vmax is not None:
                im.set_clim(self._plot_vmin, self._plot_vmax)
            draw_selection()

        self._plot_redraw = _redraw

        tk.Label(scale_frame, text="Heat", bg="#1e1e1e", fg="#888888", font=("Arial", 8)).pack(pady=(4, 2))
        heat_scale = tk.Scale(
            scale_frame,
            from_=vmax,
            to=vmin,
            orient="vertical",
            bg="#1e1e1e",
            fg="#cccccc",
            troughcolor="#333333",
            highlightthickness=0,
            showvalue=0,
            length=220
        )
        heat_scale.set(vmax)
        heat_scale.pack(fill="y")

        def _on_heat(val):
            try:
                new_max = float(val)
            except Exception:
                return
            if new_max <= vmin:
                new_max = vmin + 1.0
            self._plot_vmin = vmin
            self._plot_vmax = new_max
            im.set_clim(self._plot_vmin, self._plot_vmax)
            fig.canvas.draw_idle()

        heat_scale.configure(command=_on_heat)

    def _create_3d_surface(self, parent):
        if not _MATPLOTLIB_OK:
            return
        data = self._collect_table_matrix()
        fig = Figure(figsize=(5.5, 3.5), dpi=100)
        ax = fig.add_subplot(111, projection="3d")
        ax.set_facecolor("#1e1e1e")
        fig.patch.set_facecolor("#1e1e1e")
        x = np.arange(self.cols)
        y = np.arange(self.rows)
        X, Y = np.meshgrid(x, y)
        ax.plot_surface(X, Y, data, cmap="turbo", edgecolor="none")
        ax.set_title(self.name, color="#cccccc", fontsize=10)
        ax.tick_params(colors="#aaaaaa", labelsize=8)
        if self.axis_x_title:
            ax.set_xlabel(str(self.axis_x_title), color="#aaaaaa", fontsize=9)
        if self.axis_y_title:
            ax.set_ylabel(str(self.axis_y_title), color="#aaaaaa", fontsize=9)
        if self.axis_x_title:
            ax.set_xlabel(str(self.axis_x_title), color="#aaaaaa", fontsize=9)
        if self.axis_y_title:
            ax.set_ylabel(str(self.axis_y_title), color="#aaaaaa", fontsize=9)

        canvas = FigureCanvasTkAgg(fig, master=parent)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        self._surface_canvas = canvas
        self._surface_fig = fig
        self._surface_ax = ax

    def _refresh_3d_surface(self):
        if not _MATPLOTLIB_OK or not hasattr(self, "_surface_ax"):
            return
        self._surface_ax.clear()
        data = self._collect_table_matrix()
        self._surface_ax.set_facecolor("#1e1e1e")
        self._surface_fig.patch.set_facecolor("#1e1e1e")
        x = np.arange(self.cols)
        y = np.arange(self.rows)
        X, Y = np.meshgrid(x, y)
        self._surface_ax.plot_surface(X, Y, data, cmap="turbo", edgecolor="none")
        self._surface_ax.set_title(self.name, color="#cccccc", fontsize=10)
        self._surface_ax.tick_params(colors="#aaaaaa", labelsize=8)
        if self.axis_x_title:
            self._surface_ax.set_xlabel(str(self.axis_x_title), color="#aaaaaa", fontsize=9)
        if self.axis_y_title:
            self._surface_ax.set_ylabel(str(self.axis_y_title), color="#aaaaaa", fontsize=9)
        try:
            self._surface_canvas.draw_idle()
        except Exception:
            pass

    def _create_table_2d_plot(self, parent):
        """Cria tabela 2D com linha e pontos arrastáveis"""
        x = np.arange(self.cols, dtype=float)
        y = np.zeros(self.cols, dtype=float)
        for c in range(self.cols):
            x_val = self.data.get(f"0_{c}", c)
            y_val = self.data.get(f"1_{c}", 0)
            try:
                x[c] = float(x_val)
            except Exception:
                x[c] = float(c)
            try:
                y[c] = float(y_val)
            except Exception:
                y[c] = 0.0
            self.data[f"0_{c}"] = x[c]
            self.data[f"1_{c}"] = y[c]

        # Layout vertical do grÃ¡fico com rÃ³tulos ao lado
        container = tk.Frame(parent, bg="#1e1e1e")
        container.pack(fill="both", expand=True)

        top_bar = tk.Frame(container, bg="#1e1e1e")
        top_bar.pack(fill="x")
        x_title = self.axis_x_title or "X Axis"
        y_title = self.axis_y_title or "Y Axis"
        tk.Label(top_bar, text=str(x_title), bg="#1e1e1e", fg="#aaaaaa", font=("Arial", 9)).pack(side="left", padx=6)
        tk.Label(top_bar, text=str(y_title), bg="#1e1e1e", fg="#aaaaaa", font=("Arial", 9)).pack(side="left", padx=6)
        hint = tk.Label(
            top_bar,
            text="Ctrl: alterna selecao  |  Shift: multiselecao  |  Duplo clique: editar",
            bg="#1e1e1e", fg="#666666", font=("Arial", 8)
        )
        hint.pack(side="right", padx=6)

        plot_frame = tk.Frame(container, bg="#1e1e1e")
        plot_frame.pack(side="left", fill="both", expand=True)

        fig = Figure(figsize=(7.2, 2.8), dpi=100)
        ax = fig.add_subplot(111)
        ax.set_title(self.name, fontsize=10, color="#cccccc")
        ax.set_facecolor("#1e1e1e")
        fig.patch.set_facecolor("#1e1e1e")
        ax.tick_params(colors="#aaaaaa", labelsize=8)
        if self.axis_x_title:
            ax.set_xlabel(str(self.axis_x_title), color="#aaaaaa", fontsize=9)
        if self.axis_y_title:
            ax.set_ylabel(str(self.axis_y_title), color="#aaaaaa", fontsize=9)
        if x_title:
            ax.set_xlabel(str(x_title), color="#aaaaaa", fontsize=9)
        if y_title:
            ax.set_ylabel(str(y_title), color="#aaaaaa", fontsize=9)

        line_color = "#1fc9ff"
        line, = ax.plot(x, y, color=line_color, linewidth=2)
        scatter = ax.scatter(x, y, c=[line_color] * len(x), s=40)

        if self.dash_x_key:
            dash_line = ax.axvline(x=x[0] if len(x) else 0.0, color="#ffcc00", linewidth=1.5, linestyle="--")
            dash_text = ax.text(0.98, 0.02, "", transform=ax.transAxes, ha="right", va="bottom", color="#ffcc00", fontsize=8)
            self._dash_x_line = dash_line
            self._dash_x_text = dash_text

        if self.min_val is not None or self.max_val is not None:
            y_min = float(self.min_val) if self.min_val is not None else min(y)
            y_max = float(self.max_val) if self.max_val is not None else max(y)
            if y_max == y_min:
                y_max = y_min + 1.0
            ax.set_ylim(y_min, y_max)

        selected = set()
        drag_state = {"active": False, "start_y": None, "base_values": None}
        key_state = {"shift": False}

        def update_colors():
            colors = []
            for i in range(len(x)):
                colors.append("#ffcc00" if i in selected else line_color)
            scatter.set_color(colors)
            fig.canvas.draw_idle()

        def find_nearest_point(event):
            if event.xdata is None or event.ydata is None:
                return None
            try:
                pts = np.c_[x, y]
                display_pts = ax.transData.transform(pts)
                d = display_pts - np.array([event.x, event.y])
                dist = np.sqrt((d[:, 0] ** 2) + (d[:, 1] ** 2))
                idx = int(np.argmin(dist))
                if dist[idx] > 10:
                    return None
                return idx
            except Exception:
                return None

        def on_click(event):
            idx = find_nearest_point(event)
            if idx is None:
                return
            canvas.get_tk_widget().focus_set()
            shift = key_state["shift"]
            if shift:
                if idx in selected:
                    selected.remove(idx)
                else:
                    selected.add(idx)
            else:
                selected.clear()
                selected.add(idx)
            update_colors()
            drag_state["active"] = True
            drag_state["start_y"] = event.ydata
            drag_state["base_values"] = {i: y[i] for i in selected}

            if event.dblclick:
                try:
                    from tkinter import simpledialog
                    current = y[idx]
                    new_val = simpledialog.askfloat(
                        "Editar valor",
                        f"Novo valor para ponto {idx}:",
                        initialvalue=current,
                        parent=self.parent
                    )
                    if new_val is None:
                        return
                    targets = list(selected) if selected else [idx]
                    for i in targets:
                        y[i] = self._clamp_value(new_val)
                        self.data[f"1_{i}"] = y[i]
                        self._set_entry_value(1, i, y[i])
                    line.set_ydata(y)
                    scatter.set_offsets(np.c_[x, y])
                    fig.canvas.draw_idle()
                except Exception:
                    pass

        def on_release(event):
            drag_state["active"] = False
            drag_state["start_y"] = None
            drag_state["base_values"] = None

        def on_motion(event):
            if not drag_state["active"]:
                return
            if event.ydata is None or drag_state["start_y"] is None:
                return
            dy = event.ydata - drag_state["start_y"]
            for i, base in drag_state["base_values"].items():
                y[i] = self._clamp_value(base + dy)
                self.data[f"1_{i}"] = y[i]
                self._set_entry_value(1, i, y[i])
            line.set_ydata(y)
            scatter.set_offsets(np.c_[x, y])
            fig.canvas.draw_idle()

        def on_key_press(event):
            if event.key == "shift":
                key_state["shift"] = True

        def on_key_release(event):
            if event.key == "shift":
                key_state["shift"] = False

        canvas = FigureCanvasTkAgg(fig, master=parent)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        canvas.mpl_connect("button_press_event", on_click)
        canvas.mpl_connect("button_release_event", on_release)
        canvas.mpl_connect("motion_notify_event", on_motion)
        canvas.mpl_connect("key_press_event", on_key_press)
        canvas.mpl_connect("key_release_event", on_key_release)

        self._plot_ax = ax
        self._plot_fig = fig
        self._plot_line = line
        self._plot_scatter = scatter
        self._plot_x = x
        self._plot_y = y

    def _interp_horizontal(self):
        if self._plot_data is not None and self._plot_selection:
            data = self._plot_data
            rows = {}
            for r, c in self._plot_selection:
                rows.setdefault(r, []).append(c)
            for r, cols in rows.items():
                cols_sorted = sorted(cols)
                if len(cols_sorted) < 2:
                    continue
                c0 = cols_sorted[0]
                c1 = cols_sorted[-1]
                v0 = data[r, c0]
                v1 = data[r, c1]
                span = c1 - c0
                if span <= 0:
                    continue
                for c in range(c0, c1 + 1):
                    t = (c - c0) / span
                    data[r, c] = self._clamp_value(v0 + (v1 - v0) * t)
                    self.data[f"{r}_{c}"] = data[r, c]
            if self._plot_redraw:
                self._plot_redraw()
            return

        if not self._selected_entries:
            return
        rows = {}
        for key in self._selected_entries:
            r, c = map(int, key.split("_"))
            rows.setdefault(r, []).append(c)
        for r, cols in rows.items():
            cols_sorted = sorted(cols)
            if len(cols_sorted) < 2:
                continue
            c0 = cols_sorted[0]
            c1 = cols_sorted[-1]
            v0 = self._entry_value(r, c0)
            v1 = self._entry_value(r, c1)
            span = c1 - c0
            if span <= 0:
                continue
            for c in range(c0, c1 + 1):
                t = (c - c0) / span
                self._set_entry_value(r, c, v0 + (v1 - v0) * t)

    def _interp_vertical(self):
        if self._plot_data is not None and self._plot_selection:
            data = self._plot_data
            cols = {}
            for r, c in self._plot_selection:
                cols.setdefault(c, []).append(r)
            for c, rows in cols.items():
                rows_sorted = sorted(rows)
                if len(rows_sorted) < 2:
                    continue
                r0 = rows_sorted[0]
                r1 = rows_sorted[-1]
                v0 = data[r0, c]
                v1 = data[r1, c]
                span = r1 - r0
                if span <= 0:
                    continue
                for r in range(r0, r1 + 1):
                    t = (r - r0) / span
                    data[r, c] = self._clamp_value(v0 + (v1 - v0) * t)
                    self.data[f"{r}_{c}"] = data[r, c]
            if self._plot_redraw:
                self._plot_redraw()
            return

        if not self._selected_entries:
            return
        cols = {}
        for key in self._selected_entries:
            r, c = map(int, key.split("_"))
            cols.setdefault(c, []).append(r)
        for c, rows in cols.items():
            rows_sorted = sorted(rows)
            if len(rows_sorted) < 2:
                continue
            r0 = rows_sorted[0]
            r1 = rows_sorted[-1]
            v0 = self._entry_value(r0, c)
            v1 = self._entry_value(r1, c)
            span = r1 - r0
            if span <= 0:
                continue
            for r in range(r0, r1 + 1):
                t = (r - r0) / span
                self._set_entry_value(r, c, v0 + (v1 - v0) * t)

    def _interp_diagonal(self):
        if self._plot_data is not None and self._plot_selection:
            data = self._plot_data
            coords = list(self._plot_selection)
            if len(coords) < 2:
                return
            min_r = min(r for r, _ in coords)
            min_c = min(c for _, c in coords)
            max_r = max(r for r, _ in coords)
            max_c = max(c for _, c in coords)
            dr = max_r - min_r
            dc = max_c - min_c
            if dr <= 0 or dc <= 0:
                return
            v00 = data[min_r, min_c]
            v01 = data[min_r, max_c]
            v10 = data[max_r, min_c]
            v11 = data[max_r, max_c]
            for r in range(min_r, max_r + 1):
                ty = (r - min_r) / dr if dr else 0.0
                for c in range(min_c, max_c + 1):
                    tx = (c - min_c) / dc if dc else 0.0
                    v0 = v00 + (v01 - v00) * tx
                    v1 = v10 + (v11 - v10) * tx
                    v = v0 + (v1 - v0) * ty
                    v = self._clamp_value(v)
                    data[r, c] = v
                    self.data[f"{r}_{c}"] = v
            if self._plot_redraw:
                self._plot_redraw()
            return

        if not self._selected_entries:
            return
        coords = [tuple(map(int, k.split("_"))) for k in self._selected_entries]
        if len(coords) < 2:
            return
        min_r = min(r for r, _ in coords)
        min_c = min(c for _, c in coords)
        max_r = max(r for r, _ in coords)
        max_c = max(c for _, c in coords)
        dr = max_r - min_r
        dc = max_c - min_c
        if dr <= 0 or dc <= 0:
            return
        v00 = self._entry_value(min_r, min_c)
        v01 = self._entry_value(min_r, max_c)
        v10 = self._entry_value(max_r, min_c)
        v11 = self._entry_value(max_r, max_c)
        for r in range(min_r, max_r + 1):
            ty = (r - min_r) / dr if dr else 0.0
            for c in range(min_c, max_c + 1):
                tx = (c - min_c) / dc if dc else 0.0
                v0 = v00 + (v01 - v00) * tx
                v1 = v10 + (v11 - v10) * tx
                v = v0 + (v1 - v0) * ty
                self._set_entry_value(r, c, v)

    def _open_3d_surface(self):
        if not _MATPLOTLIB_OK or self._plot_data is None:
            return
        if not hasattr(self, "_surface_parent"):
            return
        if not hasattr(self, "_surface_container") or self._surface_container is None:
            self._surface_container = tk.Frame(self._surface_parent, bg="#1e1e1e", height=180)
            if self._button_frame:
                self._surface_container.pack(fill="x", padx=10, pady=(0, 10), before=self._button_frame)
            else:
                self._surface_container.pack(fill="x", padx=10, pady=(0, 10))
        data = self._plot_data
        fig = Figure(figsize=(5.5, 3.5), dpi=100)
        ax = fig.add_subplot(111, projection="3d")
        ax.set_facecolor("#1e1e1e")
        fig.patch.set_facecolor("#1e1e1e")
        x = np.arange(self.cols)
        y = np.arange(self.rows)
        X, Y = np.meshgrid(x, y)
        ax.plot_surface(X, Y, data, cmap="turbo", edgecolor="none")
        ax.set_title(self.name, color="#cccccc", fontsize=10)
        ax.tick_params(colors="#aaaaaa", labelsize=8)

        for w in self._surface_container.winfo_children():
            w.destroy()
        canvas = FigureCanvasTkAgg(fig, master=self._surface_container)
        canvas.get_tk_widget().pack(fill="both", expand=True)
    
    def _create_table_2d(self, parent):
        """Cria tabela 2D (2 linhas)"""
        # Header
        header_frame = tk.Frame(parent, bg="#2a2a2a")
        header_frame.pack(fill="x")
        
        for col in range(self.cols):
            tk.Label(
                header_frame, text=str(col),
                bg="#3a3a3a", fg="#00ffcc",
                width=8, relief="solid", bd=1
            ).pack(side="left", padx=1)
        
        labels = [self.axis_x_title or "X Axis", self.axis_y_title or "Y Axis"]
        
        for row in range(2):
            row_frame = tk.Frame(parent, bg="#1e1e1e")
            row_frame.pack(fill="x", pady=2)
            
            tk.Label(
                row_frame, text=labels[row],
                bg="#2a2a2a", fg="white",
                width=10, relief="solid", bd=1
            ).pack(side="left", padx=1)
            
            for col in range(self.cols):
                key = f"{row}_{col}"
                value = self.data.get(key, "0")
                
                vcmd = (row_frame.register(self._validate_numeric), "%P")
                entry = tk.Entry(
                    row_frame,
                    width=8,
                    bg="#3a3a3a", fg="white",
                    relief="solid", bd=1,
                    selectbackground="#0d7377",
                    validate="key",
                    validatecommand=vcmd,
                    state="disabled" if (self.axis_lock and row == 0) else "normal"
                )
                entry.insert(0, self._format_value_display(value))
                entry.pack(side="left", padx=1)
                
                # Permitir seleção múltipla
                entry.bind("<Control-a>", self._select_all_entries)
                entry.bind("<Control-c>", self._copy_entries)
                entry.bind("<Control-v>", self._paste_entries)
                entry.bind("<Button-1>", lambda e, r=row, c=col: self._on_entry_click(e, r, c))
                entry.bind("<B1-Motion>", lambda e, r=row, c=col: self._on_entry_drag(e, r, c))
                entry.bind("<FocusOut>", lambda e, r=row, c=col: self._on_entry_change(r, c))
                
                self.entries[key] = entry
    
    def load_saved_data(self):
        """Carrega dados salvos"""
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        
        if "CONFIG" in cfg and self.name in cfg["CONFIG"]:
            try:
                self.data = json.loads(cfg["CONFIG"][self.name])
            except:
                pass
        # Carregar labels de eixos (3D)
        if "CONFIG" in cfg:
            x_key = f"{self.name}__x_labels"
            y_key = f"{self.name}__y_labels"
            if x_key in cfg["CONFIG"]:
                try:
                    self.axis_x_labels = json.loads(cfg["CONFIG"][x_key])
                except Exception:
                    self.axis_x_labels = []
            if y_key in cfg["CONFIG"]:
                try:
                    self.axis_y_labels = json.loads(cfg["CONFIG"][y_key])
                except Exception:
                    self.axis_y_labels = []
        if self.axis_lock:
            self.axis_x_labels = []
            self.axis_y_labels = []
        self._ensure_axis_labels()
    
    def save_data(self):
        """Salva dados da tabela"""
        data = {}
        if self.entries:
            for key, entry in self.entries.items():
                try:
                    value = float(entry.get())
                except Exception:
                    value = 0
                if self.table_type == "2D" and key.startswith("0_"):
                    data[key] = value
                else:
                    data[key] = self._clamp_value(value)
        else:
            for key, value in self.data.items():
                try:
                    if self.table_type == "2D" and key.startswith("0_"):
                        data[key] = float(value)
                    else:
                        data[key] = self._clamp_value(float(value))
                except Exception:
                    data[key] = 0
        
        cfg = configparser.ConfigParser()
        cfg.read(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}")
        
        if "CONFIG" not in cfg:
            cfg["CONFIG"] = {}
        
        cfg["CONFIG"][self.name] = json.dumps(data)
        if self.axis_x_labels:
            cfg["CONFIG"][f"{self.name}__x_labels"] = json.dumps(self.axis_x_labels)
        if self.axis_y_labels:
            cfg["CONFIG"][f"{self.name}__y_labels"] = json.dumps(self.axis_y_labels)
        
        with open(f"{PROJECTS_PATH}/{self.project_name}{PROJECT_EXT}", "w") as f:
            cfg.write(f)
        
        if self.on_save:
            try:
                self.on_save(self.name, self.table_def, data)
            except Exception:
                pass
        if hasattr(self, "_cancel_btn") and self._cancel_btn:
            try:
                self._cancel_btn.configure(text="Fechar")
            except Exception:
                pass
        if self.close_on_save:
            return

    def _handle_cancel(self):
        if self.on_cancel:
            try:
                self.on_cancel()
            except Exception:
                pass
            return
        if self.close_on_save:
            try:
                self.parent.destroy()
            except Exception:
                pass
    
    def _select_all_entries(self, event):
        """Seleciona todo o texto do entry"""
        self._clear_selection()
        for key in self.entries.keys():
            self._selected_entries.add(key)
        self._apply_selection_styles()
        self._selection_anchor = self._last_clicked
        return "break"
    
    def _copy_entries(self, event):
        """Copia valor(es) selecionado(s)"""
        try:
            if self._selected_entries:
                text = self._serialize_selection()
            else:
                text = event.widget.selection_get()
            event.widget.clipboard_clear()
            event.widget.clipboard_append(text)
        except:
            pass
    
    def _paste_entries(self, event):
        """Cola valor nos entries selecionados"""
        try:
            text = event.widget.clipboard_get()
            if self._selected_entries:
                self._apply_paste(text)
            else:
                event.widget.delete(0, tk.END)
                event.widget.insert(0, text)
        except:
            pass

    def _toolbar_event_widget(self):
        widget = self.parent.focus_get()
        if isinstance(widget, tk.Entry):
            return widget
        if self.entries:
            return next(iter(self.entries.values()))
        return None

    def _toolbar_copy(self):
        widget = self._toolbar_event_widget()
        if not widget:
            return
        class _Evt:
            pass
        evt = _Evt()
        evt.widget = widget
        self._copy_entries(evt)

    def _toolbar_paste(self):
        widget = self._toolbar_event_widget()
        if not widget:
            return
        class _Evt:
            pass
        evt = _Evt()
        evt.widget = widget
        self._paste_entries(evt)

    def _apply_selection_operation(self, op):
        try:
            from tkinter import simpledialog
            prompt = "Valor:" if op == "set" else "Delta:"
            value = simpledialog.askfloat("Aplicar valor", prompt, parent=self.parent)
        except Exception:
            value = None
        if value is None:
            return

        if self._plot_data is not None and self._plot_selection:
            for r, c in self._plot_selection:
                base = self._plot_data[r, c]
                if op == "set":
                    new_val = value
                elif op == "add":
                    new_val = base + value
                else:
                    new_val = base - value
                new_val = self._clamp_value(new_val)
                self._plot_data[r, c] = new_val
                self.data[f"{r}_{c}"] = new_val
                self._set_entry_value(r, c, new_val)
            if self._plot_redraw:
                self._plot_redraw()
            return

        targets = list(self._selected_entries)
        if not targets:
            widget = self._toolbar_event_widget()
            if widget:
                for key, entry in self.entries.items():
                    if entry == widget:
                        targets = [key]
                        break
        if not targets:
            return
        for key in targets:
            entry = self.entries.get(key)
            if not entry:
                continue
            try:
                base = float(entry.get())
            except Exception:
                base = 0.0
            if op == "set":
                new_val = value
            elif op == "add":
                new_val = base + value
            else:
                new_val = base - value
            entry.delete(0, tk.END)
            entry.insert(0, str(new_val))
            try:
                r, c = map(int, key.split("_"))
                self._on_entry_change(r, c)
            except Exception:
                pass

    def _open_axis_config_old(self):
        if self.table_type != "3D":
            return
        win = tk.Toplevel(self.parent)
        win.title("Eixos 2D" if self.table_type == "2D" else "Eixos 3D")
        win.geometry("360x260")
        win.configure(bg="#1e1e1e")
        try:
            from icon_manager import IconManager
            icon = IconManager.load_icon("logo1.ico", 32)
            if icon:
                win.iconphoto(False, icon)
                win._modal_icon_ref = icon
        except Exception:
            pass

        tk.Label(
            win, text="Configuração do Eixo X",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 10))

        locked = bool(self.axis_lock)
        if locked:
            tk.Label(
                win, text="Eixos travados pelo .ecu",
                bg="#1e1e1e", fg="#888888", font=("Arial", 9)
            ).pack(pady=(0, 8))

        frame = tk.Frame(win, bg="#1e1e1e")
        frame.pack(fill="x", padx=16, pady=6)

        x_min_var = tk.StringVar(value=str(self.x_min) if self.x_min is not None else "")
        x_max_var = tk.StringVar(value=str(self.x_max) if self.x_max is not None else "")
        y_min_var = tk.StringVar(value=str(self.y_min) if self.y_min is not None else "")
        y_max_var = tk.StringVar(value=str(self.y_max) if self.y_max is not None else "")

        tk.Label(frame, text="X min", bg="#1e1e1e", fg="#cccccc").grid(row=0, column=0, sticky="w")
        tk.Entry(frame, textvariable=x_min_var, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc", width=10, state="disabled" if locked else "normal").grid(row=0, column=1, padx=6, pady=4)
        tk.Label(frame, text="X max", bg="#1e1e1e", fg="#cccccc").grid(row=0, column=2, sticky="w")
        tk.Entry(frame, textvariable=x_max_var, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc", width=10, state="disabled" if locked else "normal").grid(row=0, column=3, padx=6, pady=4)

        tk.Label(frame, text="Y min", bg="#1e1e1e", fg="#cccccc").grid(row=1, column=0, sticky="w")
        tk.Entry(frame, textvariable=y_min_var, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc", width=10, state="disabled" if locked else "normal").grid(row=1, column=1, padx=6, pady=4)
        tk.Label(frame, text="Y max", bg="#1e1e1e", fg="#cccccc").grid(row=1, column=2, sticky="w")
        tk.Entry(frame, textvariable=y_max_var, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc", width=10, state="disabled" if locked else "normal").grid(row=1, column=3, padx=6, pady=4)

        def apply_axis():
            if locked:
                win.destroy()
                return
            try:
                x_min = float(x_min_var.get()) if x_min_var.get().strip() else None
                x_max = float(x_max_var.get()) if x_max_var.get().strip() else None
                y_min = float(y_min_var.get()) if y_min_var.get().strip() else None
                y_max = float(y_max_var.get()) if y_max_var.get().strip() else None
            except Exception:
                return
            if x_min is not None and x_max is not None and x_min >= x_max:
                return
            if y_min is not None and y_max is not None and y_min >= y_max:
                return
            # respeitar limites do .ecu
            if self.x_min is not None and x_min is not None:
                x_min = max(x_min, float(self.x_min))
            if self.x_max is not None and x_max is not None:
                x_max = min(x_max, float(self.x_max))
            if self.y_min is not None and y_min is not None:
                y_min = max(y_min, float(self.y_min))
            if self.y_max is not None and y_max is not None:
                y_max = min(y_max, float(self.y_max))

            if self.table_type == "2D":
                if x_min is not None and x_max is not None:
                    span = (x_max - x_min) / max(1, (self.cols - 1))
                    for i in range(self.cols):
                        val = x_min + span * i
                        self._set_entry_value(0, i, val)
                        self.data[f"0_{i}"] = val
                if y_min is not None and y_max is not None:
                    for i in range(self.cols):
                        try:
                            v = float(self.entries[f"1_{i}"].get())
                        except Exception:
                            v = y_min
                        v = max(y_min, min(y_max, v))
                        self._set_entry_value(1, i, v)
                        self.data[f"1_{i}"] = v
            else:
                # 3D: atualiza limites para clamp
                self.min_val = y_min if y_min is not None else self.min_val
                self.max_val = y_max if y_max is not None else self.max_val
            self.x_min = x_min
            self.x_max = x_max
            self.y_min = y_min if y_min is not None else self.y_min
            self.y_max = y_max if y_max is not None else self.y_max
            if self.table_type == "2D":
                self._on_entry_change(0, 0)
            win.destroy()

        btns = tk.Frame(win, bg="#1e1e1e")
        btns.pack(fill="x", padx=16, pady=12)
        tk.Button(
            btns, text="Aplicar",
            bg="#0d7377", fg="white", relief="flat",
            padx=14, pady=6, font=("Arial", 9, "bold"),
            command=apply_axis
        ).pack(side="left")
        tk.Button(
            btns, text="Fechar",
            bg="#444444", fg="white", relief="flat",
            padx=14, pady=6, font=("Arial", 9),
            command=win.destroy
        ).pack(side="left", padx=6)

    def _open_axis_config(self):
        if self.table_type != "3D":
            return
        win = tk.Toplevel(self.parent)
        win.title("Eixos")
        win.geometry("360x340")
        win.configure(bg="#1e1e1e")
        try:
            from icon_manager import IconManager
            icon = IconManager.load_icon("logo1.ico", 32)
            if icon:
                win.iconphoto(False, icon)
                win._modal_icon_ref = icon
        except Exception:
            pass

        tk.Label(
            win, text="Configuração dos Eixos",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(15, 10))

        locked = bool(self.axis_lock)
        if locked:
            tk.Label(
                win, text="Eixos travados pelo .ecu",
                bg="#1e1e1e", fg="#888888", font=("Arial", 9)
            ).pack(pady=(0, 8))

        frame = tk.Frame(win, bg="#1e1e1e")
        frame.pack(fill="both", expand=True, padx=16, pady=6)

        tk.Label(frame, text="Eixo X", bg="#1e1e1e", fg="#cccccc", font=("Arial", 9, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        tk.Label(frame, text="Inicio", bg="#1e1e1e", fg="#cccccc").grid(row=1, column=0, sticky="w")
        tk.Label(frame, text="Fim", bg="#1e1e1e", fg="#cccccc").grid(row=2, column=0, sticky="w")

        start_var = tk.StringVar(value=str(self.axis_x_labels[0]) if self.axis_x_labels else "0")
        end_var = tk.StringVar(value=str(self.axis_x_labels[self.cols - 1]) if self.axis_x_labels else str(self.cols - 1))

        tk.Entry(
            frame, textvariable=start_var, width=14,
            bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc",
            state="disabled" if locked else "normal"
        ).grid(row=1, column=1, padx=6, pady=2, sticky="w")

        tk.Entry(
            frame, textvariable=end_var, width=14,
            bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc",
            state="disabled" if locked else "normal"
        ).grid(row=2, column=1, padx=6, pady=2, sticky="w")

        tk.Label(frame, text="Eixo Y", bg="#1e1e1e", fg="#cccccc", font=("Arial", 9, "bold")).grid(row=3, column=0, columnspan=2, sticky="w", pady=(6, 4))
        tk.Label(frame, text="Inicio", bg="#1e1e1e", fg="#cccccc").grid(row=4, column=0, sticky="w")
        tk.Label(frame, text="Fim", bg="#1e1e1e", fg="#cccccc").grid(row=5, column=0, sticky="w")

        y_start_var = tk.StringVar(value=str(self.axis_y_labels[0]) if self.axis_y_labels else "0")
        y_end_var = tk.StringVar(value=str(self.axis_y_labels[self.rows - 1]) if self.axis_y_labels else str(self.rows - 1))

        tk.Entry(
            frame, textvariable=y_start_var, width=14,
            bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc",
            state="disabled" if locked else "normal"
        ).grid(row=4, column=1, padx=6, pady=2, sticky="w")

        tk.Entry(
            frame, textvariable=y_end_var, width=14,
            bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc",
            state="disabled" if locked else "normal"
        ).grid(row=5, column=1, padx=6, pady=2, sticky="w")

        tk.Label(
            frame,
            text="O meio e calculado automaticamente",
            bg="#1e1e1e", fg="#777777", font=("Arial", 8)
        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))

        def apply_axis():
            if locked:
                win.destroy()
                return
            try:
                start_val = float(start_var.get())
                end_val = float(end_var.get())
            except Exception:
                return
            try:
                y_start = float(y_start_var.get())
                y_end = float(y_end_var.get())
            except Exception:
                y_start = None
                y_end = None

            if self.cols <= 1:
                self.axis_x_labels = [self._format_value_display(start_val)]
            else:
                step = (end_val - start_val) / float(self.cols - 1)
                self.axis_x_labels = [self._format_value_display(start_val + step * i) for i in range(self.cols)]

            if y_start is not None and y_end is not None:
                if self.rows <= 1:
                    self.axis_y_labels = [self._format_value_display(y_start)]
                else:
                    y_step = (y_end - y_start) / float(self.rows - 1)
                    self.axis_y_labels = [self._format_value_display(y_start + y_step * i) for i in range(self.rows)]
            self._refresh_axis_labels()
            win.destroy()

        btns = tk.Frame(win, bg="#1e1e1e")
        btns.pack(fill="x", padx=16, pady=12)
        tk.Button(
            btns, text="Aplicar",
            bg="#0d7377", fg="white", relief="flat",
            padx=14, pady=6, font=("Arial", 9, "bold"),
            command=apply_axis
        ).pack(side="left")
        tk.Button(
            btns, text="Fechar",
            bg="#444444", fg="white", relief="flat",
            padx=14, pady=6, font=("Arial", 9),
            command=win.destroy
        ).pack(side="left", padx=6)

    def _set_selection_value(self, value):
        targets = list(self._selected_entries)
        if not targets:
            widget = self._toolbar_event_widget()
            if widget:
                for key, entry in self.entries.items():
                    if entry == widget:
                        targets = [key]
                        break
        if not targets:
            return
        for key in targets:
            entry = self.entries.get(key)
            if not entry:
                continue
            entry.delete(0, tk.END)
            entry.insert(0, str(value))
            try:
                r, c = map(int, key.split("_"))
                self._on_entry_change(r, c)
            except Exception:
                pass
    
    @staticmethod
    def _clear_frame(frame):
        for widget in frame.winfo_children():
            widget.destroy()

    def _format_value_display(self, value):
        try:
            v = float(value)
        except Exception:
            return str(value)
        if v == 0:
            return "0"
        av = abs(v)
        if av >= 1e6 or av < 1e-3:
            return f"{v:.6g}"
        s = f"{v:.3f}".rstrip("0").rstrip(".")
        return s if s else "0"
    
    def _clamp_value(self, value):
        try:
            val = float(value)
        except Exception:
            return value
        if self.min_val is not None:
            try:
                val = max(val, float(self.min_val))
            except Exception:
                pass
        if self.max_val is not None:
            try:
                val = min(val, float(self.max_val))
            except Exception:
                pass
        return val

    def _bind_mousewheel(self, canvas):
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)

    def _get_dash_value(self, key):
        if not key:
            return None
        source = None
        if callable(self._dash_values_provider):
            try:
                source = self._dash_values_provider()
            except Exception:
                source = None
        elif isinstance(self._dash_values_provider, dict):
            source = self._dash_values_provider
        if source is None and hasattr(self.parent, "_dash_last_values"):
            try:
                source = self.parent._dash_last_values
            except Exception:
                source = None
        if not source:
            return None
        data = source.get(key)
        if data is None:
            return None
        try:
            if isinstance(data, (list, tuple)):
                value = data[0]
            else:
                value = data
            return float(value)
        except Exception:
            return None

    def _start_dash_helpers(self):
        if self.table_type == "2D" and self.dash_x_key:
            self._update_dash_x_bar()
        if self.table_type == "3D" and self.dash_x_key and self.dash_y_key:
            self._update_dash_highlight()

    def _update_dash_x_bar(self):
        if not self._dash_x_line or not hasattr(self, "_plot_fig"):
            return
        value = self._get_dash_value(self.dash_x_key)
        if value is not None:
            try:
                self._dash_x_line.set_xdata([value, value])
                if self._dash_x_text is not None:
                    self._dash_x_text.set_text(f"{self.dash_x_key}: {self._format_value_display(value)}")
                self._plot_fig.canvas.draw_idle()
            except Exception:
                pass
        try:
            self._dash_update_job = self.parent.after(200, self._update_dash_x_bar)
        except Exception:
            pass

    def _update_dash_highlight(self):
        if self.table_type != "3D":
            return
        x_val = self._get_dash_value(self.dash_x_key)
        y_val = self._get_dash_value(self.dash_y_key)
        if x_val is None or y_val is None:
            try:
                self._dash_highlight_job = self.parent.after(250, self._update_dash_highlight)
            except Exception:
                pass
            return

        def _labels_to_float(labels):
            values = []
            for lbl in labels:
                try:
                    values.append(float(lbl))
                except Exception:
                    values.append(None)
            return values

        xs = _labels_to_float(self.axis_x_labels)
        ys = _labels_to_float(self.axis_y_labels)
        if all(v is None for v in xs) or all(v is None for v in ys):
            try:
                self._dash_highlight_job = self.parent.after(250, self._update_dash_highlight)
            except Exception:
                pass
            return

        def _nearest_index(values, target):
            best_i = None
            best_d = None
            for i, v in enumerate(values):
                if v is None:
                    continue
                d = abs(v - target)
                if best_d is None or d < best_d:
                    best_d = d
                    best_i = i
            return best_i

        col = _nearest_index(xs, x_val)
        row = _nearest_index(ys, y_val)
        if row is None or col is None:
            try:
                self._dash_highlight_job = self.parent.after(250, self._update_dash_highlight)
            except Exception:
                pass
            return

        key = f"{row}_{col}"
        if key != self._dash_highlight_key:
            self._dash_highlight_key = key
            self._dash_blink_state = False
            self._apply_value_colors()

        entry = self.entries.get(key)
        if entry:
            try:
                self._dash_blink_state = not self._dash_blink_state
                if key in self._selected_entries:
                    entry.configure(bg="#2b5d5d")
                else:
                    if self._dash_blink_state:
                        entry.configure(bg="#ffcc00")
                    else:
                        try:
                            val = float(entry.get())
                        except Exception:
                            val = 0.0
                        entry.configure(bg=self._color_for_value(val))
            except Exception:
                pass

        try:
            self._dash_highlight_job = self.parent.after(250, self._update_dash_highlight)
        except Exception:
            pass

    def _apply_selection_styles(self):
        for key, entry in self.entries.items():
            if key in self._selected_entries:
                entry.configure(bg="#2b5d5d")
            else:
                if self.table_type == "3D":
                    try:
                        val = float(entry.get())
                    except Exception:
                        val = 0.0
                    entry.configure(bg=self._color_for_value(val))
                else:
                    entry.configure(bg="#3a3a3a")

    def _clear_selection(self):
        self._selected_entries.clear()
        self._apply_selection_styles()

    def _color_for_value(self, val):
        try:
            v = float(val)
        except Exception:
            v = 0.0
        if self.min_val is not None:
            vmin = float(self.min_val)
        else:
            try:
                vmin = min(float(self.entries[k].get()) for k in self.entries)
            except Exception:
                vmin = 0.0
        if self.max_val is not None:
            vmax = float(self.max_val)
        else:
            try:
                vmax = max(float(self.entries[k].get()) for k in self.entries)
            except Exception:
                vmax = vmin + 1.0
        if vmax == vmin:
            vmax = vmin + 1.0
        t = (v - vmin) / (vmax - vmin)
        t = max(0.0, min(1.0, t))
        try:
            if _MATPLOTLIB_OK:
                rgba = cm.get_cmap("turbo")(t)
                r = int(rgba[0] * 255)
                g = int(rgba[1] * 255)
                b = int(rgba[2] * 255)
                return f"#{r:02x}{g:02x}{b:02x}"
        except Exception:
            pass
        r = int(40 + 215 * t)
        g = int(120 - 70 * t)
        b = int(255 - 215 * t)
        return f"#{r:02x}{g:02x}{b:02x}"

    def _apply_value_colors(self):
        if self.table_type != "3D":
            return
        for key, entry in self.entries.items():
            if key in self._selected_entries:
                entry.configure(bg="#2b5d5d")
                continue
            try:
                val = float(entry.get())
            except Exception:
                val = 0.0
            entry.configure(bg=self._color_for_value(val))

    def _ensure_axis_labels(self):
        if not self.axis_x_labels or len(self.axis_x_labels) != self.cols:
            if self.axis_x_start is not None and self.axis_x_end is not None:
                try:
                    start_val = float(self.axis_x_start)
                    end_val = float(self.axis_x_end)
                    if self.cols <= 1:
                        self.axis_x_labels = [self._format_value_display(start_val)]
                    else:
                        step = (end_val - start_val) / float(self.cols - 1)
                        self.axis_x_labels = [self._format_value_display(start_val + step * i) for i in range(self.cols)]
                except Exception:
                    self.axis_x_labels = [str(i) for i in range(self.cols)]
            else:
                self.axis_x_labels = [str(i) for i in range(self.cols)]
        if not self.axis_y_labels or len(self.axis_y_labels) != self.rows:
            if self.axis_y_start is not None and self.axis_y_end is not None:
                try:
                    start_val = float(self.axis_y_start)
                    end_val = float(self.axis_y_end)
                    if self.rows <= 1:
                        self.axis_y_labels = [self._format_value_display(start_val)]
                    else:
                        step = (end_val - start_val) / float(self.rows - 1)
                        self.axis_y_labels = [self._format_value_display(start_val + step * i) for i in range(self.rows)]
                except Exception:
                    self.axis_y_labels = [str(i) for i in range(self.rows)]
            else:
                self.axis_y_labels = [str(i) for i in range(self.rows)]

    def _refresh_axis_labels(self):
        if self.table_type != "3D":
            return
        for i, lbl in self._axis_label_widgets_x.items():
            if i < len(self.axis_x_labels):
                try:
                    lbl.config(text=str(self.axis_x_labels[i]))
                except Exception:
                    pass
        for i, lbl in self._axis_label_widgets_y.items():
            if i < len(self.axis_y_labels):
                try:
                    lbl.config(text=str(self.axis_y_labels[i]))
                except Exception:
                    pass

    def _on_axis_label_change(self, axis, idx, value):
        if self.axis_lock:
            return
        if axis == "x":
            if idx < len(self.axis_x_labels):
                self.axis_x_labels[idx] = str(value)
        else:
            if idx < len(self.axis_y_labels):
                self.axis_y_labels[idx] = str(value)

    def _on_entry_click(self, event, row, col):
        key = f"{row}_{col}"
        self._last_clicked = (row, col)
        ctrl = (event.state & 0x0004) != 0
        shift = (event.state & 0x0001) != 0
        if shift and self._selection_anchor:
            self._select_range(self._selection_anchor, (row, col))
        elif ctrl:
            if key in self._selected_entries:
                self._selected_entries.remove(key)
            else:
                self._selected_entries.add(key)
        else:
            self._selected_entries = {key}
            self._selection_anchor = (row, col)
        self._apply_selection_styles()

    def _on_entry_drag(self, event, row, col):
        if self._selection_anchor:
            self._select_range(self._selection_anchor, (row, col))
            self._apply_selection_styles()

    def _select_range(self, start, end):
        r0, c0 = start
        r1, c1 = end
        rmin, rmax = sorted([r0, r1])
        cmin, cmax = sorted([c0, c1])
        self._selected_entries.clear()
        for r in range(rmin, rmax + 1):
            for c in range(cmin, cmax + 1):
                key = f"{r}_{c}"
                if key in self.entries:
                    self._selected_entries.add(key)

    def _serialize_selection(self):
        coords = [tuple(map(int, k.split("_"))) for k in self._selected_entries]
        if not coords:
            return ""
        rows = [r for r, _ in coords]
        cols = [c for _, c in coords]
        rmin, rmax = min(rows), max(rows)
        cmin, cmax = min(cols), max(cols)
        lines = []
        for r in range(rmin, rmax + 1):
            vals = []
            for c in range(cmin, cmax + 1):
                key = f"{r}_{c}"
                if key in self.entries:
                    vals.append(self.entries[key].get())
                else:
                    vals.append("")
            lines.append("\t".join(vals))
        return "\n".join(lines)

    def _apply_paste(self, text):
        if not text:
            return
        if "\n" not in text and "\t" not in text:
            for key in self._selected_entries:
                entry = self.entries.get(key)
                if not entry:
                    continue
                entry.delete(0, tk.END)
                entry.insert(0, text)
            return
        rows = text.splitlines()
        matrix = [row.split("\t") for row in rows]
        if not self._last_clicked:
            return
        start_r, start_c = self._last_clicked
        for r_idx, row in enumerate(matrix):
            for c_idx, val in enumerate(row):
                key = f"{start_r + r_idx}_{start_c + c_idx}"
                entry = self.entries.get(key)
                if entry:
                    entry.delete(0, tk.END)
                    entry.insert(0, val)

    def _validate_numeric(self, proposed):
        if proposed == "":
            return True
        try:
            float(proposed)
            return True
        except Exception:
            return False

    def _collect_table_matrix(self):
        data = np.zeros((self.rows, self.cols), dtype=float)
        for r in range(self.rows):
            for c in range(self.cols):
                key = f"{r}_{c}"
                if key in self.entries:
                    try:
                        data[r, c] = float(self.entries[key].get())
                    except Exception:
                        data[r, c] = 0.0
                else:
                    try:
                        data[r, c] = float(self.data.get(key, 0))
                    except Exception:
                        data[r, c] = 0.0
        return data

    def _entry_value(self, row, col):
        key = f"{row}_{col}"
        entry = self.entries.get(key)
        if not entry:
            return 0.0
        try:
            return float(entry.get())
        except Exception:
            return 0.0

    def _set_entry_value(self, row, col, value):
        key = f"{row}_{col}"
        entry = self.entries.get(key)
        if not entry:
            return
        if self.table_type == "2D" and row == 0:
            val = value
        else:
            if self.table_type == "2D" and self.y_min is not None and self.y_max is not None:
                try:
                    v = float(value)
                    v = max(float(self.y_min), min(float(self.y_max), v))
                    val = v
                except Exception:
                    val = self._clamp_value(value)
            else:
                val = self._clamp_value(value)
        entry.delete(0, tk.END)
        entry.insert(0, self._format_value_display(val))

    def _on_entry_change(self, row, col):
        key = f"{row}_{col}"
        if key not in self.entries:
            return
        if self.table_type == "2D" and row == 0 and self.axis_lock:
            try:
                original = self.data.get(key, col)
                self.entries[key].delete(0, tk.END)
                self.entries[key].insert(0, self._format_value_display(original))
            except Exception:
                pass
            return
        try:
            val = float(self.entries[key].get())
        except Exception:
            val = 0.0
        if self.table_type == "2D" and row == 0:
            val = val
        else:
            if self.table_type == "2D" and self.y_min is not None and self.y_max is not None:
                try:
                    v = float(val)
                    v = max(float(self.y_min), min(float(self.y_max), v))
                    val = v
                except Exception:
                    val = self._clamp_value(val)
            else:
                val = self._clamp_value(val)
        try:
            val_f = float(val)
        except Exception:
            val_f = 0.0
        self.data[key] = val_f
        try:
            self.entries[key].delete(0, tk.END)
            self.entries[key].insert(0, self._format_value_display(val_f))
        except Exception:
            pass
        if self.table_type == "3D":
            self._refresh_3d_surface()
            self._apply_value_colors()
        elif self.table_type == "2D" and hasattr(self, "_plot_line"):
            try:
                x = self._plot_x
                y = self._plot_y
                for i in range(self.cols):
                    try:
                        x[i] = float(self.entries[f"0_{i}"].get())
                    except Exception:
                        x[i] = float(i)
                    try:
                        y[i] = float(self.entries[f"1_{i}"].get())
                    except Exception:
                        y[i] = 0.0
                    if self.min_val is not None or self.max_val is not None:
                        y[i] = self._clamp_value(y[i])
                self._plot_line.set_xdata(x)
                self._plot_line.set_ydata(y)
                self._plot_scatter.set_offsets(np.c_[x, y])
                if hasattr(self, "_plot_ax"):
                    self._plot_ax.relim()
                    self._plot_ax.autoscale_view()
                    if self.min_val is not None or self.max_val is not None:
                        y_min = float(self.min_val) if self.min_val is not None else min(y)
                        y_max = float(self.max_val) if self.max_val is not None else max(y)
                        if y_max == y_min:
                            y_max = y_min + 1.0
                        self._plot_ax.set_ylim(y_min, y_max)
                self._plot_fig.canvas.draw_idle()
            except Exception:
                pass
