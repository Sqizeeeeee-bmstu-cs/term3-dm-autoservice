"""Карточка администратора, ремонт и списание мастера."""

from datetime import date
from decimal import Decimal
from tkinter import ttk

from app.data.database import DatabaseError
from app.services.auth import AuthError
from app.services.dates import to_display
from app.services.intake import money, positive_integer
from app.services.orders import ACTIVE_STATUSES, REPAIR_STATUSES, WriteOff
from app.ui.dialogs.common import confirm
from app.ui.widgets.forms import Card, ChoiceField, Field, MessageBar, button
from app.ui.widgets.scroll import ScrollableFrame
from app.ui.widgets.table import Column, DataTable

ERRORS = (ValueError, DatabaseError, AuthError)


class OrderScreen(ttk.Frame):
    def __init__(self, parent, app, mode="order"):
        super().__init__(parent)
        self.app, self.mode = app, mode
        self.number = app.context.selected_order
        self.snapshot = None
        self.request = None
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.message = MessageBar(self)
        self.message.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.message.grid_remove()
        scroll = ScrollableFrame(self)
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.body.columnconfigure(0, weight=1)
        details = Card(scroll.body, "Приёмка и исполнитель")
        details.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        self.order_info = ttk.Label(
            details.body, style="Card.TLabel", justify="left", wraplength=680
        )
        self.order_info.grid(row=0, column=0, sticky="ew")
        details.body.columnconfigure(0, weight=1)
        actions = Card(
            scroll.body,
            {
                "order": "Выдача автомобиля",
                "repair": "Ремонт и статус",
                "parts": "Списание запчастей",
            }[mode],
        )
        actions.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        body = actions.body
        if mode == "order":
            self.master_field = ChoiceField(body, "Мастер-механик")
            self.master_field.grid(row=0, column=0, sticky="ew", pady=(0, 12))
            self.assign_button = button(body, "Сохранить назначение", self.assign)
            self.assign_button.grid(row=1, column=0, sticky="w", pady=(0, 20))
            self.end = Field(
                body,
                "Дата выдачи · ДД.ММ.ГГГГ",
                value=date.today().strftime("%d.%m.%Y"),
            )
            self.end.grid(row=2, column=0, sticky="ew", pady=(0, 12))
            self.action_button = button(
                body, "Подтвердить выдачу", self.issue, primary=True
            )
        elif mode == "repair":
            self.status = ChoiceField(
                body, "Статус ремонта", [(s, s) for s in REPAIR_STATUSES]
            )
            self.status.grid(row=0, column=0, sticky="ew", pady=(0, 12))
            self.action_button = button(
                body, "Сохранить статус", self.status_save, primary=True
            )
            button(
                body,
                "Списать запчасти",
                lambda: app.navigate("parts", order_number=self.number),
            ).grid(row=4, column=0, sticky="w", pady=(12, 0))
        else:
            self.part = ChoiceField(body, "Совместимая запчасть · цена · остаток")
            self.part.grid(row=0, column=0, sticky="ew", pady=(0, 12))
            self.quantity = Field(body, "Количество", value="1")
            self.quantity.grid(row=1, column=0, sticky="ew", pady=(0, 12))
            self.action_button = button(body, "Списать", self.write_off, primary=True)
            self.part.combo.bind(
                "<<ComboboxSelected>>", lambda _event: self._new_request()
            )
            self.quantity.value.trace_add("write", lambda *_args: self._new_request())
            button(
                body,
                "Вернуться к ремонту",
                lambda: app.navigate("repair", order_number=self.number),
            ).grid(row=4, column=0, sticky="w", pady=(12, 0))
        self.action_button.grid(row=3, column=0, sticky="w")
        positions = Card(scroll.body, "Услуги и предыдущие списания")
        positions.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        self.lines = DataTable(
            positions.body,
            [
                Column("kind", "Тип", 100),
                Column("name", "Наименование", 260),
                Column("quantity", "Кол-во", 90),
                Column("price", "Цена, ₽", 100),
                Column("total", "Сумма, ₽", 110),
            ],
        )
        self.lines.grid(row=0, column=0, sticky="ew")
        self.total = ttk.Label(positions.body, style="CardTitle.TLabel")
        self.total.grid(row=1, column=0, sticky="e", pady=(12, 0))
        history = Card(scroll.body, "История статусов")
        history.grid(row=3, column=0, sticky="ew")
        self.history = DataTable(
            history.body,
            [
                Column("status", "Статус", 180),
                Column("changed_at", "Дата и время (SQLite, UTC)", 220),
            ],
        )
        self.history.grid(row=0, column=0, sticky="ew")
        footer = ttk.Frame(self)
        footer.grid(row=2, column=0, sticky="w", pady=(16, 0))
        button(
            footer,
            "В журнал заказов" if mode == "order" else "Мои задания",
            lambda: app.navigate("orders" if mode == "order" else "tasks"),
        ).pack(side="left", padx=(0, 8))
        button(footer, "Обновить", self.refresh).pack(side="left")

    def show(self, text, error=False):
        self.message.show(text, error=error)
        self.message.grid()

    def _new_request(self):
        self.request = None
        self.quantity.set_error()
        if self.snapshot and self.snapshot["status"] in ACTIVE_STATUSES:
            self.action_button.state(["!disabled"])

    def refresh(self):
        try:
            row = dict(self.app.workspace.order(self.number))
            self.snapshot = row
            self.order_info.configure(
                text=f"Заказ-наряд № {self.number} · {row['status']}\n{row['automobile']} · {row['gos_number']}\nVIN: {row['vin']}\nКлиент: {row['client_name']}\nПринял: {row['admin_name']} · Мастер: {row['master_name']}\nПриём: {to_display(row['start_date'])} · План: {to_display(row['planned_date']) or '—'} · Выдача: {to_display(row['end_date']) or '—'}\nНеисправность: {row['malfunction'] or '—'}"
            )
            if self.mode == "order":
                selected = self.master_field.get()
                self.master_field.set_choices(
                    (
                        r["master_id"],
                        " ".join(
                            str(r[k] or "")
                            for k in ("last_name", "first_name", "middle_name")
                        ),
                    )
                    for r in self.app.workspace.records("Master")
                )
                self.master_field.set(
                    selected if selected is not None else row["master_id"]
                )
                self.assign_button.state(
                    ["!disabled"] if row["status"] in REPAIR_STATUSES else ["disabled"]
                )
                self.action_button.state(
                    ["!disabled"] if row["status"] == "готов" else ["disabled"]
                )
                if row["end_date"]:
                    self.end.value.set(to_display(row["end_date"]))
            elif self.mode == "repair":
                self.status.set(row["status"])
                self.action_button.state(
                    ["!disabled"] if row["status"] in REPAIR_STATUSES else ["disabled"]
                )
            else:
                self.part.set_choices(
                    (
                        r["article"],
                        f"{r['article']} · {r['name']} · {r['price']:.2f} ₽ · {r['stock']} шт.",
                    )
                    for r in self.app.workspace.compatible_parts(row["model_id"])
                )
                enabled = row["status"] in ACTIVE_STATUSES and not (
                    self.request and self.request.completed
                )
                self.action_button.state(["!disabled"] if enabled else ["disabled"])
            lines, total = [], Decimal("0.00")
            for kind, records in (
                ("Услуга", self.app.workspace.order_services(self.number)),
                ("Запчасть", self.app.workspace.order_parts(self.number)),
            ):
                for index, record in enumerate(records):
                    amount = money(record["price"]) * record["quantity"]
                    total += amount
                    lines.append(
                        {
                            "key": (kind, index),
                            "kind": kind,
                            "name": record["name"],
                            "quantity": record["quantity"],
                            "price": f"{money(record['price']):.2f}",
                            "total": f"{amount:.2f}",
                        }
                    )
            self.lines.set_rows(lines, key=lambda r: r["key"])
            self.total.configure(text=f"Итого по текущему прайсу: {total:.2f} ₽")
            self.history.set_rows(
                self.app.workspace.status_history(self.number),
                key=lambda r: r["change_id"],
            )
        except ERRORS as error:
            self.action_button.state(["disabled"])
            if self.mode == "order":
                self.assign_button.state(["disabled"])
            self.snapshot = None
            self.show(str(error), True)

    def perform(self, operation, message):
        if self.snapshot is None:
            self.show("Обновите карточку.", True)
            return
        self.action_button.state(["disabled"])
        try:
            operation()
        except ERRORS as error:
            self.show(str(error), True)
            self.action_button.state(["!disabled"])
            return
        self.refresh()
        self.show(message)

    def assign(self):
        self.perform(
            lambda: self.app.order_service.assign(
                self.number, self.master_field.get(), expected=self.snapshot
            ),
            "Назначение сохранено.",
        )

    def issue(self):
        if confirm(
            self,
            "Подтвердить выдачу?",
            f"Заказ № {self.number} получит статус «выдан». Дата: {self.end.value.get()}.",
        ):
            self.perform(
                lambda: self.app.order_service.issue(
                    self.number, self.end.value.get(), expected=self.snapshot
                ),
                "Автомобиль передан клиенту. Выдача подтверждена.",
            )

    def status_save(self):
        self.perform(
            lambda: self.app.order_service.change_status(
                self.number, self.status.get(), expected=self.snapshot
            ),
            "Статус сохранён.",
        )

    def write_off(self):
        try:
            positive_integer(self.quantity.value.get(), "Количество")
            self.quantity.set_error()
        except ValueError as error:
            self.quantity.set_error(str(error))
            self.quantity.focus_input()
            return
        if self.request is None:
            self.request = WriteOff(
                self.number, self.part.get(), self.quantity.value.get()
            )
        self.perform(
            lambda: self.app.order_service.write_off(
                self.request, expected=self.snapshot
            ),
            "Запчасть списана. Для новой позиции выберите запчасть или измените количество.",
        )
