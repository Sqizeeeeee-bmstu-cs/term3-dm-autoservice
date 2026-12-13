"""Экран входа по макету: отдельная двухколоночная компоновка и реальные сессии."""

import tkinter as tk
from tkinter import ttk

from app.data.database import DatabaseError
from app.services.auth import AuthError
from app.ui.theme import COLORS
from app.ui.widgets.forms import MessageBar
from app.ui.widgets.login import LoginButton, LoginField, RoundedSurface


class LoginScreen(ttk.Frame):
    def __init__(self, parent, application):
        super().__init__(parent)
        self.app = application
        self._busy = False
        self._pending = None
        self._focus_job = None
        self.columnconfigure(0, weight=1, uniform="login")
        self.columnconfigure(1, weight=2, uniform="login")
        self.rowconfigure(0, weight=1)
        left = tk.Frame(self, background=COLORS["text"])
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        brand = tk.Label(
            left,
            text="АВТОСЕРВИС\nУчёт и ремонт",
            anchor="w",
            justify="left",
            background=COLORS["text"],
            foreground="white",
            font=application.fonts["body"],
        )
        brand.grid(row=0, column=0, sticky="ew", padx=48, pady=(52, 0))
        introduction = tk.Frame(left, background=COLORS["text"])
        introduction.place(relx=0, rely=0.354, x=48, relwidth=1, width=-80)
        introduction.columnconfigure(0, weight=1)
        title = tk.Label(
            introduction,
            text="Рабочее место\nавтосервиса",
            anchor="w",
            justify="left",
            background=COLORS["text"],
            foreground="white",
            font=application.fonts["heading"],
        )
        title.grid(row=0, column=0, sticky="ew", pady=(0, 24))
        captions = tk.Label(
            introduction,
            text="ЗАКАЗ-НАРЯДЫ\n\nСПРАВОЧНИКИ\n\nРАБОТА С ДАННЫМИ\nЛокальная база SQLite",
            anchor="w",
            justify="left",
            background=COLORS["text"],
            foreground="white",
            font=application.fonts["small"],
        )
        captions.grid(row=1, column=0, sticky="ew")
        left.bind(
            "<Configure>",
            lambda event: title.configure(wraplength=max(100, event.width - 64)),
        )
        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)
        right.rowconfigure(2, weight=1)
        surface = RoundedSurface(
            right,
            background=COLORS["background"],
            fill=COLORS["surface"],
            border=COLORS["border"],
            radius=10,
            padding=36,
        )
        surface.grid(row=1, column=0, sticky="ew", padx=32, pady=24)
        card = surface.body
        card.columnconfigure(0, weight=1)
        ttk.Label(card, text="ВХОД В СИСТЕМУ", style="Kicker.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        heading = ttk.Label(card, text="Добро пожаловать", style="LoginHeading.TLabel")
        heading.grid(row=1, column=0, sticky="ew", pady=(8, 24))
        self.login = LoginField(card, "Логин")
        self.login.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        self.password = LoginField(card, "Пароль", password=True)
        self.password.grid(row=3, column=0, sticky="ew", pady=(0, 16))
        self.message = MessageBar(card)
        self.message.grid(row=4, column=0, sticky="ew", pady=(0, 16))
        self.message.grid_remove()
        self.submit_button = LoginButton(card, self.submit)
        self.submit_button.grid(row=5, column=0, sticky="ew")
        footer = ttk.Label(
            card,
            text="Нет доступа? Обратитесь к администратору сервиса.",
            style="LoginHint.TLabel",
            justify="left",
        )
        footer.grid(row=6, column=0, sticky="ew", pady=(20, 0))

        def resize(event):
            surface.grid_configure(padx=max(16, (event.width - 440) // 2))
            width = max(120, min(440, event.width - 32) - 72)
            heading.configure(wraplength=width)
            footer.configure(wraplength=width)

        right.bind("<Configure>", resize)
        for field in (self.login, self.password):
            field.entry.bind("<Return>", self.submit)
            field.entry.bind("<Escape>", self.clear_password)
            target = self.password if field is self.login else self.login
            for key in ("Up", "Down"):
                field.entry.bind(
                    f"<{key}>",
                    lambda _event, destination=target: self._move_to(destination),
                )
        self.password.toggle.bind("<Return>", self._toggle_password)
        self._focus_job = self.after_idle(self._focus_login)

    def _move_to(self, field):
        if not self._busy:
            field.focus_input()
            field.entry.icursor("end")
        return "break"

    def _focus_login(self):
        self._focus_job = None
        self.login.focus_input()

    def _toggle_password(self, _event):
        self.password._toggle_password()
        return "break"

    def clear_password(self, _event=None):
        self.password.value.set("")
        self.password.entry.configure(show="•")
        self.password.toggle.configure(text="Показать")
        return "break"

    def _set_busy(self, busy):
        self._busy = busy
        state = ["disabled"] if busy else ["!disabled"]
        for widget in (
            self.login.entry,
            self.password.entry,
            self.password.toggle,
            self.submit_button,
        ):
            widget.state(state)
        self.submit_button.configure(text="Вход…" if busy else "Войти")

    def submit(self, _event=None):
        if self._busy:
            return "break"
        self.login.set_error()
        self.password.set_error()
        missing_login = not self.login.value.get().strip()
        missing_password = not self.password.value.get()
        if missing_login or missing_password:
            self.login.set_error("Введите логин." if missing_login else "")
            self.password.set_error("Введите пароль." if missing_password else "")
            self.message.show("Заполните логин и пароль.", error=True)
            self.message.grid()
            (self.login if missing_login else self.password).focus_input()
            return "break"
        self.message.grid_remove()
        self._generation = self.app.database.generation
        self._set_busy(True)
        self._pending = self.after_idle(self._authenticate)
        return "break"

    def _authenticate(self):
        self._pending = None
        succeeded = False
        try:
            if self._generation != self.app.database.generation:
                raise AuthError("База данных изменилась. Повторите вход.")
            self.app.auth.login(self.login.value.get(), self.password.value.get())
            succeeded = True
        except (AuthError, DatabaseError) as error:
            self.message.show(str(error), error=True)
            self.message.grid()
        finally:
            self.clear_password()
            self._set_busy(False)
        if succeeded:
            self.login.value.set("")
            self.app.activate_session()
        else:
            self.password.focus_input()

    def destroy(self):
        for job in (self._pending, self._focus_job):
            if job is not None:
                self.after_cancel(job)
        self.clear_password()
        self.login.value.set("")
        super().destroy()
