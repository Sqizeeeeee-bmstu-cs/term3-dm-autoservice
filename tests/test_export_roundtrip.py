"""Экспорт и обратный импорт через CLI без обращения к рабочей базе."""
import csv
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'CREATE TABLE Sample (id INTEGER PRIMARY KEY, text TEXT, amount REAL)'
ROWS = [
    (1, None, None), (2, '', 0.0),
    (3, 'Кириллица; запятая, "кавычки"\nновая строка', 1.25),
    (4, r'\N', -3.5), (5, r'\\N', 12.0), (6, r'\путь', None),
]


class ExportRoundtripTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source.sqlite'
        with sqlite3.connect(self.source) as conn:
            conn.execute(SCHEMA)
            conn.executemany('INSERT INTO Sample VALUES (?,?,?)', ROWS)

    def cli(self, script, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / 'io' / script), *map(str, args)],
            capture_output=True, text=True,
        )

    def test_roundtrip_csv_and_json(self):
        for fmt, delimiter in [('csv', ';'), ('csv', ','), ('json', ';')]:
            with self.subTest(format=fmt, delimiter=delimiter):
                file = self.root / f'export.{fmt}'
                flags = ['--delimiter', ','] if delimiter == ',' else []
                result = self.cli('export.py', '--db', self.source, '--table', 'Sample', '--file', file, *flags)
                self.assertEqual(result.returncode, 0, result.stderr)
                if fmt == 'csv':
                    with file.open(encoding='utf-8-sig', newline='') as stream:
                        reader = csv.DictReader(stream, delimiter=delimiter)
                        self.assertEqual(reader.fieldnames, ['id', 'text', 'amount'])
                        self.assertEqual(len(list(reader)), len(ROWS))
                else:
                    data = json.loads(file.read_text())
                    self.assertEqual(list(data[0]), ['id', 'text', 'amount'])
                    self.assertEqual(len(data), len(ROWS))
                target = self.root / 'target.sqlite'
                if target.exists():
                    target.unlink()
                with sqlite3.connect(target) as conn:
                    conn.execute(SCHEMA)
                result = self.cli('import.py', '--db', target, '--table', 'Sample', '--file', file, *flags)
                self.assertEqual(result.returncode, 0, result.stderr)
                with sqlite3.connect(target) as conn:
                    self.assertEqual(conn.execute('SELECT * FROM Sample ORDER BY id').fetchall(), ROWS)

    def test_format_mismatch_does_not_overwrite_file(self):
        file = self.root / 'export.csv'
        file.write_text('исходное содержимое')
        result = self.cli('export.py', '--db', self.source, '--table', 'Sample', '--file', file, '--format', 'json')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('не соответствует', result.stderr)
        self.assertEqual(file.read_text(), 'исходное содержимое')

    def test_legacy_csv_import(self):
        file = self.root / 'old.csv'
        file.write_text('id,text,amount\n7,,\n8,\\N,1\n')
        result = self.cli('import.py', '--db', self.source, '--table', 'Sample', '--file', file,
                          '--delimiter', ',', '--legacy-empty-null')
        self.assertEqual(result.returncode, 0, result.stderr)
        with sqlite3.connect(self.source) as conn:
            self.assertEqual(conn.execute('SELECT * FROM Sample WHERE id >= 7 ORDER BY id').fetchall(),
                             [(7, None, None), (8, r'\N', 1.0)])


if __name__ == '__main__':
    unittest.main()
