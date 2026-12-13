"""Маршруты рабочих мест; GUI не определяет права самостоятельно."""

from dataclasses import dataclass

from app.services.intake import OrderDraft


@dataclass(frozen=True)
class Route:
    key: str
    title: str
    roles: tuple[str, ...]
    permission: str
    needs_order: bool = False


ROUTES = {
    route.key: route
    for route in (
        Route("orders", "Журнал заказов", ("administrator",), "orders.read"),
        Route("intake", "Приёмка автомобиля", ("administrator",), "orders.create"),
        Route("order", "Карточка заказа", ("administrator",), "orders.read", True),
        Route("tasks", "Мои задания", ("master",), "orders.read"),
        Route("repair", "Ремонт автомобиля", ("master",), "repair.status", True),
        Route("parts", "Списание запчастей", ("master",), "repair.parts", True),
        Route("catalogs", "Справочники", ("administrator",), "catalog.read"),
        Route("sql", "SQL-запрос", ("administrator",), "sql.execute"),
        Route("exchange", "Импорт и экспорт", ("administrator",), "data.import"),
        Route("summary", "Сводка", ("administrator",), "orders.read"),
        Route("document", "Документы", ("administrator",), "orders.read"),
    )
}


@dataclass
class NavigationContext:
    selected_order: int | None = None
    intake_draft: OrderDraft | None = None

    def reset(self):
        self.selected_order = None
        self.intake_draft = None


def role_routes(role: str) -> list[Route]:
    return [route for route in ROUTES.values() if role in route.roles]
