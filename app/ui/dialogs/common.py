"""Модальные подтверждения и универсальная форма справочной записи."""

import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass
from tkinter import ttk

from app.ui.widgets.forms import ChoiceField, Field, MessageBar, button
from app.ui.widgets.scroll import ScrollableFrame


class ModalDialog(tk.Toplevel):
    def __init__(self, parent, title: str):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.result = None
        self.initial_focus = None
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", self.cancel)
        self.bind("<Return>", self._enter)
        self.configure(background="white")
        self.container = ttk.Frame(self, padding=28, style="CardBody.TFrame")
        self.container.pack(fill="both", expand=True)

    def _enter(self, event):
        if event.widget.winfo_class() not in {"Text", "Button", "TButton"}:
            self.accept()
            return "break"
        return None

    def accept(self):
        self.destroy()

    def cancel(self, _event=None):
        self.result = None
        self.destroy()
        return "break"

    def show(self):
        previous_focus = self.master.focus_get()
        previous_grab = self.grab_current()
        self.update_idletasks()
        width = min(
            max(456, self.winfo_reqwidth()), max(320, self.winfo_screenwidth() - 80)
        )
        height = min(
            max(184, self.winfo_reqheight()), max(240, self.winfo_screenheight() - 120)
        )
        parent = self.master.winfo_toplevel()
        x = max(0, parent.winfo_rootx() + (parent.winfo_width() - width) // 2)
        y = max(0, parent.winfo_rooty() + (parent.winfo_height() - height) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.deiconify()
        try:
            self.wait_visibility()
            self.grab_set()
            (self.initial_focus or self).focus_set()
            self.wait_window()
        finally:
            if previous_grab is not None and previous_grab.winfo_exists():
                previous_grab.grab_set()
            if previous_focus is not None and previous_focus.winfo_exists():
                previous_focus.focus_set()
        return self.result


class ConfirmDialog(ModalDialog):
    def __init__(self, parent, title: str, message: str):
        super().__init__(parent, title)
        self.container.columnconfigure(0, weight=1)
        ttk.Label(self.container, text=title, style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            self.container,
            text=message,
            style="CardBodyText.TLabel",
            wraplength=480,
            justify="left",
        ).grid(row=1, column=0, sticky="ew", pady=(12, 24))
        actions = ttk.Frame(self.container, style="CardBody.TFrame")
        actions.grid(row=2, column=0, sticky="ew")
        actions.columnconfigure((0, 1), weight=1)
        cancel = button(actions, "Отмена", self.cancel)
        cancel.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        button(actions, "Подтвердить", self.accept, primary=True).grid(
            row=0, column=1, sticky="ew"
        )
        self.initial_focus = cancel

    def accept(self):
        self.result = True
        self.destroy()


def confirm(parent, title: str, message: str) -> bool:
    return ConfirmDialog(parent, title, message).show() is True


@dataclass(frozen=True)
class FormField:
    name: str
    label: str
    value: object = ""
    required: bool = True
    choices: tuple[tuple[object, str], ...] | None = None


class RecordDialog(ModalDialog):
    """Возвращает значения формы; предметная валидация задаётся validate."""

    def __init__(
        self,
        parent,
        title: str,
        fields: list[FormField],
        *,
        validate: Callable[[dict], None] | None = None,
    ):
        super().__init__(parent, title)
        if len({field.name for field in fields}) != len(fields):
            self.destroy()
            raise ValueError("Повторяющееся имя поля формы.")
        self.fields = fields
        self.validate = validate
        self.inputs = {}
        self.container.columnconfigure(0, weight=1)
        self.container.rowconfigure(0, weight=1)
        scroll = ScrollableFrame(self.container)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.body.columnconfigure(0, weight=1)
        for index, field in enumerate(fields):
            if field.choices is not None:
                widget = ChoiceField(scroll.body, field.label, field.choices)
                widget.set(field.value)
            else:
                widget = Field(
                    scroll.body,
                    field.label,
                    value="" if field.value is None else str(field.value),
                )
            widget.grid(row=index, column=0, sticky="ew", pady=(0, 12))
            self.inputs[field.name] = widget
        self.message = MessageBar(self.container)
        self.message.grid(row=1, column=0, sticky="ew", pady=12)
        self.message.grid_remove()
        actions = ttk.Frame(self.container)
        actions.grid(row=2, column=0, sticky="e")
        button(actions, "Отмена", self.cancel).pack(side="left", padx=(0, 8))
        button(actions, "Сохранить", self.accept, primary=True).pack(side="left")
        if fields:
            first = self.inputs[fields[0].name]
            self.initial_focus = (
                first.combo if isinstance(first, ChoiceField) else first.entry
            )

    def accept(self):
        values = {}
        try:
            for field in self.fields:
                widget = self.inputs[field.name]
                value = (
                    widget.get()
                    if isinstance(widget, ChoiceField)
                    else widget.value.get().strip()
                )
                if field.required and (value is None or value == ""):
                    widget.focus_input()
                    raise ValueError(f"Заполните поле «{field.label}».")
                values[field.name] = value if value != "" else None
            if self.validate is not None:
                self.validate(values)
        except ValueError as error:
            self.message.show(str(error), error=True)
            self.message.grid()
            return
        self.result = values
        self.destroy()
