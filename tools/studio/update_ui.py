"""The "A new version is ready" dialog and the update card in Studio's sidebar."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from tkinter import ttk
from typing import Callable

import versioning

BG, PANEL, FIELD, TEXT, MUTED, PRIMARY = "#13111C", "#16131F", "#1E1B2B", "#F5F5F7", "#A9A6BC", "#7C3AED"
BORDER, RED = "#2E2A40", "#F87171"


def _styles(master):
    s = ttk.Style(master)
    for name, color in (("Update", PRIMARY), ("Failed", RED)):
        s.configure(f"{name}.Horizontal.TProgressbar", troughcolor="#221F30", background=color, bordercolor=BORDER,
                    lightcolor=color, darkcolor=color, thickness=14)


class UpdateDialog(tk.Toplevel):
    def __init__(self, master, installed: str, update, on_update: Callable[[], None], on_later: Callable[[], None]):
        super().__init__(master, bg=BG, highlightthickness=1, highlightbackground=BORDER)
        _styles(self)
        self.title("Drayspo Studio")
        self.resizable(False, False)
        self.transient(master)
        self.update_info, self.on_update, self.on_later = update, on_update, on_later
        self.failed = False
        self.protocol("WM_DELETE_WINDOW", self.later)
        body = tk.Frame(self, bg=BG, padx=28, pady=24)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="A new version is ready", bg=BG, fg=TEXT, font=("Segoe UI Semibold", 20),
                 anchor="w").pack(fill="x")
        tk.Label(body, text=f"Version {update.version} is out. You have version {installed}.", bg=BG, fg=MUTED,
                 font=("Segoe UI", 10), anchor="w").pack(fill="x", pady=(6, 16))
        tk.Label(body, text="What's new", bg=BG, fg=TEXT, font=("Segoe UI Semibold", 10), anchor="w").pack(fill="x")
        box = tk.Frame(body, bg=FIELD)
        box.pack(fill="x", pady=(8, 16))
        self.notes = tk.Text(box, height=9, width=64, wrap="word", bg=FIELD, fg="#DCD9EA", relief="flat", bd=0,
                             font=("Segoe UI", 10), padx=14, pady=12, highlightthickness=0, spacing2=2, spacing3=6)
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.notes.yview)
        self.notes.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.notes.pack(side="left", fill="both", expand=True)
        self.notes.insert("1.0", versioning.whats_new(update.notes, installed) or "No notes for this version.")
        self.notes.configure(state="disabled")

        self.status_lbl = tk.Label(body, text="", bg=BG, fg="#DCD9EA", font=("Segoe UI", 10), anchor="w",
                                   wraplength=540, justify="left")
        self.status_lbl.pack(fill="x")
        self.bar = ttk.Progressbar(body, orient="horizontal", mode="determinate", maximum=100,
                                   style="Update.Horizontal.TProgressbar")
        self.bar.pack(fill="x", pady=(8, 18))

        row = tk.Frame(body, bg=BG)
        row.pack(fill="x")
        self.release_link = tk.Label(row, text="Release page", bg=BG, fg=MUTED, cursor="hand2",
                                     font=("Segoe UI", 10, "underline"))
        self.release_link.pack(side="left")
        self.release_link.bind("<Button-1>", lambda e: webbrowser.open(update.page_url or
                                                                       "https://github.com/draymcfarlane/Drayspo/releases"))
        self.later_btn = tk.Button(row, text="Later", command=self.later, bg=BG, fg="#DCD9EA", relief="flat",
                                   highlightthickness=1, highlightbackground="#3A3550", bd=0, padx=26, pady=12,
                                   font=("Segoe UI", 10), activebackground=FIELD, activeforeground=TEXT)
        self.later_btn.pack(side="right")
        self.update_btn = tk.Button(row, text="UPDATE NOW", command=self.update_now, bg=PRIMARY, fg="#FFFFFF",
                                    relief="flat", bd=0, padx=34, pady=12, font=("Segoe UI Black", 13),
                                    activebackground="#6D28D9", activeforeground="#FFFFFF",
                                    disabledforeground="#8C88A3")
        self.update_btn.pack(side="right", padx=12)
        self.update_idletasks()
        x = master.winfo_rootx() + max(0, (master.winfo_width() - self.winfo_reqwidth()) // 2)
        y = master.winfo_rooty() + 70
        self.geometry(f"+{x}+{y}")

    def notes_text(self) -> str:
        return self.notes.get("1.0", "end").rstrip("\n")

    def update_now(self):
        self.failed = False
        self.bar.configure(style="Update.Horizontal.TProgressbar")
        self.on_update()

    def later(self):
        self.on_later()
        self.destroy()

    def busy(self, on: bool):
        self.update_btn.configure(state="disabled" if on else "normal", bg="#2A2638" if on else PRIMARY)
        self.later_btn.configure(state="disabled" if on else "normal")

    def set_progress(self, pct: int, text: str):
        self.bar["value"] = max(0, min(100, pct))
        self.status_lbl.configure(text=text, fg="#DCD9EA")

    def fail(self, text: str):
        self.failed = True
        self.bar.configure(style="Failed.Horizontal.TProgressbar")
        self.status_lbl.configure(text=text, fg="#FCA5A5")
        self.busy(False)
        self.update_btn.configure(text="Try again")

    def info(self, text: str):
        self.status_lbl.configure(text=text, fg="#DCD9EA")


class UpdateCard(tk.Frame):
    """Sits under the sidebar tabs: shown only while an update is available or installing."""

    def __init__(self, master):
        super().__init__(master, bg=PANEL)
        self.inner = None

    def _box(self):
        if self.inner is not None:
            self.inner.destroy()
        self.inner = tk.Frame(self, bg="#191428", highlightthickness=1, highlightbackground=PRIMARY, padx=12, pady=12)
        self.inner.pack(fill="x", pady=(6, 0))
        return self.inner

    def _button(self, parent, text, cmd):
        tk.Button(parent, text=text, command=cmd, bg=FIELD, fg=TEXT, relief="flat", bd=0, highlightthickness=1,
                  highlightbackground="#3A3550", pady=6, font=("Segoe UI", 10), activebackground="#2A2638",
                  activeforeground=TEXT).pack(fill="x", pady=(6, 0))

    def show_available(self, version: str, on_update: Callable[[], None], on_whats_new: Callable[[], None]):
        box = self._box()
        tk.Label(box, text="Update available", bg="#191428", fg=TEXT, font=("Segoe UI Semibold", 10), anchor="w").pack(fill="x")
        tk.Label(box, text=f"v{version} is ready to install", bg="#191428", fg=MUTED, font=("Segoe UI", 9),
                 anchor="w").pack(fill="x", pady=(2, 2))
        self._button(box, "Update", on_update)
        self._button(box, "What's new", on_whats_new)

    def show_progress(self, pct: int):
        box = self.inner if self.inner is not None and getattr(self, "_pct_lbl", None) and self._pct_lbl.winfo_exists() else None
        if box is None:
            box = self._box()
            self._pct_lbl = tk.Label(box, text="", bg="#191428", fg=TEXT, font=("Segoe UI Semibold", 10), anchor="w")
            self._pct_lbl.pack(fill="x")
            self._pct_bar = ttk.Progressbar(box, orient="horizontal", mode="determinate", maximum=100,
                                            style="Update.Horizontal.TProgressbar")
            self._pct_bar.pack(fill="x", pady=(6, 0))
        self._pct_lbl.configure(text=f"{pct}%")
        self._pct_bar["value"] = pct

    def hide(self):
        if self.inner is not None:
            self.inner.destroy()
            self.inner = None
