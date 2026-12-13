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
from app.ui.widgets.calendar import DateField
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
        self._planned_snapshot = None
        self.request = None
        self._parts = {}
        self._quantity_trace = None
        self._status_saved = False
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        scroll = ScrollableFrame(self)
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.body.columnconfigure(0, weight=1)
        container = scroll.body
        if mode != "parts":
            details = Card(
                container,
                "Приёмка и исполнитель"
                if mode == "order"
                else "Заявленная неисправность",
            )
            details.grid(row=0, column=0, sticky="ew", pady=(0, 20))
            for col in range(3):
                details.body.columnconfigure(col, weight=1, uniform="details")
            if mode == "order":
                self.client_info = self.readonly(details.body, "Клиент", 0, 0)
                self.start_info = self.readonly(details.body, "Дата приёма", 0, 1)
                self.master_field = ChoiceField(details.body, "Мастер-механик")
                self.master_field.grid(row=0, column=2, sticky="ew")
                self.assign_button = button(
                    details.body, "Сохранить назначение", self.assign
                )
                self.assign_button.grid(row=1, column=0, sticky="sw", pady=(16, 0))
            else:
                self.fault_info = ttk.Label(
                    details.body,
                    style="CardBodyText.TLabel",
                    wraplength=950,
                    justify="left",
                )
                self.fault_info.grid(
                    row=0, column=0, columnspan=3, sticky="ew", pady=(0, 16)
                )
                self.start_info = self.readonly(details.body, "Принято", 1, 0)
            self.planned_info = DateField(
                details.body,
                "Плановая готовность",
                minimum=lambda: (self.snapshot or {}).get("start_date"),
            )
            self.planned_info.grid(
                row=1,
                column=1,
                sticky="ew",
                padx=(0, 12),
                pady=(16, 0) if mode == "order" else 0,
            )
            self.planned_button = button(
                details.body, "Сохранить срок", self.save_planned_date
            )
            self.planned_button.grid(
                row=1, column=2, sticky="sw", pady=(16, 0) if mode == "order" else 0
            )
            self.planned_info.entry.bind("<Return>", self.save_planned_date)
        actions = Card(
            container,
            {
                "order": "Выдача автомобиля",
                "repair": "Статус ремонта",
                "parts": "Запчасть из каталога",
            }[mode],
        )
        actions.grid(
            row=1 if mode != "parts" else 0, column=0, sticky="ew", pady=(0, 20)
        )
        body = actions.body
        for col in range(3):
            body.columnconfigure(col, weight=1, uniform="actions")
        if mode == "order":
            self.current_status = self.readonly(body, "Статус ремонта", 0, 0)
            self.end = Field(
                body,
                "Дата выдачи · ДД.ММ.ГГГГ",
                value=date.today().strftime("%d.%m.%Y"),
            )
            self.end.grid(row=0, column=1, sticky="ew", padx=(0, 12))
            self.action_button = button(
                body, "Подтвердить выдачу", self.issue, primary=True
            )
        elif mode == "repair":
            self.current_status = self.readonly(body, "Текущий статус", 0, 0)
            self.status = ChoiceField(
                body, "Новый статус", [(s, s.capitalize()) for s in REPAIR_STATUSES]
            )
            self.status.grid(row=0, column=1, sticky="ew", padx=(0, 12))
            self.action_button = button(
                body, "Сохранить статус", self.status_save, primary=True
            )
            self.status.combo.bind("<<ComboboxSelected>>", self._status_edited)
            button(
                body,
                "Списать запчасть",
                lambda: app.navigate("parts", order_number=self.number),
            ).grid(row=2, column=1, sticky="w", pady=(28, 0))
        else:
            body.columnconfigure(0, weight=2)
            self.part = ChoiceField(body, "Артикул или название")
            self.part.grid(row=0, column=0, sticky="ew", padx=(0, 12))
            self.quantity = Field(body, "Количество", value="1")
            self.quantity.grid(row=0, column=1, sticky="ew", padx=(0, 12))
            self.stock = self.readonly(body, "Остаток на складе, шт.", 0, 2)
            ttk.Label(
                body,
                text="В списке только совместимые запчасти. Проверьте доступный остаток перед списанием.",
                style="LoginHint.TLabel",
                wraplength=900,
            ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(16, 0))
            self.action_button = button(
                body, "Подтвердить списание", self.write_off, primary=True
            )
            self.part.combo.bind(
                "<<ComboboxSelected>>", lambda _event: self._new_request()
            )
            self._quantity_trace = self.quantity.value.trace_add(
                "write", lambda *_args: self._new_request()
            )
            self.quantity.entry.bind("<Return>", lambda _event: self.write_off())
        self.action_button.grid(row=2, column=0, sticky="w", pady=(28, 0))
        self.message = MessageBar(container)
        self.message.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        self.message.grid_remove()
        if mode == "parts":
            self.lines = DataTable(
                container,
                [
                    Column("article", "Артикул", 200),
                    Column("name", "Запчасть", 600),
                    Column("quantity", "Количество", 200),
                ],
            )
            self.lines.grid(row=3, column=0, sticky="ew")
            self.lines.tree.configure(height=4)
        else:
            positions = Card(container, "Работы и запчасти")
            positions.grid(row=3, column=0, sticky="ew", pady=(0, 16))
            positions.body.columnconfigure(1, weight=1)
            self.lines_text = ttk.Label(
                positions.body,
                style="CardBodyText.TLabel",
                justify="left",
                wraplength=500,
            )
            self.lines_text.grid(row=0, column=0, sticky="nw", padx=(0, 24))
            if mode == "order":
                self.history_text = ttk.Label(
                    positions.body,
                    style="CardBodyText.TLabel",
                    justify="left",
                    wraplength=450,
                )
                self.history_text.grid(row=0, column=1, sticky="nw")
        self.total = ttk.Label(container, style="Muted.TLabel")
        self.total.grid(row=4, column=0, sticky="w", pady=(8, 16))
        footer = ttk.Frame(self)
        footer.grid(row=1, column=0, sticky="w", pady=(16, 0))
        if mode == "order":
            button(
                footer,
                "Открыть документ",
                lambda: app.navigate("document", order_number=self.number),
            ).pack(side="left", padx=(0, 12))
        button(
            footer,
            "В журнал заказов"
            if mode == "order"
            else "Вернуться к ремонту"
            if mode == "parts"
            else "Мои задания",
            lambda: app.navigate(
                "orders"
                if mode == "order"
                else "repair"
                if mode == "parts"
                else "tasks",
                order_number=self.number,
            ),
        ).pack(side="left", padx=(0, 8))
        button(footer, "Обновить", self.reload).pack(side="left")

    def readonly(self, parent, title, row, column):
        field = Field(parent, title)
        field.entry.state(["readonly"])
        field.grid(row=row, column=column, sticky="ew", padx=(0, 12))
        return field

    def show(self, text, error=False):
        self.message.show(text, error=error)
        self.message.grid()

    def _new_request(self):
        self.request = None
        self.quantity.set_error()
        record = self._parts.get(self.part.get())
        self.stock.value.set(str(record["stock"]) if record else "—")
        enabled = bool(
            record
            and self.snapshot
            and self.snapshot["status"] in ACTIVE_STATUSES
            and self.quantity.value.get().strip() not in {"", "-"}
        )
        self.action_button.state(["!disabled"] if enabled else ["disabled"])
        self.action_button.configure(
            text="Подтвердить списание", command=self.write_off
        )

    def _status_edited(self, _event=None):
        self._status_saved = False
        self.action_button.configure(text="Сохранить статус", command=self.status_save)

    def reload(self):
        self._planned_snapshot = None
        if self.mode != "parts":
            self.planned_info.set_error()
        self.refresh()

    def save_planned_date(self, _event=None):
        if self._planned_snapshot is None:
            self.show("Обновите карточку.", True)
            return "break"
        if self.planned_button.instate(["disabled"]):
            return "break"
        self.planned_info.set_error()
        self.planned_button.state(["disabled"])
        try:
            self.app.order_service.change_planned_date(
                self.number,
                self.planned_info.value.get(),
                expected=self._planned_snapshot,
            )
        except ERRORS as error:
            self.planned_info.set_error(str(error))
            self.planned_info.focus_input()
            self.show(str(error), True)
            self.planned_button.state(["!disabled"])
        else:
            self._planned_snapshot = None
            self.refresh()
            self.show(
                f"Плановая готовность: {self.planned_info.value.get()}. Срок сохранён."
            )
        return "break"

    def refresh(self):
        try:
            row = dict(self.app.workspace.order(self.number))
            self.snapshot = row
            title = {
                "order": f"Заказ-наряд № {self.number}",
                "repair": f"Ремонт по заказу № {self.number}",
                "parts": "Списание запчастей",
            }[self.mode]
            self.app.shell.set_heading(
                title,
                f"{row['automobile']} · {row['gos_number']}"
                if self.mode != "parts"
                else f"Заказ № {self.number} · {row['automobile']}",
                active=self.mode,
            )
            if self.mode != "parts":
                self.start_info.value.set(to_display(row["start_date"]))
                self.current_status.value.set(row["status"].capitalize())
                editable = row["status"] in REPAIR_STATUSES and row["end_date"] is None
                previous = self._planned_snapshot
                if (
                    previous is None
                    or not editable
                    or self.planned_info.value.get()
                    == to_display(previous["planned_date"])
                ):
                    self.planned_info.value.set(to_display(row["planned_date"]))
                    self._planned_snapshot = row.copy()
                elif row["planned_date"] == previous["planned_date"]:
                    self._planned_snapshot = row.copy()
                self.planned_info.set_editable(editable)
                self.planned_button.state(["!disabled"] if editable else ["disabled"])
            if self.mode == "order":
                self.client_info.value.set(row["client_name"])
                selected = self.master_field.get()
                self.master_field.set_choices(
                    (r["master_id"], f"{r['last_name']} {r['first_name']}")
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
                self.end.entry.state(
                    ["readonly"] if row["status"] == "выдан" else ["!readonly"]
                )
                if row["end_date"]:
                    self.end.value.set(to_display(row["end_date"]))
                if row["status"] == "выдан":
                    self.action_button.configure(
                        text="В журнал заказов",
                        command=lambda: self.app.navigate("orders"),
                    )
                    self.action_button.state(["!disabled"])
            elif self.mode == "repair":
                self.fault_info.configure(
                    text=row["malfunction"] or "Неисправность не указана"
                )
                self.status.set(row["status"])
                self.action_button.state(
                    ["!disabled"] if row["status"] in REPAIR_STATUSES else ["disabled"]
                )
            else:
                self._parts = {
                    r["article"]: dict(r)
                    for r in self.app.workspace.compatible_parts(row["model_id"])
                }
                self.part.set_choices(
                    (r["article"], f"{r['article']} · {r['name']}")
                    for r in self._parts.values()
                )
                record = self._parts.get(self.part.get())
                self.stock.value.set(str(record["stock"]) if record else "—")
                enabled = bool(
                    record
                    and row["status"] in ACTIVE_STATUSES
                    and self.quantity.value.get().strip() not in {"", "-"}
                    and not (self.request and self.request.completed)
                )
                self.action_button.state(["!disabled"] if enabled else ["disabled"])
                if self.request and self.request.completed:
                    self.action_button.configure(
                        text="Вернуться к ремонту",
                        command=lambda: self.app.navigate(
                            "repair", order_number=self.number
                        ),
                    )
                    self.action_button.state(["!disabled"])
            services = self.app.workspace.order_services(self.number)
            parts = self.app.workspace.order_parts(self.number)
            total, lines = Decimal("0.00"), []
            for record in [*services, *parts]:
                amount = money(record["price"]) * record["quantity"]
                total += amount
                lines.append(
                    f"{record['name']} — {record['quantity']} × {money(record['price']):,.2f} ₽"
                )
            if self.mode == "parts":
                self.lines.set_rows(
                    parts,
                    key=lambda r: r["position_number"],
                    empty_text="Запчасти пока не списаны",
                )
                self.lines.tree.configure(height=min(5, len(parts)))
            else:
                self.lines_text.configure(
                    text="\n".join(lines) or "Услуги и запчасти пока не добавлены."
                )
                if self.mode == "order":
                    history = self.app.workspace.status_history(self.number)
                    self.history_text.configure(
                        text="История обработки\n"
                        + (
                            "\n".join(
                                f"{r['changed_at']} · {r['status']}"
                                for r in history[-5:]
                            )
                            or "Изменений статуса пока нет."
                        )
                    )
            self.total.configure(text=f"Итого по текущему прайсу: {total:,.2f} ₽")
        except ERRORS as error:
            self.action_button.state(["disabled"])
            if self.mode == "order":
                self.assign_button.state(["disabled"])
            self.snapshot = None
            if self.mode != "parts":
                self._planned_snapshot = None
                self.planned_button.state(["disabled"])
            self.show(str(error), True)

    def perform(self, operation, message):
        if self.snapshot is None:
            self.show("Обновите карточку.", True)
            return False
        self.action_button.state(["disabled"])
        try:
            operation()
        except ERRORS as error:
            self.show(str(error), True)
            self.action_button.state(["!disabled"])
            return False
        self.refresh()
        self.show(message)
        return True

    def assign(self):
        self.perform(
            lambda: self.app.order_service.assign(
                self.number, self.master_field.get(), expected=self.snapshot
            ),
            "Назначение сохранено.",
        )

    def issue(self):
        if self.snapshot is None:
            self.show("Обновите карточку.", True)
            return
        if confirm(
            self,
            "Подтвердить выдачу?",
            f"Заказ № {self.number} · {self.snapshot['automobile']}\nДата выдачи: {self.end.value.get()}. Статус изменится на «Выдан».",
        ):
            self.perform(
                lambda: self.app.order_service.issue(
                    self.number, self.end.value.get(), expected=self.snapshot
                ),
                "Автомобиль передан клиенту. Выдача подтверждена.",
            )

    def status_save(self):
        saved = self.perform(
            lambda: self.app.order_service.change_status(
                self.number, self.status.get(), expected=self.snapshot
            ),
            f"Статус «{self.status.get()}» сохранён.",
        )
        if saved:
            self._status_saved = True
            self.action_button.configure(
                text="В мои задания", command=lambda: self.app.navigate("tasks")
            )

    def write_off(self):
        try:
            positive_integer(self.quantity.value.get(), "Количество")
            self.quantity.set_error()
        except ValueError as error:
            self.quantity.set_error(str(error))
            self.action_button.configure(
                text="Исправить количество", command=self.quantity.focus_input
            )
            self.quantity.focus_input()
            return
        if self.request is None:
            self.request = WriteOff(
                self.number, self.part.get(), self.quantity.value.get()
            )
        saved = self.perform(
            lambda: self.app.order_service.write_off(
                self.request, expected=self.snapshot
            ),
            "Запчасть списана. Для новой позиции выберите запчасть или измените количество.",
        )
        if saved:
            self.action_button.configure(
                text="Вернуться к ремонту",
                command=lambda: self.app.navigate("repair", order_number=self.number),
            )
            self.action_button.state(["!disabled"])

    def destroy(self):
        if self._quantity_trace is not None:
            self.quantity.value.trace_remove("write", self._quantity_trace)
        super().destroy()
