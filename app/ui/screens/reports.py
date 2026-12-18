"""Сводка загрузки мастеров и оформленный заказ-наряд из макета Figma."""

from datetime import date
from pathlib import Path
from tkinter import filedialog, ttk

from app.data.database import DatabaseError
from app.services.auth import AuthError
from app.services.dates import to_display
from app.ui.dialogs.common import ModalDialog, confirm
from app.ui.widgets.forms import Card, ChoiceField, Field, MessageBar, button
from app.ui.widgets.scroll import ScrollableFrame
from app.ui.widgets.table import Column, DataTable

ERRORS = (ValueError, DatabaseError, AuthError, OSError)


class SummaryScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)
        card = Card(self, "Период выдачи заказов")
        card.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        for col in (0, 1):
            card.body.columnconfigure(col, weight=1)
        bounds = app.reports.issued_date_range()
        end = bounds[1] if bounds else date.today()
        start = end.replace(day=1)
        self.start = Field(
            card.body, "С · ДД.ММ.ГГГГ", value=start.strftime("%d.%m.%Y")
        )
        self.end = Field(card.body, "По · ДД.ММ.ГГГГ", value=end.strftime("%d.%m.%Y"))
        self.start.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.end.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        button(card.body, "Показать", self.refresh, primary=True).grid(
            row=0, column=2, sticky="s", padx=(0, 8)
        )
        button(card.body, "Все даты", self.show_all_dates).grid(
            row=0, column=3, sticky="s"
        )
        self.message = MessageBar(self)
        self.message.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.table = DataTable(
            self,
            [
                Column("master_name", "Мастер", 240),
                Column("issued", "Выдано", 72),
                Column("average_duration", "Средний срок, дн.", 135),
                Column("late", "С опозданием", 105),
                Column("on_time", "В срок, %", 85),
                Column("average_delay", "Ср. просрочка, дн.", 126),
            ],
            fit_columns=True,
        )
        ttk.Style(self).configure("Summary.Treeview", rowheight=34)
        self.table.tree.configure(style="Summary.Treeview")
        self.table.grid(row=2, column=0, sticky="nsew")
        self.table.status.grid_remove()
        note = ttk.Label(
            self,
            text=(
                "Средний срок считается от приёма до выдачи. Показатель «В срок» "
                "учитывает заказы с плановой датой. Средняя просрочка считается "
                "только по заказам, выданным позже плана."
            ),
            style="Muted.TLabel",
            justify="left",
        )
        note.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.bind(
            "<Configure>",
            lambda event: note.configure(wraplength=max(200, event.width)),
        )
        for field in (self.start, self.end):
            field.entry.bind("<Return>", lambda _event: self.refresh())

    def show_all_dates(self):
        try:
            bounds = self.app.reports.issued_date_range()
            if bounds:
                start, end = bounds
                self.start.value.set(to_display(start.isoformat()))
                self.end.value.set(to_display(end.isoformat()))
        except ERRORS as error:
            self.message.show(str(error), error=True)
            return
        self.refresh()

    def refresh(self):
        try:
            stats = self.app.reports.summary(
                self.start.value.get(), self.end.value.get()
            )
        except ERRORS as error:
            self.table.set_rows([], key=lambda row: row["master_id"])
            self.message.show(str(error), error=True)
            return

        def number(value, scale=1):
            return "—" if value is None else f"{value * scale:.1f}".replace(".", ",")

        self.table.set_rows(
            [
                {
                    **row,
                    "average_duration": number(row["average_duration"]),
                    "on_time": number(row["on_time"], 100),
                    "average_delay": number(row["average_delay"]),
                }
                for row in stats
            ],
            key=lambda row: row["master_id"],
        )
        with_orders = sum(row["issued"] > 0 for row in stats)
        self.message.show(
            f"Выдано заказов: {sum(row['issued'] for row in stats)} · "
            f"Мастеров с выдачами: {with_orders} из {len(stats)}"
        )


class SaveDocumentDialog(ModalDialog):
    def __init__(self, parent, number, app):
        super().__init__(parent, "Сохранить заказ-наряд")
        self.app, self.number = app, number
        self.container.columnconfigure(0, weight=1)
        ttk.Label(
            self.container, text="Сохранить заказ-наряд", style="Heading.TLabel"
        ).grid(row=0, column=0, sticky="w", pady=(0, 24))
        self.filename = Field(
            self.container, "Имя файла", value=f"Заказ-наряд_{number}.pdf"
        )
        self.filename.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        self.folder = Field(
            self.container, "Папка", value=str(app.config_data.export_directory)
        )
        self.folder.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        button(self.container, "Выбрать папку…", self.choose).grid(
            row=3, column=0, sticky="w"
        )
        ttk.Label(self.container, text="Формат: PDF (.pdf)", style="Muted.TLabel").grid(
            row=4, column=0, sticky="w", pady=16
        )
        self.message = MessageBar(self.container)
        self.message.grid(row=5, column=0, sticky="ew", pady=(0, 12))
        self.message.grid_remove()
        actions = ttk.Frame(self.container)
        actions.grid(row=6, column=0, sticky="w")
        button(actions, "Сохранить", self.accept, primary=True).pack(
            side="left", padx=(0, 12)
        )
        button(actions, "Отмена", self.cancel).pack(side="left")
        self.initial_focus = self.filename.entry

    def choose(self):
        selected = filedialog.askdirectory(
            parent=self, initialdir=self.folder.value.get()
        )
        if selected:
            self.folder.value.set(selected)

    def accept(self):
        try:
            name = self.filename.value.get().strip()
            if not name or Path(name).name != name or name in {".", ".."}:
                raise ValueError("Укажите имя файла без пути к папке.")
            if not name.lower().endswith(".pdf"):
                name += ".pdf"
            folder = Path(self.folder.value.get()).expanduser()
            if not folder.is_dir():
                raise ValueError("Выберите существующую папку.")
            target = folder / name
            if target.exists() and not confirm(
                self, "Перезаписать документ?", str(target)
            ):
                return
            self.result = self.app.reports.save_pdf(self.number, target)
        except ModuleNotFoundError as error:
            if error.name != "reportlab":
                raise
            self.message.show(
                "Для сохранения PDF установите зависимости приложения: "
                "python -m pip install -e .",
                error=True,
            )
            self.message.grid()
            return
        except ERRORS as error:
            self.message.show(str(error), error=True)
            self.message.grid()
            return
        self.destroy()


class DocumentScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.number = app.context.selected_order
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.selector = ChoiceField(self, "Заказ-наряд")
        self.selector.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        self.selector.set_choices(
            (
                r["order_number"],
                f"№ {r['order_number']} · {r['automobile']} · {r['client_name']}",
            )
            for r in app.workspace.orders()
        )
        self.selector.set(self.number)
        self.selector.combo.bind("<<ComboboxSelected>>", self.select)
        scroll = ScrollableFrame(self)
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.body.columnconfigure(0, weight=1)
        self.card = Card(scroll.body, "АВТОСЕРВИС · Заказ-наряд")
        self.card.grid(row=0, column=0, sticky="ew")
        select_order = button(
            self.card.header,
            "Другой заказ",
            lambda: (
                self.selector.grid()
                if not self.selector.winfo_ismapped()
                else self.selector.grid_remove()
            ),
        )
        select_order.configure(style="Link.TButton")
        select_order.pack(side="right")
        if self.number is not None:
            self.selector.grid_remove()
        self.content = ttk.Label(
            self.card.body, style="CardBodyText.TLabel", justify="left", wraplength=900
        )
        self.content.grid(row=0, column=0, sticky="ew")
        self.card.body.bind(
            "<Configure>",
            lambda event: self.content.configure(wraplength=max(200, event.width)),
        )
        self.message = MessageBar(scroll.body)
        self.message.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        self.message.grid_remove()
        self.save_button = button(scroll.body, "Сохранить PDF", self.save, primary=True)
        self.save_button.grid(row=2, column=0, sticky="w", pady=(18, 12))
        self.back = button(scroll.body, "К карточке заказа", self.open_order)
        self.back.grid(row=3, column=0, sticky="w")

    def select(self, _event=None):
        self.number = self.selector.get()
        self.app.context.selected_order = self.number
        if self.number is not None:
            self.selector.grid_remove()
        self.refresh()

    def open_order(self):
        if self.number is not None:
            self.app.navigate("order", order_number=self.number)

    def refresh(self):
        enabled = self.number is not None
        self.save_button.state(["!disabled"] if enabled else ["disabled"])
        self.back.state(["!disabled"] if enabled else ["disabled"])
        if not enabled:
            self.content.configure(
                text="Выберите заказ-наряд для просмотра и сохранения документа."
            )
            return
        try:
            data = self.app.reports.document(self.number)
            r = data["order"]
            self.card.title.configure(text=f"АВТОСЕРВИС · Заказ-наряд № {self.number}")
            self.app.shell.set_heading(
                f"Заказ-наряд № {self.number}",
                "Автосервис · оформленный документ для клиента",
                active="document",
            )
            text = f"Клиент: {r['client_name']} · {data['phones']}\nАвтомобиль: {r['automobile']} · {r['gos_number']}\nVIN: {r['vin']}\nПринято: {to_display(r['start_date'])} · Плановая готовность: {to_display(r['planned_date']) or '—'}\nНеисправность: {r['malfunction'] or '—'}\n\nИсполнитель: {r['master_name']}\n\n"
            text += "\n".join(
                f"{line['name']} — {line['quantity']} × {line['price']:,.2f} ₽"
                for line in data["lines"]
            )
            text += f"\nИтого: {data['total']:,.2f} ₽\n\nСтатус: {r['status']}       Дата выдачи: {to_display(r['end_date']) or '—'}\n\nИсполнитель __________________    Заказчик __________________"
            self.content.configure(text=text)
        except ERRORS as error:
            self.message.show(str(error), error=True)
            self.message.grid()
            self.save_button.state(["disabled"])

    def save(self):
        result = SaveDocumentDialog(self, self.number, self.app).show()
        if result:
            dialog = ModalDialog(self, "Документ сохранён")
            ttk.Label(
                dialog.container, text="Документ сохранён", style="Heading.TLabel"
            ).pack(anchor="w", pady=(0, 16))
            ttk.Label(dialog.container, text=str(result), wraplength=550).pack(
                anchor="w", pady=(0, 16)
            )
            ttk.Label(
                dialog.container,
                text="Формат: PDF. Можно вернуться к просмотру документа.",
            ).pack(anchor="w", pady=(0, 24))
            button(
                dialog.container, "Вернуться к документу", dialog.accept, primary=True
            ).pack(anchor="w")
            dialog.show()
