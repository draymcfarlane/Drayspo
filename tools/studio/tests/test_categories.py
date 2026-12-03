import copy

import pytest

import categories as c


def layout(cats=None, hidden=None):
    out = {"sectionOrder": list(c.SECTION_IDS), "hiddenSections": list(hidden or [])}
    if cats is not None:
        out["categories"] = cats
    return out


def all_sections(lay):
    return [s for cat in lay["categories"] for s in cat["sections"]]


def test_defaults_cover_all_sections():
    assert sorted(s for cat in c.DEFAULT_CATEGORIES for s in cat["sections"]) == sorted(c.SECTION_IDS)
    assert [cat["id"] for cat in c.DEFAULT_CATEGORIES] == ["home", "work", "personal", "contact"]


def test_normalize_fills_missing_categories_with_defaults():
    lay = layout()
    c.normalize(lay)
    assert lay["categories"] == c.DEFAULT_CATEGORIES
    assert lay["categories"] is not c.DEFAULT_CATEGORIES


def test_normalize_repairs_broken_layout():
    lay = layout([{"id": "about", "label": "A", "sections": ["hero", "bogus", "hero"]},
                  {"id": "", "label": "B", "sections": ["hero", "music"]}])
    c.normalize(lay)
    secs = all_sections(lay)
    assert secs == ["hero", "music"]
    assert [cat["id"] for cat in lay["categories"]] == ["a", "b"]
    assert lay["sectionOrder"] == c.flatten(lay)
    # Sections in no category are off the site now (kept in hiddenSections), not dumped into the first one.
    assert sorted(c.off_site(lay)) == sorted(set(c.SECTION_IDS) - {"hero", "music"})
    assert set(c.off_site(lay)) <= set(lay["hiddenSections"])


def test_old_content_is_unchanged():
    # Review focus: content saved by Studio 1.1.0 (every section placed, no "hidden") loads as it was.
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES), hidden=["music"])
    before = copy.deepcopy(lay)
    c.normalize(lay)
    assert lay["categories"] == before["categories"]
    assert lay["hiddenSections"] == ["music"]
    assert c.off_site(lay) == []


def test_normalize_keeps_hidden_only_when_true():
    cats = copy.deepcopy(c.DEFAULT_CATEGORIES)
    cats[2]["hidden"] = True
    cats[3]["hidden"] = False
    lay = layout(cats)
    c.normalize(lay)
    assert lay["categories"][2]["hidden"] is True
    assert "hidden" not in lay["categories"][3]


def test_take_off_site_and_add_back():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.take_off_site(lay, "music")
    assert c.off_site(lay) == ["music"] and "music" in lay["hiddenSections"]
    assert "music" not in lay["sectionOrder"]
    c.add_section(lay, "music", "work")
    assert lay["categories"][1]["sections"][-1] == "music"
    assert "music" not in lay["hiddenSections"] and c.off_site(lay) == []


def test_add_section_moves_from_another_category_and_keeps_its_hidden_state():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES), hidden=["skills"])
    c.add_section(lay, "skills", "work")
    assert c.category_of(lay, "skills") == "work" and "skills" in lay["hiddenSections"]


def test_hiding_categories():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.set_category_hidden(lay, "personal", True)
    assert lay["categories"][2]["hidden"] is True
    c.set_category_hidden(lay, "personal", False)
    assert "hidden" not in lay["categories"][2]


def test_last_shown_category_cannot_be_hidden():
    # Review focus: the site needs at least one category to show.
    lay = layout([{"id": "a", "label": "A", "sections": ["hero"]}, {"id": "b", "label": "B", "sections": ["about"], "hidden": True}])
    with pytest.raises(ValueError, match="Keep at least one category shown"):
        c.set_category_hidden(lay, "a", True)


def test_site_menu_skips_hidden_and_empty_categories():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES), hidden=["contact"])
    c.add_category(lay, "Extras")
    c.set_category_hidden(lay, "personal", True)
    assert c.site_menu(lay) == ["Home", "Work"]


def test_category_may_share_id_with_its_own_section():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.normalize(lay)
    assert lay["categories"][-1]["id"] == "contact"


