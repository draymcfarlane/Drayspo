import pytest

import toolgroups as tg


def content(*tools, groups=None):
    c = {"tools": [dict(t) for t in tools]}
    if groups is not None:
        c["toolGroups"] = [dict(g) for g in groups]
    return c


def t(name, group=None):
    d = {"name": name, "url": f"https://{name.lower()}.test", "icon": "", "note": ""}
    if group:
        d["group"] = group
    return d


def test_groups_reads_without_changing_old_content():
    c = content(t("A"))
    assert tg.groups(c) == []
    assert "toolGroups" not in c


def test_add_group_makes_unique_ids():
    c = content()
    a = tg.add_group(c, "Development & AI")
    b = tg.add_group(c, "Development & AI")
    assert (a["id"], a["label"]) == ("development-ai", "Development & AI")
    assert b["id"] == "development-ai-2"
    assert [g["id"] for g in c["toolGroups"]] == ["development-ai", "development-ai-2"]


def test_add_group_needs_a_name():
    with pytest.raises(ValueError):
        tg.add_group(content(), "   ")


def test_rename_and_move_group():
    c = content(groups=[{"id": "a", "label": "A"}, {"id": "b", "label": "B"}])
    tg.rename_group(c, "a", "Alpha")
    tg.move_group(c, "a", 1)
    assert c["toolGroups"] == [{"id": "b", "label": "B"}, {"id": "a", "label": "Alpha"}]
    tg.move_group(c, "a", 1)  # already last: nothing happens
    assert c["toolGroups"][-1]["id"] == "a"


def test_delete_group_keeps_its_tools_ungrouped():
    c = content(t("A", "dev"), t("B"), groups=[{"id": "dev", "label": "Dev"}])
    tg.delete_group(c, "dev")
    assert c["toolGroups"] == []
    assert [x.get("group") for x in c["tools"]] == [None, None]
    assert len(c["tools"]) == 2


def test_grouped_order_with_other_last():
    c = content(t("A", "db"), t("B"), t("C", "dev"), t("D", "gone"), t("E", "db"),
                groups=[{"id": "dev", "label": "Dev"}, {"id": "db", "label": "DB"}, {"id": "empty", "label": "Empty"}])
    out = [(g["label"] if g else None, idx) for g, idx in tg.grouped(c)]
    # Every group is listed (Studio shows empty ones so you can fill them); unknown group ids count as Other.
    assert out == [("Dev", [2]), ("DB", [0, 4]), ("Empty", []), (None, [1, 3])]


def test_grouped_without_groups_is_one_list():
    c = content(t("A"), t("B"))
    assert tg.grouped(c) == [(None, [0, 1])]


def test_set_tool_group_and_group_of():
    c = content(t("A"), groups=[{"id": "dev", "label": "Dev"}])
    tg.set_tool_group(c["tools"][0], "dev")
    assert tg.group_of(c, c["tools"][0]) == "dev"
    tg.set_tool_group(c["tools"][0], None)
    assert "group" not in c["tools"][0]
    assert tg.group_of(c, t("X", "missing")) is None


def test_move_tool_stays_within_its_group():
    c = content(t("A", "dev"), t("B"), t("C", "dev"), groups=[{"id": "dev", "label": "Dev"}])
    assert tg.move_tool(c, 2, -1) == 0  # C swaps with A, skipping B (another group)
    assert [x["name"] for x in c["tools"]] == ["C", "B", "A"]
    assert tg.move_tool(c, 0, -1) == 0  # first in its group: nothing happens


def test_insert_tool_goes_last_in_its_group():
    c = content(t("A", "dev"), t("B"), t("C", "dev"), t("D"), groups=[{"id": "dev", "label": "Dev"}])
    i = tg.insert_tool(c, t("E", "dev"))
    assert i == 3 and [x["name"] for x in c["tools"]] == ["A", "B", "C", "E", "D"]
    assert tg.insert_tool(c, t("F")) == 5


def test_find_group_by_label_ignores_case():
    c = content(groups=[{"id": "dev", "label": "Development & AI"}])
    assert tg.find_group_by_label(c, "  development & ai ")["id"] == "dev"
    assert tg.find_group_by_label(c, "Other") is None
