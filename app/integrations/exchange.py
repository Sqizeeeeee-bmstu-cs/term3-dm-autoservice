"""Ограниченный предпросмотр и subprocess-адаптер существующих io-скриптов."""

import csv
import io
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from app.config import PROJECT_ROOT
from app.data.database import REQUIRED_COLUMNS


def validate_options(table, path, fmt, delimiter):
    if table not in REQUIRED_COLUMNS:
        raise ValueError("Выберите предметную таблицу.")
    if fmt not in {"csv", "json"} or path.suffix.lower() != "." + fmt:
        raise ValueError("Расширение файла должно соответствовать выбранному CSV/JSON.")
    if delimiter not in {";", ","}:
        raise ValueError("Выберите разделитель CSV: ; или ,.")


def preview(
    path, table, fmt, delimiter, legacy, cancel, *, max_bytes=2 * 1024 * 1024, limit=50
):
    validate_options(table, path, fmt, delimiter)
    with path.open("rb") as stream:
        content = stream.read(max_bytes + 1)
    if cancel.is_set():
        raise ValueError("Предпросмотр отменён.")
    if len(content) > max_bytes:
        return (
            (),
            (),
            "Файл больше 2 МиБ: предпросмотр пропущен. При импорте скрипт проверит весь файл.",
        )
    text = content.decode("utf-8-sig")
    if fmt == "json":
        rows = json.loads(text)
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ValueError("JSON должен быть массивом объектов.")
        columns = tuple(dict.fromkeys(k for row in rows for k in row))
    else:
        reader = csv.DictReader(
            io.StringIO(text, newline=""), delimiter=delimiter, strict=True
        )
        columns = tuple(reader.fieldnames or ())
        if (
            not columns
            or any(not name.strip() for name in columns)
            or any(v > 1 for v in Counter(columns).values())
        ):
            raise ValueError("В CSV нужны непустые уникальные заголовки.")
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("Число полей CSV не совпадает с заголовком.")

            def decode(value):
                if legacy:
                    return None if value == "" else value
                if value == "\\N":
                    return None
                return value[1:] if value.startswith("\\\\") else value

            rows.append({k: decode(v) for k, v in row.items()})
    unknown = set(columns) - set(REQUIRED_COLUMNS[table].split())
    # Миграция может добавлять category: реальные колонки проверяет сам импортёр.
    if unknown - {"category"}:
        raise ValueError(
            "Поля не принадлежат выбранной таблице: " + ", ".join(sorted(unknown))
        )
    display = tuple(
        {k: ("NULL" if row.get(k) is None else row[k]) for k in columns}
        for row in rows[:limit]
    )
    return (
        columns,
        display,
        f"Предпросмотр: {min(limit, len(rows))} из {len(rows)} строк. Проверка типов и связей — при импорте.",
    )


def run_script(
    operation,
    database,
    table,
    path,
    fmt,
    delimiter,
    legacy,
    cancel,
    *,
    overwrite=False,
    timeout=120,
):
    database, path = Path(database).resolve(), Path(path).expanduser().resolve()
    validate_options(table, path, fmt, delimiter)
    if operation not in {"import", "export"}:
        raise ValueError("Неизвестная операция обмена.")
    if not database.is_file():
        raise ValueError("Файл базы данных недоступен.")
    if path == database:
        raise ValueError("Файл обмена не может совпадать с базой данных.")
    staged = None
    if operation == "export":
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and not overwrite:
            raise ValueError("Файл уже существует. Подтвердите перезапись.")
        handle, name = tempfile.mkstemp(
            prefix=".autoservice-", suffix="." + fmt, dir=path.parent
        )
        os.close(handle)
        staged = Path(name)
    elif not path.is_file():
        raise ValueError("Файл импорта не найден.")
    target = staged or path
    arguments = [
        sys.executable,
        "-m",
        "app.integrations.runner",
        operation,
        "--db",
        str(database),
        "--table",
        table,
        "--file",
        str(target),
        "--delimiter",
        delimiter,
    ]
    if operation == "export":
        arguments.extend(["--format", fmt])
    elif legacy and fmt == "csv":
        arguments.append("--legacy-empty-null")
    process = None
    started = time.monotonic()
    try:
        if cancel.is_set():
            raise ValueError("Операция отменена до запуска.")
        process = subprocess.Popen(
            arguments,
            cwd=PROJECT_ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        while True:
            try:
                stdout, stderr = process.communicate(timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                if cancel.is_set() or time.monotonic() - started > timeout:
                    # Сначала проверить, не успел ли процесс штатно завершиться.
                    if process.poll() is not None:
                        stdout, stderr = process.communicate()
                        break
                    process.terminate()
                    try:
                        process.communicate(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate()
                    raise ValueError(
                        "Операция прервана. Незавершённая транзакция откатится. Если импорт уже успел выполнить commit, данные сохранены; проверьте таблицу перед повтором."
                    ) from None
        if process.returncode:
            detail = (stderr or stdout).strip()[-4000:]
            if "No module named 'sqlalchemy'" in detail:
                detail = "Установите SQLAlchemy: python -m pip install -e ."
            raise ValueError(
                detail or f"Скрипт завершился с кодом {process.returncode}."
            )
        if staged:
            if path.exists() and not overwrite:
                raise ValueError(
                    "Файл назначения появился во время экспорта. Подтвердите перезапись."
                )
            with staged.open("rb") as stream:
                os.fsync(stream.fileno())
            if overwrite:
                os.replace(staged, path)
            else:
                # link не перезапишет файл, созданный другим процессом после проверки.
                os.link(staged, path)
                staged.unlink()
            return f"Экспорт завершён: {path}\n" + stdout.strip().replace(
                str(staged), str(path)
            )
        return stdout.strip()
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.communicate()
        if staged is not None:
            staged.unlink(missing_ok=True)
