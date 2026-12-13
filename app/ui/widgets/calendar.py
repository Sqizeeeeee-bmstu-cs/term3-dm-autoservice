"""Выбор даты в компактном календаре с клавиатурой и палитрой приложения."""

import calendar
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk

from app.services.dates import to_database
from app.ui.theme import COLORS
from app.ui.widgets.forms import Field, button

MONTHS = (
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
)


def as_date(value):
    if isinstance(value, date):
        return value
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError):
        try:
            return date.fromisoformat(to_database(value))
        except (ValueError, TypeError, AttributeError):
            return None


class DateField(Field):
    def __init__(self, parent, label, *, value="", minimum=None):
        super().__init__(parent, label, value=value)
        self.minimum = minimum
        self.popup = None
        self.entry.configure(width=12)
        self.calendar_button = button(self, "Дата", self.open_calendar)
        self.calendar_button.configure(style="Calendar.Trigger.TButton")
        self.calendar_button.grid(row=1, column=1, padx=(6, 0), sticky="ns")
        self.entry.bind("<Alt-Down>", self.open_calendar)

    def set_editable(self, editable):
        self.entry.state(["!readonly"] if editable else ["readonly"])
        self.calendar_button.state(["!disabled"] if editable else ["disabled"])
        if not editable and self.popup is not None:
            self.popup.close()

    def open_calendar(self, _event=None):
        if self.entry.instate(["readonly"]) or self.entry.instate(["disabled"]):
            return "break"
        if self.popup is not None:
            self.popup.lift()
            return "break"
        minimum = self.minimum() if callable(self.minimum) else self.minimum
        self.popup = CalendarPopup(self, as_date(self.value.get()), as_date(minimum))
        self.popup.show()
        return "break"

    def choose(self, selected):
        self.value.set(selected.strftime("%d.%m.%Y"))
        self.set_error()
        self.event_generate("<<DateSelected>>", when="tail")

    def destroy(self):
        if self.popup is not None:
            self.popup.close()
        super().destroy()


