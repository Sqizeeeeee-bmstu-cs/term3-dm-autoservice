"""Запуск: python -m app или autoservice после editable-установки."""

import argparse
import logging
import sys

from app.config import AppConfig, resolve_database


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Рабочее место автосервиса")
    parser.add_argument(
        "--db",
        default="db/autoservice.sqlite",
        help="файл БД; относительный путь считается от корня проекта",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    config = AppConfig(database=resolve_database(args.db))

    # Отложенный импорт позволяет использовать --help даже без установленного Tk.
    try:
        from tkinter import TclError

        from app.ui.application import Application
    except ImportError as error:
        print(f"Не удалось загрузить Tkinter: {error}", file=sys.stderr)
        return 1

    try:
        application = Application(config)
        application.mainloop()
    except TclError:
        logging.exception("Не удалось запустить графический интерфейс Tkinter")
        return 1
    except Exception:
        logging.exception("Не удалось запустить приложение")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
