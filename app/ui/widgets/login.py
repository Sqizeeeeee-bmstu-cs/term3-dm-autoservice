"""Скруглённые элементы карточки входа средствами Tkinter Canvas."""

import tkinter as tk
from tkinter import ttk

from app.ui.theme import COLORS


class RoundedSurface(tk.Canvas):
    def __init__(self, parent, *, background, fill, border, radius=12, padding=1):
        super().__init__(
            parent, background=background, highlightthickness=0, borderwidth=0
        )
        self.fill, self.border, self.radius = fill, border, radius
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.body = ttk.Frame(self, style="CardBody.TFrame")
        self.body.grid(row=0, column=0, sticky="nsew", padx=padding, pady=padding)
        self.bind("<Configure>", self._draw)

    def _draw(self, _event=None):
        width, height = self.winfo_width() - 1, self.winfo_height() - 1
        radius = min(self.radius, width / 2, height / 2)
        self.delete("outline")
        self.create_polygon(
            1 + radius,
            1,
            width - radius,
            1,
            width,
            1,
            width,
            1 + radius,
            width,
            height - radius,
            width,
            height,
            width - radius,
            height,
            1 + radius,
            height,
            1,
            height,
            1,
            height - radius,
            1,
            1 + radius,
            1,
            1,
            smooth=True,
            splinesteps=24,
            fill=self.fill,
            outline=self.border,
            width=1,
            tags="outline",
        )
        self.tag_lower("outline")


class LoginField(ttk.Frame):
    def __init__(self, parent, label, *, password=False):
        super().__init__(parent, style="CardBody.TFrame")
        self.columnconfigure(0, weight=1)
        self.value = tk.StringVar(self)
        self._has_error = False
        ttk.Label(self, text=label, style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 10)
        )
        self.surface = RoundedSurface(
            self,
            background=COLORS["surface"],
            fill=COLORS["surface"],
            border=COLORS["border"],
            radius=9,
            padding=10,
        )
        self.surface.grid(row=1, column=0, sticky="ew")
        self.surface.body.columnconfigure(0, weight=1)
        self.entry = ttk.Entry(
            self.surface.body,
            textvariable=self.value,
            show="•" if password else "",
            style="Login.TEntry",
            width=12,
            cursor="xterm",
        )
        self.entry.grid(row=0, column=0, sticky="ew", padx=3, pady=5)
        self.surface.bind("<Button-1>", lambda _event: self.focus_input())
        self.surface.body.bind("<Button-1>", lambda _event: self.focus_input())
        self.placeholder = ttk.Label(
            self.surface.body,
            text="••••••••" if password else "Введите логин",
            style="LoginPlaceholder.TLabel",
            cursor="xterm",
        )
        self.placeholder.grid(row=0, column=0, sticky="w", padx=3)
        self.placeholder.bind("<Button-1>", lambda _event: self.focus_input())
        if password:
            self.toggle = ttk.Button(
                self.surface.body,
                text="Показать",
                style="LoginLink.TButton",
                command=self._toggle_password,
                takefocus=True,
            )
            self.toggle.grid(row=0, column=1, padx=(8, 3))
        self.error = ttk.Label(self, style="LoginError.TLabel", wraplength=320)
        self.error.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        self.error.grid_remove()
        self._trace = self.value.trace_add("write", self._placeholder)
        self.entry.bind("<FocusIn>", self._focus_changed)
        self.entry.bind("<FocusOut>", self._focus_changed)

    def _focus_changed(self, event=None):
        self._placeholder(event)
        self.surface.border = (
            COLORS["error"]
            if self._has_error
            else COLORS["primary"]
            if self.focus_get() == self.entry
            else COLORS["border"]
        )
        self.surface._draw()

    def _placeholder(self, _event=None, *_args):
        if self.value.get() or self.focus_get() == self.entry:
            self.placeholder.grid_remove()
        else:
            self.placeholder.grid()

    def _toggle_password(self):
        hidden = bool(self.entry.cget("show"))
        self.entry.configure(show="" if hidden else "•")
        self.toggle.configure(text="Скрыть" if hidden else "Показать")
        self.focus_input()

    def focus_input(self):
        self.entry.focus_set()
        self.placeholder.grid_remove()

    def set_error(self, message=""):
        self._has_error = bool(message)
        self.error.configure(text=message)
        self._focus_changed()
        if message:
            self.error.grid()
        else:
            self.error.grid_remove()

    def destroy(self):
        self.value.trace_remove("write", self._trace)
        super().destroy()


class LoginButton(RoundedSurface):
    def __init__(self, parent, command):
        super().__init__(
            parent,
            background=COLORS["surface"],
            fill=COLORS["primary"],
            border=COLORS["primary"],
            radius=10,
            padding=0,
        )
        self.widget = ttk.Button(
            self.body, text="Войти", command=command, style="Card.Primary.TButton"
        )
        self.widget.pack(fill="both", expand=True)
        self.widget.bind("<Return>", lambda _event: self.widget.invoke())

    def state(self, states):
        self.widget.state(states)

    def configure(self, cnf=None, **kwargs):
        if "text" in kwargs:
            self.widget.configure(text=kwargs.pop("text"))
        if cnf or kwargs:
            return super().configure(cnf, **kwargs)
        return None
