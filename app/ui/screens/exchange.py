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
        scroll.body.columnconfigure(0, weight=1, uniform="exchange")
        scroll.body.columnconfigure(1, weight=1, uniform="exchange")
        self.inputs = {}
        self.operation_messages = {}
        for index, (operation, title) in enumerate(
            (("import", "Импорт данных"), ("export", "Экспорт данных"))
        ):
            card = Card(scroll.body, title)
            card.grid(
                row=0, column=index, sticky="new", padx=(0, 18) if index == 0 else 0
            )
            body = card.body
            variables = {
                "table": tk.StringVar(
                    value="Work_Order" if index == 0 else "Automobile"
                ),
                "fmt": tk.StringVar(value="csv"),
                "delimiter": tk.StringVar(value="," if index == 0 else ";"),
                "path": tk.StringVar(),
                "legacy": tk.BooleanVar(value=index == 0),
            }
            self.inputs[operation] = variables
            ttk.Label(
                body,
                text="Загрузите исходный файл в базу приложения"
                if index == 0
                else "Сохраните таблицу или выбранный набор данных",
                style="LoginHint.TLabel",
            ).grid(row=0, column=0, sticky="w", pady=(0, 16))
            ttk.Label(
                body,
                text="Файл данных" if index == 0 else "Источник",
                style="Card.TLabel",
            ).grid(row=1, column=0, sticky="w", pady=(0, 6))
            if index == 0:
                button(body, "Выбрать файл…", lambda: self.choose("import")).grid(
                    row=2, column=0, sticky="ew", pady=(0, 12)
                )
                ttk.Label(
                    body,
                    textvariable=variables["path"],
                    style="LoginHint.TLabel",
                    wraplength=420,
                ).grid(row=3, column=0, sticky="ew", pady=(0, 8))
            else:
                source = ttk.Combobox(
                    body,
                    state="readonly",
                    textvariable=variables["table"],
                    values=tuple(REQUIRED_COLUMNS),
                    width=25,
                )
                source.grid(row=2, column=0, sticky="ew", pady=(0, 12))
            formats = ttk.Frame(body, style="CardBody.TFrame")
            formats.grid(row=4, column=0, sticky="w", pady=(0, 16))
            ttk.Label(formats, text="Формат", style="Card.TLabel").pack(
                side="left", padx=(0, 8)
            )
            for fmt in ("csv", "json"):
                ttk.Radiobutton(
                    formats,
                    text=fmt.upper(),
                    value=fmt,
                    variable=variables["fmt"],
                    style="Format.TRadiobutton",
                    command=lambda op=operation: self.format_changed(op),
                ).pack(side="left", padx=(0, 8))
            if index == 1:
                ttk.Label(body, text="Куда сохранить", style="Card.TLabel").grid(
                    row=5, column=0, sticky="w", pady=(0, 6)
                )
                button(
                    body, "Выбрать файл назначения…", lambda: self.choose("export")
                ).grid(row=6, column=0, sticky="ew", pady=(0, 8))
                ttk.Label(
                    body,
                    textvariable=variables["path"],
                    style="LoginHint.TLabel",
                    wraplength=420,
                ).grid(row=7, column=0, sticky="ew", pady=(0, 12))
            advanced = ttk.Frame(body, style="CardBody.TFrame")
            advanced.grid(row=9, column=0, sticky="ew", pady=(0, 12))
            advanced.columnconfigure(0, weight=1)
            if index == 0:
                ttk.Label(
                    advanced, text="Таблица назначения", style="Card.TLabel"
                ).grid(row=0, column=0, sticky="w", pady=(0, 6))
                ttk.Combobox(
                    advanced,
                    state="readonly",
                    textvariable=variables["table"],
                    values=tuple(REQUIRED_COLUMNS),
                ).grid(row=1, column=0, sticky="ew", pady=(0, 12))
            ttk.Label(advanced, text="Разделитель CSV", style="Card.TLabel").grid(
                row=2, column=0, sticky="w"
            )
            ttk.Combobox(
                advanced,
                state="readonly",
                textvariable=variables["delimiter"],
                values=(";", ","),
                width=5,
            ).grid(row=3, column=0, sticky="w", pady=(6, 12))
            if index == 0:
                ttk.Checkbutton(
                    advanced,
                    text="Старый CSV: пустое поле = NULL",
                    variable=variables["legacy"],
                ).grid(row=4, column=0, sticky="w")
            advanced.grid_remove()
            button(
                body,
                "Параметры CSV и таблицы",
                lambda panel=advanced: (
                    panel.grid_remove() if panel.winfo_ismapped() else panel.grid()
                ),
            ).grid(row=8, column=0, sticky="w", pady=(0, 12))
            actions = ttk.Frame(body, style="CardBody.TFrame")
            actions.grid(row=10, column=0, sticky="w", pady=(0, 12))
            button(
                actions,
                "Импортировать" if index == 0 else "Экспортировать",
                lambda op=operation: self.execute(op),
                primary=True,
            ).pack(side="left", padx=(0, 8))
            if index == 0:
                button(actions, "Предпросмотр", self.preview).pack(side="left")
            message = MessageBar(body)
            message.grid(row=11, column=0, sticky="ew")
            message.show(
                "Выберите исходный файл"
                if index == 0
                else "Выберите источник и файл назначения"
            )
            self.operation_messages[operation] = message
        self.table = DataTable(scroll.body, [Column("result", "Предпросмотр", 200)])
        ttk.Label(scroll.body, text="Предпросмотр", style="Section.TLabel").grid(
            row=1, column=0, sticky="w", pady=(24, 12)
        )
        self.table.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.table.tree.configure(height=4)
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

    def format_changed(self, operation):
        variables = self.inputs[operation]
        if operation == "export" and variables["path"].get():
            variables["path"].set(
                str(
                    Path(variables["path"].get()).with_suffix(
                        "." + variables["fmt"].get()
                    )
                )
            )
        self.operation_messages[operation].show(
            "Формат выбран: " + variables["fmt"].get().upper()
        )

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
            self.operation_messages[operation].show("Файл выбран · " + Path(name).name)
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
            self.operation_messages[operation].show(error or result, error=bool(error))
            if operation == "import":
                # Даже после прерывания импорт мог успеть завершить commit.
                self.app.database.revision += 1

        self.app.jobs.start(work, done)
