"""Приёмка: черновик в памяти и единое сохранение через IntakeService."""

import tkinter as tk
from collections import Counter
from decimal import Decimal
from tkinter import ttk

from app.data.database import DatabaseError
from app.services.auth import AuthError
from app.services.intake import OrderDraft, QuotedLine, money
from app.ui.dialogs.common import FormField, RecordDialog, confirm
from app.ui.screens.orders import JournalState
from app.ui.theme import COLORS
from app.ui.widgets.calendar import DateField
from app.ui.widgets.forms import Card, ChoiceField, Field, MessageBar, button
from app.ui.widgets.scroll import ScrollableFrame
from app.ui.widgets.table import Column, DataTable

ERRORS = (ValueError, DatabaseError, AuthError)


def full_name(row):
    return " ".join(
        str(row.get(k) or "") for k in ("last_name", "first_name", "middle_name")
    ).strip()


class ClientSearch(ttk.Frame):
    def __init__(self, parent, on_change):
        super().__init__(parent, style="CardBody.TFrame")
        self.columnconfigure(0, weight=1)
        self.on_change = on_change
        self.choices = {}
        self.matches = []
        self.selected = None
        self.field = Field(self, "Клиент * · введите имя или фамилию")
        self.field.grid(row=0, column=0, sticky="ew")
        self.suggestions = tk.Listbox(self, height=5, exportselection=False)
        self.suggestions.grid(row=1, column=0, sticky="ew")
        self.empty = ttk.Label(
            self,
            text="Клиент не найден. Нажмите «+ Клиент», чтобы создать карточку.",
            style="CardBodyText.TLabel",
        )
        self.empty.grid(row=2, column=0, sticky="w")
        self._hide_suggestions()
        self.field.entry.bind("<Down>", self._focus_suggestions)
        self.field.entry.bind("<Return>", self._accept)
        self.suggestions.bind("<Return>", self._accept)
        self.suggestions.bind("<ButtonRelease-1>", self._accept)
        for widget in (self.field.entry, self.suggestions):
            widget.bind("<Escape>", self._dismiss)
        self.field.value.trace_add("write", self._filter)

    def get(self):
        return self.selected

    def set_choices(self, rows, selected):
        names = [(row["client_id"], full_name(row)) for row in rows]
        counts = Counter(name for _, name in names)
        self.choices = {
            key: f"{name} · № {key}" if counts[name] > 1 else name
            for key, name in names
        }
        if selected in self.choices:
            self._select(selected)
        else:
            self._filter()

    def _hide_suggestions(self):
        self.matches = []
        self.suggestions.grid_remove()
        self.empty.grid_remove()

    def _filter(self, *_args):
        text = self.field.value.get()
        self._hide_suggestions()
        if self.selected is not None:
            if text == self.choices.get(self.selected):
                return
            self.selected = None
            self.on_change()
        words = text.casefold().replace("ё", "е").split()
        if not words:
            return
        self.matches = [
            key
            for key, name in self.choices.items()
            if all(word in name.casefold().replace("ё", "е") for word in words)
        ]
        if not self.matches:
            self.empty.grid()
            return
        self.suggestions.delete(0, "end")
        for key in self.matches:
            self.suggestions.insert("end", self.choices[key])
        self.suggestions.configure(height=min(5, len(self.matches)))
        self.suggestions.grid()

    def _focus_suggestions(self, _event):
        if self.matches:
            self.suggestions.selection_set(0)
            self.suggestions.activate(0)
            self.suggestions.focus_set()
        return "break"

    def _select(self, key):
        self.selected = key
        self.field.value.set(self.choices[key])

    def _accept(self, event):
        if self.matches:
            selection = self.suggestions.curselection()
            if event.widget is self.field.entry or selection:
                self._select(self.matches[selection[0] if selection else 0])
                self.on_change()
                self.field.focus_input()
        return "break"

    def _dismiss(self, _event):
        self._hide_suggestions()
        self.field.focus_input()
        return "break"


