"""Таблица с прокруткой и устойчивым выбором по ключу записи."""

from dataclasses import dataclass
from tkinter import ttk

from app.ui.widgets.scroll import AutoScrollbar


@dataclass(frozen=True)
class Column:
    name: str
    title: str
    width: int = 160
    stretch: bool = True


class DataTable(ttk.Frame):
    def __init__(
        self, parent, columns: list[Column], *, on_open=None, fit_columns=False
    ):
        super().__init__(parent)
        self.fit_columns = fit_columns
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self, show="headings", selectmode="browse", height=8)
        self.tree.tag_configure("alternate", background="#FAFCFA")
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical = AutoScrollbar(self, orient="vertical", command=self.tree.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        self.horizontal = None
        self.tree.configure(yscrollcommand=vertical.set)
        if not fit_columns:
            self.horizontal = AutoScrollbar(
                self, orient="horizontal", command=self.tree.xview
            )
            self.horizontal.grid(row=1, column=0, sticky="ew")
            self.tree.configure(xscrollcommand=self.horizontal.set)
        self.status = ttk.Label(self, style="Muted.TLabel")
        self.status.grid(row=2, column=0, sticky="w", pady=(8, 0))
        self._keys = {}
        self._rows = {}
        self.set_columns(columns)
        if fit_columns:
            self.tree.bind("<Configure>", self._fit_columns)
            self.tree.bind("<ButtonPress-1>", self._keep_fitted)
        if on_open is not None:

            def open_selected(_event):
                if (
                    str(_event.type) != "2"
                    and self.tree.identify_region(_event.x, _event.y) != "cell"
                ):
                    return None
                key = self.selected_key()
                if key is not None:
                    on_open(key)
                return "break"

            self.tree.bind("<Return>", open_selected)
            self.tree.bind("<Double-1>", open_selected)

    def set_columns(self, columns):
        names = [column.name for column in columns]
        if len(set(names)) != len(names):
            raise ValueError("Имена столбцов должны быть уникальны.")
        self.columns = columns
        self.tree.configure(columns=names, displaycolumns="#all")
        for column in columns:
            self.tree.heading(column.name, text=column.title, anchor="w")
            self.tree.column(
                column.name,
                width=column.width,
                minwidth=min(column.width, 90),
                stretch=column.stretch,
                anchor="w",
            )
        if self.fit_columns:
            self._fit_columns()

    def _keep_fitted(self, event):
        if self.tree.identify_region(event.x, event.y) == "separator":
            return "break"
        return None

    def _fit_columns(self, _event=None):
        available = self.tree.winfo_width() - 6
        if available < len(self.columns) or not self.columns:
            return
        fixed = sum(c.width for c in self.columns if not c.stretch)
        flexible = sum(c.width for c in self.columns if c.stretch)
        if fixed >= available or not flexible:
            widths = [
                max(1, available * c.width // sum(c.width for c in self.columns))
                for c in self.columns
            ]
        else:
            widths = [
                max(1, (available - fixed) * c.width // flexible)
                if c.stretch
                else c.width
                for c in self.columns
            ]
        widths[-1] += available - sum(widths)
        for column, width in zip(self.columns, widths, strict=True):
            self.tree.column(column.name, width=width, minwidth=1, stretch=False)
        self.tree.xview_moveto(0)

    def selected_key(self):
        selection = self.tree.selection()
        return self._keys.get(selection[0]) if selection else None

    def selected_row(self):
        selection = self.tree.selection()
        return self._rows.get(selection[0]) if selection else None

    def select_key(self, key):
        for item, identity in self._keys.items():
            if key is not None and identity == key:
                self.tree.selection_set(item)
                self.tree.focus(item)
                self.tree.see(item)
                return True
        return False

    def set_rows(self, rows, *, key, empty_text="Записи не найдены"):
        selected = self.selected_key()
        prepared = []
        seen = set()
        for row in rows:
            identity = key(row)
            if identity in seen or identity is None:
                raise ValueError("Каждой строке нужен уникальный непустой ключ.")
            seen.add(identity)
            prepared.append(
                (
                    identity,
                    row,
                    ["" if row[c.name] is None else row[c.name] for c in self.columns],
                )
            )
        children = self.tree.get_children()
        if children:
            self.tree.delete(*children)
        self._keys.clear()
        self._rows.clear()
        for index, (identity, row, values) in enumerate(prepared):
            item = str(index)
            self.tree.insert(
                "",
                "end",
                iid=item,
                values=values,
                tags=("alternate",) if index % 2 else (),
            )
            self._keys[item] = identity
            self._rows[item] = row
            if selected is not None and identity == selected:
                self.tree.selection_set(item)
                self.tree.focus(item)
                self.tree.see(item)
        self.status.configure(
            text=f"Записей: {len(prepared)}" if prepared else empty_text
        )
        if selected is not None and selected not in seen:
            self.event_generate("<<SelectionInvalidated>>", when="tail")
