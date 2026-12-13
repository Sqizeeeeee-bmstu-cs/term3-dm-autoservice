"""Справочники: описание полей, проверка данных и атомарные операции CRUD."""

import math
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.data.database import Database, identifier
from app.services.auth import AuthService


@dataclass(frozen=True)
class CatalogField:
    name: str
    title: str
    kind: str = "text"
    required: bool = True
    reference: tuple[str, str] | None = None


@dataclass(frozen=True)
class CatalogSpec:
    table: str
    title: str
    key: tuple[str, ...]
    fields: tuple[CatalogField, ...]
    columns: tuple[tuple[str, str], ...]


PERSON_FIELDS = (
    CatalogField("last_name", "Фамилия"),
    CatalogField("first_name", "Имя"),
    CatalogField("middle_name", "Отчество", required=False),
)
PERSON_COLUMNS = (
    ("last_name", "Фамилия"),
    ("first_name", "Имя"),
    ("middle_name", "Отчество"),
)
CLIENT = CatalogField(
    "client_id", "Клиент", "integer", reference=("Client", "client_id")
)
MODEL = CatalogField(
    "model_id", "Модель автомобиля", "integer", reference=("Model", "model_id")
)
PART = CatalogField("article", "Запчасть", reference=("Part", "article"))
SPECS = {
    spec.table: spec
    for spec in (
        CatalogSpec(
            "Client",
            "Клиенты",
            ("client_id",),
            PERSON_FIELDS,
            PERSON_COLUMNS + (("phones", "Телефоны"),),
        ),
        CatalogSpec(
            "Automobile",
            "Автомобили",
            ("vin",),
            (
                CatalogField("vin", "VIN"),
                CatalogField("gos_number", "Госномер"),
                CLIENT,
                MODEL,
            ),
            (
                ("vin", "VIN"),
                ("gos_number", "Госномер"),
                ("brand", "Марка"),
                ("model_name", "Модель"),
                ("client_label", "Владелец"),
            ),
        ),
        CatalogSpec("Master", "Мастера", ("master_id",), PERSON_FIELDS, PERSON_COLUMNS),
        CatalogSpec(
            "Administrator",
            "Администраторы",
            ("admin_id",),
            PERSON_FIELDS,
            PERSON_COLUMNS,
        ),
        CatalogSpec(
            "Service",
            "Услуги",
            ("service_id",),
            (CatalogField("name", "Услуга"), CatalogField("price", "Цена, ₽", "money")),
            (("name", "Услуга"), ("price", "Цена, ₽")),
        ),
        CatalogSpec(
            "Part",
            "Запчасти",
            ("article",),
            (
                CatalogField("article", "Артикул"),
                CatalogField("name", "Название"),
                CatalogField("price", "Цена, ₽", "money"),
                CatalogField("stock", "Остаток, шт.", "integer"),
            ),
            (
                ("article", "Артикул"),
                ("name", "Запчасть"),
                ("price", "Цена, ₽"),
                ("stock", "Остаток"),
            ),
        ),
        CatalogSpec(
            "Model",
            "Модели",
            ("model_id",),
            (CatalogField("brand", "Марка"), CatalogField("model_name", "Модель")),
            (("brand", "Марка"), ("model_name", "Модель")),
        ),
        CatalogSpec(
            "Client_Phone",
            "Телефоны",
            ("client_id", "phone"),
            (CLIENT, CatalogField("phone", "Телефон")),
            (("client_label", "Клиент"), ("phone", "Телефон")),
        ),
        CatalogSpec(
            "Model_Part_Compatibility",
            "Совместимость",
            ("model_id", "article"),
            (MODEL, PART),
            (
                ("model_label", "Марка и модель"),
                ("article", "Артикул"),
                ("part_label", "Запчасть"),
            ),
        ),
    )
}

