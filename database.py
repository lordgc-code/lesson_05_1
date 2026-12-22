from calendar import monthrange
from datetime import datetime, timedelta
import sqlite3

WAITING, DONE, LATE, CANCELLED = STATUSES = (
    "Ожидает", "Готово", "Просрочено", "Отменено"
)


PRIORITIES = ("Высокий", "Обычный", "Низкий")
REPEATS = ("Без повтора", "Ежедневно", "По будням", "Еженедельно", "Ежемесячно")


def following(anchor, rule, after):
    """First scheduled time strictly after the completed occurrence and now."""
    if rule == REPEATS[4]:
        year, month = after.year, after.month
        while True:
            day = min(anchor.day, monthrange(year, month)[1])
            candidate = anchor.replace(year=year, month=month, day=day)
            if candidate > after:
                return candidate
            year, month = year + month // 12, month % 12 + 1
    step = 7 if rule == REPEATS[3] else 1
    count = (after - anchor) // timedelta(days=step) + 1
    candidate = anchor + timedelta(days=count * step)
    if rule == REPEATS[2]:
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)
    return candidate


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path, timeout=0.25)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL CHECK(length(trim(title)) > 0),
                description TEXT NOT NULL,
                due TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Ожидает'
                    CHECK(status IN ('Ожидает','Готово','Просрочено','Отменено'))
            );
            CREATE INDEX IF NOT EXISTS by_status_due ON reminders(status, due);
        """)

        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(reminders)")}
        if "ack" not in columns:
            with self.conn:
                self.conn.execute("ALTER TABLE reminders ADD COLUMN ack INTEGER NOT NULL DEFAULT 0")
        self.conn.execute("CREATE INDEX IF NOT EXISTS pending ON reminders(status, ack, due)")

        with self.conn:
            for field, definition in (
                ("priority", "TEXT NOT NULL DEFAULT 'Обычный'"),
                ("cycle", "TEXT NOT NULL DEFAULT 'Без повтора'"),
                ("anchor", "TEXT")
            ):
                if field not in columns:
                    self.conn.execute(f"ALTER TABLE reminders ADD COLUMN {field} {definition}")
            self.conn.execute("CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT)")

    def dark(self):
        return bool(self.conn.execute(
            "SELECT 1 FROM settings WHERE name='theme' AND value='dark'"
        ).fetchone())

    def set_dark(self, value):
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO settings VALUES ('theme', ?)",
                              ("dark" if value else "light",))

    def next_due(self):
        return self.conn.execute(
            """SELECT * FROM reminders WHERE status=? AND ack=0 ORDER BY due,CASE priority WHEN 'Высокий' THEN 0 WHEN 'Низкий' THEN 2 ELSE 1 END,id LIMIT 1""",
            (LATE,)
        ).fetchone()

    def snooze(self, key, due):
        with self.conn:
            self.conn.execute("UPDATE reminders SET due=?,status=?,ack=0 WHERE id=?",
                              (due.isoformat(timespec="seconds"), WAITING, key))

    def edit(self, key, title, description, due, priority=PRIORITIES[1], cycle=REPEATS[0]):
        stamp = due.isoformat(timespec="seconds")
        with self.conn:
            self.conn.execute("""
                UPDATE reminders SET title=?, description=?, priority=?,
                anchor=CASE WHEN due=? AND cycle=? THEN anchor ELSE ? END,
                due=?, cycle=?, status=?, ack=0 WHERE id=?
            """, (title.strip(), description, priority, stamp, cycle, stamp, stamp, cycle, WAITING, key))

    def add(self, title, description, due, priority=PRIORITIES[1], cycle=REPEATS[0]):
        stamp = due.isoformat(timespec="seconds")
        with self.conn:
            return self.conn.execute("""
                INSERT INTO reminders(title,description,due,anchor,priority,cycle)
                VALUES (?,?,?,?,?,?)
            """, (title.strip(), description, stamp, stamp, priority, cycle)).lastrowid

    def rows(self, status=None, search=""):
        rows = self.conn.execute(
            "SELECT * FROM reminders WHERE ? IS NULL OR status=? ORDER BY due,CASE priority WHEN 'Высокий' THEN 0 WHEN 'Низкий' THEN 2 ELSE 1 END,id",
            (status, status)
        )
        query = search.strip().casefold()
        return [r for r in rows if not query or query in r["title"].casefold()
                or query in r["description"].casefold()]

    def acknowledge(self, key):
        self.finish(key, LATE)

    def finish(self, key, status):
        if status not in (DONE, CANCELLED, LATE):
            raise ValueError(status)
        with self.conn:
            row = self.conn.execute("SELECT * FROM reminders WHERE id=?", (key,)).fetchone()
            if (row and row["cycle"] != REPEATS[0] and status != CANCELLED
                    and row["status"] in (WAITING, LATE)):
                anchor = datetime.fromisoformat(row["anchor"])
                after = max(datetime.now(), datetime.fromisoformat(row["due"]))
                due = following(anchor, row["cycle"], after)
                self.conn.execute("UPDATE reminders SET status=?,due=?,ack=0 WHERE id=?",
                                  (WAITING, due.isoformat(timespec="seconds"), key))
            else:
                self.conn.execute("UPDATE reminders SET status=?,ack=1 WHERE id=?", (status, key))

    def delete(self, key):
        with self.conn:
            self.conn.execute("DELETE FROM reminders WHERE id=?", (key,))

    def expire(self, now):
        with self.conn:
            return self.conn.execute(
                "UPDATE reminders SET status=? WHERE status=? AND due<=?",
                (LATE, WAITING, now.isoformat(timespec="seconds"))
            ).rowcount

    def close(self):
        self.conn.close()