def test_delete_last_category_refused():
    lay = layout([{"id": "all", "label": "All", "sections": list(c.SECTION_IDS)}])
    with pytest.raises(ValueError, match="Keep at least one category"):
        c.delete_category(lay, "all", None)


def test_delete_last_shown_category_refused():
    lay = layout([{"id": "a", "label": "A", "sections": ["hero"]}, {"id": "b", "label": "B", "sections": [], "hidden": True}])
    with pytest.raises(ValueError, match="Keep at least one category shown"):
        c.delete_category(lay, "a", "b")


def test_delete_moves_sections_where_you_choose():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.delete_category(lay, "personal", "contact")
    assert [cat["id"] for cat in lay["categories"]] == ["home", "work", "contact"]
    assert lay["categories"][-1]["sections"] == ["contact", "music", "thoughts"]


def test_delete_can_take_sections_off_the_site():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.delete_category(lay, "personal", None)
    assert c.off_site(lay) == ["music", "thoughts"]
    assert {"music", "thoughts"} <= set(lay["hiddenSections"])


def test_move_section_between_categories():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.move_section(lay, "skills", "work", 0)
    assert lay["categories"][1]["sections"][0] == "skills"
    assert "skills" not in lay["categories"][0]["sections"]
    assert c.category_of(lay, "skills") == "work"


def test_add_rename_and_move_category():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    new = c.add_category(lay, "Side Projects")
    assert new == {"id": "side-projects", "label": "Side Projects", "sections": []}
    c.rename_category(lay, "side-projects", "Extras")
    assert lay["categories"][-1]["label"] == "Extras" and lay["categories"][-1]["id"] == "side-projects"
    c.move_category(lay, "side-projects", -1)
    assert lay["categories"][-2]["id"] == "side-projects"


def test_make_id_avoids_section_ids_and_taken():
    assert c.make_id("Tools", set()) == "tools-2"
    assert c.make_id("Work", {"work"}) == "work-2"
    assert c.make_id("!!!", set()) == "category"


def test_sidebar_model_default():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    groups = c.sidebar_model(lay, [])
    assert [g["label"] for g in groups] == ["Home", "Work", "Personal", "Contact", "Settings"]
    assert [r["label"] for r in groups[0]["rows"]] == ["Hero card", "Profile", "Experience", "Skills"]
    work = groups[1]["rows"]
    assert [(r["kind"], r["label"]) for r in work] == [("tab", "Projects"), ("auto", "GitHub"), ("tab", "Tools")]
    assert [r["tab"] for r in groups[-1]["rows"]] == list(c.SETTINGS_TABS)
    assert all(r["section"] is None for r in groups[-1]["rows"])


def test_sidebar_model_marks_hidden_and_empty():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES), hidden=["tools"])
    c.add_category(lay, "Extras")
    groups = c.sidebar_model(lay, lay["hiddenSections"])
    tools = next(r for r in groups[1]["rows"] if r["section"] == "tools")
    assert tools["hidden"] is True
    extras = next(g for g in groups if g["label"] == "Extras")
    assert extras["rows"] == []


def test_normalize_only_uses_sections_the_site_knows():
    # Before the site gains "tools", Studio must not put it in the layout (the old schema would reject it).
    known = [s for s in c.SECTION_IDS if s != "tools"]
    lay = {"sectionOrder": known, "hiddenSections": []}
    c.normalize(lay, known)
    assert "tools" not in c.flatten(lay)
    assert sorted(c.flatten(lay)) == sorted(known)
    assert lay["categories"][1]["sections"] == ["projects", "github"]


def test_sidebar_model_adds_off_site_group_and_hidden_flags():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.take_off_site(lay, "music")
    c.set_category_hidden(lay, "contact", True)
    groups = c.sidebar_model(lay, lay["hiddenSections"])
    assert [g["label"] for g in groups] == ["Home", "Work", "Personal", "Contact", "Not on the site", "Settings"]
    assert [g["id"] for g in groups][-2:] == ["__offsite", "__settings"]
    assert groups[3]["hidden"] is True and groups[0]["hidden"] is False
    assert [r["label"] for r in groups[4]["rows"]] == ["Music"]
