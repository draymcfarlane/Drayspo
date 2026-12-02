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
    assert secs.count("hero") == 1 and "hero" in lay["categories"][0]["sections"]
    assert "bogus" not in secs
    assert sorted(secs) == sorted(c.SECTION_IDS)
    assert lay["categories"][1]["sections"] == ["music"]
    assert [cat["id"] for cat in lay["categories"]] == ["a", "b"]
    assert lay["sectionOrder"] == c.flatten(lay)


def test_category_may_share_id_with_its_own_section():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.normalize(lay)
    assert lay["categories"][-1]["id"] == "contact"


def test_delete_last_category_refused():
    lay = layout([{"id": "all", "label": "All", "sections": list(c.SECTION_IDS)}])
    with pytest.raises(ValueError, match="Keep at least one category"):
        c.delete_category(lay, "all")


def test_delete_moves_sections_to_first():
    lay = layout(copy.deepcopy(c.DEFAULT_CATEGORIES))
    c.delete_category(lay, "personal")
    assert [cat["id"] for cat in lay["categories"]] == ["home", "work", "contact"]
    assert lay["categories"][0]["sections"][-2:] == ["music", "thoughts"]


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
