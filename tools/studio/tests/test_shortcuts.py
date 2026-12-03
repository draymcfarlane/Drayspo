"""Copy, cut, paste, select all and Ctrl+S, whatever the keyboard layout or Caps Lock."""
import tkinter as tk
from tkinter import ttk

import pytest

import shortcuts


class FakeApp:
    def __init__(self):
        self.draft = {"content": {"items": [{"name": "Hello world"}]}}
        self.dirty = 0

    def mark_dirty(self):
        self.dirty += 1


@pytest.fixture
def root():
    r = tk.Tk()
    r.geometry("400x300+0+0")
    yield r
    r.destroy()


def editor(root):
    import studio
    app = FakeApp()
    ed = studio.ListEditor(root, app, ["content", "items"], [("name", "Name", "text")], "name", lambda: {"name": ""})
    ed.pack(fill="both", expand=True)
    root.update()
    return app, ed


def test_selection_survives_a_list_editor_change(root):
    # Bug in Studio 1.1.0: releasing the A of Ctrl+A ran _changed, which reselected the list row; the list took
    # over the selection, so Ctrl+C then had nothing to copy.
    app, ed = editor(root)
    entry = ed.widgets["name"][0]
    entry.focus_force()
    entry.select_range(0, "end")
    root.update()
    ed._changed()
    root.update()
    assert entry.selection_present()
    assert app.dirty == 0  # nothing changed, so nothing is saved


def test_typing_still_updates_the_item_and_its_row(root):
    app, ed = editor(root)
    entry = ed.widgets["name"][0]
    entry.delete(0, "end")
    entry.insert(0, "Renamed")
    ed._changed()
    assert app.draft["content"]["items"][0]["name"] == "Renamed"
    assert ed.lb.get(0) == "Renamed"
    assert app.dirty == 1


def test_lists_never_take_the_text_selection(root):
    app, ed = editor(root)
    assert int(ed.lb.cget("exportselection")) == 0


@pytest.mark.parametrize("keycode,keysym,windows,expected", [
    (65, "A", True, "select_all"),   # Caps Lock on: keysym is "A", the key code is still 65
    (67, "Cyrillic_es", True, "copy"),  # another keyboard layout: Windows key code still says C
    (86, "v", True, "paste"),
    (88, "x", True, "cut"),
    (90, "z", True, "undo"),
    (83, "s", True, "save"),
    (38, "A", False, "select_all"),  # elsewhere the key name decides, in either case
    (54, "c", False, "copy"),
    (10, "1", False, None),
])
def test_action_for(keycode, keysym, windows, expected):
    assert shortcuts.action_for(keycode, keysym, windows=windows) == expected


def test_ctrl_a_with_caps_lock_selects_all_and_ctrl_c_copies(root):
    saved = []
    shortcuts.install(root, on_save=lambda: saved.append(1))
    e = ttk.Entry(root)
    e.pack()
    e.insert(0, "copy me")
    e.focus_force()
    root.update()
    e.event_generate("<FocusIn>")
    shortcuts.handle(e, "select_all")
    assert e.selection_present() and e.selection_get() == "copy me"
    shortcuts.handle(e, "copy")
    root.update()
    assert root.clipboard_get() == "copy me"


def test_text_widget_select_all(root):
    shortcuts.install(root, on_save=lambda: None)
    t = tk.Text(root)
    t.pack()
    t.insert("1.0", "line one\nline two")
    shortcuts.handle(t, "select_all")
    assert t.get("sel.first", "sel.last") == "line one\nline two"


def test_entry_undo_goes_back_one_change(root):
    shortcuts.install(root, on_save=lambda: None)
    e = ttk.Entry(root)
    e.pack()
    e.insert(0, "first")
    shortcuts.remember(e)
    e.delete(0, "end")
    e.insert(0, "second")
    shortcuts.remember(e)
    shortcuts.handle(e, "undo")
    assert e.get() == "first"


def test_ctrl_s_saves(root):
    saved = []
    shortcuts.install(root, on_save=lambda: saved.append(1))
    shortcuts.on_key(root, keycode=83, keysym="s", widget=root)
    assert saved == [1]


def test_right_click_menu_has_the_four_actions(root):
    shortcuts.install(root, on_save=lambda: None)
    e = ttk.Entry(root)
    e.pack()
    menu = shortcuts.context_menu(e)
    labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) == "command"]
    assert labels == ["Cut", "Copy", "Paste", "Select all"]


def test_studio_turns_the_shortcuts_on(studio_home, monkeypatch):
    from fakes import open_studio, site_default
    app = open_studio(studio_home, site_default())
    try:
        pushed = []
        monkeypatch.setattr(app, "push_draft", lambda: pushed.append(1))
        shortcuts.on_key(app, keycode=83, keysym="s")
        assert pushed == [1]
        assert app.bind_class("TEntry", "<FocusIn>")  # fields get the DrayKeys tag when focused
    finally:
        app.destroy()
