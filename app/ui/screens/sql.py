"""Редактор SQL, подготовленные запросы и фоновое выполнение."""

import tkinter as tk
from tkinter import ttk

from app.data.database import DatabaseError, identifier
from app.services.auth import AuthError
from app.services.sql import prepared_queries
from app.ui.theme import COLORS
from app.ui.widgets.forms import Card, MessageBar, button
from app.ui.widgets.table import Column, DataTable


class SQLScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        tabs = ttk.Frame(self)
        tabs.grid(row=0, column=0, sticky="w", pady=(0, 16))
        for title, route in (
            ("SQL-запрос", "sql"),
            ("Импорт", "exchange"),
            ("Экспорт", "exchange"),
        ):
            button(
                tabs, title, lambda key=route: app.navigate(key), primary=route == "sql"
            ).pack(side="left", padx=(0, 8))
        toolbar = ttk.Frame(self)
        toolbar.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        toolbar.columnconfigure(0, weight=1)
        self.queries = prepared_queries(app.config_data.queries_file)
        self.selector = ttk.Combobox(
            toolbar, state="readonly", values=[r[0] for r in self.queries], width=30
        )
        self.selector.set("Выберите готовый запрос")
        self.selector.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        button(toolbar, "Загрузить запрос", self.load).grid(row=0, column=1)
        tables = ttk.Frame(toolbar)
        tables.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        tables.columnconfigure(1, weight=1)
        ttk.Label(tables, text="Таблицы БД", style="Muted.TLabel").grid(
            row=0, column=0, padx=(0, 12)
        )
        self.table_selector = ttk.Combobox(
            tables, state="readonly", width=24, height=10, postcommand=self.refresh
        )
        self.table_selector.set("Выберите таблицу")
        self.table_selector.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        button(tables, "Вставить имя", self.insert_table).grid(row=0, column=2)
        card = Card(self, "SQL-запрос")
        card.grid(row=2, column=0, sticky="ew")
        ttk.Label(
            card.body,
            text=f"SQLite · база {app.database.path.name}",
            style="LoginHint.TLabel",
        ).grid(row=0, column=0, sticky="e", pady=(0, 6))
        self.editor = tk.Text(
            card.body,
            height=7,
            wrap="none",
            font=app.fonts["mono"],
            undo=True,
            background=COLORS["surface"],
            foreground=COLORS["text"],
            insertbackground=COLORS["primary"],
            relief="flat",
            highlightthickness=0,
            padx=0,
            pady=4,
        )
        self.editor.grid(row=1, column=0, sticky="ew")
        self.editor.insert(
            "1.0",
            getattr(
                app,
                "sql_text",
                "SELECT order_number, status, start_date, malfunction\nFROM Work_Order\nWHERE order_number IN (1, 2, 3)\nORDER BY order_number;",
            ),
        )
        actions = ttk.Frame(self)
        actions.grid(row=3, column=0, sticky="ew", pady=12)
        self.run_button = button(actions, "Выполнить", self.execute, primary=True)
        self.run_button.pack(side="left", padx=(0, 8))
        button(actions, "Очистить", self.clear).pack(side="left", padx=(0, 8))
        button(actions, "Отменить выполнение", app.jobs.cancel).pack(side="left")
        self.table = DataTable(self, [Column("result", "Результат", 200)])
        self.table.grid(row=4, column=0, sticky="nsew")
        self.message = MessageBar(self)
        self.message.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        self.message.show(f"SQLite · {app.database.path.name}")
        self.refresh()

    def refresh(self):
        try:
            names = self.app.sql_service.table_names()
            selected = self.table_selector.get()
            self.table_selector.configure(values=names)
            if selected not in names:
                self.table_selector.set("Выберите таблицу")
        except (AuthError, DatabaseError) as error:
            self.message.show(str(error), error=True)

    def insert_table(self):
        if self.app.jobs.busy:
            return
        selected = self.table_selector.get()
        if selected not in self.table_selector.cget("values"):
            self.message.show("Выберите таблицу из списка.", error=True)
            return
        self.editor.insert("insert", identifier(selected))
        self.editor.focus_set()

    def load(self):
        if self.app.jobs.busy:
            return
        index = self.selector.current()
        if index >= 0:
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", self.queries[index][1])

    def clear(self):
        if self.app.jobs.busy:
            return
        self.editor.delete("1.0", "end")
        self.table.set_rows([], key=lambda r: r["_key"])
        self.message.show("Запрос очищен · 0 строк")

    def execute(self):
        sql = self.editor.get("1.0", "end-1c")
        if self.app.jobs.busy:
            return
        try:
            work = self.app.sql_service.prepare(sql)
        except (ValueError, AuthError, DatabaseError) as error:
            self.message.show(str(error), error=True)
            return
        self.run_button.state(["disabled"])
        self.message.show("Выполняется…")

        def done(result, error):
            self.run_button.state(["!disabled"])
            if error:
                self.table.set_rows([], key=lambda r: r["_key"])
                self.message.show(error, error=True)
                return
            columns = [
                Column(f"c{i}", name, 180) for i, name in enumerate(result.columns)
            ] or [Column("result", "Результат", 200)]
            self.table.set_columns(columns)
            self.table.set_rows(
                [
                    {"_key": index, **{f"c{i}": value for i, value in enumerate(row)}}
                    for index, row in enumerate(result.rows)
                ],
                key=lambda r: r["_key"],
            )
            self.message.show(
                f"SQL выполнен · строк: {len(result.rows)} · изменений: {result.changed}"
                + (
                    " · результат ограничен 1000 строками / 2 МиБ"
                    if result.truncated
                    else ""
                )
            )
            if result.changed:
                self.app.database.revision += 1

        self.app.jobs.start(work, done)

    def destroy(self):
        if self.app._logged_in and not self.app._closing:
            self.app.sql_text = self.editor.get("1.0", "end-1c")
        super().destroy()