class IntakeScreen(ttk.Frame):
    def __init__(self, parent, application):
        super().__init__(parent)
        self.app = application
        session = application.auth.require("orders.create")
        if application.context.intake_draft is None:
            application.context.intake_draft = OrderDraft()
        self.draft = application.context.intake_draft
        self._busy = False
        self.lookups = {}
        self.displayed_lines = ()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.message = MessageBar(self)
        self.message.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.message.grid_remove()
        scroll = ScrollableFrame(self)
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.body.columnconfigure(0, weight=1)
        self.cards = []
        self.card_panels = []
        for index, title in enumerate(
            ("Клиент", "Автомобиль", "Неисправность и исполнитель", "Услуги и запчасти")
        ):
            card = Card(scroll.body, title)
            card.grid(row=index, column=0, sticky="ew", pady=(0, 16))
            card.body.columnconfigure(0, weight=1)
            card.body.columnconfigure(1, weight=1)
            self.cards.append(card.body)
            self.card_panels.append(card)
        client, car, repair, items = self.cards
        for body in (client, car, repair):
            for col in range(4):
                body.columnconfigure(col, weight=1, uniform="fields")
        self.client = ClientSearch(client, self._client_changed)
        self.client.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.phones = self.readonly(client, "Телефон", 1, 0, "—")
        self.phones.grid_configure(sticky="new")
        self.phones.entry.configure(width=1)
        self.additional_phones = ttk.Frame(self.phones, style="CardBody.TFrame")
        self.additional_phones.columnconfigure(0, weight=1)
        self.additional_phones.grid(row=3, column=0, sticky="ew")
        self.administrator = self.readonly(
            client, "Принял заказ", 1, 1, session.employee_name
        )
        self.administrator.grid_configure(sticky="new")
        self.start = Field(
            client, "Дата приёма * · ДД.ММ.ГГГГ", value=self.draft.start_date
        )
        self.start.grid(row=1, column=2, columnspan=2, sticky="new", pady=(12, 0))
        client_actions = ttk.Frame(self.card_panels[0].header, style="CardBody.TFrame")
        client_actions.pack(side="right")
        button(client_actions, "+ Клиент", lambda: self.new_record("Client")).pack(
            side="left", padx=(0, 8)
        )
        button(
            client_actions, "+ Телефон", lambda: self.new_record("Client_Phone")
        ).pack(side="left")
        self.car = ChoiceField(car, "Марка и модель *")
        self.car.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.plate = self.readonly(car, "Государственный номер", 0, 1)
        self.vin = self.readonly(car, "VIN", 0, 2)
        self.model = self.readonly(car, "Владелец", 0, 3)
        car_actions = ttk.Frame(self.card_panels[1].header, style="CardBody.TFrame")
        car_actions.pack(side="right")
        button(car_actions, "+ Автомобиль", lambda: self.new_record("Automobile")).pack(
            side="left", padx=(0, 8)
        )
        button(car_actions, "+ Модель", lambda: self.new_record("Model")).pack(
            side="left"
        )
        for panel in (client_actions, car_actions):
            for control in panel.winfo_children():
                control.configure(style="Link.TButton")
        ttk.Label(repair, text="Описание неисправности *", style="Card.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 6)
        )
        self.fault = tk.Text(
            repair,
            height=2,
            wrap="word",
            undo=True,
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground=COLORS["border"],
            highlightcolor=COLORS["primary"],
            background=COLORS["surface"],
            foreground=COLORS["text"],
            padx=10,
            pady=9,
        )
        self.fault.grid(row=1, column=0, columnspan=2, sticky="ew", padx=(0, 12))
        self.fault.insert("1.0", self.draft.malfunction)
        self.fault.edit_modified(False)
        self.fault.bind("<<Modified>>", self._fault_changed)
        self.master_field = ChoiceField(repair, "Мастер-механик *")
        self.master_field.grid(row=0, column=2, rowspan=2, sticky="new", padx=(0, 12))
        self.readonly(repair, "Статус", 0, 3, "в работе").grid_configure(rowspan=2)
        self.planned = DateField(
            repair,
            "Плановая готовность",
            value=self.draft.planned_date,
            minimum=lambda: self.start.value.get(),
        )
        self.planned.grid(row=2, column=0, sticky="ew", padx=(0, 12), pady=(12, 0))
        self.readonly(repair, "Дата выдачи", 2, 1, "—")
        self.number = self.readonly(
            repair, "Номер заказ-наряда", 2, 2, "Присвоится при сохранении"
        )
        self.table = DataTable(
            items,
            [
                Column("kind", "Тип", 100),
                Column("name", "Наименование", 260),
                Column("quantity", "Кол-во", 90),
                Column("price", "Цена, ₽", 110),
                Column("total", "Сумма, ₽", 120),
            ],
            on_open=lambda _key: self.edit_line(),
        )
        self.table.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.table.tree.configure(height=1, show="")
        self.empty_lines = ttk.Label(
            items, text="Позиции пока не добавлены", style="CardBodyText.TLabel"
        )
        self.empty_lines.grid(row=0, column=0, columnspan=2, sticky="w", pady=8)
        actions = ttk.Frame(items, style="CardBody.TFrame")
        actions.grid(row=1, column=0, columnspan=2, sticky="w", pady=12)
        for title, command in (
            ("+ Услуга", lambda: self.line_dialog("service")),
            ("+ Запчасть", lambda: self.line_dialog("part")),
            ("Количество", self.edit_line),
            ("Удалить", self.remove_line),
        ):
            control = button(actions, title, command)
            control.configure(style="Link.TButton")
            control.pack(side="left", padx=(0, 16))
        self.total = ttk.Label(items, style="CardTitle.TLabel")
        self.total.grid(row=2, column=0, columnspan=2, sticky="e")
        hint = ttk.Label(
            items,
            text="Стоимость рассчитывается по действующему прайсу. Запчасти учитываются при сохранении заказа.",
            style="LoginHint.TLabel",
            wraplength=650,
        )
        hint.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        footer = ttk.Frame(self)
        footer.grid(row=2, column=0, sticky="ew", pady=(16, 0))
        self.save_button = button(
            footer, "Принять и создать заказ", self.save, primary=True
        )
        self.save_button.pack(side="left", padx=(0, 8))
        button(footer, "Отмена", self.cancel).pack(side="left", padx=(0, 8))
        button(footer, "Обновить справочники", self.refresh).pack(side="left")
        self.car.combo.bind("<<ComboboxSelected>>", self._car_changed)
        self.master_field.combo.bind("<<ComboboxSelected>>", lambda _event: self.sync())
        self._traces = [
            (field.value, field.value.trace_add("write", lambda *_args: self.sync()))
            for field in (self.start, self.planned)
        ]
        self.bind("<Destroy>", self._cleanup)

    def readonly(self, parent, label, row, column, value=""):
        field = Field(parent, label, value=value)
        field.entry.state(["readonly"])
        field.grid(
            row=row,
            column=column,
            sticky="ew",
            padx=(0, 12) if column < 3 else 0,
            pady=(12, 0) if row > 0 else 0,
        )
        return field

    def show(self, text, *, error=False):
        self.message.show(text, error=error)
        self.message.grid()

    def sync(self):
        self.draft.client_id = self.client.get()
        self.draft.vin = self.car.get()
        self.draft.master_id = self.master_field.get()
        self.draft.start_date = self.start.value.get()
        self.draft.planned_date = self.planned.value.get()
        self.draft.malfunction = self.fault.get("1.0", "end-1c")

    def _fault_changed(self, _event):
        if self.fault.edit_modified():
            self.draft.malfunction = self.fault.get("1.0", "end-1c")
            self.fault.edit_modified(False)

    def _client_changed(self, _event=None):
        self.draft.client_id = self.client.get()
        self._cars()
        self.sync()

    def _cars(self):
        self.car.set_choices(
            (r["vin"], f"{r['brand']} {r['model_name']} · {r['gos_number']}")
            for r in self.lookups.get("automobiles", [])
            if r["client_id"] == self.draft.client_id
        )
        self.car.set(self.draft.vin)
        self.draft.vin = self.car.get()
        self._show_phones()
        self._car_changed()

    def _show_phones(self):
        phones = self.lookups.get("client_phones", {}).get(self.draft.client_id, ())
        self.phones.label.configure(text="Телефоны" if len(phones) > 1 else "Телефон")
        self.phones.value.set(phones[0] if phones else "—")
        for entry in self.additional_phones.winfo_children():
            entry.destroy()
        for row, phone in enumerate(phones[1:]):
            entry = ttk.Entry(self.additional_phones, width=1)
            entry.insert(0, phone)
            entry.state(["readonly"])
            entry.grid(row=row, column=0, sticky="ew", pady=(6, 0))

    def _car_changed(self, _event=None):
        self.draft.vin = self.car.get()
        car = next(
            (
                r
                for r in self.lookups.get("automobiles", [])
                if r["vin"] == self.draft.vin
            ),
            {},
        )
        self.vin.value.set(car.get("vin", "—"))
        self.plate.value.set(car.get("gos_number", "—"))
        self.model.value.set(car.get("owner_name", "—"))
        self._render_lines()

    def refresh(self):
        try:
            self.lookups = self.app.intake.lookups()
            self.client.set_choices(self.lookups["clients"], self.draft.client_id)
            self.draft.client_id = self.client.get()
            self.master_field.set_choices(
                (r["master_id"], full_name(r)) for r in self.lookups["masters"]
            )
            self.master_field.set(self.draft.master_id)
            self.draft.master_id = self.master_field.get()
            self._cars()
        except ERRORS as error:
            self.show(str(error), error=True)

    def _render_lines(self):
        rows, lines, total = [], [], Decimal("0.00")
        valid = True
        for kind, source, values, key_name in (
            ("service", "services", self.draft.services, "service_id"),
            ("part", "parts", self.draft.parts, "article"),
        ):
            catalog = {r[key_name]: r for r in self.lookups.get(source, [])}
            for key, quantity in sorted(values.items()):
                record = catalog.get(key)
                try:
                    if record is None:
                        raise ValueError("Позиция удалена из справочника.")
                    line = QuotedLine(
                        kind, key, record["name"], quantity, money(record["price"])
                    )
                    total += line.total
                    lines.append(line)
                    price, amount = f"{line.price:.2f}", f"{line.total:.2f}"
                except ValueError:
                    valid = False
                    price = amount = "Ошибка прайса"
                rows.append(
                    {
                        "key": (kind, key),
                        "kind": "Услуга" if kind == "service" else "Запчасть",
                        "name": record["name"]
                        if record
                        else f"Удалённая позиция: {key}",
                        "quantity": quantity,
                        "price": price,
                        "total": amount,
                    }
                )
        self.displayed_lines = tuple(lines) if valid else None
        self.table.set_rows(
            rows, key=lambda row: row["key"], empty_text="Позиции пока не добавлены"
        )
        self.table.tree.configure(height=max(1, min(3, len(rows))))
        if rows:
            self.table.grid()
            self.empty_lines.grid_remove()
            self.table.status.grid_remove()
            self.table.tree.grid()
        else:
            self.table.grid_remove()
            self.empty_lines.grid()
        self.total.configure(
            text=f"Итого: {total:.2f} ₽" if valid else "Исправьте позиции заказа"
        )

    def line_dialog(self, kind, key=None):
        self.sync()
        try:
            self.lookups = self.app.intake.lookups()
            if kind == "service":
                choices = tuple(
                    (r["service_id"], f"{r['name']} · {r['price']:.2f} ₽")
                    for r in self.lookups["services"]
                )
                values = self.draft.services
            else:
                car = next(
                    (
                        r
                        for r in self.lookups["automobiles"]
                        if r["vin"] == self.draft.vin
                    ),
                    None,
                )
                if car is None:
                    raise ValueError("Сначала выберите автомобиль.")
                choices = tuple(
                    (
                        r["article"],
                        f"{r['article']} · {r['name']} · {r['price']:.2f} ₽ · остаток {r['stock']}",
                    )
                    for r in self.lookups["parts"]
                    if (car["model_id"], r["article"]) in self.lookups["compatibility"]
                )
                values = self.draft.parts
            if not choices:
                raise ValueError("В справочнике нет подходящих позиций.")
            fields = (
                []
                if key is not None
                else [
                    FormField(
                        "key",
                        "Услуга" if kind == "service" else "Запчасть",
                        choices=choices,
                    )
                ]
            ) + [FormField("quantity", "Количество", str(values.get(key, 1)))]

            def save(data):
                selected = key if key is not None else data["key"]
                if key is None and selected in values:
                    raise ValueError(
                        "Позиция уже добавлена. Измените её количество в таблице."
                    )
                try:
                    self.app.intake.set_line(
                        self.draft, kind, selected, data["quantity"]
                    )
                except ERRORS as error:
                    raise ValueError(str(error)) from error

            RecordDialog(
                self,
                "Количество" if key is not None else "Добавить позицию",
                fields,
                validate=save,
            ).show()
            self._render_lines()
        except ERRORS as error:
            self.show(str(error), error=True)

    def edit_line(self):
        selected = self.table.selected_key()
        if selected is not None:
            self.line_dialog(*selected)
        else:
            self.show("Выберите позицию.", error=True)

    def remove_line(self):
        selected = self.table.selected_key()
        if selected is not None:
            kind, key = selected
            (self.draft.services if kind == "service" else self.draft.parts).pop(
                key, None
            )
            self._render_lines()
        else:
            self.show("Выберите позицию.", error=True)

    def new_record(self, table):
        self.sync()
        try:
            if table in {"Automobile", "Client_Phone"} and self.draft.client_id is None:
                raise ValueError("Сначала выберите или создайте клиента.")
            spec = self.app.catalogs.spec(table)
            fields = [
                FormField(
                    f.name,
                    f.title,
                    self.draft.client_id if f.name == "client_id" else "",
                    f.required,
                    self.app.catalogs.choices(f) if f.reference else None,
                )
                for f in spec.fields
            ]
            saved = None

            def save(values):
                nonlocal saved
                try:
                    saved = self.app.catalogs.create(table, values)
                except ERRORS as error:
                    raise ValueError(str(error)) from error

            dialog = RecordDialog(
                self, "Добавить: " + spec.title, fields, validate=save
            )
            dialog.message.show(
                "Запись сохраняется в справочнике отдельно от заказа и останется при отмене приёмки."
            )
            dialog.message.grid()
            if dialog.show() is not None:
                if table == "Client":
                    self.draft.client_id = saved[0]
                    self.draft.vin = None
                elif table == "Automobile":
                    self.draft.vin = saved[0]
                    self.draft.client_id = self.app.database.query(
                        "SELECT client_id FROM Automobile WHERE vin=?", (saved[0],)
                    )[0]["client_id"]
                self.refresh()
        except ERRORS as error:
            self.show(str(error), error=True)

    def save(self):
        if self._busy:
            return
        self._busy = True
        self.save_button.state(["disabled"])
        try:
            self.sync()
            quote = self.app.intake.quote(self.draft)
            if quote.lines != self.displayed_lines:
                self.refresh()
                raise ValueError(
                    "Прайс изменился. Проверьте обновлённую сумму и повторите сохранение."
                )
            number = self.app.intake.create(self.draft, expected_quote=quote)
        except ERRORS as error:
            self.show(str(error), error=True)
            self._busy = False
            self.save_button.state(["!disabled"])
            return
        self.app.context.intake_draft = None
        self.app.context.selected_order = number
        self.app.journal_state = JournalState()
        self.app.navigate("orders")
        screen = self.app.current_screen
        screen.notify(f"Заказ № {number} создан.")

    def cancel(self):
        if confirm(
            self,
            "Отмена приёмки",
            "Закрыть черновик без создания заказа и списания склада?",
        ):
            self.app.context.intake_draft = None
            self.app.navigate("orders")

    def _cleanup(self, event):
        if event.widget == self:
            for variable, trace in self._traces:
                variable.trace_remove("write", trace)