class CalendarPopup(tk.Toplevel):
    def __init__(self, field, selected=None, minimum=None):
        super().__init__(field)
        self.withdraw()
        self.field, self.minimum = field, minimum
        self.focused = max(selected or date.today(), minimum or date.min)
        self.year, self.month = self.focused.year, self.focused.month
        self.previous_focus = field.focus_get()
        self.previous_grab = field.grab_current()
        self.transient(field.winfo_toplevel())
        self.overrideredirect(True)
        self.configure(background=COLORS["border"], padx=1, pady=1)
        self.protocol("WM_DELETE_WINDOW", self.close)
        body = ttk.Frame(self, padding=16, style="CardBody.TFrame")
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        ttk.Label(body, text="ВЫБЕРИТЕ ДАТУ", style="Kicker.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 12)
        )
        header = ttk.Frame(body, style="CardBody.TFrame")
        header.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        header.columnconfigure(1, weight=1)
        self.previous_button = button(header, "‹", lambda: self.shift_month(-1))
        self.previous_button.configure(style="Calendar.Nav.TButton")
        self.previous_button.grid(row=0, column=0, padx=(0, 6))
        self.month_choice = ttk.Combobox(
            header, values=MONTHS, state="readonly", width=10
        )
        self.month_choice.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.year_choice = ttk.Combobox(header, state="readonly", width=5, height=8)
        self.year_choice.grid(row=0, column=2, padx=(0, 6))
        self.next_button = button(header, "›", lambda: self.shift_month(1))
        self.next_button.configure(style="Calendar.Nav.TButton")
        self.next_button.grid(row=0, column=3)
        for choice in (self.month_choice, self.year_choice):
            choice.bind("<<ComboboxSelected>>", self.change_month)
        self.days = ttk.Frame(body, style="CardBody.TFrame")
        self.days.grid(row=2, column=0, sticky="ew")
        for week in range(1, 7):
            self.days.rowconfigure(week, minsize=38)
        for col, weekday in enumerate(("ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС")):
            self.days.columnconfigure(col, weight=1, uniform="days")
            ttk.Label(
                self.days,
                text=weekday,
                style="Calendar.Weekday.TLabel",
                anchor="center",
            ).grid(row=0, column=col, sticky="ew", pady=(0, 8))
        footer = ttk.Frame(body, style="CardBody.TFrame")
        footer.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        footer.columnconfigure(0, weight=1)
        self.today_button = button(footer, "Сегодня", lambda: self.select(date.today()))
        self.today_button.configure(style="Link.TButton")
        self.today_button.grid(row=0, column=0, sticky="w")
        if minimum and date.today() < minimum:
            self.today_button.state(["disabled"])
        close_button = button(footer, "Закрыть", self.close)
        close_button.configure(style="Link.TButton")
        close_button.grid(row=0, column=1, sticky="e")
        self.bind("<Escape>", self.close)
        self.bind("<Button-1>", self.outside_click, add="+")
        for key, offset in (("Left", -1), ("Right", 1), ("Up", -7), ("Down", 7)):
            self.bind(
                f"<{key}>", lambda event, step=offset: self.move_focus(event, step)
            )
        self.bind("<Return>", self.accept_focused)
        self.day_buttons = {}
        self.render()

    def render(self):
        for widget in self.days.winfo_children():
            if int(widget.grid_info()["row"]) > 0:
                widget.destroy()
        self.day_buttons.clear()
        self.month_choice.current(self.month - 1)
        self.year_choice.configure(
            values=tuple(range(max(1, self.year - 100), min(9999, self.year + 100) + 1))
        )
        self.year_choice.set(str(self.year))
        weeks = calendar.monthcalendar(self.year, self.month)
        weeks += [[0] * 7 for _ in range(6 - len(weeks))]
        for week, days in enumerate(weeks, start=1):
            for col, day in enumerate(days):
                if not day:
                    ttk.Label(self.days, text="", style="Calendar.Weekday.TLabel").grid(
                        row=week, column=col, sticky="nsew", pady=2
                    )
                    continue
                selected = date(self.year, self.month, day)
                style = (
                    "Calendar.Selected.TButton"
                    if selected == self.focused
                    else "Calendar.Today.TButton"
                    if selected == date.today()
                    else "Calendar.Day.TButton"
                )
                cell = button(
                    self.days, str(day), lambda value=selected: self.select(value)
                )
                cell.configure(style=style)
                cell.grid(row=week, column=col, sticky="nsew", padx=2, pady=2)
                if self.minimum and selected < self.minimum:
                    cell.state(["disabled"])
                self.day_buttons[day] = cell
        previous_exists = self.year > 1 or self.month > 1
        if previous_exists and self.minimum:
            previous_end = date(self.year, self.month, 1) - timedelta(days=1)
            previous_exists = previous_end >= self.minimum
        self.previous_button.state(["!disabled"] if previous_exists else ["disabled"])
        self.next_button.state(
            ["disabled"] if (self.year, self.month) == (9999, 12) else ["!disabled"]
        )

    def show(self):
        self.update_idletasks()
        width = max(340, self.winfo_reqwidth())
        height = self.winfo_reqheight()
        x = min(self.field.winfo_rootx(), max(0, self.winfo_screenwidth() - width - 12))
        below = self.field.entry.winfo_rooty() + self.field.entry.winfo_height() + 6
        y = (
            below
            if below + height < self.winfo_screenheight() - 12
            else max(12, self.field.winfo_rooty() - height - 6)
        )
        self.geometry(f"{width}x{height}+{max(0, x)}+{y}")
        self.deiconify()
        self.wait_visibility()
        self.grab_set()
        self.day_buttons[self.focused.day].focus_set()

    def shift_month(self, offset):
        month_index = (self.year - 1) * 12 + self.month - 1 + offset
        if not 0 <= month_index < 9999 * 12:
            return
        self.year, month = divmod(month_index, 12)
        self.year += 1
        self.month = month + 1
        day = min(self.focused.day, calendar.monthrange(self.year, self.month)[1])
        self.focused = date(self.year, self.month, day)
        self.render()

    def change_month(self, _event=None):
        self.year = int(self.year_choice.get())
        self.month = self.month_choice.current() + 1
        self.focused = date(
            self.year,
            self.month,
            min(self.focused.day, calendar.monthrange(self.year, self.month)[1]),
        )
        self.render()

    def move_focus(self, event, offset):
        if event.widget in (self.month_choice, self.year_choice):
            return None
        try:
            candidate = self.focused + timedelta(days=offset)
        except OverflowError:
            return "break"
        if not self.minimum or candidate >= self.minimum:
            self.focused = candidate
            self.year, self.month = candidate.year, candidate.month
            self.render()
            self.day_buttons[candidate.day].focus_set()
        return "break"

    def accept_focused(self, event):
        if event.widget not in (self.month_choice, self.year_choice):
            self.select(self.focused)
            return "break"
        return None

    def select(self, selected):
        if not self.minimum or selected >= self.minimum:
            self.field.choose(selected)
            self.close()

    def outside_click(self, event):
        if not (
            self.winfo_rootx() <= event.x_root < self.winfo_rootx() + self.winfo_width()
            and self.winfo_rooty()
            <= event.y_root
            < self.winfo_rooty() + self.winfo_height()
        ):
            return self.close()
        return None

    def close(self, _event=None):
        self.destroy()
        return "break"

    def destroy(self):
        if not self.winfo_exists():
            return
        super().destroy()
        self.field.popup = None
        if self.previous_grab is not None and self.previous_grab.winfo_exists():
            self.previous_grab.grab_set()
        if self.previous_focus is not None and self.previous_focus.winfo_exists():
            self.previous_focus.focus_set()
