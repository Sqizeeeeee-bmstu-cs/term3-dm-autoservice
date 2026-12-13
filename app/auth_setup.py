"""Первый вход и создание учётных записей из терминала без паролей в аргументах."""

import argparse
import sys
from getpass import getpass

from app.config import AppConfig, resolve_database
from app.data.database import Database, DatabaseError
from app.services.auth import AuthError, AuthService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Настройка учётных записей автосервиса"
    )
    parser.add_argument("command", choices=["bootstrap", "add-user"])
    parser.add_argument("--db", default="db/autoservice.sqlite")
    args = parser.parse_args(argv)
    database = Database()
    try:
        database.connect(resolve_database(args.db))
        auth = AuthService(database, AppConfig().accounts_file)
        if args.command == "add-user":
            auth.login(
                input("Логин администратора: "), getpass("Пароль администратора: ")
            )
            auth.require("accounts.manage")
            role = input("Роль нового пользователя (administrator/master): ").strip()
        else:
            role = "administrator"
        # ФИО и ID помогают выбрать существующего сотрудника без изменения БД.
        table, key = (
            ("Administrator", "admin_id")
            if role == "administrator"
            else ("Master", "master_id")
        )
        if role not in ("administrator", "master"):
            raise AuthError("Укажите administrator или master.")
        for row in database.query(f"SELECT * FROM {table} ORDER BY {key}"):
            print(
                row[key], row["last_name"], row["first_name"], row["middle_name"] or ""
            )
        employee_id = int(input("ID сотрудника: "))
        login = input("Новый логин: ")
        password = getpass("Новый пароль (не менее 10 символов): ")
        if password != getpass("Повторите пароль: "):
            raise AuthError("Пароли не совпадают.")
        if args.command == "bootstrap":
            auth.bootstrap(login, password, employee_id)
        else:
            auth.create_account(login, password, role, employee_id)
        print("Учётная запись создана. Используйте её для входа в приложение.")
        return 0
    except (AuthError, DatabaseError, ValueError, EOFError) as error:
        print(f"Настройка не завершена: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nНастройка отменена.", file=sys.stderr)
        return 1
    finally:
        database.close()


if __name__ == "__main__":
    raise SystemExit(main())
