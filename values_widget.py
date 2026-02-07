import tkinter as tk
from tkinter import ttk
import ast
import math
from datetime import datetime
from PIL import Image, ImageTk
import os
from tkinter import colorchooser
import configparser


class ValuesPanel(tk.Frame):
    """Painel reutilizavel para editar valores."""

    _styled = False

    def __init__(self, parent, item_id, value_def, project_path, on_save=None, on_close=None, show_header=True, show_buttons=True, show_scroll=True, dash_values_provider=None):
        super().__init__(parent, bg="#1e1e1e")
        self.item_id = item_id
        self.value_def = value_def
        self.project_path = project_path
        self.widgets = {}
        self.on_save = on_save
        self.on_close = on_close
        self.show_header = show_header
        self.show_buttons = show_buttons
        self.show_scroll = show_scroll
        self._dash_values_provider = dash_values_provider
        self._dash_job = None

        self._ensure_style()

        # Carregar valores existentes
        self.data = self._load_data()

        # Conteudo com scroll
        self._create_scrollable_content()

        if self.show_buttons:
            self._create_button_frame()

    def _create_scrollable_content(self):
        """Cria area de conteudo com scroll."""
        if self.show_header:
            header = tk.Frame(self, bg="#2a2a2a", height=50)
            header.pack(fill="x")
            header.pack_propagate(False)

            header_inner = tk.Frame(header, bg="#2a2a2a")
            header_inner.pack(fill="both", expand=True, padx=15, pady=10)

            item_icon_path = self.value_def.get("icon")
            if item_icon_path:
                try:
                    from icon_manager import IconManager
                    icon = IconManager.load_icon(item_icon_path, size=32)
                    if icon:
                        icon_label = tk.Label(header_inner, image=icon, bg="#2a2a2a")
                        icon_label.pack(side="left", padx=(0, 10))
                        icon_label._image = icon
                except Exception:
                    pass

            title_label = tk.Label(
                header_inner, text=self.item_id.replace("_", " ").title(),
                bg="#2a2a2a", fg="#00ffcc",
                font=("Arial", 12, "bold")
            )
            title_label.pack(side="left", anchor="w")

        if not self.show_scroll:
            frame = tk.Frame(self, bg="#1e1e1e")
            frame.pack(fill="both", expand=True)
            self._create_widgets(frame)
            return

        canvas_frame = tk.Frame(self, bg="#1e1e1e")
        canvas_frame.pack(fill="both", expand=True)

        canvas = tk.Canvas(canvas_frame, bg="#1e1e1e", highlightthickness=0)
        canvas.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(canvas_frame, orient="vertical", command=canvas.yview)
        scrollbar.pack(side="right", fill="y")

        canvas.configure(yscrollcommand=scrollbar.set)

        frame = tk.Frame(canvas, bg="#1e1e1e")
        window_id = canvas.create_window((0, 0), window=frame, anchor="nw")

        def _on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event):
            canvas.itemconfig(window_id, width=event.width)

        frame.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        self._bind_mousewheel(canvas)

        self._create_widgets(frame)

    def _create_button_frame(self):
        """Cria frame fixo no bottom com botoes."""
        btn_frame = tk.Frame(self, bg="#2a2a2a", height=50)
        btn_frame.pack(fill="x", side="bottom")
        btn_frame.pack_propagate(False)

        tk.Button(
            btn_frame, text="Salvar",
            bg="#0d7377", fg="white", font=("Arial", 10, "bold"),
            relief="flat", padx=20, pady=8,
            command=self._save
        ).pack(side="left", padx=10, pady=10)

        self._cancel_btn = tk.Button(
            btn_frame, text="Cancelar",
            bg="#444444", fg="white", font=("Arial", 10),
            relief="flat", padx=20, pady=8,
            command=self._cancel
        )
        self._cancel_btn.pack(side="left", padx=5, pady=10)

    def _cancel(self):
        if self.on_close:
            self.on_close()

    def _load_data(self):
        """Carrega dados do projeto se existentes."""
        try:
            config = configparser.ConfigParser()
            config.read(self.project_path, encoding="utf-8")
            section_name = f"DATA:{self.item_id}"
            if config.has_section(section_name):
                return dict(config[section_name])
        except Exception:
            pass
        return {}

    def _get_limits(self):
        min_val = self.value_def.get("min", None)
        max_val = self.value_def.get("max", None)
        mem = self.value_def.get("mem")
        if mem:
            if min_val is None:
                min_val = mem.get("min", None)
            if max_val is None:
                max_val = mem.get("max", None)
        return min_val, max_val

    def _clamp(self, value):
        min_val, max_val = self._get_limits()
        try:
            val = float(value)
        except Exception:
            return value
        if min_val is not None:
            try:
                val = max(val, float(min_val))
            except Exception:
                pass
        if max_val is not None:
            try:
                val = min(val, float(max_val))
            except Exception:
                pass
        return val

    def _format_number(self, value, min_val=None, max_val=None):
        try:
            num = float(value)
        except Exception:
            return str(value)
        is_int = False
        for v in (min_val, max_val):
            try:
                if v is not None and float(v).is_integer():
                    is_int = True
            except Exception:
                pass
        if is_int and float(num).is_integer():
            return str(int(num))
        return f"{num:.2f}"

    def _safe_eval(self, expr, variables):
        allowed_funcs = {
            "abs": abs,
            "min": min,
            "max": max,
            "round": round,
            "pow": pow,
            "sqrt": math.sqrt,
            "sin": math.sin,
            "cos": math.cos,
            "tan": math.tan,
            "log": math.log,
            "exp": math.exp
        }
        allowed_names = {**allowed_funcs, **variables}

        def _eval(node):
            if isinstance(node, ast.Expression):
                return _eval(node.body)
            if isinstance(node, ast.Constant):
                return node.value
            if isinstance(node, ast.Num):
                return node.n
            if isinstance(node, ast.BinOp):
                left = _eval(node.left)
                right = _eval(node.right)
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.Div):
                    return left / right
                if isinstance(node.op, ast.FloorDiv):
                    return left // right
                if isinstance(node.op, ast.Mod):
                    return left % right
                if isinstance(node.op, ast.Pow):
                    return left ** right
                raise ValueError("Operador inválido")
            if isinstance(node, ast.UnaryOp):
                operand = _eval(node.operand)
                if isinstance(node.op, ast.UAdd):
                    return +operand
                if isinstance(node.op, ast.USub):
                    return -operand
                raise ValueError("Operador inválido")
            if isinstance(node, ast.Name):
                if node.id in allowed_names:
                    return allowed_names[node.id]
                raise ValueError("Variável inválida")
            if isinstance(node, ast.Call):
                if not isinstance(node.func, ast.Name):
                    raise ValueError("Função inválida")
                func = allowed_names.get(node.func.id)
                if func is None:
                    raise ValueError("Função inválida")
                args = [_eval(arg) for arg in node.args]
                return func(*args)
            raise ValueError("Expressão inválida")

        tree = ast.parse(expr, mode="eval")
        return _eval(tree)

    def _parse_math_inputs(self):
        inputs = self.value_def.get("inputs") or []
        parsed = []
        for raw in inputs:
            if "=" in raw:
                name, label = raw.split("=", 1)
            else:
                name = raw
                label = raw
            name = name.strip() or "x"
            label = label.strip() or name
            parsed.append({"name": name, "label": label})
        if not parsed:
            parsed = [{"name": "x", "label": "x"}]
        return parsed

    def _open_math_modal(self, entry_widget):
        win = tk.Toplevel(self)
        win.title("Calcular")
        win.geometry("420x360")
        win.configure(bg="#1e1e1e")
        win.transient(self)
        win.grab_set()
        try:
            from icon_manager import IconManager
            icon = IconManager.load_icon("logo1.ico", 32)
            if icon:
                win.iconphoto(False, icon)
                win._modal_icon_ref = icon
        except Exception:
            pass

        tk.Label(
            win, text="Calculadora",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 12, "bold")
        ).pack(pady=(14, 10))

        formula = str(self.value_def.get("formula", "x"))
        tk.Label(
            win, text=f"Formula: {formula}",
            bg="#1e1e1e", fg="#cccccc",
            font=("Arial", 9)
        ).pack(anchor="w", padx=16)

        inputs = self._parse_math_inputs()
        form = tk.Frame(win, bg="#1e1e1e")
        form.pack(fill="x", padx=16, pady=(10, 6))

        vars_entries = {}
        for i, item in enumerate(inputs):
            tk.Label(form, text=item["label"], bg="#1e1e1e", fg="#cccccc").grid(row=i, column=0, sticky="w")
            ent = tk.Entry(form, bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc")
            ent.grid(row=i, column=1, sticky="ew", padx=8, pady=4)
            ent.insert(0, "0")
            vars_entries[item["name"]] = ent
        form.columnconfigure(1, weight=1)

        result_label = tk.Label(
            win, text="Resultado: --",
            bg="#1e1e1e", fg="#00ffcc",
            font=("Arial", 11, "bold")
        )
        result_label.pack(anchor="w", padx=16, pady=(8, 6))

        def calc():
            vars_dict = {}
            for name, ent in vars_entries.items():
                try:
                    vars_dict[name] = float(ent.get().strip())
                except Exception:
                    vars_dict[name] = 0.0
            try:
                res = self._safe_eval(formula, vars_dict)
                res = self._clamp(res)
                result_label.config(text=f"Resultado: {res}")
                return res
            except Exception:
                result_label.config(text="Resultado: erro")
                return None

        def apply():
            res = calc()
            if res is None:
                return
            entry_widget.delete(0, "end")
            entry_widget.insert(0, str(res))

        btns = tk.Frame(win, bg="#1e1e1e")
        btns.pack(fill="x", padx=16, pady=12)
        tk.Button(
            btns, text="Calcular",
            bg="#0d7377", fg="white", relief="flat",
            padx=14, pady=6, font=("Arial", 9, "bold"),
            command=calc
        ).pack(side="left")
        tk.Button(
            btns, text="Aplicar",
            bg="#444444", fg="white", relief="flat",
            padx=14, pady=6, font=("Arial", 9),
            command=apply
        ).pack(side="left", padx=6)

    def _create_widgets(self, parent):
        """Cria widgets baseado na definicao."""
        value_type = self.value_def.get("type", "text")
        options = self.value_def.get("options", [])
        default = self.value_def.get("default", "")
        help_text = self.value_def.get("help", "")

        if help_text:
            label = tk.Label(
                parent, text=help_text,
                bg="#1e1e1e", fg="#aaaaaa",
                font=("Arial", 10), wraplength=400
            )
            label.pack(anchor="w", pady=(15, 10), padx=15)

        widget_frame = tk.Frame(parent, bg="#232323", bd=1, relief="solid")
        widget_frame.pack(fill="x", padx=15, pady=10)
        widget_frame.configure(padx=10, pady=8)

        if value_type == "combobox":
            tk.Label(
                widget_frame, text="Selecione:",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            option_values = self.value_def.get("option_values") or []
            current = self.data.get("value", default)
            label_current = self.data.get("label", "")
            display_value = label_current if label_current else current
            if option_values and len(option_values) == len(options):
                idx = self._find_option_index(current, option_values)
                if idx is not None:
                    display_value = options[idx]
            # Ajustar valor de exibicao
            idx = self._find_option_index(display_value, option_values)
            if idx is not None and idx < len(options):
                display_value = options[idx]
            if display_value not in options and options:
                display_value = options[0]

            combo = ttk.Combobox(
                widget_frame, values=options, state="readonly",
                font=("Arial", 10), width=40,
                style="Dark.TCombobox"
            )
            combo.set(display_value)
            combo.pack(fill="x", pady=5)
            self.widgets["value"] = combo

        elif value_type == "multi_combobox":
            tk.Label(
                widget_frame, text="Selecione uma ou mais opcoes:",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 10))

            option_values = self.value_def.get("option_values") or []
            current_value = self.data.get("value", default)
            if current_value:
                selected = [v.strip() for v in current_value.replace(",", ";").split(";")]
            else:
                selected = []

            if option_values and len(option_values) == len(options):
                mapped = []
                for val in selected:
                    idx = self._find_option_index(val, option_values)
                    if idx is not None and idx < len(options):
                        mapped.append(options[idx])
                if mapped:
                    selected = mapped

            self.widgets["values"] = {}
            for option in options:
                var = tk.BooleanVar(value=option in selected)
                check = ttk.Checkbutton(
                    widget_frame, text=option,
                    variable=var,
                    style="Accent.TCheckbutton"
                )
                check.pack(anchor="w", pady=3, padx=20)
                self.widgets["values"][option] = var

        elif value_type == "checkbox":
            current = self.data.get("value", default).lower() in ["true", "1", "sim", "yes"]
            var = tk.BooleanVar(value=current)
            check = ttk.Checkbutton(
                widget_frame, text=help_text or "Ativar",
                variable=var,
                style="Accent.TCheckbutton"
            )
            check.pack(anchor="w", pady=5)
            self.widgets["value"] = var

        elif value_type == "spinbox":
            tk.Label(
                widget_frame, text="Valor:",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            min_val, max_val = self._get_limits()
            min_val = 0 if min_val is None else min_val
            max_val = 100 if max_val is None else max_val

            current = self.data.get("value", default)
            try:
                current = int(current)
            except Exception:
                try:
                    current = int(float(default))
                except Exception:
                    current = min_val

            spin = ttk.Spinbox(
                widget_frame, from_=min_val, to=max_val,
                justify="center", font=("Arial", 10), width=14,
                style="Dark.TSpinbox"
            )
            spin.set(current)
            spin.pack(fill="x", pady=5)
            self.widgets["value"] = spin

            bar = tk.Canvas(widget_frame, height=8, bg="#1e1e1e", highlightthickness=0)
            bar.pack(fill="x", pady=(2, 0))

            def _update_bar():
                try:
                    val = float(spin.get())
                except Exception:
                    val = min_val
                if max_val == min_val:
                    pct = 0.0
                else:
                    pct = (val - min_val) / (max_val - min_val)
                pct = max(0.0, min(1.0, pct))
                w = bar.winfo_width()
                bar.delete("all")
                bar.create_rectangle(0, 0, w, 8, fill="#2b2b2b", outline="")
                bar.create_rectangle(0, 0, w * pct, 8, fill="#00ffcc", outline="")

            spin.bind("<KeyRelease>", lambda _e: _update_bar())
            spin.bind("<FocusOut>", lambda _e: _update_bar())
            bar.bind("<Configure>", lambda _e: _update_bar())
            _update_bar()

        elif value_type == "slider":
            tk.Label(
                widget_frame, text="Valor:",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            min_val, max_val = self._get_limits()
            min_val = 0 if min_val is None else min_val
            max_val = 100 if max_val is None else max_val

            current = self.data.get("value", default)
            try:
                current = float(current)
            except Exception:
                try:
                    current = float(default)
                except Exception:
                    current = float(min_val)

            value_var = tk.DoubleVar(value=current)
            display_var = tk.StringVar(value=self._format_number(current, min_val, max_val))

            row = tk.Frame(widget_frame, bg="#1e1e1e")
            row.pack(fill="x", pady=(2, 6))

            tk.Label(
                row, text=self._format_number(min_val, min_val, max_val),
                bg="#1e1e1e", fg="#888888", font=("Arial", 9)
            ).pack(side="left")

            entry = tk.Entry(
                row, textvariable=display_var,
                bg="#2a2a2a", fg="#00ffcc", insertbackground="#00ffcc",
                font=("Arial", 10, "bold"), width=10, justify="center",
                relief="flat"
            )
            entry.pack(side="left", padx=8)

            tk.Label(
                row, text=self._format_number(max_val, min_val, max_val),
                bg="#1e1e1e", fg="#888888", font=("Arial", 9)
            ).pack(side="right")

            unit = ""
            mem = self.value_def.get("mem")
            if mem:
                unit = mem.get("unit", "")
            if unit:
                tk.Label(
                    row, text=unit,
                    bg="#1e1e1e", fg="#888888", font=("Arial", 9)
                ).pack(side="right", padx=(0, 6))

            def _apply_value(val):
                clamped = self._clamp(val)
                try:
                    num = float(clamped)
                except Exception:
                    num = float(min_val)
                value_var.set(num)
                display_var.set(self._format_number(num, min_val, max_val))

            def _on_slide(val):
                _apply_value(val)

            def _on_entry_commit(_event=None):
                _apply_value(display_var.get())

            entry.bind("<Return>", _on_entry_commit)
            entry.bind("<FocusOut>", _on_entry_commit)

            slider = ttk.Scale(
                widget_frame, from_=min_val, to=max_val,
                variable=value_var, command=_on_slide,
                style="Accent.Horizontal.TScale"
            )
            slider.pack(fill="x", pady=6)
            self.widgets["value"] = value_var

            bar = tk.Canvas(widget_frame, height=8, bg="#1e1e1e", highlightthickness=0)
            bar.pack(fill="x", pady=(2, 0))

            def _update_bar():
                try:
                    val = float(value_var.get())
                except Exception:
                    val = min_val
                if max_val == min_val:
                    pct = 0.0
                else:
                    pct = (val - min_val) / (max_val - min_val)
                pct = max(0.0, min(1.0, pct))
                w = bar.winfo_width()
                bar.delete("all")
                bar.create_rectangle(0, 0, w, 8, fill="#2b2b2b", outline="")
                bar.create_rectangle(0, 0, w * pct, 8, fill="#00ffcc", outline="")

            value_var.trace_add("write", lambda *_: _update_bar())
            bar.bind("<Configure>", lambda _e: _update_bar())
            _update_bar()

        elif value_type == "dashbar":
            dash_key = self.value_def.get("dash_key")
            min_val = self.value_def.get("min", 0)
            max_val = self.value_def.get("max", 100)
            label_text = self.value_def.get("label") or dash_key or "Valor"
            tk.Label(
                widget_frame, text=str(label_text),
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 6))
            bar = ttk.Progressbar(widget_frame, orient="horizontal", length=260, mode="determinate", maximum=100.0)
            bar.pack(fill="x", pady=(0, 6))
            value_label = tk.Label(
                widget_frame, text="",
                bg="#1e1e1e", fg="#ffcc00", font=("Arial", 9, "bold")
            )
            value_label.pack(anchor="w")
            self.widgets["dashbar"] = {"bar": bar, "label": value_label, "key": dash_key}
            self._start_dash_bar(bar, value_label, dash_key, min_val, max_val)

        elif value_type == "multi_spinbox":
            tk.Label(
                widget_frame, text="Adicione valores (separe com Enter):",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            min_val, max_val = self._get_limits()
            min_val = 0 if min_val is None else min_val
            max_val = 100 if max_val is None else max_val

            current_value = self.data.get("value", default)
            if current_value:
                values_list = [v.strip() for v in current_value.replace(",", ";").split(";")]
            else:
                values_list = []

            list_frame = tk.Frame(widget_frame, bg="#1e1e1e")
            list_frame.pack(fill="both", expand=True, pady=5)

            scrollbar = ttk.Scrollbar(list_frame, orient="vertical")
            scrollbar.pack(side="right", fill="y")

            listbox = tk.Listbox(
                list_frame, bg="#2a2a2a", fg="#cccccc", font=("Arial", 9),
                yscrollcommand=scrollbar.set, height=6
            )
            listbox.pack(side="left", fill="both", expand=True)
            scrollbar.config(command=listbox.yview)

            for val in values_list:
                listbox.insert("end", val)

            ctrl_frame = tk.Frame(widget_frame, bg="#1e1e1e")
            ctrl_frame.pack(fill="x", pady=10)

            new_val_var = tk.StringVar()
            entry = ttk.Spinbox(
                ctrl_frame, from_=min_val, to=max_val,
                textvariable=new_val_var, justify="center",
                font=("Arial", 10), width=12,
                style="Dark.TSpinbox"
            )
            entry.pack(side="left", padx=5)

            def add_value():
                try:
                    val = float(new_val_var.get())
                    if min_val <= val <= max_val:
                        listbox.insert("end", str(val))
                        new_val_var.set("")
                except Exception:
                    pass

            tk.Button(
                ctrl_frame, text="Adicionar",
                bg="#0d7377", fg="white", relief="flat",
                font=("Arial", 9), padx=10, pady=4,
                command=add_value
            ).pack(side="left", padx=5)

            def remove_value():
                selection = listbox.curselection()
                if selection:
                    listbox.delete(selection[0])

            tk.Button(
                ctrl_frame, text="Remover",
                bg="#7d3a3a", fg="white", relief="flat",
                font=("Arial", 9), padx=10, pady=4,
                command=remove_value
            ).pack(side="left", padx=5)

            self.widgets["listbox"] = listbox

        elif value_type == "math":
            tk.Label(
                widget_frame, text="Valor:",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            current = self.data.get("value", default)
            entry = tk.Entry(
                widget_frame, bg="#2a2a2a", fg="#cccccc",
                insertbackground="#00ffcc", font=("Arial", 10)
            )
            entry.pack(fill="x", pady=5)
            entry.insert(0, str(current))
            self.widgets["value"] = entry

            btn = tk.Button(
                widget_frame, text="Calcular",
                bg="#0d7377", fg="white", relief="flat",
                padx=12, pady=6, font=("Arial", 9, "bold"),
                command=lambda: self._open_math_modal(entry)
            )
            btn.pack(anchor="e", pady=(4, 2))

        elif value_type == "color":
            mode = str(self.value_def.get("mode", "RGB")).upper()
            if mode not in ("RGB", "RGBA"):
                mode = "RGB"

            tk.Label(
                widget_frame, text=f"Cor {mode}:",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            current = self.data.get("value", default)
            parts = [p.strip() for p in str(current).split(",") if p.strip()]
            while len(parts) < (4 if mode == "RGBA" else 3):
                parts.append("0")

            row = tk.Frame(widget_frame, bg="#1e1e1e")
            row.pack(fill="x", pady=4)

            labels = ["R", "G", "B"] + (["A"] if mode == "RGBA" else [])
            vars_list = []

            def clamp_color(v):
                try:
                    val = int(float(v))
                except Exception:
                    val = 0
                return max(0, min(255, val))

            def update_preview(*_args):
                vals = [clamp_color(var.get()) for var in vars_list[:3]]
                color = f"#{vals[0]:02x}{vals[1]:02x}{vals[2]:02x}"
                try:
                    preview.configure(bg=color)
                except Exception:
                    pass

            for i, label in enumerate(labels):
                tk.Label(row, text=label, bg="#1e1e1e", fg="#cccccc", width=2).pack(side="left")
                var = tk.IntVar(value=clamp_color(parts[i] if i < len(parts) else 0))
                vars_list.append(var)
                spin = ttk.Spinbox(
                    row, from_=0, to=255, width=5,
                    justify="center", font=("Arial", 9),
                    style="Dark.TSpinbox",
                    textvariable=var
                )
                spin.pack(side="left", padx=(0, 6))
                var.trace_add("write", update_preview)

            preview = tk.Frame(widget_frame, width=60, height=24, bg="#000000")
            preview.pack(anchor="w", pady=(6, 2))
            preview.pack_propagate(False)
            update_preview()

            def pick_color():
                vals = [clamp_color(var.get()) for var in vars_list[:3]]
                initial = f"#{vals[0]:02x}{vals[1]:02x}{vals[2]:02x}"
                result = colorchooser.askcolor(color=initial, parent=self)
                if not result or not result[0]:
                    return
                r, g, b = [int(v) for v in result[0]]
                vars_list[0].set(r)
                vars_list[1].set(g)
                vars_list[2].set(b)
                update_preview()

            tk.Button(
                widget_frame, text="Picker",
                bg="#0d7377", fg="white", relief="flat",
                padx=10, pady=4, font=("Arial", 9, "bold"),
                command=pick_color
            ).pack(anchor="w", pady=(6, 2))

            self.widgets["color"] = {"mode": mode, "vars": vars_list}

        elif value_type == "rtc":
            tk.Label(
                widget_frame, text="Relogio (RTC):",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            status = tk.Label(widget_frame, text="Offline", bg="#1e1e1e", fg="#888888")
            status.pack(anchor="w")

            date_label = tk.Label(
                widget_frame, text="----/--/--",
                bg="#1e1e1e", fg="#00ffcc", font=("Arial", 12, "bold")
            )
            date_label.pack(anchor="w", pady=(4, 0))

            time_label = tk.Label(
                widget_frame, text="--:--:--",
                bg="#1e1e1e", fg="#00ffcc", font=("Arial", 16, "bold")
            )
            time_label.pack(anchor="w", pady=(0, 8))

            date_var = tk.StringVar()
            time_var = tk.StringVar()
            combined_var = tk.StringVar()

            row = tk.Frame(widget_frame, bg="#1e1e1e")
            row.pack(fill="x", pady=5)

            tk.Label(row, text="Data", bg="#1e1e1e", fg="#cccccc").pack(side="left")
            date_entry = tk.Entry(
                row, textvariable=date_var,
                bg="#2a2a2a", fg="#cccccc",
                insertbackground="#00ffcc", font=("Arial", 10), width=12
            )
            date_entry.pack(side="left", padx=6)

            tk.Label(row, text="Hora", bg="#1e1e1e", fg="#cccccc").pack(side="left", padx=(8, 0))
            time_entry = tk.Entry(
                row, textvariable=time_var,
                bg="#2a2a2a", fg="#cccccc",
                insertbackground="#00ffcc", font=("Arial", 10), width=10
            )
            time_entry.pack(side="left", padx=6)

            combined_var.set(str(self.data.get("value", default)))
            self.widgets["value"] = combined_var

            btn_row = tk.Frame(widget_frame, bg="#1e1e1e")
            btn_row.pack(fill="x", pady=(4, 2))

            def refresh_rtc():
                app = getattr(self, "master", None)
                comm = getattr(app, "_comm", None)
                if comm and (getattr(comm, "is_connected", lambda: False)() or getattr(comm, "serial", None) and comm.serial.running):
                    status.config(text="Online", fg="#00ffcc")
                    try:
                        comm.request_snapshot()
                    except Exception:
                        pass
                    def _update():
                        value = None
                        try:
                            mem = self.value_def.get("mem")
                            value = comm.get_last_value(mem) if mem else None
                        except Exception:
                            value = None
                        if value is None:
                            now = datetime.now()
                            date_label.config(text=now.strftime("%Y-%m-%d"))
                            time_label.config(text=now.strftime("%H:%M:%S"))
                            date_var.set(now.strftime("%Y-%m-%d"))
                            time_var.set(now.strftime("%H:%M:%S"))
                            combined_var.set(now.strftime("%Y-%m-%d %H:%M:%S"))
                        else:
                            try:
                                seconds = int(float(value))
                                if seconds > 172800:
                                    dt = datetime.fromtimestamp(seconds)
                                else:
                                    base = datetime.now()
                                    seconds = max(0, seconds)
                                    h = (seconds // 3600) % 24
                                    m = (seconds % 3600) // 60
                                    s = seconds % 60
                                    dt = base.replace(hour=h, minute=m, second=s, microsecond=0)
                                date_label.config(text=dt.strftime("%Y-%m-%d"))
                                time_label.config(text=dt.strftime("%H:%M:%S"))
                                date_var.set(dt.strftime("%Y-%m-%d"))
                                time_var.set(dt.strftime("%H:%M:%S"))
                                combined_var.set(dt.strftime("%Y-%m-%d %H:%M:%S"))
                            except Exception:
                                now = datetime.now()
                                date_label.config(text=now.strftime("%Y-%m-%d"))
                                time_label.config(text=now.strftime("%H:%M:%S"))
                                date_var.set(now.strftime("%Y-%m-%d"))
                                time_var.set(now.strftime("%H:%M:%S"))
                                combined_var.set(now.strftime("%Y-%m-%d %H:%M:%S"))
                    self.after(220, _update)
                else:
                    status.config(text="Offline", fg="#888888")
                    time_label.config(text="Offline")
                    date_label.config(text="----/--/--")

            def apply_manual():
                d = date_var.get().strip()
                t = time_var.get().strip()
                if not d:
                    d = datetime.now().strftime("%Y-%m-%d")
                if not t:
                    t = "00:00:00"
                combined_var.set(f"{d} {t}")

            tk.Button(
                btn_row, text="Atualizar",
                bg="#0d7377", fg="white", relief="flat",
                padx=10, pady=6, font=("Arial", 9, "bold"),
                command=refresh_rtc
            ).pack(side="left")
            tk.Button(
                btn_row, text="Definir",
                bg="#444444", fg="white", relief="flat",
                padx=10, pady=6, font=("Arial", 9),
                command=apply_manual
            ).pack(side="left", padx=6)

            refresh_rtc()

        else:  # text
            tk.Label(
                widget_frame, text="Valor:",
                bg="#1e1e1e", fg="#cccccc", font=("Arial", 10)
            ).pack(anchor="w", pady=(0, 5))

            current = self.data.get("value", default)
            entry = tk.Entry(
                widget_frame, font=("Arial", 10),
                bg="#2a2a2a", fg="#cccccc", insertbackground="#00ffcc"
            )
            entry.insert(0, current)
            entry.pack(fill="x", pady=5)
            self.widgets["value"] = entry

    def _save(self):
        """Salva valores no projeto."""
        config = configparser.ConfigParser()
        config.read(self.project_path, encoding="utf-8")

        section_name = f"DATA:{self.item_id}"
        if not config.has_section(section_name):
            config.add_section(section_name)

        saved = {}
        for key, widget in self.widgets.items():
            if key == "dashbar":
                continue
            if key == "color":
                mode = widget.get("mode", "RGB")
                vars_list = widget.get("vars", [])
                vals = []
                for var in vars_list:
                    try:
                        vals.append(str(int(var.get())))
                    except Exception:
                        vals.append("0")
                value = ",".join(vals[:4] if mode == "RGBA" else vals[:3])
                config.set(section_name, "value", value)
                saved["value"] = value
                continue
            if key == "values":
                selected = [opt for opt, var in widget.items() if var.get()]
                option_values = self.value_def.get("option_values") or []
                options = self.value_def.get("options", [])
                if option_values and len(option_values) == len(options):
                    mapped = []
                    for opt in selected:
                        if opt in options:
                            mapped.append(str(option_values[options.index(opt)]))
                    value = ";".join(mapped)
                else:
                    value = ";".join(selected)
            elif key == "listbox":
                raw_vals = list(widget.get(0, "end"))
                cleaned = []
                for v in raw_vals:
                    try:
                        cleaned.append(str(self._clamp(float(v))))
                    except Exception:
                        continue
                value = ";".join(cleaned)
            elif isinstance(widget, tk.BooleanVar):
                value = "true" if widget.get() else "false"
            elif isinstance(widget, ttk.Spinbox):
                try:
                    value = str(int(float(self._clamp(widget.get()))))
                except Exception:
                    value = str(int(float(widget.get()))) if str(widget.get()).strip() else "0"
            elif isinstance(widget, tk.DoubleVar):
                value = str(self._clamp(widget.get()))
            else:
                value = str(widget.get())
                if isinstance(widget, ttk.Combobox):
                    option_values = self.value_def.get("option_values") or []
                    options = self.value_def.get("options", [])
                    label_value = value
                    if option_values and len(option_values) == len(options) and value in options:
                        value = str(option_values[options.index(value)])
                    # salva label para referencia visual
                    config.set(section_name, "label", label_value)
                    saved["label"] = label_value

            value = str(self._clamp(value)) if key != "values" and key != "listbox" else value
            config.set(section_name, key if key != "values" and key != "listbox" else "value", value)
            saved[key if key != "values" and key != "listbox" else "value"] = value

        with open(self.project_path, "w", encoding="utf-8") as f:
            config.write(f)

        if self.on_save:
            try:
                self.on_save(self.item_id, self.value_def, saved)
            except Exception:
                pass
        if hasattr(self, "_cancel_btn") and self._cancel_btn:
            try:
                self._cancel_btn.configure(text="Fechar")
            except Exception:
                pass

        # ApÃ³s salvar, mantÃ©m aberto e deixa o botÃ£o como "Fechar"
        if self.on_close:
            return

    def save(self):
        """Salva sem fechar o painel."""
        prev_on_close = self.on_close
        self.on_close = None
        try:
            self._save()
        finally:
            self.on_close = prev_on_close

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
        if not source and hasattr(self.master, "_dash_last_values"):
            try:
                source = self.master._dash_last_values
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

    def _start_dash_bar(self, bar, label_widget, dash_key, min_val, max_val):
        def _tick():
            value = self._get_dash_value(dash_key)
            if value is not None:
                try:
                    vmin = float(min_val) if min_val is not None else 0.0
                    vmax = float(max_val) if max_val is not None else 100.0
                    if vmax == vmin:
                        vmax = vmin + 1.0
                    pct = (value - vmin) / (vmax - vmin)
                    pct = max(0.0, min(1.0, pct))
                    bar.configure(value=pct * 100.0, maximum=100.0)
                    label_widget.config(text=f"{dash_key}: {self._format_number(value, vmin, vmax)}")
                except Exception:
                    pass
            try:
                self._dash_job = self.after(200, _tick)
            except Exception:
                pass
        _tick()

    def _ensure_style(self):
        if ValuesPanel._styled:
            return
        try:
            style = ttk.Style()
            try:
                style.theme_use("clam")
            except Exception:
                pass
            style.configure(
                "Dark.TCombobox",
                fieldbackground="#1f1f1f",
                background="#1f1f1f",
                foreground="#e6e6e6",
                arrowcolor="#00ffcc",
                borderwidth=1,
                padding=(8, 4)
            )
            style.map(
                "Dark.TCombobox",
                fieldbackground=[("readonly", "#1f1f1f"), ("active", "#2b2b2b")],
                foreground=[("readonly", "#e6e6e6")]
            )
            style.configure(
                "Dark.TSpinbox",
                fieldbackground="#1f1f1f",
                background="#1f1f1f",
                foreground="#e6e6e6",
                arrowcolor="#00ffcc",
                borderwidth=1,
                padding=(6, 4),
                arrowsize=12
            )
            style.configure(
                "Dark.Horizontal.TScale",
                background="#1e1e1e",
                troughcolor="#333333"
            )
            style.configure(
                "Accent.Horizontal.TScale",
                background="#1e1e1e",
                troughcolor="#2b2b2b"
            )
            style.configure(
                "Accent.TCheckbutton",
                background="#1e1e1e",
                foreground="#cccccc",
                padding=(6, 4)
            )
            style.map(
                "Accent.TCheckbutton",
                foreground=[("selected", "#00ffcc"), ("active", "#ffffff")],
                indicatorcolor=[("selected", "#00ffcc"), ("!selected", "#555555")],
                background=[("active", "#1e1e1e")]
            )
        except Exception:
            pass
        ValuesPanel._styled = True

    def _find_option_index(self, value, option_values):
        if not option_values:
            return None
        # string match
        for i, opt_val in enumerate(option_values):
            if str(opt_val) == str(value):
                return i
        # numeric match
        try:
            val_f = float(value)
            for i, opt_val in enumerate(option_values):
                try:
                    if float(opt_val) == val_f:
                        return i
                except Exception:
                    continue
        except Exception:
            pass
        return None


class ValuesWidget(tk.Toplevel):
    """Widget para exibir e editar valores (COMBOBOX, CHECKBOX, SPINBOX)."""

    def __init__(self, parent, item_id, value_def, project_path, on_save=None, dash_values_provider=None):
        super().__init__(parent)
        self.title(item_id)
        self.geometry("520x360")
        self.parent = parent
        self.item_id = item_id
        self.value_def = value_def
        self.project_path = project_path
        self.on_save = on_save

        self.transient(parent)
        self.grab_set()
        self.configure(bg="#1e1e1e")
        try:
            from icon_manager import IconManager
            icon = IconManager.load_icon("logo1.ico", 32)
            if icon:
                self.iconphoto(False, icon)
                self._modal_icon_ref = icon
        except Exception:
            pass

        item_icon_path = value_def.get("icon")
        if item_icon_path:
            try:
                icon_img = Image.open(os.path.join("assets/icons_lib", item_icon_path))
                icon_img = icon_img.resize((32, 32), Image.Resampling.LANCZOS)
                import tempfile
                with tempfile.NamedTemporaryFile(delete=False, suffix=".ppm") as f:
                    icon_img.save(f.name)
                    try:
                        self.iconphoto(False, tk.PhotoImage(file=f.name))
                    except Exception:
                        pass
                    try:
                        os.unlink(f.name)
                    except Exception:
                        pass
            except Exception:
                pass

        panel = ValuesPanel(
            self, item_id, value_def, project_path,
            on_save=on_save, on_close=self.destroy,
            show_header=True, show_buttons=True,
            dash_values_provider=dash_values_provider
        )
        panel.pack(fill="both", expand=True)