# Зависимости, удаляемые каскадно или запрещающие удаление справочной записи.
DEPENDENCIES = {
    "Client": (
        ("Automobile", "client_id", "автомобилей", "restrict"),
        ("Client_Phone", "client_id", "телефонов", "cascade"),
    ),
    "Model": (
        ("Automobile", "model_id", "автомобилей", "restrict"),
        ("Model_Part_Compatibility", "model_id", "связей совместимости", "cascade"),
    ),
    "Part": (
        ("Part_Position", "article", "позиций заказов", "restrict"),
        ("Model_Part_Compatibility", "article", "связей совместимости", "cascade"),
    ),
    "Service": (("Order_Service", "service_id", "услуг в заказах", "restrict"),),
    "Master": (("Work_Order", "master_id", "заказов", "restrict"),),
    "Administrator": (("Work_Order", "admin_id", "заказов", "restrict"),),
    "Automobile": (("Work_Order", "vin", "заказов", "restrict"),),
}


class CatalogService:
    def __init__(self, database: Database, auth: AuthService):
        self.database = database
        self.auth = auth

    def spec(self, table: str) -> CatalogSpec:
        self.auth.require("catalog.write")
        if table not in SPECS:
            raise ValueError("Неизвестный справочник.")
        return SPECS[table]

    def _raw(self, spec: CatalogSpec):
        return [
            dict(row)
            for row in self.database.query(f"SELECT * FROM {identifier(spec.table)}")
        ]

    def choices(self, field: CatalogField) -> tuple[tuple[object, str], ...]:
        self.auth.require("catalog.write")
        if field.reference is None:
            return ()
        table, key = field.reference
        if table not in SPECS or key not in SPECS[table].key:
            raise ValueError("Неизвестная ссылка справочника.")
        rows = self._raw(SPECS[table])

        def label(row):
            if table == "Client":
                return " ".join(
                    str(row.get(name) or "")
                    for name in ("last_name", "first_name", "middle_name")
                ).strip()
            if table == "Model":
                return f"{row['brand']} {row['model_name']}"
            return f"{row['article']} · {row['name']}"

        return tuple(
            sorted(
                ((row[key], label(row)) for row in rows),
                key=lambda item: (item[1].casefold(), str(item[0])),
            )
        )

    def records(self, table: str, search: str = "") -> list[dict]:
        spec = self.spec(table)
        rows = self._raw(spec)
        labels = {
            field.name: dict(self.choices(field))
            for field in spec.fields
            if field.reference
        }
        phones = {}
        models = (
            {r["model_id"]: dict(r) for r in self.database.query("SELECT * FROM Model")}
            if table == "Automobile"
            else {}
        )
        if table == "Client":
            for row in self.database.query("SELECT * FROM Client_Phone ORDER BY phone"):
                phones.setdefault(row["client_id"], []).append(row["phone"])
        for row in rows:
            row["_snapshot"] = row.copy()
            row["_key"] = tuple(row[name] for name in spec.key)
            if "client_id" in labels:
                row["client_label"] = labels["client_id"].get(
                    row["client_id"], "Клиент не найден"
                )
            if "model_id" in labels:
                row["model_label"] = labels["model_id"].get(
                    row["model_id"], "Модель не найдена"
                )
                if table == "Automobile":
                    model = models.get(row["model_id"], {})
                    row["brand"] = model.get("brand", "—")
                    row["model_name"] = model.get("model_name", "—")
            if "article" in labels:
                row["part_label"] = labels["article"].get(
                    row["article"], "Запчасть не найдена"
                )
            if table == "Client":
                row["phones"] = ", ".join(phones.get(row["client_id"], []))
        rows.sort(
            key=lambda row: (
                tuple(str(row.get(name) or "").casefold() for name, _ in spec.columns)
                + tuple(str(v) for v in row["_key"])
            )
        )
        needle = search.strip().casefold()
        if needle:
            rows = [
                row
                for row in rows
                if any(
                    needle
                    in str(
                        row.get(name) if row.get(name) is not None else ""
                    ).casefold()
                    for name, _ in spec.columns
                )
            ]
        return rows

    def normalize(self, table: str, values: dict) -> dict:
        spec = self.spec(table)
        if set(values) != {field.name for field in spec.fields}:
            raise ValueError(
                "Поля формы не соответствуют справочнику. Откройте форму повторно."
            )
        normalized = {}
        for field in spec.fields:
            value = values[field.name]
            if isinstance(value, str):
                value = value.strip()
            if value is None or value == "":
                if field.required:
                    raise ValueError(f"Заполните поле «{field.title}».")
                normalized[field.name] = None
                continue
            if field.kind == "integer":
                if type(value) is not int:
                    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+", value):
                        raise ValueError(
                            f"{field.title}: укажите целое неотрицательное число."
                        )
                    if len(value) > 19:
                        raise ValueError(
                            f"{field.title}: число вне допустимого диапазона."
                        )
                    value = int(value)
                if value < 0 or value > 2**63 - 1 or (field.reference and value == 0):
                    raise ValueError(f"{field.title}: число вне допустимого диапазона.")
            elif field.kind == "money":
                if isinstance(value, bool) or not isinstance(
                    value, (str, int, float, Decimal)
                ):
                    raise ValueError(f"{field.title}: укажите неотрицательную цену.")
                try:
                    decimal = Decimal(str(value).replace(",", "."))
                    if (
                        not decimal.is_finite()
                        or decimal < 0
                        or decimal.as_tuple().exponent < -2
                    ):
                        raise InvalidOperation
                    value = float(decimal)
                    if not math.isfinite(value):
                        raise InvalidOperation
                except (InvalidOperation, ValueError, OverflowError) as error:
                    raise ValueError(
                        f"{field.title}: нужна конечная цена с точностью до копеек."
                    ) from error
            else:
                if (
                    not isinstance(value, str)
                    or len(value) > 250
                    or any(ord(char) < 32 for char in value)
                ):
                    raise ValueError(
                        f"{field.title}: укажите текст длиной до 250 символов."
                    )
            if field.name == "vin":
                value = value.upper()
                if not re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", value):
                    raise ValueError("VIN: 17 латинских букв и цифр, без I, O и Q.")
            elif field.name == "gos_number":
                value = " ".join(value.upper().split())
                if not re.fullmatch(r"[A-ZА-ЯЁ0-9 -]{4,20}", value):
                    raise ValueError(
                        "Госномер: от 4 до 20 букв, цифр, пробелов или дефисов."
                    )
            elif field.name == "phone":
                if not re.fullmatch(r"[+0-9() -]+", value):
                    raise ValueError("Телефон содержит недопустимые символы.")
                digits = re.sub(r"\D", "", value)
                if not 7 <= len(digits) <= 15 or "+" in value[1:]:
                    raise ValueError(
                        "Телефон: от 7 до 15 цифр, плюс разрешён в начале."
                    )
                value = ("+" if value.startswith("+") else "") + digits
            normalized[field.name] = value
        return normalized

    def _references(self, spec, values):
        for field in spec.fields:
            if field.reference:
                table, key = field.reference
                found = self.database.query(
                    f"SELECT 1 FROM {identifier(table)} WHERE {identifier(key)}=?",
                    (values[field.name],),
                )
                if not found:
                    raise ValueError(
                        f"{field.title}: связанная запись уже удалена. Обновите список."
                    )

    def _snapshot(self, spec: CatalogSpec, key: tuple, expected: dict | None = None):
        if not isinstance(key, tuple) or len(key) != len(spec.key):
            raise ValueError("Некорректный ключ записи.")
        where = " AND ".join(f"{identifier(name)}=?" for name in spec.key)
        rows = self.database.query(
            f"SELECT * FROM {identifier(spec.table)} WHERE {where}", key
        )
        if not rows:
            raise ValueError("Запись уже удалена. Обновите справочник.")
        current = dict(rows[0])
        if expected is not None and current != expected:
            raise ValueError(
                "Запись изменена после открытия формы. Обновите справочник и повторите действие."
            )
        return current, where

    def _protect_current_employee(self, spec, current, values=None):
        session = self.auth.require("catalog.write")
        if spec.table == "Administrator" and current["admin_id"] == session.employee_id:
            if values is None or any(
                current[field.name] != values[field.name] for field in spec.fields
            ):
                raise ValueError(
                    "Собственную запись администратора менять или удалять нельзя: это нарушит привязку входа."
                )

    def _used_compatibility(self, model_id, article):
        return self.database.query(
            """
            SELECT 1 FROM Part_Position p JOIN Work_Order w USING(order_number)
            JOIN Automobile a ON a.vin=w.vin
            WHERE a.model_id=? AND p.article=? LIMIT 1
        """,
            (model_id, article),
        )

    def _check_update(self, spec, current, values):
        self._protect_current_employee(spec, current, values)
        if spec.table == "Model_Part_Compatibility" and any(
            current[name] != values[name] for name in spec.key
        ):
            if self._used_compatibility(current["model_id"], current["article"]):
                raise ValueError(
                    "Связь совместимости используется в заказах. Изменять её нельзя."
                )
        if spec.table == "Automobile" and current["model_id"] != values["model_id"]:
            incompatible = self.database.query(
                """
                SELECT 1 FROM Part_Position p JOIN Work_Order w USING(order_number)
                WHERE w.vin=? AND NOT EXISTS (
                    SELECT 1 FROM Model_Part_Compatibility c WHERE c.model_id=? AND c.article=p.article
                ) LIMIT 1
            """,
                (current["vin"], values["model_id"]),
            )
            if incompatible:
                raise ValueError(
                    "У автомобиля есть заказы с запчастями, несовместимыми с новой моделью."
                )

    def create(self, table: str, values: dict) -> tuple:
        spec = self.spec(table)
        values = self.normalize(table, values)
        with self.database.transaction() as connection:
            self.auth.require("catalog.write")
            self._references(spec, values)
            names = list(values)
            cursor = connection.execute(
                f"INSERT INTO {identifier(table)} ({', '.join(identifier(n) for n in names)}) "
                f"VALUES ({', '.join('?' for _ in names)})",
                tuple(values.values()),
            )
            key = tuple(
                values[name] if name in values else cursor.lastrowid
                for name in spec.key
            )
        return key

    def update(self, table: str, key: tuple, values: dict, *, expected: dict) -> tuple:
        spec = self.spec(table)
        values = self.normalize(table, values)
        with self.database.transaction() as connection:
            current, where = self._snapshot(spec, key, expected)
            self._check_update(spec, current, values)
            self._references(spec, values)
            connection.execute(
                f"UPDATE {identifier(table)} SET "
                + ", ".join(f"{identifier(name)}=?" for name in values)
                + f" WHERE {where}",
                tuple(values.values()) + key,
            )
            new_key = tuple(values.get(name, current[name]) for name in spec.key)
        return new_key

    def _deletion_message(self, spec, current):
        self._protect_current_employee(spec, current)
        if spec.table == "Model_Part_Compatibility" and self._used_compatibility(
            current["model_id"], current["article"]
        ):
            raise ValueError(
                "Связь совместимости используется в заказах. Удалять её нельзя."
            )
        cascades = []
        for table, field, title, action in DEPENDENCIES.get(spec.table, ()):
            count = self.database.query(
                f"SELECT COUNT(*) FROM {identifier(table)} WHERE {identifier(field)}=?",
                (current[field],),
            )[0][0]
            if count and action == "restrict":
                raise ValueError(
                    f"Удаление невозможно: с записью связано {title}: {count}."
                )
            if count:
                cascades.append(f"{title}: {count}")
        message = "Удалить выбранную запись?"
        if cascades:
            message += "\nТакже будут удалены: " + "; ".join(cascades) + "."
        if spec.table in {"Master", "Administrator"}:
            message += "\nСвязанные учётные записи сотрудника потеряют доступ."
        return message

    def deletion_message(self, table: str, key: tuple, *, expected: dict) -> str:
        spec = self.spec(table)
        current, _ = self._snapshot(spec, key, expected)
        return self._deletion_message(spec, current)

    def delete(
        self, table: str, key: tuple, *, expected: dict, confirmed_message: str
    ) -> None:
        spec = self.spec(table)
        with self.database.transaction() as connection:
            current, where = self._snapshot(spec, key, expected)
            if self._deletion_message(spec, current) != confirmed_message:
                raise ValueError(
                    "Зависимые записи изменились. Обновите данные и подтвердите удаление заново."
                )
            connection.execute(f"DELETE FROM {identifier(table)} WHERE {where}", key)
