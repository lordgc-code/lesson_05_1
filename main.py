import logging
import sqlite3
from tkcalendar import Calendar
from desktop import Desktop, single_instance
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
        self.editing = None
        self.active = None
        self.desktop = None
        self.failed = False
        root.report_callback_exception = self.error
        self.popup = None
        root.title("Мои напоминания 2.0")
        root.geometry("940x630")
        root.minsize(840, 550)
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
        dates = ttk.Frame(frame)
        dates.grid(row=1, column=1, sticky="ew")
        self.date = ttk.Entry(dates)
        self.date.pack(side="left", fill="x", expand=True)
        ttk.Button(dates, text="Календарь", command=self.calendar).pack(side="left")
        self.reset_date()
        ttk.Label(frame, text="Описание").grid(row=2, column=0, sticky="w", pady=(8, 2))
        self.description = ScrolledText(frame, height=3, width=30, wrap="word",
                                        font="TkDefaultFont", relief="solid", bd=1)
        self.description.grid(row=3, column=0, columnspan=2, sticky="ew")
        bar = ttk.Frame(frame)
        bar.grid(row=4, column=0, columnspan=2, sticky="ew", pady=12)
        self.save = ttk.Button(bar, text="Добавить", command=self.add)
        self.save.pack(side="left")
        ttk.Button(bar, text="Очистить", command=self.clear).pack(side="left")
        self.info = ttk.Label(bar, foreground="#ac3523")
        self.info.pack(side="left", padx=8)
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
        for label, fn in (("Подробнее", self.details), ("Изменить", self.edit), ("Готово", lambda: self.change(DONE)),
                          ("Отменить напоминание", lambda: self.change(CANCELLED)),
                          ("Удалить", lambda: self.change(None))):
            ttk.Button(actions, text=label, command=fn).pack(side="left", padx=(0, 6))
        self.footer = ttk.Frame(frame)
        self.footer.grid(row=7, column=0, columnspan=2, sticky="ew")
        self.refresh()
        self.timer = root.after(100, self.tick)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def error(self, kind, value, trace):
        logging.error("Ошибка приложения", exc_info=(kind, value, trace))
        messagebox.showerror("Напоминания", f"Не удалось выполнить действие.\n{value}",
                             parent=self.popup or self.root)

    def calendar(self):
        win = tk.Toplevel(self.root)
        win.title("Выберите дату")
        win.transient(self.root)
        try:
            current = datetime.strptime(self.date.get(), FORMAT)
        except ValueError:
            current = datetime.now() + timedelta(minutes=5)
        cal = Calendar(win, locale="ru_RU", selectmode="day", year=current.year,
                       month=current.month, day=current.day, mindate=datetime.now().date())
        cal.pack()

        def apply_date():
            chosen = datetime.combine(cal.selection_get(), current.time())
            self.date.delete(0, "end")
            self.date.insert(0, chosen.strftime(FORMAT))
            win.destroy()

        ttk.Button(win, text="Выбрать", command=apply_date).pack()

    def edit(self):
        row = self.selected()
        if row:
            self.clear()
            self.editing = row["id"]
            self.title.insert(0, row["title"])
            self.description.insert("1.0", row["description"])
            self.date.delete(0, "end")
            self.date.insert(0, display(row))
            self.save.configure(text="Сохранить и запланировать")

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
        if due <= datetime.now():
            return messagebox.showwarning("Дата и время", "Выберите время в будущем.")
        values = (title, self.description.get("1.0", "end-1c"), due)
        if self.editing is None:
            self.db.add(*values)
        else:
            self.db.edit(self.editing, *values)
            self.hide_popup(self.editing)
        self.filter.current(0)
        self.clear()
        self.refresh()

    def clear(self):
        self.editing = None
        self.save.configure(text="Добавить")
        self.title.delete(0, "end")
        self.description.delete("1.0", "end")
        self.reset_date()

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
        if self.editing == key:
            self.clear()
        self.hide_popup(key)
        self.refresh()

    def tick(self):
        try:
            changed = self.db.expire(datetime.now())
            if changed or self.failed:
                self.refresh()
            self.notify()
            self.failed = False
            self.info.configure(text="")
        except sqlite3.Error:
            if not self.failed:
                logging.exception("Ошибка проверки базы")
            self.failed = True
            self.info.configure(text="База недоступна. Повтор через 5 с.")
        finally:
            self.timer = self.root.after(5000 if self.failed else 1000, self.tick)

    def notify(self):
        if self.popup:
            return
        row = self.db.next_due()
        if row is None:
            return
        self.active = row
        # Independent top-level window stays visible when the main window is minimized.
        win = self.popup = tk.Toplevel(self.root)
        win.title("Напоминание · " + display(row))
        win.attributes("-topmost", True)
        win.protocol("WM_DELETE_WINDOW", self.dismiss)
        bar = ttk.Frame(win, padding=10)
        bar.pack(side="bottom", fill="x")
        ttk.Button(bar, text="Готово", command=lambda: self.dismiss(DONE)).pack(side="left")
        ttk.Button(bar, text="Отменено", command=lambda: self.dismiss(CANCELLED)).pack(side="left")
        ttk.Button(bar, text="Отложить на 5 мин", command=self.snooze).pack(side="left")
        ttk.Button(bar, text="Закрыть", command=self.dismiss).pack(side="right")
        self.show_text(win, row)
        win.lift()
        win.bell()

    def snooze(self):
        row = self.active
        self.db.edit(row["id"], row["title"], row["description"],
                     datetime.now() + timedelta(minutes=5))
        self.complete_popup()

    def dismiss(self, status=None):
        if status:
            self.db.finish(self.active["id"], status)
        else:
            self.db.acknowledge(self.active["id"])
        self.complete_popup()

    def complete_popup(self):
        key = self.active["id"]
        if self.editing == key:
            self.clear()
        self.hide_popup(key)
        self.refresh()
        self.notify()

    def hide_popup(self, key):
        if self.active and self.active["id"] == key:
            self.popup.destroy()
            self.popup = self.active = None

    def close(self):
        self.root.after_cancel(self.timer)
        if self.desktop:
            self.desktop.stop()
        self.db.close()
        self.root.destroy()


def main():
    window = tk.Tk()
    window.withdraw()
    try:
        if not single_instance():
            messagebox.showinfo("Напоминания", "Программа уже запущена. Проверьте панель задач и трей.")
            return
        folder = Path(os.environ["LOCALAPPDATA"]) / "Lesson05Reminders"
        folder.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=folder / "errors.log", encoding="utf-8", level=logging.WARNING)
        app = App(window, Database(folder / "reminders.sqlite3"))
        window.deiconify()
        app.desktop = Desktop(app)
        window.mainloop()
    except (OSError, sqlite3.Error) as exc:
        logging.exception("Ошибка запуска")
        messagebox.showerror("Не удалось запустить напоминания", str(exc))


if __name__ == "__main__":
    main()
