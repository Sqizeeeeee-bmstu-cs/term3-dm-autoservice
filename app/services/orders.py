"""Изменения заказа: повторная проверка прав и данных внутри ACID-транзакции."""

from dataclasses import dataclass

from app.data.database import Database
from app.data.repository import Repository
from app.services.auth import AuthService
from app.services.dates import to_database
from app.services.intake import positive_integer

REPAIR_STATUSES = ("в работе", "ожидает запчасти", "готов")
ACTIVE_STATUSES = REPAIR_STATUSES[:2]


@dataclass
class WriteOff:
    order_number: int
    article: str
    quantity: object
    completed: bool = False


class OrderService:
    def __init__(self, database: Database, auth: AuthService):
        self.database = database
        self.auth = auth

    def _current(self, number, permission, expected):
        self.auth.require(permission, order_number=number)
        current = dict(Repository(self.database).order(number))
        # Снимок всех полей самого заказа обнаруживает переназначение/выдачу другим окном.
        fields = self.database.table_info("Work_Order")
        if any(current[r["name"]] != expected.get(r["name"]) for r in fields):
            raise ValueError("Заказ изменился. Обновите карточку и повторите действие.")
        return current

    def assign(self, number, master_id, *, expected):
        master_id = positive_integer(master_id, "Мастер")
        with self.database.transaction() as con:
            row = self._current(number, "orders.assign", expected)
            if row["status"] not in REPAIR_STATUSES or row["end_date"] is not None:
                raise ValueError(
                    "Нельзя менять мастера выданного или отменённого заказа."
                )
            if not self.database.query(
                "SELECT 1 FROM Master WHERE master_id=?", (master_id,)
            ):
                raise ValueError("Мастер не найден.")
            con.execute(
                "UPDATE Work_Order SET master_id=? WHERE order_number=?",
                (master_id, number),
            )

    def change_planned_date(self, number, planned_date, *, expected):
        planned = to_database(planned_date)
        with self.database.transaction() as con:
            row = self._current(number, "orders.schedule", expected)
            if row["status"] not in REPAIR_STATUSES or row["end_date"] is not None:
                raise ValueError(
                    "Нельзя менять плановую дату выданного или отменённого заказа."
                )
            if planned < row["start_date"]:
                raise ValueError(
                    "Плановая готовность не может быть раньше даты приёма."
                )
            con.execute(
                "UPDATE Work_Order SET planned_date=? WHERE order_number=?",
                (planned, number),
            )

    def issue(self, number, end_date, *, expected):
        end = to_database(end_date)
        with self.database.transaction() as con:
            row = self._current(number, "orders.issue", expected)
            if row["status"] != "готов" or row["end_date"] is not None:
                raise ValueError("Выдать можно только готовый заказ.")
            if end < row["start_date"]:
                raise ValueError("Дата выдачи не может быть раньше приёма.")
            con.execute(
                "UPDATE Work_Order SET status='выдан',end_date=? WHERE order_number=?",
                (end, number),
            )
            con.execute(
                "INSERT INTO Status_Change(order_number,status) VALUES(?,'выдан')",
                (number,),
            )

    def change_status(self, number, status, *, expected):
        if status not in REPAIR_STATUSES:
            raise ValueError("Выберите статус ремонта из списка.")
        with self.database.transaction() as con:
            row = self._current(number, "repair.status", expected)
            if row["status"] not in REPAIR_STATUSES or row["end_date"] is not None:
                raise ValueError("Заказ закрыт; ремонт недоступен.")
            if row["status"] == status:
                raise ValueError("Этот статус уже установлен.")
            con.execute(
                "UPDATE Work_Order SET status=? WHERE order_number=?", (status, number)
            )
            con.execute(
                "INSERT INTO Status_Change(order_number,status) VALUES(?,?)",
                (number, status),
            )

    def write_off(self, request: WriteOff, *, expected):
        if request.completed:
            raise ValueError(
                "Это списание уже выполнено. Для новой позиции выберите запчасть заново."
            )
        quantity = positive_integer(request.quantity, "Количество")
        if not isinstance(request.article, str) or not request.article:
            raise ValueError("Выберите запчасть.")
        with self.database.transaction() as con:
            row = self._current(request.order_number, "repair.parts", expected)
            if row["status"] not in ACTIVE_STATUSES or row["end_date"] is not None:
                raise ValueError("Списание доступно только для незавершённого ремонта.")
            if not self.database.query(
                "SELECT 1 FROM Model_Part_Compatibility WHERE model_id=? AND article=?",
                (row["model_id"], request.article),
            ):
                raise ValueError("Запчасть несовместима с моделью автомобиля.")
            changed = con.execute(
                "UPDATE Part SET stock=stock-? WHERE article=? AND stock>=?",
                (quantity, request.article, quantity),
            ).rowcount
            if changed != 1:
                raise ValueError(
                    "Недостаточный остаток или запчасть удалена. Обновите каталог."
                )
            position = con.execute(
                "SELECT COALESCE(MAX(position_number),0)+1 FROM Part_Position WHERE order_number=?",
                (request.order_number,),
            ).fetchone()[0]
            con.execute(
                "INSERT INTO Part_Position(order_number,position_number,article,quantity) VALUES(?,?,?,?)",
                (request.order_number, position, request.article, quantity),
            )
        request.completed = True
        return position
