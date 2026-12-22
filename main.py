import ui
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

FORMAT = "%d.%m.%Y %H:%M:%S"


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
        ui.build(self)
        self.refresh()
        self.timer = root.after(100, self.tick)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def toggle_theme(self):
        self.db.set_dark(not self.dark)
        self.dark = not self.dark
        ui.theme(self)

    def quick(self, minutes):
        self.date.delete(0, "end")
        self.date.insert(0, (datetime.now() + timedelta(minutes=minutes)).strftime(FORMAT))
        self.add()

    def parse_date(self):
        value = self.date.get().strip()
        try:
            return datetime.strptime(value, FORMAT)
        except ValueError:
            return datetime.strptime(value, "%d.%m.%Y %H:%M")

    def error(self, kind, value, trace):
        logging.error("Ошибка приложения", exc_info=(kind, value, trace))
        messagebox.showerror("Напоминания", f"Не удалось выполнить действие.\n{value}",
                             parent=self.popup or self.root)

    def calendar(self):
        win = tk.Toplevel(self.root)
        win.title("Выберите дату")
        win.transient(self.root)
        try:
            current = self.parse_date()
        except ValueError:
            current = datetime.now() + timedelta(minutes=5)
        bg, fg = self.colors["bg"], self.colors["fg"]
        cal = Calendar(win, background=bg, foreground=fg, normalbackground=bg,
                       normalforeground=fg, weekendbackground=bg, weekendforeground=fg,
                       headersbackground=bg, headersforeground=fg, locale="ru_RU", selectmode="day", year=current.year,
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
            if (self.title.get() or self.description.get("1.0", "end-1c")) and not messagebox.askyesno(
                    "Изменить", "Заменить содержимое формы выбранной записью?"):
                return
            self.clear()
            self.heading.configure(text="Редактирование")
            self.priority.set(row["priority"])
            self.cycle.set(row["cycle"])
            self.editing = row["id"]
            self.title.insert(0, row["title"])
            self.description.insert("1.0", row["description"])
            self.date.delete(0, "end")
            self.date.insert(0, display(row))
            self.save.configure(text="Сохранить")

    def reset_date(self):
        self.date.delete(0, "end")
        self.date.insert(0, (datetime.now() + timedelta(minutes=5)).strftime(FORMAT))

    def add(self):
        title = self.title.get().strip()
        if not title:
            return messagebox.showwarning("Заголовок", "Введите заголовок напоминания.")
        try:
            due = self.parse_date()
        except ValueError:
            return messagebox.showwarning("Дата и время", "Используйте формат ДД.ММ.ГГГГ ЧЧ:ММ.")
        if due <= datetime.now():
            return messagebox.showwarning("Дата и время", "Выберите время в будущем.")
        values = (title, self.description.get("1.0", "end-1c"), due,
                  self.priority.get(), self.cycle.get())
        if self.editing is None:
            self.db.add(*values)
        else:
            self.db.edit(self.editing, *values)
            self.hide_popup(self.editing)
        self.filter.current(0)
        if self.query.get():
            self.query.set("")
        self.clear()
        self.refresh()

    def clear(self):
        self.editing = None
        self.heading.configure(text="Новое напоминание")
        self.priority.current(1)
        self.cycle.current(0)
        self.save.configure(text="Добавить")
        self.title.delete(0, "end")
        self.description.delete("1.0", "end")
        self.reset_date()

    def refresh(self, event=None):
        selected = self.table.selection()
        status = self.filter.get() if self.filter.current() else None
        try:
            rows = self.db.rows(status, self.query.get())
        except sqlite3.Error:
            self.failed = True
            raise
        self.visible = {str(r["id"]): r for r in rows}
        self.table.delete(*self.table.get_children())
        self.count.configure(text=f"Задачи  ·  {len(self.visible)}")
        for key, r in self.visible.items():
            self.table.insert("", "end", iid=key, tags=(r["status"],),
                              values=(display(r), r["title"], r["priority"], r["cycle"], r["status"]))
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

    def show_text(self, win, row):
        text = ScrolledText(win, width=48, height=9, wrap="word", font=("Segoe UI", 11),
                            padx=14, pady=10, relief="flat")
        win.body = text
        text.configure(**self.colors)
        text.pack(fill="both", expand=True)
        text.tag_configure("heading", font=("Segoe UI", 14, "bold"))
        text.insert("end", row["title"] + "\n\n", "heading")
        text.insert("end", f'{row["priority"]} приоритет   ·   {row["cycle"]}\n\n')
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
        if self.editing == key and not status:
            self.editing = None
            self.heading.configure(text="Черновик")
            self.save.configure(text="Добавить")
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
        ttk.Button(bar, text="Отменить серию" if row["cycle"] != "Без повтора" else "Отменить", command=lambda: self.dismiss(CANCELLED)).pack(side="left")
        delay = ttk.Frame(win, padding=8)
        delay.pack(side="bottom", fill="x")
        ttk.Label(delay, text="Отложить на", style="Muted.TLabel").pack(anchor="w")
        ui.shortcuts(delay, self.snooze)
        ttk.Button(bar, text="Закрыть", command=self.dismiss).pack(side="right")
        self.show_text(win, row)
        win.lift()
        win.bell()

    def snooze(self, minutes=5):
        self.db.snooze(self.active["id"], datetime.now() + timedelta(minutes=minutes))
        self.complete_popup()

    def dismiss(self, status=None):
        if status:
            self.db.finish(self.active["id"], status)
        else:
            self.db.acknowledge(self.active["id"])
        self.complete_popup()

    def complete_popup(self):
        key = self.active["id"]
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
