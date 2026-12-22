import sqlite3

WAITING, DONE, LATE, CANCELLED = STATUSES = (
    "Ожидает", "Готово", "Просрочено", "Отменено"
)


class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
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

    def add(self, title, description, due):
        with self.conn:
            return self.conn.execute(
                "INSERT INTO reminders(title, description, due) VALUES (?, ?, ?)",
                (title.strip(), description, due.isoformat(timespec="seconds"))
            ).lastrowid

    def rows(self, status=None):
        return self.conn.execute(
            "SELECT * FROM reminders WHERE ? IS NULL OR status=? ORDER BY due, id",
            (status, status)
        ).fetchall()

    def finish(self, key, status):
        if status not in (DONE, CANCELLED):
            raise ValueError(status)
        with self.conn:
            self.conn.execute("UPDATE reminders SET status=? WHERE id=?", (status, key))

    def delete(self, key):
        with self.conn:
            self.conn.execute("DELETE FROM reminders WHERE id=?", (key,))

    def expire(self, now):
        with self.conn:
            return self.conn.execute(
                "UPDATE reminders SET status=? WHERE status=? AND due<=? RETURNING *",
                (LATE, WAITING, now.isoformat(timespec="seconds"))
            ).fetchall()

    def close(self):
        self.conn.close()
