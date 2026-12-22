import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
import sqlite3
import tkinter as tk

import ui
from main import App
from database import Database, following, PRIORITIES, REPEATS, DONE, CANCELLED


class VersionThree(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.addCleanup(self.db.close)

    def test_calendar(self):
        jan = datetime(2028, 1, 31, 9)
        feb = following(jan, REPEATS[4], jan)
        self.assertEqual(feb, datetime(2028, 2, 29, 9))
        self.assertEqual(following(jan, REPEATS[4], feb), datetime(2028, 3, 31, 9))
        friday = datetime(2027, 1, 1, 12)
        self.assertEqual(following(friday, REPEATS[2], friday), friday + timedelta(days=3))
        self.assertEqual(following(friday, REPEATS[3], friday), friday + timedelta(days=7))

    def test_series(self):
        start = datetime.now().replace(microsecond=0) + timedelta(days=1)
        key = self.db.add("Звонок", "СЕМЬЯ", start, PRIORITIES[0], REPEATS[1])
        self.db.snooze(key, start + timedelta(minutes=45))
        self.db.finish(key, DONE)
        row = self.db.rows(search="семь")[0]
        self.assertEqual(datetime.fromisoformat(row["due"]), start + timedelta(days=1))
        self.assertEqual(row["priority"], PRIORITIES[0])
        self.db.finish(key, CANCELLED)
        self.assertEqual(len(self.db.rows(CANCELLED, "зво")), 1)

    def test_priority(self):
        now = datetime.now()
        for priority in reversed(PRIORITIES):
            self.db.add("Task", "", now, priority)
        self.db.expire(now)
        self.assertEqual(self.db.next_due()["priority"], PRIORITIES[0])

    def test_window(self):
        root = tk.Tk()
        root.withdraw()
        a = App(root, self.db)
        self.addCleanup(a.close)
        a.toggle_theme()
        self.assertTrue(self.db.dark())
        a.toggle_theme()
        for m in ui.MINUTES:
            a.title.insert(0, str(m))
            a.description.insert("1.0", "Пример")
            a.quick(m)
            due = datetime.fromisoformat(self.db.rows()[-1]["due"])
            self.assertAlmostEqual((due - datetime.now()).total_seconds(), m * 60, delta=2)
        a.query.set("пРИМЕР")
        self.assertEqual(len(a.visible), 9)
        a.query.set("45")
        self.assertEqual(len(a.visible), 1)
        with patch.object(self.db, "rows", side_effect=sqlite3.OperationalError("locked")):
            with self.assertRaises(sqlite3.Error):
                a.refresh()
        self.assertEqual(len(a.table.get_children()), 1)
        a.query.set("")
        a.table.selection_set("1")
        a.edit()
        a.title.insert("end", " draft")
        self.db.expire(datetime.now() + timedelta(seconds=61))
        a.notify()
        a.popup.withdraw()
        a.dismiss()
        self.assertEqual(a.title.get(), "1 draft")
        for m in ui.MINUTES:
            self.db.expire(datetime.now() + timedelta(days=1))
            a.notify()
            key = a.active["id"]
            a.popup.withdraw()
            a.snooze(m)
            row = next(r for r in self.db.rows() if r["id"] == key)
            due = datetime.fromisoformat(row["due"])
            self.assertAlmostEqual((due - datetime.now()).total_seconds(), m * 60, delta=2)
