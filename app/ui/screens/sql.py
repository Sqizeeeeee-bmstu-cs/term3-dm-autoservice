"""Редактор SQL, подготовленные запросы и фоновое выполнение."""

import tkinter as tk
from tkinter import ttk

from app.services.sql import prepared_queries
from app.ui.widgets.forms import MessageBar, button
from app.ui.widgets.table import Column, DataTable


class SQLScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(4, weight=1)
        toolbar = ttk.Frame(self)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.queries = prepared_queries(app.config_data.queries_file)
        self.selector = ttk.Combobox(
            toolbar, state="readonly", values=[r[0] for r in self.queries], width=52
        )
        self.selector.pack(side="left", padx=(0, 8))
        button(toolbar, "Загрузить запрос", self.load).pack(side="left", padx=(0, 8))
        button(toolbar, "Импорт / экспорт", lambda: app.navigate("exchange")).pack(
            side="left"
        )
        ttk.Label(
            self,
            text="Один SELECT/INSERT/UPDATE/DELETE, до 5 секунд и 1000 строк. DDL, PRAGMA и управление транзакциями недоступны.",
            style="Muted.TLabel",
            wraplength=700,
        ).grid(row=1, column=0, sticky="w", pady=(0, 8))
        self.editor = tk.Text(
            self, height=9, wrap="none", font=app.fonts["mono"], undo=True
        )
        self.editor.grid(row=2, column=0, sticky="ew")
        self.editor.insert(
            "1.0",
            getattr(
                app,
                "sql_text",
                "SELECT order_number, status, start_date, malfunction\nFROM Work_Order\nORDER BY order_number LIMIT 10;",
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
        work = self.app.sql_service.prepare(sql)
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
