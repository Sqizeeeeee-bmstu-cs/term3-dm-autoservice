r"""Загружает данные из CSV или JSON в таблицу SQLite (через SQLAlchemy).

Примеры (из любого места):
    python io/import.py --file data/model.csv
    python io/import.py --file data/model.csv --delimiter ',' --legacy-empty-null
    python io/import.py --file data/client.json
    python io/import.py --file data/part.csv --table Part
    python io/import.py --file data/model.csv --db db/autoservice.sqlite

Разделитель CSV по умолчанию — точка с запятой (;).
В новом CSV \N означает NULL, пустое поле — пустую строку; начальная
обратная косая черта текста удваивается. Для старых CSV из генераторов
нужен --legacy-empty-null: пустое поле = NULL, текст читается без декодирования.
"""
import argparse
import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

from csv_values import decode_csv_value
from sqlalchemy import (
    Float,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    event,
    inspect,
)
from sqlalchemy.engine import Engine
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "db" / "autoservice.sqlite"


@event.listens_for(Engine, "connect")
def _enable_foreign_keys(dbapi_connection, _record):
    # PRAGMA действует только на текущее соединение, поэтому включаем на каждом
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()


def resolve_path(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else Path.cwd() / path


def read_csv(path: Path, delimiter: str = ";", legacy_empty_null: bool = False):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=delimiter, strict=True)
        headers = reader.fieldnames
        if not headers:
            raise ValueError("CSV не содержит заголовка")
        empty = [i for i, name in enumerate(headers, start=1) if not name.strip()]
        if empty:
            raise ValueError(f"пустые названия столбцов CSV в позициях: {empty}")
        duplicates = [name for name, count in Counter(headers).items() if count > 1]
        if duplicates:
            raise ValueError(f"повторяющиеся названия столбцов CSV: {duplicates}")
        rows = []
        for row in reader:
            if None in row:
                raise ValueError(
                    f"строка CSV, заканчивающаяся на строке {reader.line_num}: "
                    f"полей больше, чем в заголовке ({len(headers)}). "
                    "Проверьте разделитель и кавычки"
                )
            missing = [name for name, value in row.items() if value is None]
            if missing:
                raise ValueError(
                    f"строка CSV, заканчивающаяся на строке {reader.line_num}: "
                    f"полей меньше, чем в заголовке; отсутствуют: {missing}"
                )
            rows.append(row)
    return [
        {k: decode_csv_value(v, legacy_empty_null) for k, v in row.items()}
        for row in rows
    ]


def read_json(path: Path):
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise ValueError("JSON должен быть массивом объектов [{...}, {...}]")
    return data


def find_table_name(engine, name: str) -> str:
    tables = inspect(engine).get_table_names()
    for t in tables:
        if t.lower() == name.lower():
            return t
    raise ValueError(f"таблица '{name}' не найдена. Есть: {', '.join(tables)}")


def required_columns(table: Table) -> list[str]:
    return [
        col.name for col in table.columns
        if not col.nullable
        and col.default is None
        and col.server_default is None
        and col.computed is None
        and col is not table.autoincrement_column
    ]


def validate_json_row(table: Table, row: dict, number: int):
    location = f"объект JSON №{number}"
    unknown = [name for name in row if name not in table.c]
    if unknown:
        raise ValueError(f"{location}: неизвестные поля таблицы {table.name}: {unknown}")
    missing = [name for name in required_columns(table) if name not in row]
    if missing:
        raise ValueError(f"{location}: отсутствуют обязательные поля: {missing}")
    for name, value in row.items():
        col = table.c[name]
        if value is None:
            if not col.nullable and col is not table.autoincrement_column:
                raise ValueError(f"{location}: поле {name} не допускает null")
            continue
        expected = None
        if isinstance(col.type, Integer) and type(value) is not int:
            expected = "целое число"
        elif isinstance(col.type, Float):
            if type(value) not in (int, float):
                expected = "число"
            elif type(value) is float and not math.isfinite(value):
                expected = "конечное число"
        elif isinstance(col.type, String) and not isinstance(value, str):
            expected = "строка"
        if expected:
            raise ValueError(f"{location}: поле {name}: ожидается {expected}, получено {value!r}")


