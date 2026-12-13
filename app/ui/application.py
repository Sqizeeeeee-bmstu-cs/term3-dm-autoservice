"""Жизненный цикл GUI и навигация рабочих мест."""

import logging
import tkinter as tk
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from types import TracebackType

from app.config import APP_TITLE, AppConfig
from app.data.database import Database, DatabaseError
from app.data.repository import Repository
from app.services.auth import ADMIN_ACTIONS, MASTER_ACTIONS, AuthError, AuthService
from app.services.catalogs import CatalogService
from app.services.exchange import ExchangeService
from app.services.intake import IntakeService
from app.services.orders import OrderService
from app.services.reports import ReportService
from app.services.sql import SQLService
from app.services.workspace import WorkspaceService
from app.ui.jobs import Jobs
from app.ui.navigation import ROUTES, NavigationContext
from app.ui.screens.catalogs import CatalogsScreen
from app.ui.screens.exchange import ExchangeScreen
from app.ui.screens.intake import IntakeScreen
from app.ui.screens.login import LoginScreen
from app.ui.screens.order import OrderScreen
from app.ui.screens.orders import OrdersScreen
from app.ui.screens.reports import DocumentScreen, SummaryScreen
from app.ui.screens.sql import SQLScreen
from app.ui.shell import Shell
from app.ui.theme import apply_theme
from app.ui.widgets.forms import button

logger = logging.getLogger(__name__)


