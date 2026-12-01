"""Проверки JSON-импорта через CLI на отдельной временной базе."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "io" / "import.py"


class JsonImportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / "test.sqlite"
        with sqlite3.connect(self.db) as conn:
            conn.execute(
                "CREATE TABLE Sample (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "name TEXT NOT NULL UNIQUE, quantity INTEGER NOT NULL DEFAULT 1, "
                "price REAL NOT NULL DEFAULT 0 CHECK(price >= 0), note TEXT)"
            )
            conn.execute("INSERT INTO Sample(name) VALUES ('исходная запись')")

    def run_import(self, data):
        file = self.root / "sample.json"
        file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--file", str(file),
             "--db", str(self.db), "--table", "Sample"],
            capture_output=True, text=True,
        )

    def records(self):
        with sqlite3.connect(self.db) as conn:
            return conn.execute("SELECT name, quantity, price, note FROM Sample ORDER BY id").fetchall()

    def test_invalid_second_object_rolls_back_first(self):
        cases = [
            ({"name": "ошибка", "extra": 1}, "неизвестные поля"),
            ({"note": "нет имени"}, "обязательные поля"),
            ({"name": None}, "не допускает null"),
            ({"name": "ошибка", "quantity": None}, "не допускает null"),
            ({"name": "ошибка", "quantity": 1.5}, "целое число"),
            ({"name": "ошибка", "quantity": True}, "целое число"),
            ({"name": "ошибка", "quantity": "2"}, "целое число"),
            ({"name": "ошибка", "price": False}, "ожидается число"),
            ({"name": "ошибка", "price": float("inf")}, "конечное число"),
            ({"name": "ошибка", "price": float("nan")}, "конечное число"),
            ({"name": ["ошибка"]}, "ожидается строка"),
            ({"name": "ошибка", "note": {}}, "ожидается строка"),
        ]
        original = self.records()
        for bad_row, message in cases:
            with self.subTest(bad_row=bad_row):
                result = self.run_import([{"name": "валидная"}, bad_row])
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("объект JSON №2", result.stderr)
                self.assertIn(message, result.stderr)
                self.assertEqual(self.records(), original)

    def test_optional_fields_can_differ_between_objects(self):
        result = self.run_import([
            {"name": "первая"},
            {"name": "вторая", "quantity": 2, "price": 3.5, "note": "текст"},
            {"name": "третья", "note": None, "price": 4},
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.records()[1:], [
            ("первая", 1, 0, None),
            ("вторая", 2, 3.5, "текст"),
            ("третья", 1, 4, None),
        ])

    def test_database_constraint_failure_rolls_back(self):
        original = self.records()
        result = self.run_import([{"name": "новая"}, {"name": "исходная запись"}])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("UNIQUE", result.stderr)
        self.assertEqual(self.records(), original)


if __name__ == "__main__":
    unittest.main()
