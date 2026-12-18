"""Приёмка: несохранённый черновик, расчёт прайса и атомарное создание заказа."""

import math
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.data.database import Database
from app.data.repository import Repository
from app.services.auth import AuthService
from app.services.dates import to_database


def positive_integer(value, title: str) -> int:
    if (
        isinstance(value, str)
        and value.isascii()
        and value.isdigit()
        and len(value) <= 19
    ):
        value = int(value)
    if type(value) is not int or not 1 <= value <= 2**63 - 1:
        raise ValueError(f"{title}: укажите целое число больше нуля.")
    return value


def money(value) -> Decimal:
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result < 0:
            raise InvalidOperation
        return result.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as error:
        raise ValueError("В прайсе некорректная цена. Исправьте справочник.") from error


@dataclass
class OrderDraft:
    client_id: int | None = None
    vin: str | None = None
    master_id: int | None = None
    start_date: str = field(default_factory=lambda: date.today().strftime("%d.%m.%Y"))
    planned_date: str = ""
    malfunction: str = ""
    services: dict[int, int] = field(default_factory=dict)
    parts: dict[str, int] = field(default_factory=dict)
    created_order: int | None = None


@dataclass(frozen=True)
class OrderRequest:
    client_id: int
    vin: str
    master_id: int
    admin_id: int
    start_date: str
    planned_date: str | None
    malfunction: str
    services: tuple[tuple[int, int], ...]
    parts: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class QuotedLine:
    kind: str
    key: int | str
    name: str
    quantity: int
    price: Decimal

    @property
    def total(self) -> Decimal:
        return self.price * self.quantity


@dataclass(frozen=True)
class OrderQuote:
    request: OrderRequest
    lines: tuple[QuotedLine, ...]

    @property
    def total(self) -> Decimal:
        return sum((line.total for line in self.lines), Decimal("0.00"))


