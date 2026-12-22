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

        columns = {r["name"] for r in self.conn.execute("PRAGMA table_info(reminders)")}
        if "ack" not in columns:
            with self.conn:
                self.conn.execute("ALTER TABLE reminders ADD COLUMN ack INTEGER NOT NULL DEFAULT 0")
        self.conn.execute("CREATE INDEX IF NOT EXISTS pending ON reminders(status, ack, due)")

    def next_due(self):
        return self.conn.execute(
            "SELECT * FROM reminders WHERE status=? AND ack=0 ORDER BY due,id LIMIT 1",
            (LATE,)
        ).fetchone()

    def acknowledge(self, key):
        with self.conn:
            self.conn.execute("UPDATE reminders SET ack=1 WHERE id=?", (key,))

    def edit(self, key, title, description, due):
        with self.conn:
            self.conn.execute(
                "UPDATE reminders SET title=?, description=?, due=?, status=?, ack=0 WHERE id=?",
                (title.strip(), description, due.isoformat(timespec="seconds"), WAITING, key)
            )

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
                "UPDATE reminders SET status=? WHERE status=? AND due<=?",
                (LATE, WAITING, now.isoformat(timespec="seconds"))
            ).rowcount

    def close(self):
        self.conn.close()
