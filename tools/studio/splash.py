"""The animated splash screen shown while Studio loads."""
from __future__ import annotations

import time
import tkinter as tk
from pathlib import Path
from typing import Callable

BG, TEXT, MUTED, PRIMARY, ACCENT_TEXT, BORDER = "#0B0B14", "#F5F5F7", "#A9A6BC", "#7C3AED", "#C4B5FD", "#2E2A40"
W, H = 560, 340
MIN_SHOW = 1.5      # seconds: never just a flash
FRAME_MS = 100


class Splash(tk.Toplevel):
    def __init__(self, root: tk.Misc, version: str, frames_dir: Path):
        super().__init__(root, bg=BG, highlightthickness=1, highlightbackground=BORDER)
        self.overrideredirect(True)
        self.t0 = time.monotonic()
        x = max(0, (self.winfo_screenwidth() - W) // 2)
        y = max(0, (self.winfo_screenheight() - H) // 2)
        self.geometry(f"{W}x{H}+{x}+{y}")
        self.c = tk.Canvas(self, width=W, height=H, bg=BG, highlightthickness=0, bd=0)
        self.c.pack()
        self.frames: list[tk.PhotoImage] = []
        for p in sorted(Path(frames_dir).glob("frame-*.png")):
            try:
                self.frames.append(tk.PhotoImage(master=self, file=str(p)))
            except tk.TclError:
                pass
        self._img = self.c.create_image(W - 290, 22, anchor="nw", image=self.frames[0]) if self.frames else None
        self.c.create_text(40, 92, anchor="nw", text="Drayspo", fill=TEXT, font=("Segoe UI Semibold", 30))
        self.c.create_text(40, 136, anchor="nw", text="Studio", fill=ACCENT_TEXT, font=("Segoe UI Semibold", 30))
        self.c.create_text(42, 186, anchor="nw", text=f"v{version}", fill=MUTED, font=("Segoe UI", 10))
        self._status = self.c.create_text(40, H - 58, anchor="w", text="Starting…", fill="#DCD9EA", font=("Segoe UI", 10))
        self._count = self.c.create_text(W - 40, H - 58, anchor="e", text="", fill=MUTED, font=("Segoe UI", 10))
        self.c.create_rectangle(40, H - 38, W - 40, H - 34, fill="#221F30", outline="")
        self._bar = self.c.create_rectangle(40, H - 38, 40, H - 34, fill=PRIMARY, outline="")
        self._i = 0
        self._closing = False
        self._tick_job = None
        self._fade_job = None
        self.lift()
        try:
            self.attributes("-topmost", True)
        except tk.TclError:
            pass
        self._tick()

    def _tick(self):
        if self._closing or not self.winfo_exists():
            return
        if self.frames and self._img is not None:
            self._i = (self._i + 1) % len(self.frames)
            self.c.itemconfigure(self._img, image=self.frames[self._i])
        self._tick_job = self.after(FRAME_MS, self._tick)

    def step(self, n: int, total: int, text: str):
        self.c.itemconfigure(self._status, text=f"{text}…")
        self.c.itemconfigure(self._count, text=f"{n} of {total}")
        self.c.coords(self._bar, 40, H - 38, 40 + (W - 80) * n / total, H - 34)

    def status_text(self) -> str:
        return self.c.itemcget(self._status, "text")

    def count_text(self) -> str:
        return self.c.itemcget(self._count, "text")

    def finish(self, then: Callable[[], None]):
        """Close after at least MIN_SHOW seconds, with a short fade, then call `then`."""
        wait = max(0.0, MIN_SHOW - (time.monotonic() - self.t0))
        self._fade_job = self.after(int(wait * 1000), lambda: self._fade(1.0, then))

    def _fade(self, alpha: float, then: Callable[[], None]):
        self._closing = True
        try:
            if alpha > 0:
                self.attributes("-alpha", alpha)
                self._fade_job = self.after(25, lambda: self._fade(round(alpha - 0.1, 2), then))
                return
        except tk.TclError:
            pass
        # Never destroy the splash inside its own after() callback: tkinter would then delete
        # a command name that the next callback (the main window's fade-in) can reuse.
        self.withdraw()
        self.master.after(0, lambda: self._close(then))

    def _close(self, then: Callable[[], None]):
        for job in (self._tick_job, self._fade_job):
            if job is not None:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        self.destroy()
        then()
