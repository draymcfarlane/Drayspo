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
