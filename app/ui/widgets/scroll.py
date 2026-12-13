"""Прокручиваемая область форм с локальной обработкой колеса мыши."""

import tkinter as tk
from tkinter import ttk

from app.ui.theme import COLORS


class AutoScrollbar(ttk.Scrollbar):
    """Показывать полосу только когда содержимое действительно не помещается."""

    def set(self, first, last):
        if float(first) <= 0 and float(last) >= 1:
            self.grid_remove()
        else:
            self.grid()
        super().set(first, last)


class ScrollableFrame(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(
            self, highlightthickness=0, background=COLORS["background"]
        )
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vertical = AutoScrollbar(
            self, orient="vertical", command=self.canvas.yview
        )
        self.vertical.grid(row=0, column=1, sticky="ns")
        self.horizontal = AutoScrollbar(
            self, orient="horizontal", command=self.canvas.xview
        )
        self.horizontal.grid(row=1, column=0, sticky="ew")
        self.canvas.configure(
            yscrollcommand=self.vertical.set, xscrollcommand=self.horizontal.set
        )
        self.body = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.canvas.bind("<Configure>", self._resize)
        self.body.bind("<Configure>", self._resize)
        self._toplevel_window = self.winfo_toplevel()
        sequences = ["<MouseWheel>", "<Shift-MouseWheel>"]
        if self.tk.call("tk", "windowingsystem") == "x11":
            sequences.extend(["<Button-4>", "<Button-5>"])
        self._bindings = {
            sequence: self._toplevel_window.bind(sequence, self._wheel, add="+")
            for sequence in sequences
        }
        self._bindings["<FocusIn>"] = self._toplevel_window.bind(
            "<FocusIn>", self._focus, add="+"
        )
        self.bind("<Destroy>", self._cleanup)

    def _resize(self, _event):
        self.canvas.itemconfigure(
            self._window,
            width=max(1, self.canvas.winfo_width()),
        )
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _wheel(self, event):
        if event.widget.winfo_toplevel() != self._toplevel_window or not str(
            event.widget
        ).startswith(str(self) + "."):
            return None
        # Оставить собственную прокрутку таблицам, спискам и многострочному тексту.
        if event.widget.winfo_class() in {"Treeview", "Text", "Listbox", "TCombobox"}:
            return None
        delta = getattr(event, "delta", 0)
        units = -int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1)
        if getattr(event, "num", None) in (4, 5):
            units = -1 if event.num == 4 else 1
        if delta == 0 and getattr(event, "num", None) not in (4, 5):
            return None
        scroll = (
            self.canvas.xview_scroll if event.state & 1 else self.canvas.yview_scroll
        )
        scroll(units, "units")
        return "break"

    def _focus(self, event):
        if event.widget.winfo_toplevel() != self._toplevel_window or not str(
            event.widget
        ).startswith(str(self.body) + "."):
            return
        top = event.widget.winfo_rooty() - self.body.winfo_rooty()
        bottom = top + event.widget.winfo_height()
        visible_top = self.canvas.canvasy(0)
        visible_height = self.canvas.winfo_height()
        if top < visible_top:
            self.canvas.yview_moveto(max(0, top - 8) / max(1, self.body.winfo_height()))
        elif bottom > visible_top + visible_height:
            self.canvas.yview_moveto(
                (bottom - visible_height + 8) / max(1, self.body.winfo_height())
            )

    def _cleanup(self, event):
        if event.widget == self:
            for sequence, binding in self._bindings.items():
                try:
                    self._toplevel_window.unbind(sequence, binding)
                except tk.TclError:
                    pass  # Tcl-интерпретатор уже закрывается вместе с корневым окном.
