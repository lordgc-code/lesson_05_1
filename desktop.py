import ctypes
import sys
import winreg
from pathlib import Path
from queue import SimpleQueue
from tkinter import BooleanVar, ttk

import pystray
from PIL import Image, ImageDraw

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Lesson05Reminders"


def single_instance():
    # Windows releases the handle when this process exits.
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateMutexW.restype = ctypes.c_void_p
    if not api.CreateMutexW(None, False, "Local\\" + NAME):
        raise ctypes.WinError(ctypes.get_last_error())
    return ctypes.get_last_error() != 183


class Desktop:
    def __init__(self, app):
        self.app = app
        self.events = SimpleQueue()
        image = Image.new("RGBA", (64, 64))
        draw = ImageDraw.Draw(image)
        draw.ellipse((2, 2, 62, 62), fill="#175ab4", outline="white", width=4)
        draw.line([(32, 13), (32, 32), (46, 40)], fill="white", width=5)
        self.icon = pystray.Icon(NAME, image, "Мои напоминания", pystray.Menu(
            pystray.MenuItem("Открыть", lambda: self.events.put("open"), default=True),
            pystray.MenuItem("Выход", lambda: self.events.put("exit"))
        ))
        self.icon.run_detached()
        self.hide = ttk.Button(app.footer, text="Скрыть в трей", command=app.root.withdraw,
                               state="disabled")
        self.hide.pack(side="left")
        self.auto = BooleanVar(value=self.enabled())
        ttk.Checkbutton(app.footer, text="Запускать при входе в Windows", variable=self.auto,
                        command=self.toggle).pack(side="right")
        self.poll()

    def poll(self):
        if self.icon.visible:
            self.hide.configure(state="normal")
        if not self.events.empty():
            if self.events.get() == "exit":
                self.app.close()
                return
            self.app.root.deiconify()
            self.app.root.lift()
        self.timer = self.app.root.after(250, self.poll)

    def stop(self):
        self.app.root.after_cancel(self.timer)
        self.icon.stop()

    @staticmethod
    def enabled():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
                winreg.QueryValueEx(key, NAME)
                return True
        except FileNotFoundError:
            return False

    def toggle(self):
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
                if self.auto.get():
                    python = Path(sys.executable).with_name("pythonw.exe")
                    script = Path(__file__).with_name("main.py").resolve()
                    winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, f'"{python}" "{script}"')
                elif self.enabled():
                    winreg.DeleteValue(key, NAME)
        finally:
            self.auto.set(self.enabled())
