"""Чтение связанных предметных данных; здесь нет зависимости от Tkinter."""

import sqlite3

from app.data.database import Database, DatabaseError, identifier

ORDER_SELECT = """
SELECT w.*, a.gos_number, a.client_id, a.model_id,
       m.brand || ' ' || m.model_name AS automobile,
       c.last_name || ' ' || c.first_name AS client_name,
       ma.last_name || ' ' || ma.first_name AS master_name,
       ad.last_name || ' ' || ad.first_name AS admin_name
FROM Work_Order w
JOIN Automobile a ON a.vin = w.vin
JOIN Model m ON m.model_id = a.model_id
JOIN Client c ON c.client_id = a.client_id
JOIN Master ma ON ma.master_id = w.master_id
JOIN Administrator ad ON ad.admin_id = w.admin_id
"""


class Repository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def order_count(self, master_id: int | None = None) -> int:
        sql = "SELECT COUNT(*) FROM Work_Order"
        parameters = ()
        if master_id is not None:
            sql += " WHERE master_id = ?"
            parameters = (master_id,)
        return self.database.query(sql, parameters)[0][0]

    def records(self, table: str) -> list[sqlite3.Row]:
        self.database.table_info(table)  # проверка имени по разрешённому списку
        key = self.database.primary_key(table)
        order = ", ".join(identifier(column) for column in key)
        return self.database.query(
            f"SELECT * FROM {identifier(table)}"
            + (f" ORDER BY {order}" if order else "")
        )

    def orders(
        self,
        *,
        master_id: int | None = None,
        status: str | None = None,
        search: str = "",
        newest_first: bool = True,
    ) -> list[sqlite3.Row]:
        conditions, parameters = [], []
        if master_id is not None:
            conditions.append("w.master_id = ?")
            parameters.append(master_id)
        if status:
            conditions.append("w.status = ?")
            parameters.append(status)
        if search.strip():
            # Поиск в Python поддерживает регистронезависимую кириллицу.
            needle = search.strip().casefold()
        else:
            needle = ""
        sql = ORDER_SELECT
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        direction = "DESC" if newest_first else "ASC"
        sql += f" ORDER BY w.start_date {direction}, w.order_number {direction}"
        rows = self.database.query(sql, parameters)
        if needle:
            fields = ("order_number", "automobile", "gos_number", "client_name")
            rows = [
                r for r in rows if any(needle in str(r[k]).casefold() for k in fields)
            ]
        return rows

    def order(self, number: int) -> sqlite3.Row:
        rows = self.database.query(
            ORDER_SELECT + " WHERE w.order_number = ?", (number,)
        )
        if not rows:
            raise DatabaseError(f"Заказ № {number} не найден. Обновите список.")
        return rows[0]

    def automobiles(self) -> list[sqlite3.Row]:
        return self.database.query("""
            SELECT a.*, m.brand, m.model_name,
                   c.last_name || ' ' || c.first_name AS owner_name
            FROM Automobile a JOIN Model m USING(model_id)
            JOIN Client c USING(client_id) ORDER BY m.brand, m.model_name, a.gos_number
        """)

    def clients(self) -> list[sqlite3.Row]:
        return self.database.query("""
            SELECT c.*, (SELECT group_concat(phone, ', ') FROM
                (SELECT phone FROM Client_Phone p WHERE p.client_id = c.client_id
                 ORDER BY phone)) AS phones
            FROM Client c ORDER BY c.last_name, c.first_name, c.client_id
        """)

    def compatible_parts(self, model_id: int) -> list[sqlite3.Row]:
        return self.database.query(
            """
            SELECT p.* FROM Part p JOIN Model_Part_Compatibility c USING(article)
            WHERE c.model_id = ? ORDER BY p.name, p.article
        """,
            (model_id,),
        )

    def order_services(self, number: int) -> list[sqlite3.Row]:
        return self.database.query(
            """
            SELECT os.*, s.name, s.price, s.price * os.quantity AS total
            FROM Order_Service os JOIN Service s USING(service_id)
            WHERE os.order_number = ? ORDER BY s.name, os.service_id
        """,
            (number,),
        )

    def order_parts(self, number: int) -> list[sqlite3.Row]:
        return self.database.query(
            """
            SELECT pp.*, p.name, p.price, p.price * pp.quantity AS total
            FROM Part_Position pp JOIN Part p USING(article)
            WHERE pp.order_number = ? ORDER BY pp.position_number
        """,
            (number,),
        )

    def status_history(self, number: int) -> list[sqlite3.Row]:
        return self.database.query(
            """
            SELECT * FROM Status_Change WHERE order_number = ?
            ORDER BY changed_at, change_id
        """,
            (number,),
        )
