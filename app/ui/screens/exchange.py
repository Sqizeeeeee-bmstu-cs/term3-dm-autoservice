"""Импорт/экспорт с явным выбором таблиц, параметров CSV и предпросмотром."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from app.data.database import REQUIRED_COLUMNS
from app.ui.dialogs.common import confirm
from app.ui.widgets.forms import Card, MessageBar, button
from app.ui.widgets.scroll import ScrollableFrame
from app.ui.widgets.table import Column, DataTable


class ExchangeScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        scroll = ScrollableFrame(self)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.body.columnconfigure(0, weight=1)
        scroll.body.columnconfigure(1, weight=1)
        self.inputs = {}
        for index, (operation, title) in enumerate(
            (("import", "Импорт"), ("export", "Экспорт"))
        ):
            card = Card(scroll.body, title)
            card.grid(
                row=0, column=index, sticky="nsew", padx=(0, 12) if index == 0 else 0
            )
            body = card.body
            variables = {
                "table": tk.StringVar(value="Automobile"),
                "fmt": tk.StringVar(value="csv"),
                "delimiter": tk.StringVar(value="," if index == 0 else ";"),
                "path": tk.StringVar(),
                "legacy": tk.BooleanVar(value=index == 0),
            }
            self.inputs[operation] = variables
            for row, key, label, values in (
                (0, "table", "Таблица", tuple(REQUIRED_COLUMNS)),
                (1, "fmt", "Формат", ("csv", "json")),
                (2, "delimiter", "Разделитель CSV", (";", ",")),
            ):
                ttk.Label(body, text=label, style="Card.TLabel").grid(
                    row=row * 2, column=0, sticky="w", pady=(0, 6)
                )
                ttk.Combobox(
                    body,
                    state="readonly",
                    textvariable=variables[key],
                    values=values,
                    width=20,
                ).grid(row=row * 2 + 1, column=0, sticky="ew", pady=(0, 12))
            ttk.Label(
                body,
                text="Входной файл" if index == 0 else "Файл назначения",
                style="Card.TLabel",
            ).grid(row=6, column=0, sticky="w")
            ttk.Entry(body, textvariable=variables["path"], width=22).grid(
                row=7, column=0, sticky="ew", pady=8
            )
            button(body, "Выбрать файл…", lambda op=operation: self.choose(op)).grid(
                row=8, column=0, sticky="w", pady=(0, 12)
            )
            if index == 0:
                ttk.Checkbutton(
                    body,
                    text="Старый CSV: пустое поле = NULL",
                    variable=variables["legacy"],
                ).grid(row=9, column=0, sticky="w", pady=(0, 12))
                button(body, "Предпросмотр", self.preview).grid(
                    row=10, column=0, sticky="w", pady=(0, 12)
                )
            button(
                body,
                "Импортировать" if index == 0 else "Экспортировать",
                lambda op=operation: self.execute(op),
                primary=True,
            ).grid(row=11, column=0, sticky="w")
        self.table = DataTable(scroll.body, [Column("result", "Предпросмотр", 200)])
        self.table.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(16, 0))
        self.message = MessageBar(self)
        self.message.grid(row=1, column=0, sticky="ew", pady=12)
        self.message.show(
            r"Новый CSV: \N = NULL, пустое поле = пустая строка. Исходные CSV: запятая и старый режим. JSON: массив объектов."
        )
        actions = ttk.Frame(self)
        actions.grid(row=2, column=0, sticky="w")
        button(actions, "Отменить операцию", app.jobs.cancel).pack(
            side="left", padx=(0, 8)
        )
        button(actions, "SQL-запрос", lambda: app.navigate("sql")).pack(side="left")

    def choose(self, operation):
        if self.app.jobs.busy:
            return
        variables = self.inputs[operation]
        fmt = variables["fmt"].get()
        if operation == "import":
            name = filedialog.askopenfilename(
                parent=self,
                initialdir=self.app.config_data.import_directory,
                filetypes=[("CSV/JSON", "*.csv *.json"), ("Все файлы", "*")],
            )
        else:
            name = filedialog.asksaveasfilename(
                parent=self,
                initialdir=self.app.config_data.export_directory,
                initialfile=variables["table"].get() + "." + fmt,
                defaultextension="." + fmt,
                filetypes=[(fmt.upper(), "*." + fmt)],
            )
        if name:
            variables["path"].set(name)
            if operation == "import":
                suffix = Path(name).suffix.lower().lstrip(".")
                if suffix in {"csv", "json"}:
                    variables["fmt"].set(suffix)
                self.preview()

    def options(self, operation):
        values = {
            key: variable.get() for key, variable in self.inputs[operation].items()
        }
        if not values["path"].strip():
            raise ValueError("Выберите файл.")
        values["path"] = Path(values["path"]).expanduser().resolve()
        return values

    def preview(self):
        if self.app.jobs.busy:
            return
        try:
            self.app.auth.require("data.import")
            v = self.options("import")
            work = self.app.exchange_service.prepare_preview(v)
        except ValueError as error:
            self.message.show(str(error), error=True)
            return
        self.message.show("Чтение предпросмотра…")

        def done(result, error):
            self.table.set_rows([], key=lambda r: r["_key"])
            if error:
                self.message.show(error, error=True)
                return
            columns, rows, message = result
            self.table.set_columns(
                [Column(f"c{i}", name, 180) for i, name in enumerate(columns)]
                or [Column("result", "Предпросмотр", 200)]
            )
            self.table.set_rows(
                [
                    {
                        "_key": index,
                        **{f"c{i}": r[name] for i, name in enumerate(columns)},
                    }
                    for index, r in enumerate(rows)
                ],
                key=lambda r: r["_key"],
            )
            self.message.show(message)

        self.app.jobs.start(work, done)

    def execute(self, operation):
        if self.app.jobs.busy:
            return
        try:
            self.app.auth.require("data." + operation)
            v = self.options(operation)
        except ValueError as error:
            self.message.show(str(error), error=True)
            return
        overwrite = False
        if operation == "export" and v["path"].exists():
            overwrite = confirm(self, "Перезаписать файл?", str(v["path"]))
            if not overwrite:
                return
        if operation == "import" and not confirm(
            self,
            "Импорт данных",
            f"Добавить строки из {v['path'].name} в {v['table']}? Дубликаты вызовут откат всего импорта.",
        ):
            return
        work = self.app.exchange_service.prepare(operation, v, overwrite=overwrite)
        self.message.show(
            "Выполняется… Переключение БД и разделов временно недоступно."
        )

        def done(result, error):
            self.message.show(error or result, error=bool(error))
            if operation == "import":
                # Даже после прерывания импорт мог успеть завершить commit.
                self.app.database.revision += 1

        self.app.jobs.start(work, done)
