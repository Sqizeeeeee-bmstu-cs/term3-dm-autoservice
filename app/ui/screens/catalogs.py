"""Пять разделов справочников и формы CRUD для девяти предметных таблиц."""

import tkinter as tk
from tkinter import ttk

from app.data.database import DatabaseError
from app.services.auth import AuthError
from app.services.catalogs import SPECS
from app.ui.dialogs.common import FormField, RecordDialog, confirm
from app.ui.widgets.forms import MessageBar, button
from app.ui.widgets.table import Column, DataTable

GROUPS = (
    ("Клиенты", ("Client", "Client_Phone")),
    ("Автомобили", ("Automobile", "Model")),
    ("Сотрудники", ("Master", "Administrator")),
    ("Услуги", ("Service",)),
    ("Запчасти", ("Part", "Model_Part_Compatibility")),
)
CATALOG_ERRORS = (ValueError, AuthError, DatabaseError)


class CatalogPane(ttk.Frame):
    def __init__(self, parent, application, tables):
        super().__init__(parent, padding=(0, 16, 0, 0))
        self.app = application
        self.service = application.catalogs
        self.tables = tables
        self.table_name = tables[0]
        self._pending = None
        self._trace = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        source = ttk.Frame(self)
        source.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        if len(tables) > 1:
            ttk.Label(source, text="Справочник").grid(row=0, column=0, padx=(0, 12))
            self.source = ttk.Combobox(
                source,
                values=[SPECS[name].title for name in tables],
                state="readonly",
                width=25,
            )
            self.source.current(0)
            self.source.grid(row=0, column=1, sticky="w")
            self.source.bind("<<ComboboxSelected>>", self._change_source)
        tools = ttk.Frame(self)
        tools.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        tools.columnconfigure(0, weight=1)
        self.search = tk.StringVar(value="")
        search = ttk.Entry(tools, textvariable=self.search, width=20)
        search.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        search.bind("<Return>", lambda _event: self.refresh())
        button(tools, "Найти", self.refresh).grid(row=0, column=1, padx=(0, 8))
        button(tools, "Сбросить", self.reset_search).grid(row=0, column=2)
        button(tools, "+ Добавить", self.add, primary=True).grid(
            row=0, column=3, padx=(12, 0)
        )
        self.message = MessageBar(self)
        self.message.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        self.message.grid_remove()
        self.table = DataTable(self, self._columns(), on_open=lambda _key: self.edit())
        self.table.grid(row=3, column=0, sticky="nsew")
        self.table.tree.bind("<<TreeviewSelect>>", self._selection_changed)
        actions = ttk.Frame(self)
        actions.grid(row=4, column=0, sticky="ew", pady=(16, 0))
        self.edit_button = button(actions, "Изменить", self.edit)
        self.edit_button.grid(row=0, column=1, padx=(0, 8))
        self.delete_button = button(actions, "Удалить", self.delete)
        self.delete_button.grid(row=0, column=2, padx=(0, 8))
        button(actions, "Обновить", self.refresh).grid(row=0, column=3)
        self._selection_changed()
        self._trace = self.search.trace_add("write", self._schedule)
        self.bind("<Destroy>", self._cleanup)

    def _columns(self):
        return [
            Column(name, title, 220 if "label" in name or name == "name" else 160)
            for name, title in SPECS[self.table_name].columns
        ]

    def _change_source(self, _event):
        self.table_name = self.tables[self.source.current()]
        self.table.set_rows([], key=lambda row: row["_key"])
        self.table.set_columns(self._columns())
        self.search.set("")
        self.message.grid_remove()
        self.refresh()

    def _schedule(self, *_args):
        if self._pending is not None:
            self.after_cancel(self._pending)
        self._pending = self.after(250, self.refresh)

    def reset_search(self):
        self.search.set("")
        self.refresh()

    def refresh(self):
        if self._pending is not None:
            self.after_cancel(self._pending)
            self._pending = None
        try:
            rows = self.service.records(self.table_name)
            needle = self.search.get().strip().casefold()
            columns = SPECS[self.table_name].columns
            filtered = [
                row
                for row in rows
                if not needle
                or any(
                    needle
                    in str(
                        row.get(name) if row.get(name) is not None else ""
                    ).casefold()
                    for name, _ in columns
                )
            ]
            display = []
            for row in filtered:
                item = row.copy()
                if "price" in item:
                    item["price"] = f"{item['price']:.2f}"
                display.append(item)
            self.table.set_rows(display, key=lambda row: row["_key"])
            self.table.status.configure(
                text=f"Найдено: {len(filtered)} · всего: {len(rows)}"
            )
        except CATALOG_ERRORS as error:
            self.table.set_rows([], key=lambda row: row["_key"])
            self.message.show(str(error), error=True)
            self.message.grid()
        self._selection_changed()

    def _selection_changed(self, _event=None):
        state = ["disabled"] if self.table.selected_key() is None else ["!disabled"]
        self.edit_button.state(state)
        self.delete_button.state(state)

    def _show_message(self, text, *, error=False):
        self.message.show(text, error=error)
        self.message.grid()

    def _edit_dialog(self, row=None):
        table_name = self.table_name
        try:
            spec = self.service.spec(table_name)
            snapshot = row["_snapshot"] if row else {}
            fields = []
            for field in spec.fields:
                default = (
                    "0"
                    if field.kind in {"money", "integer"} and not field.reference
                    else ""
                )
                fields.append(
                    FormField(
                        field.name,
                        field.title,
                        snapshot.get(field.name, default),
                        field.required,
                        self.service.choices(field) if field.reference else None,
                    )
                )
        except CATALOG_ERRORS as error:
            self._show_message(str(error), error=True)
            return
        saved = None

        def save(values):
            nonlocal saved
            try:
                if row is None:
                    saved = self.service.create(table_name, values)
                else:
                    saved = self.service.update(
                        table_name, row["_key"], values, expected=snapshot
                    )
            except CATALOG_ERRORS as error:
                raise ValueError(str(error)) from error

        dialog = RecordDialog(
            self,
            ("Изменить: " if row else "Добавить: ") + spec.title,
            fields,
            validate=save,
        )
        if table_name in {"Part", "Service"} and row:
            dialog.message.show(
                "Изменение цены также изменит расчёт стоимости прошлых заказов."
            )
            dialog.message.grid()
        elif table_name in {"Master", "Administrator"} and row:
            dialog.message.show(
                "Изменение ФИО потребует новой привязки учётной записи сотрудника."
            )
            dialog.message.grid()
        result = dialog.show()
        if result is not None:
            self.refresh()
            if not self.table.select_key(saved):
                self._show_message(
                    "Запись сохранена. Текущий поиск скрывает её; сбросьте поиск."
                )
            else:
                self._show_message("Запись сохранена.")
            self._selection_changed()

    def add(self):
        self._edit_dialog()

    def edit(self):
        row = self.table.selected_row()
        if row is None:
            self._show_message("Выберите запись в таблице.", error=True)
            return
        self._edit_dialog(row)

    def delete(self):
        row = self.table.selected_row()
        if row is None:
            self._show_message("Выберите запись в таблице.", error=True)
            return
        table_name = self.table_name
        try:
            message = self.service.deletion_message(
                table_name, row["_key"], expected=row["_snapshot"]
            )
            if not confirm(self, "Удаление записи", message):
                return
            self.service.delete(
                table_name,
                row["_key"],
                expected=row["_snapshot"],
                confirmed_message=message,
            )
        except CATALOG_ERRORS as error:
            self._show_message(str(error), error=True)
            return
        self.refresh()
        self._show_message("Запись удалена.")

    def _cleanup(self, event):
        if event.widget == self:
            if self._trace is not None:
                self.search.trace_remove("write", self._trace)
            if self._pending is not None:
                self.after_cancel(self._pending)


class CatalogsScreen(ttk.Frame):
    def __init__(self, parent, application):
        super().__init__(parent)
        application.auth.require("catalog.write")
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.notebook = ttk.Notebook(self)
        self.notebook.grid(row=0, column=0, sticky="nsew")
        self.panes = []
        for title, tables in GROUPS:
            pane = CatalogPane(self.notebook, application, tables)
            self.notebook.add(pane, text=title)
            self.panes.append(pane)
        self.notebook.bind("<<NotebookTabChanged>>", lambda _event: self.refresh())
        self.notebook.select(1)

    def refresh(self):
        index = self.notebook.index(self.notebook.select())
        self.panes[index].refresh()
