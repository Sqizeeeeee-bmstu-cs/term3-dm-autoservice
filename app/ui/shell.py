"""Оболочка: отдельная навигация роли и сменяемая рабочая область."""

import tkinter as tk
from tkinter import ttk

from app.ui.navigation import role_routes
from app.ui.theme import COLORS, PADDING, SIDEBAR_WIDTH


class Shell(ttk.Frame):
    def __init__(self, parent, *, navigate, logout):
        super().__init__(parent)
        self.navigate = navigate
        self.logout = logout
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self.sidebar = tk.Frame(self, background=COLORS["text"], width=SIDEBAR_WIDTH)
        self.sidebar.grid(row=0, column=0, sticky="ns")
        self.sidebar.grid_propagate(False)
        self.sidebar.columnconfigure(0, weight=1)
        self.sidebar.rowconfigure(3, weight=1)
        tk.Label(
            self.sidebar,
            text="Автосервис",
            background=COLORS["text"],
            foreground="white",
            font=parent.fonts["section"],
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=20, pady=(32, 12))
        self.identity = tk.Label(
            self.sidebar,
            background=COLORS["text"],
            foreground="white",
            wraplength=200,
            justify="left",
            anchor="w",
            font=parent.fonts["small"],
        )
        self.identity.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 16))
        self.links = tk.Frame(self.sidebar, background=COLORS["text"])
        self.links.grid(row=2, column=0, sticky="ew", padx=16)
        self.logout_button = ttk.Button(
            self.sidebar,
            text="Выход",
            command=logout,
            style="Nav.TButton",
            takefocus=True,
        )
        self.logout_button.grid(row=4, column=0, sticky="ew", padx=16, pady=24)
        self.main = ttk.Frame(self, padding=PADDING)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.columnconfigure(0, weight=1)
        self.main.rowconfigure(3, weight=1)
        self.kicker = ttk.Label(self.main, style="PageKicker.TLabel")
        self.kicker.grid(row=0, column=0, sticky="w", pady=(0, 7))
        self.title = ttk.Label(self.main, style="Heading.TLabel")
        self.title.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.subtitle = ttk.Label(self.main, style="Muted.TLabel")
        self.subtitle.grid(row=2, column=0, sticky="ew", pady=(0, 22))
        self.content = ttk.Frame(self.main)
        self.content.grid(row=3, column=0, sticky="nsew")
        self.content.columnconfigure(0, weight=1)
        self.content.rowconfigure(0, weight=1)
        self.main.bind("<Configure>", self._wrap)
        self.buttons = {}
        self.set_session(None)

    def _wrap(self, event):
        width = max(160, event.width - 2 * PADDING)
        self.title.configure(wraplength=width)
        self.subtitle.configure(wraplength=width)

    def set_session(self, session):
        for widget in self.links.winfo_children():
            widget.destroy()
        self.buttons.clear()
        if session is None:
            self.identity.configure(text="Вход не выполнен")
            self.logout_button.grid_remove()
            return
        role = "Администратор" if session.role == "administrator" else "Мастер-механик"
        self.identity.configure(text=role)
        self.logout_button.grid()
        for route in role_routes(session.role):
            if route.key == "exchange":
                continue  # Общий пункт «Работа с данными» для SQL и обмена.
            link = ttk.Button(
                self.links,
                text="Работа с данными" if route.key == "sql" else route.title,
                command=lambda key=route.key: self.navigate(key),
                style="Nav.TButton",
                takefocus=True,
            )
            link.pack(
                fill="x",
                pady=(0, 14) if route.key not in {"summary", "document"} else (12, 0),
            )
            self.buttons[route.key] = link

    def set_heading(self, title: str, subtitle: str = "", *, active: str = ""):
        captions = {
            "orders": (
                "ЗАКАЗ-НАРЯДЫ",
                "Заказ-наряды",
                "Текущая работа и история обслуживания автомобилей",
            ),
            "intake": (
                "ЗАКАЗ-НАРЯДЫ",
                title,
                "Поля с * обязательны. Проверьте данные клиента и автомобиля перед созданием заказа.",
            ),
            "catalogs": (
                "СПРАВОЧНИКИ",
                title,
                "Единые карточки клиентов, автомобилей и ресурсов сервиса",
            ),
            "sql": (
                "РАБОТА С ДАННЫМИ",
                title,
                "Запросы выполняются к SQLite-базе приложения",
            ),
            "exchange": ("РАБОТА С ДАННЫМИ", title, "Форматы обмена: CSV и JSON"),
            "summary": (
                "",
                "Загрузка мастеров",
                "Администратор · контроль сроков и текущей работы сервиса",
            ),
        }
        kicker, title, default_subtitle = captions.get(active, ("", title, ""))
        self.kicker.configure(text=kicker)
        if kicker:
            self.kicker.grid()
        else:
            self.kicker.grid_remove()
        self.title.configure(text=title)
        self.subtitle.configure(text=subtitle or default_subtitle)
        for key, link in self.buttons.items():
            selected = key == ("sql" if active == "exchange" else active)
            link.configure(style="ActiveNav.TButton" if selected else "Nav.TButton")
