"""Одиночный SQL в отдельном соединении с ограничением времени и результата."""

import re
import sqlite3
import time
from dataclasses import dataclass

from app.data.database import Database, DatabaseError


@dataclass(frozen=True)
class SQLResult:
    columns: tuple
    rows: tuple
    changed: int
    truncated: bool


DENIED = {
    getattr(sqlite3, name)
    for name in (
        "SQLITE_ATTACH",
        "SQLITE_DETACH",
        "SQLITE_PRAGMA",
        "SQLITE_TRANSACTION",
        "SQLITE_SAVEPOINT",
        "SQLITE_CREATE_INDEX",
        "SQLITE_CREATE_TABLE",
        "SQLITE_CREATE_TEMP_INDEX",
        "SQLITE_CREATE_TEMP_TABLE",
        "SQLITE_CREATE_TEMP_TRIGGER",
        "SQLITE_CREATE_TEMP_VIEW",
        "SQLITE_CREATE_TRIGGER",
        "SQLITE_CREATE_VIEW",
        "SQLITE_DROP_INDEX",
        "SQLITE_DROP_TABLE",
        "SQLITE_DROP_TEMP_INDEX",
        "SQLITE_DROP_TEMP_TABLE",
        "SQLITE_DROP_TEMP_TRIGGER",
        "SQLITE_DROP_TEMP_VIEW",
        "SQLITE_DROP_TRIGGER",
        "SQLITE_DROP_VIEW",
        "SQLITE_ALTER_TABLE",
        "SQLITE_REINDEX",
        "SQLITE_ANALYZE",
        "SQLITE_CREATE_VTABLE",
        "SQLITE_DROP_VTABLE",
    )
}


class SQLService:
    """Проверить сессию в её потоке и передать исполнителю только путь/текст."""

    def __init__(self, database, auth):
        self.database, self.auth = database, auth

    def prepare(self, sql):
        self.auth.require("sql.execute")
        path = self.database.path
        return lambda cancel: execute_sql(path, sql, cancel)

    def table_names(self):
        self.auth.require("sql.execute")
        return tuple(
            row["name"]
            for row in self.database.query(
                "SELECT name FROM sqlite_schema WHERE type='table' AND substr(name, 1, 7) <> 'sqlite_' ORDER BY name COLLATE NOCASE"
            )
        )


def execute_sql(path, sql, cancel, *, seconds=5, row_limit=1000):
    if not sql.strip():
        raise ValueError("Введите SQL-запрос.")
    db = Database()
    db.connect(path)
    db.connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024 * 1024)
    db.connection.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 100000)
    started = time.monotonic()

    def progress():
        return int(cancel.is_set() or time.monotonic() - started > seconds)

    def authorize(action, arg1, arg2, _database, _source):
        if action in DENIED or (
            action == sqlite3.SQLITE_FUNCTION
            and str(arg2).lower() in {"load_extension", "writefile", "readfile"}
        ):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    try:
        db.connection.set_progress_handler(progress, 1000)
        with db.transaction() as con:
            if cancel.is_set():
                raise ValueError("SQL отменён до выполнения.")
            con.set_authorizer(authorize)
            try:
                cursor = con.execute(sql)
                columns = (
                    tuple(c[0] for c in cursor.description)
                    if cursor.description
                    else ()
                )
                rows, size, truncated = [], 0, False
                if columns:
                    while (row := cursor.fetchone()) is not None:
                        size += sum(len(str(value).encode("utf-8")) for value in row)
                        if len(rows) >= row_limit or size > 2 * 1024 * 1024:
                            truncated = True
                            break
                        rows.append(tuple(row))
                changed = con.total_changes
                cursor.close()
                if cancel.is_set() or time.monotonic() - started > seconds:
                    raise ValueError(
                        "SQL отменён или превышен лимит времени. Изменения отменены."
                    )
            finally:
                con.set_authorizer(None)
            # Запросы не могут отключить ограничения/журнал и вручную выполнить commit.
            if db.query("PRAGMA foreign_key_check"):
                raise ValueError("SQL нарушает внешние ключи; изменения отменены.")
        return SQLResult(
            columns,
            tuple(tuple(r) for r in rows[:row_limit]),
            changed,
            truncated,
        )
    except (DatabaseError, sqlite3.Error) as error:
        if cancel.is_set() or time.monotonic() - started > seconds:
            raise ValueError(
                "SQL отменён или превышен лимит времени. Изменения отменены."
            ) from error
        raise ValueError(str(error)) from error
    finally:
        db.close()


QUERY_TITLES = (
    "Все услуги",
    "Прайс услуг",
    "Администраторы по фамилии",
    "Мастера: LIMIT и OFFSET",
    "Услуги от 2000 до 3000",
    "Автомобили BMW/AUDI",
    "Услуги: замена",
    "Администраторы без отчества",
    "Статистика прайса",
    "Заказы по мастерам",
    "Автомобили и владельцы",
    "Марки автомобилей",
    "Клиенты с заказами",
    "Ценовые категории запчастей",
    "Незавершённые заказы",
    "Группа запчастей с наибольшей средней ценой",
)


def prepared_queries(path):
    text = path.read_text(encoding="utf-8")
    blocks = [b.strip() for b in re.split(r"(?m)^--\s*\d+[^\n]*\n", text) if b.strip()]
    return tuple(
        (
            f"{index + 1}. {QUERY_TITLES[index] if index < len(QUERY_TITLES) else 'Запрос'}",
            sql,
        )
        for index, sql in enumerate(blocks)
    )