def coerce(table: Table, row: dict, line: int) -> dict:
    """Приводит значения из файла к типам столбцов (CSV отдаёт всё строками)."""
    out = {}
    for col_name, value in row.items():
        col_type = table.c[col_name].type
        if value is not None and isinstance(col_type, (Integer, Float)):
            py_type = int if isinstance(col_type, Integer) else float
            try:
                value = py_type(value)
            except (TypeError, ValueError):
                raise ValueError(
                    f"строка {line}: значение {value!r} в столбце {col_name} "
                    f"не подходит под тип {py_type.__name__}"
                )
        out[col_name] = value
    return out


def main():
    parser = argparse.ArgumentParser(description="Импорт CSV/JSON в SQLite")
    parser.add_argument("--file", required=True, help="путь к .csv или .json")
    parser.add_argument("--table", help="имя таблицы (по умолчанию из имени файла)")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="путь к файлу БД")
    parser.add_argument(
        "--delimiter", choices=[";", ","], default=";",
        help="разделитель CSV: ';' (по умолчанию) или ','; для JSON не используется",
    )
    parser.add_argument(
        "--legacy-empty-null", action="store_true",
        help="старый CSV: пустое поле означает NULL, обратные косые черты не декодируются",
    )
    parser.add_argument(
        "--skip-duplicates", action="store_true",
        help="пропускать строки с конфликтом первичного или уникального ключа",
    )
    args = parser.parse_args()

    file_path = resolve_path(args.file)
    db_path = resolve_path(args.db)

    if not file_path.exists():
        sys.exit(f"Ошибка: файл не найден: {file_path}")
    if not db_path.exists():
        sys.exit(f"Ошибка: база не найдена: {db_path}")

    ext = file_path.suffix.lower()
    try:
        if ext == ".csv":
            rows = read_csv(file_path, delimiter=args.delimiter,
                            legacy_empty_null=args.legacy_empty_null)
        elif ext == ".json":
            rows = read_json(file_path)
        else:
            sys.exit(f"Ошибка: неподдерживаемый формат '{ext}' (нужен .csv или .json)")
    except (ValueError, csv.Error, UnicodeDecodeError) as e:
        sys.exit(f"Ошибка чтения файла: {e}")

    if not rows:
        sys.exit("Файл не содержит данных")

    engine = create_engine(f"sqlite:///{db_path}")
    try:
        table_name = find_table_name(engine, args.table or file_path.stem)
        table = Table(table_name, MetaData(), autoload_with=engine)

        file_cols = list(rows[0].keys())
        unknown = [c for c in file_cols if c not in table.c]
        if unknown and ext == ".csv":
            delimiter_hint = (
                f" Проверьте разделитель CSV: выбран {args.delimiter!r}. "
                "Укажите --delimiter ';' или --delimiter ','."
                if ext == ".csv" else ""
            )
            raise ValueError(
                f"в файле есть столбцы, которых нет в таблице {table_name}: {unknown}. "
                f"Столбцы таблицы: {list(table.c.keys())}.{delimiter_hint}"
            )

        if ext == ".csv":
            missing_required = [
                name for name in required_columns(table) if name not in file_cols
            ]
            if missing_required:
                raise ValueError(
                    f"в заголовке CSV отсутствуют обязательные столбцы "
                    f"таблицы {table_name}: {missing_required}"
                )

        statement = table.insert()
        if args.skip_duplicates:
            statement = insert(table).on_conflict_do_nothing()
        added = 0
        # engine.begin(): одна транзакция, commit при успехе, rollback при исключении
        with engine.begin() as conn:
            for i, row in enumerate(rows, start=1):
                if ext == ".json":
                    validate_json_row(table, row, i)
                    values = row
                else:
                    values = coerce(table, row, i)
                try:
                    added += conn.execute(statement.values(**values)).rowcount
                except IntegrityError as e:
                    if "FOREIGN KEY" in str(e.orig):
                        raise ValueError(
                            f"строка {i}: отсутствует связанная запись. "
                            "Сначала загрузите родительскую таблицу."
                        ) from e
                    raise ValueError(f"строка {i}: {e.orig}") from e

        if args.skip_duplicates:
            print(
                f"{file_path.name} → {table_name}. Добавлено: {added}. "
                f"Пропущено по совпадению ключа: {len(rows) - added}."
            )
        else:
            print(f"Загружено {added} строк в таблицу {table_name} из {file_path.name}")
    except (ValueError, SQLAlchemyError) as e:
        print(f"Ошибка, загрузка отменена (откат): {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
