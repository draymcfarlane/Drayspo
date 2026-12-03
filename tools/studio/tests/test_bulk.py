import bulk


def content(tools=(), groups=()):
    return {"tools": [dict(t) for t in tools], "toolGroups": [dict(g) for g in groups]}


def one(text, c=None):
    rows = bulk.parse(text, c or content())
    assert len(rows) == 1
    return rows[0]


def test_equals_with_spaces_keeps_a_link_that_has_its_own_equals():
    r = one("Search = https://x.com/?a=b&c=d = Finds things = Dev")
    assert (r["status"], r["name"], r["url"], r["note"], r["group_label"]) == \
        ("add", "Search", "https://x.com/?a=b&c=d", "Finds things", "Dev")


def test_bare_equals():
    r = one("Docker=https://www.docker.com=Containers for apps=Cloud & DevOps")
    assert (r["name"], r["url"], r["note"], r["group_label"]) == ("Docker", "https://www.docker.com", "Containers for apps", "Cloud & DevOps")


def test_pipes_and_tabs():
    assert one("Claude | https://claude.ai | AI assistant | Dev")["url"] == "https://claude.ai"
    r = one("MongoDB\thttps://www.mongodb.com\tDocument database, for JSON\tDatabase & backend")
    assert (r["name"], r["note"], r["group_label"]) == ("MongoDB", "Document database, for JSON", "Database & backend")


def test_only_name_and_link_are_needed():
    r = one("Figma = https://www.figma.com")
    assert (r["status"], r["note"], r["group_label"]) == ("add", "", "")


def test_a_bare_domain_counts_as_a_link():
    assert one("Docker = docker.com/products")["url"] == "https://docker.com/products"


def test_link_only_line_takes_its_name_from_the_page_later():
    r = one("https://bun.sh")
    assert (r["status"], r["name"], r["url"]) == ("add", "", "https://bun.sh")


def test_line_without_a_link_needs_fixing():
    r = one("Notion = notes and docs = Productivity")
    assert r["status"] == "error" and r["message"] == "Line 1: no link found"


def test_duplicates_of_your_list_and_of_earlier_lines_are_skipped():
    c = content(tools=[{"name": "Figma", "url": "https://figma.com", "icon": "", "note": ""}])
    rows = bulk.parse("Figma = https://www.figma.com/\nBun = https://bun.sh\nBun again | http://www.bun.sh/", c)
    assert [r["status"] for r in rows] == ["duplicate", "add", "duplicate"]
    assert rows[0]["message"] == "Already in your list"
    assert rows[2]["message"] == "Same link as line 2"


def test_blank_lines_are_ignored_and_new_groups_are_flagged_once():
    c = content(groups=[{"id": "dev", "label": "Development & AI"}])
    rows = bulk.parse("\nA = https://a.test = = development & ai\n\nB = https://b.test = = Cloud\nC = https://c.test = = cloud\n", c)
    assert [(r["line"], r["new_group"]) for r in rows] == [(2, False), (4, True), (5, False)]


def test_apply_creates_groups_once_and_puts_tools_last_in_their_group():
    c = content(tools=[{"name": "Claude", "url": "https://claude.ai", "icon": "", "note": "", "group": "dev"},
                       {"name": "Figma", "url": "https://figma.com", "icon": "", "note": ""}],
                groups=[{"id": "dev", "label": "Development & AI"}])
    rows = bulk.parse("VS Code = https://code.visualstudio.com = Editor = development & ai\n"
                      "Docker = https://www.docker.com = = Cloud\nGit = https://git-scm.com = = Cloud\nNotion = x", c)
    added = bulk.apply(rows, c)
    assert [t["name"] for t in added] == ["VS Code", "Docker", "Git"]
    assert [g["label"] for g in c["toolGroups"]] == ["Development & AI", "Cloud"]
    assert [t["name"] for t in c["tools"]] == ["Claude", "VS Code", "Figma", "Docker", "Git"]
    assert c["tools"][1] == {"name": "VS Code", "url": "https://code.visualstudio.com", "icon": "", "note": "Editor",
                             "group": "dev"}


def test_summary():
    c = content(tools=[{"name": "Figma", "url": "https://figma.com", "icon": "", "note": ""}])
    rows = bulk.parse("A = https://a.test = = G1\nB = https://b.test = = G2\nFigma = figma.com\nNo link here", c)
    assert bulk.summary(rows) == "2 to add · 2 new groups · 1 already in your list · 1 line to fix"
    assert bulk.summary([]) == "Paste your tools above, one per line."