class Application(tk.Tk):
    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config_data = config
        self._close_callbacks: list[Callable[[], None]] = []
        self._closing = False
        self._logged_in = False
        self.database = Database()
        self.auth = AuthService(self.database, config.accounts_file)
        self.workspace = WorkspaceService(Repository(self.database), self.auth)
        self.reports = ReportService(self.workspace)
        self.catalogs = CatalogService(self.database, self.auth)
        self.intake = IntakeService(self.database, self.auth)
        self.context = NavigationContext()
        self.order_service = OrderService(self.database, self.auth)
        self.sql_service = SQLService(self.database, self.auth)
        self.exchange_service = ExchangeService(self.database, self.auth)
        self.jobs = Jobs(self)
        self.on_close(self.database.close)
        self.on_close(self.auth.logout)
        self.on_close(self.jobs.close)
        self._displayed_revision = self.database.revision
        self.screen_factories: dict[str, Callable[[tk.Misc], ttk.Frame]] = {}
        self.register_screen("orders", lambda parent: OrdersScreen(parent, self))
        self.register_screen("catalogs", lambda parent: CatalogsScreen(parent, self))
        self.register_screen("login", lambda parent: LoginScreen(parent, self))
        self.register_screen("intake", lambda parent: IntakeScreen(parent, self))
        self.register_screen("order", lambda parent: OrderScreen(parent, self))
        self.register_screen(
            "tasks", lambda parent: OrdersScreen(parent, self, master=True)
        )
        self.register_screen(
            "repair", lambda parent: OrderScreen(parent, self, "repair")
        )
        self.register_screen("parts", lambda parent: OrderScreen(parent, self, "parts"))
        self.register_screen("sql", lambda parent: SQLScreen(parent, self))
        self.register_screen("exchange", lambda parent: ExchangeScreen(parent, self))
        self.register_screen("summary", lambda parent: SummaryScreen(parent, self))
        self.register_screen("document", lambda parent: DocumentScreen(parent, self))
        self.current_screen: ttk.Frame | None = None
        self.current_route = "connection"
        self.title(APP_TITLE)
        self.fonts = apply_theme(self)
        width = min(1440, max(640, self.winfo_screenwidth() - 80))
        height = min(900, max(480, self.winfo_screenheight() - 120))
        self.geometry(f"{width}x{height}")
        self.minsize(min(1000, width), min(650, height))
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Command-q>", lambda _event: self.close())
        self.shell = Shell(self, navigate=self.navigate, logout=self.logout)
        self.shell.pack(fill="both", expand=True)
        self.database_status = tk.StringVar(value="Подключение к базе данных…")
        self._build_menu()
        self.show_connection()
        self.bind("<<DatabaseChanged>>", self._database_changed, add="+")
        self.after_idle(self.connect_database)
        self.after(500, self._watch_database)

    def register_screen(
        self, key: str, factory: Callable[[tk.Misc], ttk.Frame]
    ) -> None:
        """Фабрика получает контейнер; экран может реализовать refresh()."""
        if key not in ROUTES and key != "login":
            raise ValueError(f"Неизвестный маршрут: {key}")
        self.screen_factories[key] = factory

    def _mount(self, key: str) -> ttk.Frame:
        if self.current_screen is not None:
            self.current_screen.destroy()
            self.current_screen = None
        self.current_route = key
        factory = self.screen_factories.get(key)
        if key == "login":
            self.shell.pack_forget()
            parent = self
        else:
            self.shell.pack(fill="both", expand=True)
            parent = self.shell.content
        screen = factory(parent) if factory else ttk.Frame(parent)
        if key == "login":
            screen.pack(fill="both", expand=True)
        else:
            screen.grid(row=0, column=0, sticky="nsew")
        self.current_screen = screen
        return screen

    def show_connection(self) -> None:
        self.shell.set_heading(
            "Подключение к базе данных", "Выберите базу автосервиса для работы."
        )
        screen = self._mount("connection")
        screen.columnconfigure(0, weight=1)
        ttk.Label(screen, textvariable=self.database_status, wraplength=700).grid(
            row=0, column=0, sticky="ew", pady=(0, 20)
        )
        actions = ttk.Frame(screen)
        actions.grid(row=1, column=0, sticky="w")
        button(actions, "Выбрать базу", self.choose_database).pack(
            side="left", padx=(0, 8)
        )
        button(actions, "Подключиться повторно", self.connect_database).pack(
            side="left"
        )
        proceed = button(screen, "Продолжить", self.show_login, primary=True)
        proceed.grid(row=2, column=0, sticky="w", pady=24)
        proceed.state(["!disabled"] if self.database.connected else ["disabled"])

    def show_login(self) -> None:
        if not self.database.connected:
            self.show_connection()
            return
        self.shell.set_heading("Вход в систему")
        screen = self._mount("login")
        if "login" not in self.screen_factories:
            ttk.Label(screen, text="Вход пока недоступен.").pack(anchor="w")

    def activate_session(self) -> None:
        """Экран входа вызывает этот метод после успешного AuthService.login()."""
        session = self.auth.session
        self.context.reset()
        self._logged_in = True
        self.shell.set_session(session)
        self._build_menu()
        self.navigate("orders" if session.role == "administrator" else "tasks")

    def logout(self) -> None:
        if self._busy_guard():
            return
        self.auth.logout()
        self._logged_in = False
        self.context.reset()
        for name in ("journal_state", "tasks_state", "sql_text"):
            if hasattr(self, name):
                delattr(self, name)
        self.shell.set_session(None)
        self._build_menu()
        self.show_login()

    def navigate(self, key: str, *, order_number: int | None = None) -> None:
        if self._busy_guard():
            return
        route = ROUTES.get(key)
        if route is None:
            raise ValueError(f"Неизвестный маршрут: {key}")
        try:
            session = self.auth.session
            if session.role not in route.roles:
                raise AuthError("Раздел недоступен вашей роли.")
            number = (
                order_number
                if order_number is not None
                else self.context.selected_order
            )
            if route.needs_order and number is None:
                raise AuthError("Сначала выберите заказ в списке.")
            # Список заданий ограничивается WorkspaceService до передачи данных GUI.
            if not (key == "tasks" and session.role == "master"):
                self.auth.require(route.permission, order_number=number)
            if route.needs_order:
                self.workspace.order(number)
        except (AuthError, DatabaseError) as error:
            try:
                _ = self.auth.session
            except (AuthError, DatabaseError):
                self.logout()
            messagebox.showinfo(APP_TITLE, str(error), parent=self)
            return
        if order_number is not None:
            self.context.selected_order = order_number
        self.shell.set_heading(route.title, active=key)
        screen = self._mount(key)
        if key not in self.screen_factories:
            ttk.Label(screen, text="Раздел пока недоступен.").pack(anchor="w")
        self._refresh_screen()

    def _build_menu(self) -> None:
        previous = getattr(self, "main_menu", None)
        menu = tk.Menu(self)
        database = tk.Menu(menu, tearoff=False)
        database.add_command(label="Выбрать базу…", command=self.choose_database)
        database.add_command(
            label="Повторить подключение", command=self.connect_database
        )
        database.add_separator()
        database.add_command(
            label="Выйти из учётной записи",
            command=self.logout,
            state="normal" if self._logged_in else "disabled",
        )
        database.add_command(label="Выход", command=self.close)
        menu.add_cascade(label="Приложение", menu=database)
        permissions = frozenset()
        if self._logged_in:
            try:
                role = self.auth.session.role
                permissions = (
                    ADMIN_ACTIONS if role == "administrator" else MASTER_ACTIONS
                )
            except AuthError:
                pass
        for title, entries in (
            (
                "Данные",
                (
                    ("Справочники", "catalogs", "catalog.write"),
                    ("Новый заказ", "intake", "orders.create"),
                ),
            ),
            ("Запросы", (("SQL-запрос", "sql", "sql.execute"),)),
            ("Обмен", (("Импорт и экспорт", "exchange", "data.import"),)),
        ):
            submenu = tk.Menu(menu, tearoff=False)
            for label, route, permission in entries:
                submenu.add_command(
                    label=label,
                    command=lambda key=route: self.navigate(key),
                    state="normal" if permission in permissions else "disabled",
                )
            menu.add_cascade(label=title, menu=submenu)
        self.configure(menu=menu)
        self.main_menu = menu
        if previous is not None:
            previous.destroy()

    def connect_database(self) -> None:
        if self._busy_guard():
            return
        self.auth.logout()
        self._logged_in = False
        self.context.reset()
        for name in ("journal_state", "tasks_state", "sql_text"):
            if hasattr(self, name):
                delattr(self, name)
        self.shell.set_session(None)
        self._build_menu()
        try:
            self.database.connect(self.config_data.database)
        except DatabaseError as error:
            self.database_status.set(str(error))
        else:
            self.database_status.set(f"База подключена: {self.database.path}")
        if self.database.connected:
            self.show_login()
        else:
            self.show_connection()
        self.event_generate("<<DatabaseChanged>>", when="tail")

    def choose_database(self) -> None:
        if self._busy_guard():
            return
        filename = filedialog.askopenfilename(
            parent=self,
            title="Выберите базу автосервиса",
            initialdir=self.config_data.database.parent,
            filetypes=[("SQLite", "*.sqlite *.sqlite3 *.db"), ("Все файлы", "*")],
        )
        if filename:
            self.config_data = replace(self.config_data, database=Path(filename))
            self.connect_database()

    def _refresh_screen(self) -> None:
        refresh = getattr(self.current_screen, "refresh", None)
        if callable(refresh):
            refresh()

    def _database_changed(self, _event) -> None:
        if self.jobs.busy:
            return
        if self._logged_in:
            try:
                _ = self.auth.session
                if self.context.selected_order is not None:
                    self.workspace.order(self.context.selected_order)
            except (AuthError, DatabaseError):
                self.context.reset()
                try:
                    session = self.auth.session
                except (AuthError, DatabaseError):
                    self.logout()
                    return
                self.navigate("orders" if session.role == "administrator" else "tasks")
                return
        self._refresh_screen()

    def _watch_database(self) -> None:
        if self._closing:
            return
        if not self.jobs.busy and self._displayed_revision != self.database.revision:
            self._displayed_revision = self.database.revision
            self.event_generate("<<DatabaseChanged>>", when="tail")
        self.after(500, self._watch_database)

    def _busy_guard(self):
        if self.jobs.busy:
            self.bell()
            return True
        return False

    def on_close(self, callback: Callable[[], None]) -> None:
        self._close_callbacks.append(callback)

    def close(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            for callback in reversed(self._close_callbacks):
                try:
                    callback()
                except Exception:
                    logger.exception("Ошибка освобождения ресурса при завершении")
        finally:
            self.destroy()

    def report_callback_exception(
        self,
        exc: type[BaseException],
        value: BaseException,
        traceback: TracebackType | None,
    ) -> None:
        logger.error("Ошибка обработчика GUI", exc_info=(exc, value, traceback))
        if not self._closing:
            message = (
                str(value)
                if isinstance(value, (AuthError, DatabaseError, ValueError))
                else ("Не удалось выполнить действие. Подробности выведены в терминал.")
            )
            messagebox.showerror(APP_TITLE, message, parent=self)
