"""Подключение к существующей SQLite-БД и границы транзакций."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = {
    "Administrator": "admin_id last_name first_name middle_name",
    "Master": "master_id last_name first_name middle_name",
    "Client": "client_id last_name first_name middle_name",
    "Client_Phone": "client_id phone",
    "Model": "model_id brand model_name",
    "Automobile": "vin gos_number client_id model_id",
    "Service": "service_id name price",
    "Part": "article name price stock",
    "Model_Part_Compatibility": "model_id article",
    "Work_Order": (
        "order_number vin admin_id master_id status start_date planned_date end_date malfunction"
    ),
    "Order_Service": "order_number service_id quantity",
    "Part_Position": "order_number position_number article quantity",
    "Status_Change": "change_id order_number status changed_at",
}


class DatabaseError(Exception):
    """Сообщение, пригодное для показа пользователю."""


def describe_error(error: sqlite3.Error) -> str:
    code = getattr(error, "sqlite_errorcode", 0) & 0xFF
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return (
            "База занята другим процессом. Завершите его операцию и повторите попытку."
        )
    if code == sqlite3.SQLITE_READONLY:
        return "База доступна только для чтения. Проверьте права на файл и каталог."
    if isinstance(error, sqlite3.IntegrityError):
        return f"Данные нарушают ограничения базы: {error}"
    if code in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT):
        return "Файл не является исправной базой SQLite. Выберите другой файл."
    return f"Ошибка SQLite: {error}"


def identifier(name: str) -> str:
    """Экранировать проверенный идентификатор; значения передаются параметрами."""
    return '"' + name.replace('"', '""') + '"'


class Database:
    """Одно соединение в потоке владельца; рабочим потокам нужны свои соединения."""

    def __init__(self) -> None:
        self._connection: sqlite3.Connection | None = None
        self.path: Path | None = None
        self.revision = 0
        self.generation = 0
        self.file_identity: tuple[int, int] | None = None

    @property
    def connected(self) -> bool:
        return self._connection is not None

    @property
    def connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise DatabaseError("База не подключена. Выберите файл базы данных.")
        return self._connection

    def connect(self, path: Path) -> None:
        self.close()
        path = path.expanduser().resolve()
        if not path.is_file():
            raise DatabaseError(f"Файл базы данных не найден: {path}")
        connection = None
        try:
            # mode=rw не создаёт новый файл даже при гонке с удалением файла.
            connection = sqlite3.connect(
                path.as_uri() + "?mode=rw", uri=True, timeout=3, isolation_level=None
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 3000")
            connection.execute("PRAGMA synchronous = FULL")
            connection.execute("PRAGMA read_uncommitted = OFF")
            journal = connection.execute("PRAGMA journal_mode").fetchone()[0].lower()
            if journal not in {"delete", "truncate", "persist", "wal"}:
                raise DatabaseError(
                    "Для работы нужен журнал SQLite: DELETE, TRUNCATE, PERSIST или WAL."
                )
            if connection.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
                raise DatabaseError("Не удалось включить проверку внешних ключей.")
            for table, names in REQUIRED_COLUMNS.items():
                columns = {
                    row[1]
                    for row in connection.execute(
                        f"PRAGMA table_info({identifier(table)})"
                    )
                }
                missing = set(names.split()) - columns
                if missing:
                    raise DatabaseError(
                        f"Неподходящая структура базы: {table}, отсутствуют поля: "
                        + ", ".join(sorted(missing))
                    )
        except (sqlite3.Error, DatabaseError) as error:
            if connection is not None:
                connection.close()
            if isinstance(error, DatabaseError):
                raise
            raise DatabaseError(describe_error(error)) from error
        self._connection = connection
        self.path = path
        stat = path.stat()
        self.file_identity = (stat.st_dev, stat.st_ino)
        self.revision += 1

    def close(self) -> None:
        self.generation += 1
        if self._connection is not None:
            try:
                if self._connection.in_transaction:
                    self._connection.rollback()
            finally:
                self._connection.close()
                self._connection = None
        self.path = None
        self.file_identity = None

    def query(self, sql: str, parameters: Sequence[Any] = ()) -> list[sqlite3.Row]:
        try:
            return self.connection.execute(sql, parameters).fetchall()
        except sqlite3.Error as error:
            raise DatabaseError(describe_error(error)) from error

    def table_info(self, table: str) -> list[sqlite3.Row]:
        if table not in REQUIRED_COLUMNS:
            raise DatabaseError(f"Неизвестная предметная таблица: {table}")
        return self.query(f"PRAGMA table_info({identifier(table)})")

    def primary_key(self, table: str) -> tuple[str, ...]:
        return tuple(
            row["name"]
            for row in sorted(self.table_info(table), key=lambda row: row["pk"])
            if row["pk"]
        )

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self.connection
        if connection.in_transaction:
            raise DatabaseError("Вложенная транзакция не поддерживается.")
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except BaseException as error:
            if connection.in_transaction:
                connection.rollback()
            if isinstance(error, sqlite3.Error):
                raise DatabaseError(describe_error(error)) from error
            raise
        else:
            self.revision += 1
