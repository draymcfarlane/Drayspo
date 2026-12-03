"""The folding sidebar: your categories (no icons), a guide line and dot for your place, Settings at the bottom."""
import copy
import tkinter as tk

import pytest

import categories as c
from sidebar import Sidebar


def model(off=(), hidden_cat=None, hidden=()):
    lay = {"sectionOrder": list(c.SECTION_IDS), "hiddenSections": list(hidden),
           "categories": copy.deepcopy(c.DEFAULT_CATEGORIES)}
    for sid in off:
        c.take_off_site(lay, sid)
    if hidden_cat:
        c.set_category_hidden(lay, hidden_cat, True)
    return c.sidebar_model(lay, lay["hiddenSections"])


@pytest.fixture
def sb():
    root = tk.Tk()
    root.geometry("260x900+0+0")
    calls = {"select": [], "toggle": [], "check": 0}
    s = Sidebar(root, on_select=calls["select"].append, on_toggle=lambda cid, o: calls["toggle"].append((cid, o)),
                on_check_updates=lambda: calls.__setitem__("check", calls["check"] + 1), version="1.0")
    s.pack(side="left", fill="y")
    s.calls = calls
    root.update()
    yield s
    root.destroy()


def test_rows_follow_the_categories(sb):
    sb.render(model(), "Tools", {}, {"Tools": 35})
    rows = sb.rows()
    assert rows[0] == ("Home", "Hero card")
    assert ("Work", "GitHub · automatic") in rows
    assert rows[-3:] == [("Settings", "Categories"), ("Settings", "Resume"), ("Settings", "Advanced")]


def test_clicking_a_category_folds_it(sb):
    sb.render(model(), "Tools", {}, {})
    assert ("Home", "Profile") in sb.visible_rows()
    sb.click_category("home")
    assert sb.calls["toggle"] == [("home", False)]
    assert ("Home", "Profile") not in sb.visible_rows()
    assert ("Work", "Projects") in sb.visible_rows()


def test_not_on_the_site_starts_folded(sb):
    sb.render(model(off=["music"]), "Tools", {}, {})
    assert ("Not on the site", "Music") in sb.rows()
    assert ("Not on the site", "Music") not in sb.visible_rows()
    assert "Not on the site" in sb.category_labels()


def test_the_current_tab_is_highlighted_and_follows_selection(sb):
    sb.render(model(), "Tools", {}, {})
    assert sb.highlighted() == "Tools"
    sb.set_current("Projects")
    assert sb.highlighted() == "Projects"
    sb.set_current("Advanced")
    assert sb.highlighted() == "Advanced"


def test_clicking_a_row_selects_its_tab(sb):
    sb.render(model(), "Tools", {}, {})
    sb.click_tab("Thoughts")
    sb.click_tab("Resume")
    assert sb.calls["select"] == ["Thoughts", "Resume"]


def test_auto_chip_count_and_hidden_marks(sb):
    sb.render(model(hidden=["music"], hidden_cat="contact"), "Tools", {}, {"Tools": 35})
    assert sb.chips() == {"GitHub": "AUTO", "Tools": "35"}
    assert ("Personal", "Music · hidden") in sb.rows()
    assert "Contact · hidden" in sb.category_labels()


def test_settings_block_and_version_card(sb):
    sb.render(model(), "Tools", {}, {})
    texts = sb.texts()
    assert "SETTINGS" in texts and "Studio v1.0" in texts and "Check" in texts
    sb.set_status("up to date", "#34D399")
    assert "Studio v1.0 · up to date" in sb.texts()
    sb.check_lbl.event_generate("<Button-1>")
    assert sb.calls["check"] == 1


def test_long_lists_scroll(sb):
    sb.render(model(), "Tools", {}, {})
    sb.update()
    region = [float(x) for x in sb.cv.cget("scrollregion").split()]
    assert region[3] > 0