class IntakeService:
    def __init__(self, database: Database, auth: AuthService):
        self.database = database
        self.auth = auth

    def lookups(self) -> dict:
        self.auth.require("orders.create")
        repository = Repository(self.database)
        client_phones = {}
        for row in self.database.query(
            "SELECT client_id, phone FROM Client_Phone ORDER BY client_id, phone"
        ):
            client_phones.setdefault(row["client_id"], []).append(row["phone"])
        return {
            "clients": [dict(r) for r in repository.clients()],
            "client_phones": client_phones,
            "automobiles": [dict(r) for r in repository.automobiles()],
            "masters": [dict(r) for r in repository.records("Master")],
            "services": [dict(r) for r in repository.records("Service")],
            "parts": [dict(r) for r in repository.records("Part")],
            "compatibility": {
                (r["model_id"], r["article"])
                for r in repository.records("Model_Part_Compatibility")
            },
        }

    def set_line(self, draft: OrderDraft, kind: str, key, quantity) -> None:
        self.auth.require("orders.create")
        if draft.created_order is not None:
            raise ValueError("Заказ уже сохранён. Откройте новую приёмку.")
        quantity = positive_integer(quantity, "Количество")
        if kind == "service":
            key = positive_integer(key, "Услуга")
            if not self.database.query(
                "SELECT 1 FROM Service WHERE service_id=?", (key,)
            ):
                raise ValueError("Услуга не найдена. Обновите справочник.")
            draft.services[key] = quantity
        elif kind == "part":
            if not isinstance(key, str) or not key:
                raise ValueError("Выберите запчасть.")
            rows = self.database.query(
                """
                SELECT p.stock FROM Part p JOIN Model_Part_Compatibility c USING(article)
                JOIN Automobile a ON a.model_id=c.model_id
                WHERE a.vin=? AND p.article=?
            """,
                (draft.vin, key),
            )
            if not rows:
                raise ValueError(
                    "Запчасть отсутствует или несовместима с выбранным автомобилем."
                )
            if rows[0]["stock"] < quantity:
                raise ValueError("На складе недостаточно запчастей.")
            draft.parts[key] = quantity
        else:
            raise ValueError("Неизвестный тип позиции.")

    def _request(self, draft: OrderDraft) -> OrderRequest:
        session = self.auth.require("orders.create")
        if draft.created_order is not None:
            raise ValueError(
                f"Черновик уже сохранён как заказ № {draft.created_order}."
            )
        client = positive_integer(draft.client_id, "Клиент")
        master = positive_integer(draft.master_id, "Мастер")
        if not isinstance(draft.vin, str) or not draft.vin:
            raise ValueError("Выберите автомобиль.")
        if not isinstance(draft.malfunction, str) or not draft.malfunction.strip():
            raise ValueError("Укажите описание неисправности.")
        malfunction = draft.malfunction.strip()
        if len(malfunction) > 4000 or "\x00" in malfunction:
            raise ValueError("Описание неисправности: до 4000 символов.")
        start = to_database(draft.start_date)
        planned = to_database(draft.planned_date, optional=True)
        if planned is not None and planned < start:
            raise ValueError("Плановая готовность не может быть раньше даты приёма.")
        services = tuple(
            sorted(
                (positive_integer(key, "Услуга"), positive_integer(q, "Количество"))
                for key, q in draft.services.items()
            )
        )
        for key in draft.parts:
            if not isinstance(key, str) or not key:
                raise ValueError("Некорректный артикул запчасти.")
        parts = tuple(
            sorted(
                (key, positive_integer(q, "Количество"))
                for key, q in draft.parts.items()
            )
        )
        return OrderRequest(
            client,
            draft.vin,
            master,
            session.employee_id,
            start,
            planned,
            malfunction,
            services,
            parts,
        )

    def _quote(self, request: OrderRequest) -> OrderQuote:
        rows = self.database.query(
            "SELECT client_id,model_id FROM Automobile WHERE vin=?", (request.vin,)
        )
        if not rows or rows[0]["client_id"] != request.client_id:
            raise ValueError(
                "Автомобиль не найден или принадлежит другому клиенту. Обновите данные."
            )
        if not self.database.query(
            "SELECT 1 FROM Client WHERE client_id=?", (request.client_id,)
        ):
            raise ValueError("Клиент удалён. Обновите данные.")
        if not self.database.query(
            "SELECT 1 FROM Master WHERE master_id=?", (request.master_id,)
        ):
            raise ValueError("Мастер удалён. Выберите другого мастера.")
        model_id = rows[0]["model_id"]
        lines = []
        for key, quantity in request.services:
            services = self.database.query(
                "SELECT name,price FROM Service WHERE service_id=?", (key,)
            )
            if not services:
                raise ValueError("Услуга удалена из прайса. Обновите позиции заказа.")
            lines.append(
                QuotedLine(
                    "service",
                    key,
                    services[0]["name"],
                    quantity,
                    money(services[0]["price"]),
                )
            )
        for key, quantity in request.parts:
            parts = self.database.query(
                "SELECT name,price,stock FROM Part WHERE article=?", (key,)
            )
            if not parts or not self.database.query(
                "SELECT 1 FROM Model_Part_Compatibility WHERE model_id=? AND article=?",
                (model_id, key),
            ):
                raise ValueError(
                    f"Запчасть {key} удалена или несовместима с автомобилем."
                )
            if parts[0]["stock"] < quantity:
                raise ValueError(
                    f"Запчасть {key}: доступно {parts[0]['stock']}, требуется {quantity}."
                )
            lines.append(
                QuotedLine(
                    "part", key, parts[0]["name"], quantity, money(parts[0]["price"])
                )
            )
        quote = OrderQuote(request, tuple(lines))
        if not math.isfinite(float(quote.total)):
            raise ValueError("Слишком большая стоимость заказа.")
        return quote

    def quote(self, draft: OrderDraft) -> OrderQuote:
        """Предварительная оценка; перед записью всё проверяется повторно под блокировкой."""
        return self._quote(self._request(draft))

    def create(self, draft: OrderDraft, *, expected_quote: OrderQuote) -> int:
        if not isinstance(expected_quote, OrderQuote):
            raise ValueError("Перед сохранением рассчитайте стоимость заказа.")
        # A: единый commit/rollback. I: блокировка писателя до проверки остатков.
        # C: проверки предметных связей + ограничения SQLite и foreign_keys.
        # D: Database.connect включает synchronous=FULL и проверяет журнал.
        with self.database.transaction() as connection:
            request = self._request(draft)
            current = self._quote(request)
            if current != expected_quote:
                raise ValueError(
                    "Черновик или прайс изменились. Проверьте стоимость и повторите сохранение."
                )
            number = connection.execute(
                """
                INSERT INTO Work_Order(vin,admin_id,master_id,status,start_date,planned_date,malfunction)
                VALUES(?,?,?,'в работе',?,?,?)
            """,
                (
                    request.vin,
                    request.admin_id,
                    request.master_id,
                    request.start_date,
                    request.planned_date,
                    request.malfunction,
                ),
            ).lastrowid
            for key, quantity in request.services:
                connection.execute(
                    "INSERT INTO Order_Service(order_number,service_id,quantity) VALUES(?,?,?)",
                    (number, key, quantity),
                )
            for position, (key, quantity) in enumerate(request.parts, start=1):
                changed = connection.execute(
                    "UPDATE Part SET stock=stock-? WHERE article=? AND stock>=?",
                    (quantity, key, quantity),
                ).rowcount
                if changed != 1:
                    raise ValueError(
                        "Остатки изменились. Заказ не сохранён; обновите данные."
                    )
                connection.execute(
                    "INSERT INTO Part_Position(order_number,position_number,article,quantity) VALUES(?,?,?,?)",
                    (number, position, key, quantity),
                )
            connection.execute(
                "INSERT INTO Status_Change(order_number,status) VALUES(?,'в работе')",
                (number,),
            )
        draft.created_order = number
        return number
