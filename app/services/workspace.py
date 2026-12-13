"""Доступ GUI к данным с проверкой сессии и области видимости."""

from app.data.repository import Repository
from app.services.auth import AuthError, AuthService

MASTER_CATALOGS = frozenset({"Part", "Model", "Model_Part_Compatibility", "Service"})


class WorkspaceService:
    def __init__(self, repository: Repository, auth: AuthService) -> None:
        self._repository = repository
        self.auth = auth

    def orders(self, *, status=None, search="", newest_first=True, master_id=None):
        session = self.auth.session
        # Выборка мастера ограничивается до передачи данных интерфейсу.
        return self._repository.orders(
            master_id=session.employee_id if session.role == "master" else master_id,
            status=status,
            search=search,
            newest_first=newest_first,
        )

    def order(self, number: int):
        self.auth.require("orders.read", order_number=number)
        return self._repository.order(number)

    def order_count(self):
        session = self.auth.session
        return self._repository.order_count(
            session.employee_id if session.role == "master" else None
        )

    def records(self, table: str):
        session = self.auth.require("catalog.read")
        if session.role == "master" and table not in MASTER_CATALOGS:
            raise AuthError("Этот справочник недоступен мастеру.")
        return self._repository.records(table)

    def automobiles(self):
        self.auth.require("catalog.write")
        return self._repository.automobiles()

    def clients(self):
        self.auth.require("catalog.write")
        return self._repository.clients()

    def compatible_parts(self, model_id: int):
        self.auth.require("catalog.read")
        return self._repository.compatible_parts(model_id)

    def order_services(self, number: int):
        self.auth.require("orders.read", order_number=number)
        return self._repository.order_services(number)

    def order_parts(self, number: int):
        self.auth.require("orders.read", order_number=number)
        return self._repository.order_parts(number)

    def status_history(self, number: int):
        self.auth.require("orders.read", order_number=number)
        return self._repository.status_history(number)
