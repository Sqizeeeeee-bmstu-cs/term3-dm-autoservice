"""Сводка и документ на основе текущих данных, без демонстрационных констант."""

import os
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean
from xml.sax.saxutils import escape

from app.services.dates import to_database, to_display
from app.services.intake import money


def order_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


class ReportService:
    def __init__(self, workspace):
        self.workspace = workspace

    def _issued_orders(self):
        for row in self.workspace.orders(status="выдан"):
            issued = order_date(row["end_date"])
            if issued is not None:
                yield row, issued

    def issued_date_range(self):
        dates = [issued for _, issued in self._issued_orders()]
        return (min(dates), max(dates)) if dates else None

    def summary(self, start, end):
        start, end = to_database(start), to_database(end)
        if not start or not end or start > end:
            raise ValueError("Укажите корректный период: начало не позднее окончания.")
        start, end = date.fromisoformat(start), date.fromisoformat(end)
        masters = {
            row["master_id"]: {
                "master_id": row["master_id"],
                "master_name": " ".join(
                    row[key]
                    for key in ("last_name", "first_name", "middle_name")
                    if row[key]
                ),
                "issued": 0,
                "durations": [],
                "delays": [],
                "with_plan": 0,
            }
            for row in self.workspace.records("Master")
        }
        for order, issued in self._issued_orders():
            if not start <= issued <= end:
                continue
            master = masters[order["master_id"]]
            master["issued"] += 1
            received = order_date(order["start_date"])
            if received is not None and received <= issued:
                master["durations"].append((issued - received).days)
            planned = order_date(order["planned_date"])
            if planned is not None:
                master["with_plan"] += 1
                if issued > planned:
                    master["delays"].append((issued - planned).days)
        stats = []
        for master in masters.values():
            durations = master.pop("durations")
            delays = master.pop("delays")
            with_plan = master.pop("with_plan")
            stats.append(
                {
                    **master,
                    "average_duration": mean(durations) if durations else None,
                    "late": len(delays),
                    "on_time": (with_plan - len(delays)) / with_plan
                    if with_plan
                    else None,
                    "average_delay": mean(delays) if delays else None,
                }
            )
        return sorted(
            stats,
            key=lambda row: (
                -row["issued"],
                row["master_name"].casefold(),
                row["master_id"],
            ),
        )

    def document(self, number):
        row = dict(self.workspace.order(number))
        phones = next(
            (
                r["phones"]
                for r in self.workspace.clients()
                if r["client_id"] == row["client_id"]
            ),
            "",
        )
        lines, total = [], Decimal("0.00")
        for kind, records in (
            ("Услуга", self.workspace.order_services(number)),
            ("Запчасть", self.workspace.order_parts(number)),
        ):
            for record in records:
                amount = money(record["price"]) * record["quantity"]
                total += amount
                lines.append(
                    {
                        "kind": kind,
                        "name": record["name"],
                        "quantity": record["quantity"],
                        "price": money(record["price"]),
                        "total": amount,
                    }
                )
        return {"order": row, "phones": phones or "—", "lines": lines, "total": total}

    def save_pdf(self, number, destination):
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_RIGHT
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import (
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        data = self.document(number)
        row = data["order"]
        font_file = Path(__file__).resolve().parents[1] / "assets" / "DejaVuSans.ttf"
        if "Autoservice" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("Autoservice", str(font_file)))
        style = ParagraphStyle(
            "body",
            fontName="Autoservice",
            fontSize=10,
            leading=16,
            textColor=colors.HexColor("#203331"),
            spaceAfter=6,
        )
        heading = ParagraphStyle(
            "heading", parent=style, fontSize=18, leading=25, spaceAfter=18
        )

        def paragraph(text, selected=style):
            return Paragraph(escape(str(text)), selected)

        story = [paragraph(f"АВТОСЕРВИС · Заказ-наряд № {number}", heading)]
        for text in (
            f"Клиент: {row['client_name']} · {data['phones']}",
            f"Автомобиль: {row['automobile']} · {row['gos_number']}",
            f"VIN: {row['vin']}",
            f"Принято: {to_display(row['start_date'])} · Плановая готовность: {to_display(row['planned_date']) or '—'}",
            f"Неисправность: {row['malfunction'] or '—'}",
            f"Исполнитель: {row['master_name']}",
        ):
            story.append(paragraph(text))
        story.append(Spacer(1, 16))
        cells = [
            [
                paragraph(v)
                for v in ("Работа / запчасть", "Кол-во", "Цена, ₽", "Сумма, ₽")
            ]
        ]
        for line in data["lines"]:
            cells.append(
                [
                    paragraph(line["name"]),
                    paragraph(line["quantity"]),
                    paragraph(f"{line['price']:,.2f}"),
                    paragraph(f"{line['total']:,.2f}"),
                ]
            )
        if len(cells) == 1:
            cells.append([paragraph("Позиции не добавлены"), "", "", ""])
        table = Table(cells, colWidths=[265, 50, 90, 90], repeatRows=1, hAlign="LEFT")
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E7F0ED")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.5, colors.HexColor("#DCE3DF")),
                    ("TOPPADDING", (0, 0), (-1, -1), 8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story += [
            table,
            Spacer(1, 16),
            paragraph(
                f"Итого: {data['total']:,.2f} ₽",
                ParagraphStyle("total", parent=heading, alignment=TA_RIGHT),
            ),
            paragraph(
                f"Статус: {row['status']} · Дата выдачи: {to_display(row['end_date']) or '—'}"
            ),
            Spacer(1, 24),
            paragraph("Исполнитель __________________    Заказчик __________________"),
        ]
        destination = Path(destination).expanduser().resolve()
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=destination.parent, suffix=".pdf", delete=False
            ) as handle:
                temporary = Path(handle.name)
            document = SimpleDocTemplate(
                str(temporary),
                pagesize=A4,
                rightMargin=50,
                leftMargin=50,
                topMargin=44,
                bottomMargin=44,
                title=f"Заказ-наряд № {number}",
                author="Автосервис",
            )
            document.build(story)
            os.replace(temporary, destination)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return destination
