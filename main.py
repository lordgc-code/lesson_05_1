import os
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from database import Database, STATUSES, DONE, CANCELLED, LATE

FORMAT = "%d.%m.%Y %H:%M"


def display(row):
    return datetime.fromisoformat(row["due"]).strftime(FORMAT)


class App:
    def __init__(self, root, db):
        self.root, self.db = root, db
        self.queue = []
        self.popup = None
        root.title("Мои напоминания")
        root.geometry("860x590")
        root.minsize(720, 510)
        style = ttk.Style()
        style.configure("Treeview", rowheight=30)
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(5, weight=1)
        ttk.Label(frame, text="Заголовок").grid(row=0, column=0, sticky="w")
        self.title = ttk.Entry(frame)
        self.title.grid(row=1, column=0, sticky="ew", padx=(0, 12))
        ttk.Label(frame, text="Дата и время (ДД.ММ.ГГГГ ЧЧ:ММ)").grid(row=0, column=1)
        self.date = ttk.Entry(frame)
        self.date.grid(row=1, column=1, sticky="ew")
        self.reset_date()
        ttk.Label(frame, text="Описание").grid(row=2, column=0, sticky="w", pady=(8, 2))
        self.description = ScrolledText(frame, height=3, width=30, wrap="word",
                                        font="TkDefaultFont", relief="solid", bd=1)
        self.description.grid(row=3, column=0, columnspan=2, sticky="ew")
        bar = ttk.Frame(frame)
        bar.grid(row=4, column=0, columnspan=2, sticky="ew", pady=12)
        ttk.Button(bar, text="Добавить напоминание", command=self.add).pack(side="left")
        self.filter = ttk.Combobox(bar, state="readonly", values=("Все", *STATUSES))
        self.filter.current(0)
        self.filter.pack(side="right")
        self.filter.bind("<<ComboboxSelected>>", self.refresh)
        ttk.Label(bar, text="Статус   ").pack(side="right")
        self.table = ttk.Treeview(frame, columns=("date", "title", "status"),
                                  show="headings", selectmode="browse", height=6)
        for key, label, width in (("date", "Дата и время", 155), ("title", "Заголовок", 330),
                                  ("status", "Статус", 130)):
            self.table.heading(key, text=label, anchor="w")
            self.table.column(key, width=width, stretch=key == "title")
        self.table.tag_configure(LATE, foreground="#ac3523")
        self.table.tag_configure(DONE, foreground="#13724e")
        self.table.grid(row=5, column=0, columnspan=2, sticky="nsew", padx=(0, 18))
        scroll = ttk.Scrollbar(frame, command=self.table.yview)
        scroll.grid(row=5, column=1, sticky="nse")
        self.table.configure(yscrollcommand=scroll.set)
        self.table.bind("<Double-1>", self.details)
        actions = ttk.Frame(frame)
        actions.grid(row=6, column=0, columnspan=2, sticky="ew", pady=10)
        for label, fn in (("Подробнее", self.details), ("Готово", lambda: self.change(DONE)),
                          ("Отменить напоминание", lambda: self.change(CANCELLED)),
                          ("Удалить", lambda: self.change(None))):
            ttk.Button(actions, text=label, command=fn).pack(side="left", padx=(0, 6))
        ttk.Label(frame, text="Для уведомлений оставьте приложение открытым. Окно можно свернуть.",
                  foreground="#49566a").grid(row=7, column=0, columnspan=2, sticky="w")
        self.refresh()
        self.timer = root.after(100, self.tick)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def reset_date(self):
        self.date.delete(0, "end")
        self.date.insert(0, (datetime.now() + timedelta(minutes=5)).strftime(FORMAT))

    def add(self):
        title = self.title.get().strip()
        if not title:
            return messagebox.showwarning("Заголовок", "Введите заголовок напоминания.")
        try:
            due = datetime.strptime(self.date.get().strip(), FORMAT)
        except ValueError:
            return messagebox.showwarning("Дата и время", "Используйте формат ДД.ММ.ГГГГ ЧЧ:ММ.")
        self.db.add(title, self.description.get("1.0", "end-1c"), due)
        self.title.delete(0, "end")
        self.description.delete("1.0", "end")
        self.reset_date()
        self.filter.current(0)
        self.refresh()

    def refresh(self, event=None):
        selected = self.table.selection()
        self.table.delete(*self.table.get_children())
        status = self.filter.get() if self.filter.current() else None
        self.visible = {str(r["id"]): r for r in self.db.rows(status)}
        for key, r in self.visible.items():
            self.table.insert("", "end", iid=key, tags=(r["status"],),
                              values=(display(r), r["title"], r["status"]))
        if selected and selected[0] in self.visible:
            self.table.selection_set(selected[0])

    def selected(self):
        keys = self.table.selection()
        if keys:
            return self.visible[keys[0]]
        messagebox.showinfo("Напоминания", "Выберите строку в списке.")

    def details(self, event=None):
        row = self.selected()
        if row:
            win = tk.Toplevel(self.root)
            win.title(display(row) + " · " + row["status"])
            self.show_text(win, row)

    @staticmethod
    def show_text(win, row):
        text = ScrolledText(win, width=48, height=9, wrap="word", font=("Segoe UI", 11),
                            padx=14, pady=10, relief="flat")
        text.pack(fill="both", expand=True)
        text.tag_configure("heading", font=("Segoe UI", 14, "bold"))
        text.insert("end", row["title"] + "\n\n", "heading")
        text.insert("end", row["description"])
        text.configure(state="disabled")

    def change(self, status):
        row = self.selected()
        if not row:
            return
        key = row["id"]
        if status:
            self.db.finish(key, status)
        elif messagebox.askyesno("Удаление", f'Удалить «{row["title"]}»?'):
            self.db.delete(key)
        else:
            return
        if self.queue and self.queue[0]["id"] == key:
            self.dismiss()
        else:
            self.queue = [r for r in self.queue if r["id"] != key]
        self.refresh()

    def tick(self):
        self.timer = self.root.after(1000, self.tick)
        expired = self.db.expire(datetime.now())
        if expired:
            self.queue.extend(sorted(expired, key=lambda r: (r["due"], r["id"])))
            self.refresh()
            self.notify()

    def notify(self):
        if self.popup or not self.queue:
            return
        row = self.queue[0]
        # Independent top-level window stays visible when the main window is minimized.
        win = self.popup = tk.Toplevel(self.root)
        win.title("Напоминание · " + display(row))
        win.attributes("-topmost", True)
        win.protocol("WM_DELETE_WINDOW", self.dismiss)
        bar = ttk.Frame(win, padding=10)
        bar.pack(side="bottom", fill="x")
        ttk.Button(bar, text="Готово", command=lambda: self.dismiss(DONE)).pack(side="left")
        ttk.Button(bar, text="Отменено", command=lambda: self.dismiss(CANCELLED)).pack(side="left")
        ttk.Button(bar, text="Закрыть", command=self.dismiss).pack(side="right")
        self.show_text(win, row)
        win.lift()
        win.bell()

    def dismiss(self, status=None):
        if status:
            self.db.finish(self.queue[0]["id"], status)
            self.refresh()
        self.queue.pop(0)
        self.popup.destroy()
        self.popup = None
        self.notify()

    def close(self):
        self.root.after_cancel(self.timer)
        self.db.close()
        self.root.destroy()


if __name__ == "__main__":
    folder = Path(os.environ["LOCALAPPDATA"]) / "Lesson05Reminders"
    folder.mkdir(parents=True, exist_ok=True)
    window = tk.Tk()
    App(window, Database(folder / "reminders.sqlite3"))
    window.mainloop()
