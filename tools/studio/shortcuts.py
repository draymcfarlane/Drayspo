"""Copy, cut, paste, select all and undo in every text field, a right-click menu, and Ctrl+S to save.

The keys are matched by their Windows key code, so they work with Caps Lock on or another keyboard layout.
Each text field gets a "DrayKeys" binding tag in front of its own, the first time it gets focus, so these run
before (and instead of) Tk's own bindings for the same keys.
"""
from __future__ import annotations

import sys
import tkinter as tk

WINDOWS = sys.platform == "win32"
VK = {65: "select_all", 67: "copy", 86: "paste", 88: "cut", 90: "undo", 89: "redo", 83: "save"}
KEYS = {"a": "select_all", "c": "copy", "v": "paste", "x": "cut", "z": "undo", "y": "redo", "s": "save"}
CLASSES = ("Entry", "TEntry", "Text", "TCombobox", "TSpinbox", "Spinbox")
TAG = "DrayKeys"
HISTORY = 50

_on_save = None


def action_for(keycode: int, keysym: str, windows: bool = WINDOWS) -> str | None:
    if windows and keycode in VK:
        return VK[keycode]
    return KEYS.get((keysym or "").lower())


def _is_text(w) -> bool:
    return isinstance(w, tk.Text)


def _editable(w) -> bool:
    try:
        return str(w.cget("state")) not in ("disabled", "readonly")
    except tk.TclError:
        return True


def remember(w) -> None:
    """Note the field's current text for Ctrl+Z (entries; Text keeps its own undo)."""
    if _is_text(w):
        return
    try:
        value = w.get()
    except tk.TclError:
        return
    stack = getattr(w, "_dray_undo", None)
    if stack is None:
        stack = w._dray_undo = []
    if not stack or stack[-1] != value:
        stack.append(value)
        del stack[:-HISTORY]


def handle(w, action: str) -> bool:
    """Do one action on a text field. True when it was handled."""
    if action == "select_all":
        if _is_text(w):
            w.tag_add("sel", "1.0", "end-1c")
            w.mark_set("insert", "end-1c")
        else:
            w.select_range(0, "end")
            w.icursor("end")
        return True
    if action == "copy":
        w.event_generate("<<Copy>>")
        return True
    if action in ("cut", "paste"):
        if _editable(w):
            w.event_generate("<<Cut>>" if action == "cut" else "<<Paste>>")
            w.after_idle(lambda: remember(w))
        return True
    if action == "undo":
        if _is_text(w):
            try:
                w.edit_undo()
            except tk.TclError:
                pass
            return True
        stack = getattr(w, "_dray_undo", [])
        if len(stack) > 1 and _editable(w):
            stack.pop()
            w.delete(0, "end")
            w.insert(0, stack[-1])
            w.event_generate("<KeyRelease>")  # so editors save the change, as if typed
        return True
    if action == "redo":
        if _is_text(w):
            try:
                w.edit_redo()
            except tk.TclError:
                pass
        return True
    return False


def on_key(root, keycode: int, keysym: str, widget=None) -> str | None:
    action = action_for(keycode, keysym)
    if action == "save":
        if _on_save:
            _on_save()
        return "break"
    if action and widget is not None and widget.winfo_class() in CLASSES and handle(widget, action):
        return "break"
    return None


def context_menu(w) -> tk.Menu:
    from studio import PANEL, PRIMARY, TEXT
    m = tk.Menu(w, tearoff=False, bg=PANEL, fg=TEXT, activebackground=PRIMARY, activeforeground="#FFFFFF")
    m.add_command(label="Cut", command=lambda: handle(w, "cut"))
    m.add_command(label="Copy", command=lambda: handle(w, "copy"))
    m.add_command(label="Paste", command=lambda: handle(w, "paste"))
    m.add_separator()
    m.add_command(label="Select all", command=lambda: handle(w, "select_all"))
    return m


def _tag(event):
    w = event.widget
    tags = w.bindtags()
    if TAG not in tags:
        w.bindtags((TAG,) + tags)
    remember(w)


def _popup(event):
    w = event.widget
    w.focus_set()
    m = context_menu(w)
    try:
        m.tk_popup(event.x_root, event.y_root)
    finally:
        m.grab_release()
    return "break"


def install(root, on_save) -> None:
    """Turn the shortcuts on for every text field in Studio."""
    global _on_save
    _on_save = on_save
    for cls in CLASSES:
        root.bind_class(cls, "<FocusIn>", _tag, add="+")
        root.bind_class(cls, "<Button-3>", _popup, add="+")
    root.bind_class(TAG, "<Control-KeyPress>", lambda e: on_key(root, e.keycode, e.keysym, e.widget))
    root.bind_class(TAG, "<KeyRelease>", lambda e: remember(e.widget), add="+")
    # Ctrl+S anywhere, not only in text fields.
    root.bind_all("<Control-KeyPress>", lambda e: on_key(root, e.keycode, e.keysym) if
                  action_for(e.keycode, e.keysym) == "save" else None, add="+")
