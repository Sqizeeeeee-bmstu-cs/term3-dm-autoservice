"""Учётные записи, сессия и проверка прав предметных операций."""

import hashlib
import hmac
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.data.database import Database, DatabaseError

ITERATIONS = 600_000
STAFF = {
    "administrator": ("Administrator", "admin_id"),
    "master": ("Master", "master_id"),
}
ADMIN_ACTIONS = frozenset(
    {
        "accounts.manage",
        "orders.read",
        "orders.create",
        "orders.assign",
        "orders.schedule",
        "orders.issue",
        "catalog.read",
        "catalog.write",
        "sql.execute",
        "data.import",
        "data.export",
    }
)
MASTER_ACTIONS = frozenset(
    {"orders.read", "orders.schedule", "repair.status", "repair.parts", "catalog.read"}
)
ORDER_ACTIONS = frozenset(
    {"orders.read", "orders.schedule", "repair.status", "repair.parts"}
)


class AuthError(Exception):
    """Ошибка входа или недостаточные права."""


@dataclass(frozen=True)
class Session:
    account_id: int
    login: str
    role: str
    employee_id: int
    employee_name: str
    realm: str
    generation: int


def password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)


class AuthService:
    """Хранилище отдельно от предметной БД; соединения открываются на время операции.

    Привязка к пути и идентичности файла исключает перенос прав на заменённую БД.
    Изменение ФИО сотрудника требует повторного создания его привязки администратором.
    Это локальные права приложения, а не защита файла от владельца компьютера.
    """

    def __init__(self, database: Database, accounts_file: Path) -> None:
        self.database = database
        self.accounts_file = accounts_file
        self._session: Session | None = None

    @contextmanager
    def _store(self):
        connection = None
        try:
            self.accounts_file.parent.mkdir(parents=True, exist_ok=True)
            # Создать с закрытыми правами до записи каких-либо секретов.
            self.accounts_file.touch(mode=0o600, exist_ok=True)
            self.accounts_file.chmod(0o600)
            connection = sqlite3.connect(self.accounts_file, timeout=3)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA synchronous = FULL")
            connection.execute("PRAGMA read_uncommitted = OFF")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS Account (
                    account_id INTEGER PRIMARY KEY,
                    realm TEXT NOT NULL,
                    login TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('administrator','master')),
                    employee_id INTEGER NOT NULL,
                    employee_name TEXT NOT NULL,
                    salt BLOB NOT NULL,
                    password_hash BLOB NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    UNIQUE(realm, login)
                )
            """)
            connection.commit()
            with connection:
                yield connection
        except (sqlite3.Error, OSError) as error:
            raise AuthError(
                "Не удалось прочитать или сохранить учётные записи."
            ) from error
        finally:
            if connection is not None:
                connection.close()

    def _realm(self) -> str:
        if not self.database.connected or self.database.path is None:
            raise AuthError("Сначала подключите базу данных.")
        try:
            stat = self.database.path.stat()
        except OSError as error:
            self.logout()
            raise AuthError(
                "Файл базы данных недоступен. Подключитесь повторно."
            ) from error
        if (stat.st_dev, stat.st_ino) != self.database.file_identity:
            self.logout()
            raise AuthError("Файл базы заменён. Подключитесь повторно.")
        return f"{self.database.path}:{stat.st_dev}:{stat.st_ino}"

    def _employee(self, role: str, employee_id: int) -> str:
        if role not in STAFF:
            raise AuthError("Неизвестная роль сотрудника.")
        table, key = STAFF[role]
        rows = self.database.query(
            f"SELECT * FROM {table} WHERE {key} = ?", (employee_id,)
        )
        if not rows:
            raise AuthError("Сотрудник для учётной записи не найден.")
        return " ".join(
            str(rows[0][field] or "")
            for field in ("last_name", "first_name", "middle_name")
        ).strip()

    def bootstrap(self, login: str, password: str, employee_id: int) -> None:
        """Создать только первого администратора новой привязки БД."""
        self._create(login, password, "administrator", employee_id, bootstrap=True)

    def create_account(
        self, login: str, password: str, role: str, employee_id: int
    ) -> None:
        self.require("accounts.manage")
        self._create(login, password, role, employee_id, bootstrap=False)

    def _create(self, login, password, role, employee_id, *, bootstrap):
        realm = self._realm()
        login = login.strip().casefold()
        if not login or len(login) > 80 or any(char.isspace() for char in login):
            raise AuthError("Логин: от 1 до 80 символов без пробелов.")
        if len(password) < 10 or len(password) > 1024:
            raise AuthError("Пароль должен содержать от 10 до 1024 символов.")
        name = self._employee(role, employee_id)
        salt = secrets.token_bytes(32)
        digest = password_hash(password, salt)
        with self._store() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if (
                bootstrap
                and connection.execute(
                    "SELECT 1 FROM Account WHERE realm = ?", (realm,)
                ).fetchone()
            ):
                raise AuthError(
                    "Первый администратор уже создан. Войдите в его учётную запись."
                )
            if connection.execute(
                "SELECT 1 FROM Account WHERE realm=? AND login=?", (realm, login)
            ).fetchone():
                raise AuthError("Этот логин уже используется.")
            connection.execute(
                """
                INSERT INTO Account(realm, login, role, employee_id, employee_name,
                                    salt, password_hash) VALUES(?,?,?,?,?,?,?)
            """,
                (realm, login, role, employee_id, name, salt, digest),
            )

    def login(self, login: str, password: str) -> Session:
        self.logout()
        realm = self._realm()
        if len(password) > 1024:
            raise AuthError("Неверный логин или пароль.")
        with self._store() as connection:
            row = connection.execute(
                "SELECT * FROM Account WHERE realm=? AND login=?",
                (realm, login.strip().casefold()),
            ).fetchone()
        # Вычисление хеша и для отсутствующего логина.
        salt = row["salt"] if row else bytes(32)
        candidate = password_hash(password, salt)
        if (
            row is None
            or not hmac.compare_digest(candidate, row["password_hash"])
            or not row["enabled"]
        ):
            raise AuthError("Неверный логин или пароль.")
        try:
            name = self._employee(row["role"], row["employee_id"])
        except (AuthError, DatabaseError) as error:
            raise AuthError(
                "Привязка сотрудника недоступна. Обратитесь к администратору."
            ) from error
        if name != row["employee_name"]:
            raise AuthError(
                "Данные сотрудника изменились. Требуется новая привязка учётной записи."
            )
        self._session = Session(
            row["account_id"],
            row["login"],
            row["role"],
            row["employee_id"],
            name,
            realm,
            self.database.generation,
        )
        return self._session

    def logout(self) -> None:
        self._session = None

    @property
    def session(self) -> Session:
        session = self._session
        if session is None:
            raise AuthError("Войдите в систему.")
        if (
            session.generation != self.database.generation
            or session.realm != self._realm()
        ):
            self.logout()
            raise AuthError("База данных изменилась. Войдите повторно.")
        with self._store() as connection:
            row = connection.execute(
                "SELECT * FROM Account WHERE account_id=?", (session.account_id,)
            ).fetchone()
        try:
            name = self._employee(session.role, session.employee_id)
        except (AuthError, DatabaseError) as error:
            self.logout()
            raise AuthError("Сотрудник недоступен. Войдите повторно.") from error
        if (
            row is None
            or not row["enabled"]
            or row["realm"] != session.realm
            or row["login"] != session.login
            or row["role"] != session.role
            or row["employee_id"] != session.employee_id
            or row["employee_name"] != session.employee_name
            or name != session.employee_name
        ):
            self.logout()
            raise AuthError("Учётная запись или сотрудник изменены. Войдите повторно.")
        return session

    def require(self, action: str, *, order_number: int | None = None) -> Session:
        session = self.session
        allowed = ADMIN_ACTIONS if session.role == "administrator" else MASTER_ACTIONS
        if action not in allowed:
            raise AuthError("У вашей роли нет прав на это действие.")
        if session.role == "master" and action in ORDER_ACTIONS:
            if order_number is None:
                raise AuthError("Выберите назначенный вам заказ.")
            rows = self.database.query(
                "SELECT master_id FROM Work_Order WHERE order_number=?", (order_number,)
            )
            if not rows or rows[0][0] != session.employee_id:
                raise AuthError("Заказ не назначен текущему мастеру.")
        return session
