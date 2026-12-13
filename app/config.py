"""Пути проекта, не зависящие от текущего рабочего каталога."""

from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
APP_TITLE = "Автосервис"


@dataclass(frozen=True)
class AppConfig:
    """Общие настройки; подключение к БД создаётся отдельно."""

    database: Path = PROJECT_ROOT / "db" / "autoservice.sqlite"
    import_directory: Path = PROJECT_ROOT / "data_import"
    export_directory: Path = PROJECT_ROOT / "data_export"
    scripts_directory: Path = PROJECT_ROOT / "io"
    queries_file: Path = PROJECT_ROOT / "lab2" / "querries.sql"
    accounts_file: Path = PROJECT_ROOT / ".local" / "accounts.sqlite"


def resolve_database(value: str) -> Path:
    """Относительный --db отсчитывается от корня проекта."""
    path = Path(value).expanduser()
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()
