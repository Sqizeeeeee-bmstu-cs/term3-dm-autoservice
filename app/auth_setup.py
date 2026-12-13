"""Первый вход и создание учётных записей из терминала без паролей в аргументах."""

import argparse
import secrets
import sqlite3
import sys
from datetime import datetime
from getpass import getpass

from app.config import AppConfig, resolve_database
from app.data.database import Database, DatabaseError
from app.services.auth import AuthError, AuthService, password_hash


def create_demo_accounts(auth):
    """Явная учебная настройка: предметные таблицы и прочие аккаунты сохраняются."""
    database = auth.database
    admin = database.query(
        "SELECT admin_id FROM Administrator ORDER BY admin_id LIMIT 1"
    )[0][0]
    masters = database.query(
        "SELECT m.master_id FROM Master m LEFT JOIN Work_Order w ON w.master_id=m.master_id AND w.status IN ('в работе', 'ожидает запчасти') GROUP BY m.master_id ORDER BY COUNT(w.order_number) DESC, m.master_id LIMIT 2"
    )
    accounts = [("admin.demo", "AdminDemo2026!", "administrator", admin)]
    accounts += [
        (
            "master.demo" if i == 0 else "master2.demo",
            "MasterDemo2026!" if i == 0 else "MasterTwo2026!",
            "master",
            row[0],
        )
        for i, row in enumerate(masters)
    ]
    realm = auth._realm()
    if auth.accounts_file.exists():
        backup = auth.accounts_file.with_name(
            "accounts-before-demo-"
            + datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            + ".sqlite"
        )
        with (
            sqlite3.connect(auth.accounts_file) as source,
            sqlite3.connect(backup) as target,
        ):
            source.backup(target)
        backup.chmod(0o600)
    with auth._store() as connection:
        for login, password, role, employee in accounts:
            salt = secrets.token_bytes(32)
            name = auth._employee(role, employee)
            connection.execute(
                """INSERT INTO Account(realm,login,role,employee_id,employee_name,salt,password_hash)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(realm,login) DO UPDATE SET
                role=excluded.role,employee_id=excluded.employee_id,employee_name=excluded.employee_name,
                salt=excluded.salt,password_hash=excluded.password_hash,enabled=1""",
                (
                    realm,
                    login,
                    role,
                    employee,
                    name,
                    salt,
                    password_hash(password, salt),
                ),
            )
            print(f"{login} / {password} · {name}")
    return accounts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Настройка учётных записей автосервиса"
    )
    parser.add_argument("command", choices=["bootstrap", "add-user", "demo"])
    parser.add_argument("--db", default="db/autoservice.sqlite")
    args = parser.parse_args(argv)
    database = Database()
    try:
        database.connect(resolve_database(args.db))
        auth = AuthService(database, AppConfig().accounts_file)
        if args.command == "demo":
            create_demo_accounts(auth)
            return 0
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
