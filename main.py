import json
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path
from datetime import datetime
import requests

APP_DIR = Path.home() / "TRIKLZ27"
CONFIG_FILE = APP_DIR / "config.json"
WORKSPACE = APP_DIR / "workspace"
APP_DIR.mkdir(exist_ok=True)
WORKSPACE.mkdir(exist_ok=True)

try:
    import keyring
except ImportError:
    keyring = None

SERVICE_NAME = "TRIKLZ27"


def load_config():
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"profiles": [], "active_profile": "", "history": []}


def save_config(config):
    CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


class TRIKLZ27App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TRIKLZ27 — Desktop AI")
        self.geometry("1120x760")
        self.minsize(850, 600)
        self.config_data = load_config()
        self.current_file = None
        self.busy = False
        self.session_requests = 0
        self._build_ui()
        self._refresh_profiles()
        self._refresh_files()
        self._load_active_profile()

    def _build_ui(self):
        self.option_add("*Font", ("Segoe UI", 10))
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except tk.TclError:
            pass

        top = ttk.Frame(self, padding=(12, 10))
        top.pack(fill="x")
        ttk.Label(top, text="TRIKLZ27", font=("Segoe UI", 18, "bold")).pack(side="left")
        ttk.Label(top, text="Desktop AI workspace", foreground="#666").pack(side="left", padx=12)

        profile_bar = ttk.LabelFrame(self, text="API-профиль", padding=10)
        profile_bar.pack(fill="x", padx=12, pady=(0, 10))
        self.profile_var = tk.StringVar()
        self.profile_combo = ttk.Combobox(profile_bar, textvariable=self.profile_var, state="readonly", width=28)
        self.profile_combo.pack(side="left", padx=(0, 8))
        self.profile_combo.bind("<<ComboboxSelected>>", self._on_profile_selected)
        ttk.Button(profile_bar, text="Добавить / изменить ключ", command=self._profile_dialog).pack(side="left", padx=4)
        ttk.Button(profile_bar, text="Удалить профиль", command=self._delete_profile).pack(side="left", padx=4)
        ttk.Button(profile_bar, text="Проверить API", command=self._test_api).pack(side="left", padx=4)
        self.api_status = ttk.Label(profile_bar, text="API не проверен", foreground="#777")
        self.api_status.pack(side="right")

        main = ttk.Panedwindow(self, orient="horizontal")
        main.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        left = ttk.Frame(main, padding=8)
        right = ttk.Frame(main, padding=8)
        main.add(left, weight=3)
        main.add(right, weight=2)

        chat_box = ttk.LabelFrame(left, text="Чат с моделью", padding=8)
        chat_box.pack(fill="both", expand=True)
        self.chat = tk.Text(chat_box, wrap="word", state="disabled", height=20, undo=True)
        self.chat.pack(fill="both", expand=True)
        self.chat.tag_configure("user", foreground="#1456a0", font=("Segoe UI", 10, "bold"))
        self.chat.tag_configure("assistant", foreground="#16733a", font=("Segoe UI", 10, "bold"))
        self.chat.tag_configure("system", foreground="#777", font=("Segoe UI", 9, "italic"))
        self.chat.tag_configure("body", foreground="#222")
        input_row = ttk.Frame(chat_box)
        input_row.pack(fill="x", pady=(8, 0))
        self.prompt = tk.Text(input_row, height=4, wrap="word")
        self.prompt.pack(side="left", fill="both", expand=True)
        self.prompt.bind("<Control-Return>", lambda _e: self._send_message())
        self.send_btn = ttk.Button(input_row, text="Отправить", command=self._send_message)
        self.send_btn.pack(side="left", padx=(8, 0), fill="y")

        files_box = ttk.LabelFrame(right, text="Файлы проекта", padding=8)
        files_box.pack(fill="both", expand=True)
        file_toolbar = ttk.Frame(files_box)
        file_toolbar.pack(fill="x", pady=(0, 6))
        ttk.Button(file_toolbar, text="Новый", command=self._new_file).pack(side="left", padx=2)
        ttk.Button(file_toolbar, text="Открыть", command=self._open_file).pack(side="left", padx=2)
        ttk.Button(file_toolbar, text="Сохранить", command=self._save_file).pack(side="left", padx=2)
        ttk.Button(file_toolbar, text="Обновить", command=self._refresh_files).pack(side="left", padx=2)
        self.file_list = tk.Listbox(files_box, height=7)
        self.file_list.pack(fill="x")
        self.file_list.bind("<Double-Button-1>", lambda _e: self._open_selected_file())
        self.editor = tk.Text(files_box, wrap="none", undo=True, height=16)
        self.editor.pack(fill="both", expand=True, pady=(8, 0))

        bottom = ttk.Frame(self, padding=(12, 0, 12, 10))
        bottom.pack(fill="x")
        self.usage_label = ttk.Label(bottom, text="Запросов в этой сессии: 0")
        self.usage_label.pack(side="left")
        ttk.Label(bottom, text=f"Рабочая папка: {WORKSPACE}", foreground="#777").pack(side="right")

    def _profiles(self):
        return self.config_data.setdefault("profiles", [])

    def _refresh_profiles(self):
        names = [p.get("name", "Без имени") for p in self._profiles()]
        self.profile_combo["values"] = names
        active = self.config_data.get("active_profile", "")
        if active in names:
            self.profile_var.set(active)
        elif names:
            self.profile_var.set(names[0])
            self.config_data["active_profile"] = names[0]
            save_config(self.config_data)
        else:
            self.profile_var.set("")

    def _active(self):
        name = self.profile_var.get()
        return next((p for p in self._profiles() if p.get("name") == name), None)

    def _get_key(self, profile):
        if not profile:
            return ""
        if keyring:
            try:
                value = keyring.get_password(SERVICE_NAME, profile["id"])
                if value:
                    return value
            except Exception:
                pass
        return profile.get("api_key", "")

    def _set_key(self, profile, value):
        if keyring:
            try:
                keyring.set_password(SERVICE_NAME, profile["id"], value)
                profile.pop("api_key", None)
                return
            except Exception:
                pass
        profile["api_key"] = value

    def _load_active_profile(self):
        p = self._active()
        if p:
            self.api_status.config(text=f"Модель: {p.get('model', 'не задана')}", foreground="#555")
        else:
            self.api_status.config(text="Добавь API-профиль", foreground="#a65b00")

    def _on_profile_selected(self, _event=None):
        self.config_data["active_profile"] = self.profile_var.get()
        save_config(self.config_data)
        self._load_active_profile()

    def _profile_dialog(self):
        win = tk.Toplevel(self)
        win.title("Настройка API-профиля")
        win.transient(self)
        win.grab_set()
        win.resizable(False, False)
        p = self._active() or {}
        fields = [
            ("Название профиля", p.get("name", "Основной")),
            ("API Base URL", p.get("base_url", "https://triklz27.ru/v1")),
            ("Модель", p.get("model", "claude-opus-5")),
            ("API-ключ", self._get_key(p) if p else ""),
        ]
        vars_ = []
        for i, (label, default) in enumerate(fields):
            ttk.Label(win, text=label).grid(row=i, column=0, sticky="w", padx=12, pady=7)
            var = tk.StringVar(value=default)
            ttk.Entry(win, textvariable=var, width=48, show="•" if i == 3 else "").grid(row=i, column=1, padx=12, pady=7)
            vars_.append(var)
        ttk.Label(win, text="Ключ сохраняется в хранилище Windows, если оно доступно.", foreground="#666").grid(row=4, column=0, columnspan=2, padx=12, pady=(2, 8), sticky="w")

        def save():
            name, base_url, model, api_key = [v.get().strip() for v in vars_]
            if not name or not base_url or not model:
                messagebox.showerror("Ошибка", "Название, Base URL и модель обязательны.", parent=win)
                return
            if not base_url.startswith(("http://", "https://")):
                messagebox.showerror("Ошибка", "Base URL должен начинаться с http:// или https://", parent=win)
                return
            existing = next((x for x in self._profiles() if x.get("name") == p.get("name") and p), None)
            if existing is None:
                existing = {"id": datetime.now().strftime("%Y%m%d%H%M%S%f")}
                self._profiles().append(existing)
            old_name = existing.get("name")
            existing.update({"name": name, "base_url": base_url.rstrip("/"), "model": model})
            self._set_key(existing, api_key)
            self.config_data["active_profile"] = name
            save_config(self.config_data)
            self._refresh_profiles()
            self._load_active_profile()
            win.destroy()

        buttons = ttk.Frame(win)
        buttons.grid(row=5, column=0, columnspan=2, pady=10)
        ttk.Button(buttons, text="Сохранить", command=save).pack(side="left", padx=5)
        ttk.Button(buttons, text="Отмена", command=win.destroy).pack(side="left", padx=5)

    def _delete_profile(self):
        p = self._active()
        if not p:
            return
        if not messagebox.askyesno("Удалить", f"Удалить профиль «{p['name']}»?"):
            return
        if keyring:
            try:
                keyring.delete_password(SERVICE_NAME, p["id"])
            except Exception:
                pass
        self.config_data["profiles"] = [x for x in self._profiles() if x is not p]
        self.config_data["active_profile"] = ""
        save_config(self.config_data)
        self._refresh_profiles()
        self._load_active_profile()

    def _api_request(self, path, method="GET", payload=None):
        p = self._active()
        if not p:
            raise RuntimeError("Сначала добавь API-профиль.")
        key = self._get_key(p)
        if not key:
            raise RuntimeError("В выбранном профиле не указан API-ключ.")
        url = p["base_url"].rstrip("/") + path
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        if method == "GET":
            return requests.get(url, headers=headers, timeout=20)
        return requests.post(url, headers=headers, json=payload, timeout=90)

    def _test_api(self):
        p = self._active()
        if not p:
            messagebox.showinfo("API", "Сначала создай API-профиль.")
            self._profile_dialog()
            return
        self.api_status.config(text="Проверяю…", foreground="#9a6500")
        def worker():
            try:
                r = self._api_request("/models")
                if r.ok:
                    try:
                        data = r.json()
                        ids = [x.get("id") for x in data.get("data", []) if isinstance(x, dict)]
                        msg = "API доступен" + (f" · моделей: {len(ids)}" if ids else "")
                    except Exception:
                        msg = "API отвечает, но вернул не JSON"
                    self.after(0, lambda: self.api_status.config(text=msg, foreground="#16733a"))
                else:
                    detail = r.text[:180].replace("\n", " ")
                    self.after(0, lambda: self.api_status.config(text=f"HTTP {r.status_code}", foreground="#b3261e"))
                    self.after(0, lambda: messagebox.showwarning("Ответ API", f"HTTP {r.status_code}\n{detail}"))
            except Exception as e:
                self.after(0, lambda: self.api_status.config(text="Ошибка соединения", foreground="#b3261e"))
                self.after(0, lambda: messagebox.showerror("Ошибка API", str(e)))
        threading.Thread(target=worker, daemon=True).start()

    def _append_chat(self, who, text):
        self.chat.config(state="normal")
        tag = "user" if who == "Вы" else ("assistant" if who == "TRIKLZ27" else "system")
        self.chat.insert("end", f"{who}\n", tag)
        self.chat.insert("end", str(text) + "\n\n", "body")
        self.chat.see("end")
        self.chat.config(state="disabled")

    def _send_message(self):
        if self.busy:
            return
        prompt = self.prompt.get("1.0", "end").strip()
        if not prompt:
            return
        p = self._active()
        if not p:
            messagebox.showinfo("API", "Сначала добавь API-профиль.")
            self._profile_dialog()
            return
        if not self._get_key(p):
            messagebox.showinfo("API", "В выбранном профиле нет ключа.")
            self._profile_dialog()
            return
        self.prompt.delete("1.0", "end")
        self._append_chat("Вы", prompt)
        self.busy = True
        self.send_btn.config(state="disabled", text="Жду…")
        self._append_chat("Система", "Запрос отправлен.")
        def worker():
            try:
                payload = {"model": p["model"], "messages": [{"role": "user", "content": prompt}], "temperature": 0.7}
                r = self._api_request("/chat/completions", "POST", payload)
                if not r.ok:
                    raise RuntimeError(f"HTTP {r.status_code}: {r.text[:700]}")
                data = r.json()
                answer = data["choices"][0]["message"]["content"]
                if isinstance(answer, list):
                    answer = "\n".join(str(x.get("text", x)) if isinstance(x, dict) else str(x) for x in answer)
                tokens = data.get("usage", {}).get("total_tokens", 0)
                self.config_data.setdefault("history", []).append({
                    "time": datetime.now().isoformat(timespec="seconds"), "model": p["model"], "tokens": tokens
                })
                save_config(self.config_data)
                self.session_requests += 1
                self.after(0, lambda: self._append_chat("TRIKLZ27", str(answer)))
                self.after(0, lambda: self.usage_label.config(text=f"Запросов в этой сессии: {self.session_requests} · токенов в ответе: {tokens}"))
            except Exception as e:
                self.after(0, lambda: self._append_chat("Ошибка", str(e)))
            finally:
                self.busy = False
                self.after(0, lambda: self.send_btn.config(state="normal", text="Отправить"))
        threading.Thread(target=worker, daemon=True).start()

    def _refresh_files(self):
        self.file_list.delete(0, "end")
        for path in sorted(WORKSPACE.iterdir()):
            if path.is_file():
                self.file_list.insert("end", path.name)

    def _new_file(self):
        name = tk.simpledialog.askstring("Новый файл", "Имя файла (например, main.py)")
        if not name:
            return
        if Path(name).name != name or name in (".", ".."):
            messagebox.showerror("Ошибка", "Укажи только имя файла, без пути.")
            return
        self.current_file = WORKSPACE / name
        self.editor.delete("1.0", "end")
        self._refresh_files()

    def _open_selected_file(self):
        selection = self.file_list.curselection()
        if not selection:
            return
        path = WORKSPACE / self.file_list.get(selection[0])
        try:
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", path.read_text(encoding="utf-8"))
            self.current_file = path
        except UnicodeDecodeError:
            messagebox.showerror("Файл", "Это не текстовый файл. Его можно хранить отдельно, но редактор открывает только текст.")
        except Exception as e:
            messagebox.showerror("Файл", str(e))

    def _open_file(self):
        path = filedialog.askopenfilename(initialdir=WORKSPACE)
        if not path:
            return
        self.current_file = Path(path)
        try:
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", self.current_file.read_text(encoding="utf-8"))
        except Exception as e:
            messagebox.showerror("Файл", f"Не удалось открыть как текст: {e}")

    def _save_file(self):
        if not self.current_file:
            path = filedialog.asksaveasfilename(initialdir=WORKSPACE, defaultextension=".txt")
            if not path:
                return
            self.current_file = Path(path)
        try:
            self.current_file.write_text(self.editor.get("1.0", "end-1c"), encoding="utf-8")
            self._refresh_files()
            messagebox.showinfo("Сохранение", f"Сохранено:\n{self.current_file}")
        except Exception as e:
            messagebox.showerror("Сохранение", str(e))


if __name__ == "__main__":
    import tkinter.simpledialog
    TRIKLZ27App().mainloop()
