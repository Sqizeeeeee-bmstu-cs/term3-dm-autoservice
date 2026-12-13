"""Авторизация обмена в главном потоке до передачи задания исполнителю."""

from functools import partial

from app.integrations.exchange import preview, run_script


class ExchangeService:
    def __init__(self, database, auth):
        self.database, self.auth = database, auth

    def prepare_preview(self, values):
        self.auth.require("data.import")
        return partial(
            preview,
            values["path"],
            values["table"],
            values["fmt"],
            values["delimiter"],
            values["legacy"],
        )

    def prepare(self, operation, values, *, overwrite=False):
        if operation not in {"import", "export"}:
            raise ValueError("Неизвестная операция обмена.")
        self.auth.require("data." + operation)
        return partial(
            run_script,
            operation,
            self.database.path,
            values["table"],
            values["path"],
            values["fmt"],
            values["delimiter"],
            values["legacy"],
            overwrite=overwrite,
        )
