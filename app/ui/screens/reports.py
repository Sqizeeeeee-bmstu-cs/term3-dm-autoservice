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
        card = Card(self, "Период приёма заказов")
        card.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        for col in (0, 1):
            card.body.columnconfigure(col, weight=1)
        latest = app.workspace.orders()
        end = date.fromisoformat(latest[0]["start_date"]) if latest else date.today()
        start = end.replace(day=1)
        self.start = Field(
            card.body, "С · ДД.ММ.ГГГГ", value=start.strftime("%d.%m.%Y")
        )
        self.end = Field(card.body, "По · ДД.ММ.ГГГГ", value=end.strftime("%d.%m.%Y"))
        self.start.grid(row=0, column=0, sticky="ew", padx=(0, 12))
        self.end.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        button(card.body, "Показать", self.refresh, primary=True).grid(
            row=0, column=2, sticky="s"
        )
        self.message = MessageBar(self)
        self.message.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        self.table = DataTable(
            self,
            [
                Column("master_name", "Мастер", 260),
                Column("order_number", "Заказ", 100),
                Column("status", "Состояние", 260),
                Column("planned", "Плановая готовность", 200),
            ],
            on_open=lambda number: app.navigate("order", order_number=number),
        )
        self.table.grid(row=2, column=0, sticky="nsew", pady=(0, 16))
        attention = Card(self, "Какой заказ требует внимания?")
        attention.grid(row=3, column=0, sticky="ew")
        self.attention = ttk.Label(
            attention.body, style="Card.TLabel", justify="left", wraplength=950
        )
        self.attention.grid(row=0, column=0, sticky="ew")
        attention.body.bind(
            "<Configure>",
            lambda event: self.attention.configure(wraplength=max(200, event.width)),
        )
        for field in (self.start, self.end):
            field.entry.bind("<Return>", lambda _event: self.refresh())

    def refresh(self):
        try:
            rows, active, overdue = self.app.reports.summary(
                self.start.value.get(), self.end.value.get()
            )
            self.table.set_rows(
                [{**r, "planned": to_display(r["planned_date"]) or "—"} for r in rows],
                key=lambda r: r["order_number"],
            )
            self.message.show(
                f"В периоде: {len(rows)} заказов · в ремонте: {len(active)} · просрочено: {len(overdue)}"
            )
            if overdue:
                row = min(overdue, key=lambda r: r["planned_date"])
                days = (date.today() - date.fromisoformat(row["planned_date"])).days
                text = f"Заказ № {row['order_number']} просрочен на {days} дн. Плановая готовность — {to_display(row['planned_date'])}, состояние — «{row['status']}». Мастер: {row['master_name']}. Уточните срок завершения и уведомите клиента."
            else:
                text = "В выбранном периоде нет незавершённых заказов с истёкшей плановой датой."
            self.attention.configure(
                text=text
                + "\n\nУчитываются заказы, принятые в выбранном периоде. Двойное нажатие на строку откроет карточку."
            )
        except ERRORS as error:
            self.message.show(str(error), error=True)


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
