"""Поля, сообщения и карточки для предметных форм."""

import tkinter as tk
from collections import Counter
from collections.abc import Hashable, Iterable
from tkinter import ttk

from app.ui.theme import COLORS


class Field(ttk.Frame):
    def __init__(self, parent, label: str, *, value: str = "", password: bool = False):
        super().__init__(parent, style="CardBody.TFrame", padding=0)
        self.columnconfigure(0, weight=1)
        ttk.Label(self, text=label, style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 6)
        )
        self.value = tk.StringVar(self, value=value)
        self.entry = ttk.Entry(
            self, textvariable=self.value, show="•" if password else ""
        )
        self.entry.grid(row=1, column=0, sticky="ew")
        self.error = tk.Label(
            self,
            background=COLORS["surface"],
            foreground=COLORS["error"],
            anchor="w",
            justify="left",
        )
        self.error.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.error.grid_remove()
        self.bind(
            "<Configure>",
            lambda event: self.error.configure(wraplength=max(80, event.width - 8)),
        )
        if password:
            self.toggle = ttk.Button(
                self, text="Показать", command=self._toggle_password
            )
            self.toggle.grid(row=1, column=1, padx=(6, 0))

    def _toggle_password(self):
        hidden = bool(self.entry.cget("show"))
        self.entry.configure(show="" if hidden else "•")
        self.toggle.configure(text="Скрыть" if hidden else "Показать")
        self.entry.focus_set()

    def set_error(self, message: str = ""):
        self.error.configure(text=message)
        self.entry.state(["invalid"] if message else ["!invalid"])
        if message:
            self.error.grid()
        else:
            self.error.grid_remove()

    def focus_input(self):
        self.entry.focus_set()


class ChoiceField(ttk.Frame):
    """Combobox хранит идентификатор отдельно от подписи, включая составные ID."""

    def __init__(
        self, parent, label: str, choices: Iterable[tuple[Hashable, str]] = ()
    ):
        super().__init__(parent, style="CardBody.TFrame")
        self.columnconfigure(0, weight=1)
        ttk.Label(self, text=label, style="Card.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 6)
        )
        self.combo = ttk.Combobox(self, state="readonly")
        self.combo.grid(row=1, column=0, sticky="ew")
        self._ids = []
        self.set_choices(choices)

    def set_choices(self, choices):
        selected = self.get()
        items = list(choices)
        ids = [key for key, _ in items]
        if len(set(ids)) != len(ids):
            raise ValueError("Повторяющийся идентификатор списка.")
        self._ids = ids
        counts = Counter(str(label) for _, label in items)
        self.combo.configure(
            values=[
                f"{label} · {key}" if counts[str(label)] > 1 else str(label)
                for key, label in items
            ]
        )
        self.set(selected)
        if selected is not None and selected not in ids:
            self.event_generate("<<SelectionInvalidated>>", when="tail")

    def get(self):
        index = self.combo.current()
        return self._ids[index] if 0 <= index < len(self._ids) else None

    def set(self, key):
        if key in self._ids:
            self.combo.current(self._ids.index(key))
        else:
            self.combo.set("")

    def focus_input(self):
        self.combo.focus_set()


class MessageBar(tk.Label):
    def __init__(self, parent):
        super().__init__(parent, anchor="w", justify="left", padx=12, pady=10)
        self.bind(
            "<Configure>",
            lambda event: self.configure(wraplength=max(80, event.width - 24)),
        )
        self.show("")

    def show(self, text: str, *, error: bool = False):
        self.configure(
            text=text,
            foreground=COLORS["error"] if error else COLORS["text"],
            background=COLORS["error_background"] if error else COLORS["selected"],
        )


class Card(ttk.Frame):
    def __init__(self, parent, title: str):
        super().__init__(parent, style="Card.TFrame", padding=20)
        self.columnconfigure(0, weight=1)
        ttk.Label(self, text=title, style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 16)
        )
        self.body = ttk.Frame(self, style="CardBody.TFrame")
        self.body.grid(row=1, column=0, sticky="nsew")
        self.rowconfigure(1, weight=1)


def button(parent, text, command, *, primary=False):
    widget = ttk.Button(
        parent,
        text=text,
        command=command,
        style="Primary.TButton" if primary else "TButton",
    )

    def invoke(_event):
        widget.invoke()
        return "break"

    widget.bind("<Return>", invoke)
    return widget
