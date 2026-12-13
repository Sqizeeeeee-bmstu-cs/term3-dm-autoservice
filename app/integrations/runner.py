"""Запуск неизменённых io-скриптов с обязательными настройками SQLite."""

import math
import runpy
import sys
from pathlib import Path


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in {"import", "export"}:
        raise SystemExit("Нужна операция import или export.")
    try:
        from sqlalchemy import event
        from sqlalchemy.engine import Engine
    except ImportError as error:
        raise SystemExit(
            "Для обмена установите SQLAlchemy: python -m pip install -e ."
        ) from error

    @event.listens_for(Engine, "connect")
    def configure(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA synchronous=FULL")
        cursor.execute("PRAGMA read_uncommitted=OFF")
        cursor.execute("PRAGMA busy_timeout=3000")
        journal = cursor.execute("PRAGMA journal_mode").fetchone()[0]
        if journal.lower() not in {"delete", "truncate", "persist", "wal"}:
            raise ValueError("Для обмена нужен дисковый журнал SQLite.")
        cursor.close()

    @event.listens_for(Engine, "before_cursor_execute")
    def finite_values(_connection, _cursor, _statement, parameters, _context, many):
        # CSV-импортёр приводит числа, но float('inf') допустим в Python/SQLite.
        # Не менять io/: проверять связанные параметры перед выполнением SQL.
        batches = parameters if many else (parameters,)
        for batch in batches:
            values = batch.values() if isinstance(batch, dict) else batch
            if any(
                isinstance(value, float) and not math.isfinite(value)
                for value in values
            ):
                raise ValueError("В файле есть бесконечное число или NaN.")

    script = Path(__file__).resolve().parents[2] / "io" / f"{sys.argv[1]}.py"
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
