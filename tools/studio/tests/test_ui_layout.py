import copy

import pytest

import categories as c
from fakes import open_studio, site_default, texts_in


@pytest.fixture
def app(studio_home):
    draft = site_default()
    draft["layout"]["categories"] = copy.deepcopy(c.DEFAULT_CATEGORIES)
    draft["layout"]["sectionOrder"].insert(5, "tools")
    a = open_studio(studio_home, draft)
    yield a
    a.destroy()


def test_sidebar_groups_follow_categories(app):
    rows = app.sidebar_rows()
    assert rows[0] == ("Home", "Hero card")
    assert ("Work", "GitHub · automatic") in rows
    assert rows[-3:] == [("Settings", "Categories"), ("Settings", "Resume"), ("Settings", "Advanced")]


def test_sidebar_selects_tabs(app):
    app.show_tab("Tools")
    app.update()
    assert app.nb.select() == str(app.tabs["Tools"])


def test_profile_has_no_contact_fields_and_contact_tab_does(app):
    prof = texts_in(app.tabs["Profile"])
    assert "Email" not in prof and "Location" not in prof
    assert "Name" in prof and "About" in prof
    contact = texts_in(app.tabs["Contact"])
    assert "Email" in contact and "Location" in contact and "Label" in contact and "URL" in contact


def test_new_category_appears_in_sidebar(app):
    app.cat_add(label="Extras")
    app.update()
    assert ("Extras", "No sections yet") in app.sidebar_rows()
    assert app.draft["layout"]["categories"][-1]["id"] == "extras"


def test_move_section_updates_sidebar_and_marks_dirty(app, studio_home):
    app.cat_move_section("skills", "work")
    app.update()
    assert ("Work", "Skills") in app.sidebar_rows()
    assert ("Home", "Skills") not in app.sidebar_rows()
    assert '"skills"' in (studio_home / "draft.json").read_text()
    assert c.category_of(app.draft["layout"], "skills") == "work"


def test_hidden_section_marked_in_sidebar(app):
    app.cat_toggle_hidden("music", hidden=True)
    app.update()
    assert ("Personal", "Music · hidden") in app.sidebar_rows()


def test_draft_without_categories_gets_defaults(studio_home):
    draft = site_default()  # today's site: no categories, no tools
    a = open_studio(studio_home, draft)
    try:
        cats = a.draft["layout"]["categories"]
        assert [x["id"] for x in cats] == ["home", "work", "personal", "contact"]
        assert "tools" not in c.flatten(a.draft["layout"])
        assert a.draft["layout"]["hiddenSections"] == draft["layout"]["hiddenSections"]
    finally:
        a.destroy()


def test_toolbar_has_sync_menu(app):
    labels = texts_in(app._top)
    assert "Sync ▾" in labels
    assert "Pull latest" not in labels and "Sync from dev" not in labels
    assert app.check_btn.cget("text") == "Check for updates"


def test_new_section_prompt_places_section(studio_home):
    draft = site_default()  # the site before "tools" existed
    a = open_studio(studio_home, draft)
    try:
        new_site = site_default()
        new_site["layout"]["categories"] = copy.deepcopy(c.DEFAULT_CATEGORIES)
        a.draft["layout"]["sectionOrder"].append("tools")      # what merge_missing does
        a.draft["layout"]["hiddenSections"].append("tools")
        asked = []

        def ask(sid, cats, default):
            asked.append((sid, default))
            return True, "work"
        a.place_new_sections(a.draft, ["tools"], new_site, ask=ask)
        assert asked == [("tools", "work")]
        assert c.category_of(a.draft["layout"], "tools") == "work"
        assert "tools" not in a.draft["layout"]["hiddenSections"]
    finally:
        a.destroy()


def test_take_a_section_off_the_site_and_back(app):
    app.cat_take_off("music")
    app.update()
    assert ("Not on the site", "Music") in app.sidebar_rows()
    assert "music" in app.draft["layout"]["hiddenSections"] and "music" not in c.flatten(app.draft["layout"])
    app.cat_add_section("music", "personal")
    app.update()
    assert ("Personal", "Music") in app.sidebar_rows()
    assert "music" not in app.draft["layout"]["hiddenSections"]


def test_add_section_choices(app):
    app.cat_take_off("music")
    choices = app.cat_add_choices("personal")
    assert choices[0] == ("music", None)  # off the site first
    assert ("skills", "Home") in choices and ("tools", "Work") in choices
    assert all(sid != "thoughts" for sid, _ in choices)  # already here


def test_hide_and_show_a_category(app):
    app.cat_set_hidden("personal", True)
    assert app.draft["layout"]["categories"][2]["hidden"] is True
    app.cat_set_hidden("personal", False)
    assert "hidden" not in app.draft["layout"]["categories"][2]


def test_last_shown_category_cannot_be_hidden(app, monkeypatch):
    import studio
    told = []
    monkeypatch.setattr(studio.messagebox, "showinfo", lambda *a, **k: told.append(a[1]))
    for cid in ("work", "personal", "contact"):
        app.cat_set_hidden(cid, True)
    app.cat_set_hidden("home", True)
    assert told == ["Keep at least one category shown"]
    assert "hidden" not in app.draft["layout"]["categories"][0]


def test_delete_category_asks_where_its_sections_go(app, monkeypatch):
    monkeypatch.setattr(app, "_ask_delete_dest", lambda cat: "contact")
    app.cat_delete("personal")
    assert app.draft["layout"]["categories"][-1]["sections"] == ["contact", "music", "thoughts"]
    monkeypatch.setattr(app, "_ask_delete_dest", lambda cat: None)
    app.cat_delete("contact")
    assert c.off_site(app.draft["layout"]) == ["music", "thoughts", "contact"]


def test_delete_category_cancelled(app, monkeypatch):
    monkeypatch.setattr(app, "_ask_delete_dest", lambda cat: False)
    app.cat_delete("personal")
    assert [x["id"] for x in app.draft["layout"]["categories"]] == ["home", "work", "personal", "contact"]


def test_categories_tab_shows_the_site_menu_and_off_site_column(app):
    app.cat_take_off("music")
    app.show_tab("Categories")
    app.update()
    texts = texts_in(app.tabs["Categories"])
    assert "SITE MENU" in texts and "Not on the site" in texts and "+ New category" in texts
    assert "drayspo.com/#work" in texts
    assert app.cat_menu_labels() == ["Home", "Work", "Personal", "Contact"]
