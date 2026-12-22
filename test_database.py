import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from database import Database, DONE, CANCELLED, LATE, WAITING


class Tests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.db"
        self.now = datetime(2026, 12, 21, 12)
        self.db = Database(self.path)
        self.addCleanup(lambda: self.db.close())

    def test_restart(self):
        for i in range(3):
            self.db.add(str(i), "", self.now)
        self.assertEqual(self.db.expire(self.now), 3)
        self.db.acknowledge(self.db.next_due()["id"])
        self.db.close()
        self.db = Database(self.path)
        self.assertEqual(self.db.next_due()["id"], 2)
        self.db.finish(2, DONE)
        self.assertEqual(self.db.next_due()["id"], 3)
        self.db.finish(3, CANCELLED)
        self.assertIsNone(self.db.next_due())
        self.assertEqual(len(self.db.rows(LATE)), 1)

    def test_edit_and_delete(self):
        key = self.db.add("A", "", self.now)
        self.db.expire(self.now)
        self.db.acknowledge(key)
        later = self.now + timedelta(minutes=5)
        self.db.edit(key, "B", "text", later)
        self.assertEqual(self.db.rows(WAITING)[0]["title"], "B")
        self.assertEqual(self.db.expire(self.now), 0)
        self.db.expire(later)
        self.assertEqual(self.db.next_due()["description"], "text")
        self.db.delete(key)
        self.assertFalse(self.db.rows())

    def test_migration(self):
        self.db.close()
        conn = sqlite3.connect(self.path)
        conn.execute("DROP TABLE reminders")
        conn.execute("CREATE TABLE reminders(id INTEGER PRIMARY KEY,title,description,due,status)")
        conn.execute("INSERT INTO reminders VALUES(1,'old','','2025-01-01T10:00:00',?)", (LATE,))
        conn.commit()
        conn.close()
        self.db = Database(self.path)
        self.assertEqual(self.db.next_due()["title"], "old")

    def test_rollback(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.add("  ", "", self.now)
        self.assertFalse(self.db.rows())
