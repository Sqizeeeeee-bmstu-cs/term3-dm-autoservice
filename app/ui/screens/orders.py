"""Журнал заказов администратора: реальные данные и комбинируемые фильтры."""

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from app.data.database import DatabaseError
from app.services.auth import AuthError
from app.services.dates import to_display
from app.ui.widgets.forms import MessageBar, button
from app.ui.widgets.table import Column, DataTable

STATUSES = ("Все статусы", "в работе", "ожидает запчасти", "готов", "выдан", "отменён")


@dataclass
class JournalState:
    search: str = ""
    status: str = "Все статусы"
    newest_first: bool = True


class OrdersScreen(ttk.Frame):
    def __init__(self, parent, application, *, master=False):
        super().__init__(parent)
        self.app = application
        self.master_mode = master
        state_name = "tasks_state" if master else "journal_state"
        if not hasattr(application, state_name):
            setattr(application, state_name, JournalState())
        self.journal_state = getattr(application, state_name)
        self._pending = None
        self._first_refresh = True
        self._notice = ""
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        toolbar = ttk.Frame(self)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        toolbar.columnconfigure(0, weight=1)
        self.search = tk.StringVar(value=self.journal_state.search)
        search = ttk.Entry(toolbar, textvariable=self.search, width=20)
        search.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        search.bind("<Return>", lambda _event: self.refresh())
        self.status = tk.StringVar(value=self.journal_state.status)
        status = ttk.Combobox(
            toolbar,
            textvariable=self.status,
            values=STATUSES,
            state="readonly",
            width=19,
        )
        status.grid(row=0, column=1, padx=(0, 12))
        status.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        if not master:
            button(
                toolbar,
                "+ Новый заказ",
                lambda: self.app.navigate("intake"),
                primary=True,
            ).grid(row=0, column=2)
        ttk.Label(
            toolbar,
            text="Поиск по номеру, автомобилю, госномеру или клиенту",
            style="Muted.TLabel",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
        self.message = MessageBar(self)
        self.message.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.message.grid_remove()
        self.table = DataTable(
            self,
            [
                Column("order_number", "№", 85, False),
                Column("automobile", "Автомобиль", 180),
                Column("gos_number", "Госномер", 130),
                Column("client_name", "Клиент", 180),
                Column("status", "Статус", 160),
                Column("start_date", "Дата приёма", 130),
                Column("master_name", "Мастер", 180),
            ],
            on_open=self.open_order,
        )
        self.table.grid(row=2, column=0, sticky="nsew")
        actions = ttk.Frame(self)
        actions.grid(row=3, column=0, sticky="ew", pady=(16, 0))
        self.sort_button = button(actions, "", self.toggle_sort)
        self.sort_button.grid(row=0, column=0, padx=(0, 8))
        button(actions, "Сбросить фильтры", self.reset_filters).grid(
            row=0, column=1, padx=(0, 8)
        )
        button(actions, "Обновить", self.refresh).grid(row=0, column=2)
        self.open_button = button(
            actions, "Открыть заказ", self.open_order, primary=True
        )
        self.open_button.grid(row=1, column=0, sticky="w", pady=(12, 0))
        self.open_button.state(["disabled"])
        self.table.tree.bind("<<TreeviewSelect>>", self._selection_changed)
        self._search_trace = self.search.trace_add("write", self._schedule_search)
        self.bind("<Destroy>", self._cleanup)

    def _schedule_search(self, *_args):
        if self._pending is not None:
            self.after_cancel(self._pending)
        self._pending = self.after(250, self.refresh)

    def refresh(self):
        if self._pending is not None:
            self.after_cancel(self._pending)
            self._pending = None
        self.journal_state.search = self.search.get()
        self.journal_state.status = self.status.get()
        try:
            if not self.master_mode:
                self.app.auth.require("orders.read")
            rows = self.app.workspace.orders(
                search=self.journal_state.search,
                status=None
                if self.journal_state.status == STATUSES[0]
                else self.journal_state.status,
                newest_first=self.journal_state.newest_first,
            )
            total = self.app.workspace.order_count()
        except (AuthError, DatabaseError) as error:
            self.table.set_rows([], key=lambda row: row["order_number"])
            self.message.show(str(error), error=True)
            self.message.grid()
        else:
            if self._notice:
                self.notify(self._notice)
            else:
                self.message.grid_remove()
            display = [
                {**dict(row), "start_date": to_display(row["start_date"])}
                for row in rows
            ]
            self.table.set_rows(display, key=lambda row: row["order_number"])
            self.table.status.configure(
                text=f"Найдено: {len(rows)} · всего заказов: {total}"
            )
            if self._first_refresh:
                self.table.select_key(self.app.context.selected_order)
                self._first_refresh = False
        self.sort_button.configure(
            text="Дата приёма: сначала "
            + ("новые" if self.journal_state.newest_first else "старые")
        )
        self._selection_changed()

    def notify(self, text):
        self._notice = text
        self.message.show(text)
        self.message.grid()

    def _selection_changed(self, _event=None):
        key = self.table.selected_key()
        self.app.context.selected_order = key
        self.open_button.state(["disabled"] if key is None else ["!disabled"])

    def toggle_sort(self):
        self.journal_state.newest_first = not self.journal_state.newest_first
        self.refresh()

    def reset_filters(self):
        self.search.set("")
        self.status.set(STATUSES[0])
        self.refresh()

    def open_order(self, number=None):
        number = self.table.selected_key() if number is None else number
        if number is None:
            self.message.show("Выберите заказ в таблице.", error=True)
            self.message.grid()
            return
        self.app.navigate(
            "repair" if self.master_mode else "order", order_number=number
        )

    def _cleanup(self, event):
        if event.widget == self:
            self.search.trace_remove("write", self._search_trace)
            if self._pending is not None:
                self.after_cancel(self._pending)
