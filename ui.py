import tkinter as tk
from tkinter import ttk
from database import PRIORITIES, REPEATS, STATUSES, DONE, CANCELLED, LATE

MINUTES = (1, 3, 5, 10, 15, 20, 30, 45, 60)


def shortcuts(parent, callback, columns=3):
    grid = ttk.Frame(parent)
    grid.pack(fill="x", pady=4)
    for i, minutes in enumerate(MINUTES):
        grid.columnconfigure(i % columns, weight=1, uniform="time")
        label = "1 час" if minutes == 60 else f"{minutes} мин"
        ttk.Button(grid, text=label, width=6, command=lambda m=minutes: callback(m)).grid(
            row=i // columns, column=i % columns, sticky="ew", padx=2, pady=2)


def theme(a):
    dark = a.dark
    bg, card, ink, muted, field, accent, hover, danger = (
        ("#101625", "#1a2437", "#edf3ff", "#adbed8", "#273650", "#375bd4", "#344969", "#ff9f91")
        if dark else
        ("#eef2f8", "#ffffff", "#18243d", "#50617b", "#edf2fa", "#3155cb", "#dce6fc", "#ae3428")
    )
    style = ttk.Style()
    style.configure(".", background=card, foreground=ink, font=("Segoe UI", 10),
                    bordercolor=field, lightcolor=card, darkcolor=card, arrowcolor=ink)
    style.configure("Base.TFrame", background=bg)
    style.configure("Title.TLabel", background=bg, font=("Segoe UI", 19, "bold"))
    style.configure("Section.TLabel", font=("Segoe UI", 13, "bold"))
    style.configure("Muted.TLabel", foreground=muted)
    style.configure("Error.TLabel", foreground=danger)
    style.configure("TButton", padding=(7, 5), background=field, borderwidth=0)
    style.map("TButton", background=[("active", hover)], foreground=[("disabled", muted)])
    style.configure("Primary.TButton", background=accent, foreground="white")
    style.map("Primary.TButton", background=[("active", "#2246ad")])
    style.configure("Danger.TButton", foreground=danger)
    style.map("TCheckbutton", background=[("active", hover)])
    for name in ("TCombobox", "TEntry"):
        style.configure(name, fieldbackground=field, insertcolor=ink, padding=5)
        style.map(name, fieldbackground=[("readonly", field)], foreground=[("readonly", ink)])
    style.configure("Treeview", rowheight=36, background=card, fieldbackground=card,
                    borderwidth=0, foreground=ink)
    style.map("Treeview", background=[("selected", accent)], foreground=[("selected", "white")])
    style.configure("Treeview.Heading", background=field, foreground=muted, padding=6,
                    font=("Segoe UI", 9, "bold"), relief="flat")
    style.map("Treeview.Heading", background=[("active", hover)])
    a.root.configure(bg=bg)
    a.root.option_add("*Listbox.background", field)
    a.root.option_add("*Listbox.foreground", ink)
    a.colors = dict(bg=field, fg=ink, insertbackground=ink, selectbackground=accent,
                    selectforeground="white")
    a.description.configure(**a.colors)
    for win in a.root.winfo_children():
        if isinstance(win, tk.Toplevel) and hasattr(win, "body"):
            win.body.configure(**a.colors)
    a.table.tag_configure(LATE, foreground=danger)
    a.table.tag_configure(DONE, foreground="#58d9ad" if dark else "#087455")
    a.table.tag_configure(CANCELLED, foreground=muted)
    a.switch.configure(text="Светлая тема" if dark else "Тёмная тема")


def build(a):
    root = a.root
    root.title("Мои напоминания 3.0")
    root.geometry(f"{min(1190, root.winfo_screenwidth()-40)}x{min(760, root.winfo_screenheight()-90)}")
    root.minsize(910, 640)
    ttk.Style().theme_use("clam")
    root.option_add("*Font", ("Segoe UI", 10))
    head = ttk.Frame(root, style="Base.TFrame")
    head.pack(fill="x", padx=18, pady=10)
    ttk.Label(head, text="Мои напоминания", style="Title.TLabel").pack(side="left")
    a.switch = ttk.Button(head, command=a.toggle_theme)
    a.switch.pack(side="right")
    a.info = ttk.Label(head, style="Error.TLabel")
    a.info.pack(side="right", padx=10)
    a.footer = ttk.Frame(root, padding=(12, 6))
    a.footer.pack(side="bottom", fill="x")
    panel = ttk.Frame(root, padding=14)
    panel.pack(side="left", fill="y", padx=(16, 10), pady=(0, 10))
    a.heading = ttk.Label(panel, text="Новое напоминание", style="Section.TLabel")
    a.heading.pack(anchor="w")

    def label(text):
        ttk.Label(panel, text=text, style="Muted.TLabel").pack(anchor="w", pady=(6, 2))

    label("Заголовок")
    a.title = ttk.Entry(panel, width=34)
    a.title.pack(fill="x")
    label("Описание")
    a.description = tk.Text(panel, height=3, width=25, wrap="word", relief="flat", padx=6, pady=5)
    a.description.pack(fill="both", expand=True)
    label("Дата и время")
    dates = ttk.Frame(panel)
    dates.pack(fill="x")
    a.date = ttk.Entry(dates, width=20)
    a.date.pack(side="left", expand=True, fill="x")
    ttk.Button(dates, text="Календарь", command=a.calendar).pack(side="right", padx=(5, 0))
    a.reset_date()
    options = ttk.Frame(panel)
    options.pack(fill="x", pady=7)
    for i, (name, values) in enumerate((("Приоритет", PRIORITIES), ("Повтор", REPEATS))):
        options.columnconfigure(i, weight=1)
        ttk.Label(options, text=name, style="Muted.TLabel").grid(row=0, column=i, sticky="w")
        box = ttk.Combobox(options, values=values, state="readonly", width=11+i*3)
        box.grid(row=1, column=i, sticky="ew", padx=1)
        box.current(1-i)
        if i:
            a.cycle = box
        else:
            a.priority = box
    actions = ttk.Frame(panel)
    actions.pack(fill="x", pady=4)
    a.save = ttk.Button(actions, text="Добавить", style="Primary.TButton", command=a.add)
    a.save.pack(side="left", expand=True, fill="x")
    ttk.Button(actions, text="Очистить", command=a.clear).pack(side="right", padx=(6, 0))
    label("Напомнить через  ·  сразу сохранить")
    shortcuts(panel, a.quick)
    right = ttk.Frame(root, padding=12)
    right.pack(fill="both", expand=True, padx=(0, 16), pady=(0, 10))
    a.count = ttk.Label(right, style="Section.TLabel")
    a.count.pack(anchor="w", pady=(0, 8))
    search = ttk.Frame(right)
    search.pack(fill="x", pady=(0, 10))
    ttk.Label(search, text="Поиск", style="Muted.TLabel").pack(side="left", padx=(0, 6))
    a.query = tk.StringVar()
    entry = ttk.Entry(search, textvariable=a.query, width=15)
    entry.pack(side="left", fill="x", expand=True)
    root.bind("<Control-f>", lambda e: entry.focus_set())
    ttk.Button(search, text="×", width=2, command=lambda: a.query.set("")).pack(side="left")
    a.filter = ttk.Combobox(search, state="readonly", values=("Все статусы", *STATUSES), width=14)
    a.filter.current(0)
    a.filter.pack(side="right", padx=(10, 0))
    a.filter.bind("<<ComboboxSelected>>", a.refresh)
    buttons = ttk.Frame(right)
    buttons.pack(side="bottom", fill="x", pady=(10, 0))
    for title, cmd, style in (
        ("Готово", lambda: a.change(DONE), "Primary.TButton"),
        ("Изменить", a.edit, "TButton"), ("Подробнее", a.details, "TButton"),
        ("Отменить", lambda: a.change(CANCELLED), "TButton"),
        ("Удалить", lambda: a.change(None), "Danger.TButton")
    ):
        ttk.Button(buttons, text=title, command=cmd, style=style, width=9).pack(side="left", padx=2)
    cols = ("date", "title", "priority", "cycle", "status")
    a.table = ttk.Treeview(right, columns=cols, show="headings", selectmode="browse")
    for key, title, size in zip(cols, ("Когда", "Заголовок", "Приоритет", "Повтор", "Статус"),
                                (161, 175, 95, 119, 110)):
        a.table.heading(key, text=title, anchor="w")
        a.table.column(key, width=size, stretch=key == "title", minwidth=100 if key == "title" else size)
    for direction, side, fill in (("x", "bottom", "x"), ("y", "right", "y")):
        scroll = ttk.Scrollbar(right, orient="horizontal" if direction == "x" else "vertical",
                               command=getattr(a.table, direction + "view"))
        scroll.pack(side=side, fill=fill)
        a.table.configure(**{direction + "scrollcommand": scroll.set})
    a.table.pack(fill="both", expand=True)
    a.table.bind("<Double-1>", a.details)
    a.query.trace_add("write", lambda *_: a.refresh())
    a.dark = a.db.dark()
    theme(a)
    a.title.focus_set()
