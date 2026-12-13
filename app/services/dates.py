"""Преобразование дат на границе GUI и хранилища."""

from datetime import datetime


def to_database(value: str, *, optional: bool = False) -> str | None:
    value = value.strip()
    if optional and not value:
        return None
    try:
        parsed = datetime.strptime(value, "%d.%m.%Y").date()
        if parsed.strftime("%d.%m.%Y") != value:
            raise ValueError
    except ValueError as error:
        raise ValueError("Укажите существующую дату в формате ДД.ММ.ГГГГ.") from error
    return parsed.isoformat()


def to_display(value: str | None) -> str:
    if not value:
        return ""
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        # Старые импортированные значения остаются видимыми для исправления.
        return value
