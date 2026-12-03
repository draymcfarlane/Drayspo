import copy
import time

import pytest

import categories as c
import tool_icons
from fakes import FakeGitHub, open_studio, site_default

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\xcf\xc0\xf0\x1f\x00\x05\x00\x01\xff\x89\x99=\x1d\x00\x00\x00\x00IEND\xaeB`\x82")


def pump(app, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def app(studio_home):
    draft = site_default()
    draft["layout"]["categories"] = copy.deepcopy(c.DEFAULT_CATEGORIES)
    draft["layout"]["sectionOrder"].insert(5, "tools")
    draft["content"]["tools"] = []
    a = open_studio(studio_home, draft)
    yield a
    a.destroy()


def test_add_tool_fetches_icon_and_name(app, monkeypatch):
    monkeypatch.setattr(tool_icons, "fetch_icon", lambda url, **kw: ("GitHub", PNG, "png", (1, 1)))
    app.add_tool("https://github.com")
    assert pump(app, lambda: app.draft["content"]["tools"][0].get("icon"))
    tool = app.draft["content"]["tools"][0]
    assert tool["name"] == "GitHub" and tool["url"] == "https://github.com" and tool["note"] == ""
    assert tool["icon"].startswith("/media/tools/github.png?v=")
    assert (app.tool_media_dir() / "tools" / "github.png").read_bytes() == PNG


def test_icon_failure_keeps_tool_and_logs_error(app, monkeypatch):
    def boom(url, **kw):
        raise tool_icons.IconError("Couldn't find an icon on x.test. Use Choose icon file… instead.")
    monkeypatch.setattr(tool_icons, "fetch_icon", boom)
    app.add_tool("https://x.test")
    assert pump(app, lambda: app.errors)
    assert "Couldn't find an icon on x.test" in app.errors[0][2]
    tool = app.draft["content"]["tools"][0]
    assert tool["url"] == "https://x.test" and not tool.get("icon")
    assert tool["name"] == "x.test"


def test_site_assets_include_tool_icons(app):
    url = tool_icons.store_icon(app.tool_media_dir(), "bun", PNG, "png")
    app.draft["content"]["tools"] = [{"name": "Bun", "url": "https://bun.sh", "icon": url, "note": ""}]
    assert ("media/tools/bun.png", PNG) in app.site_assets()


def test_publish_uploads_tool_icons_to_content_branch(app, monkeypatch):
    import studio
    url = tool_icons.store_icon(app.tool_media_dir(), "bun", PNG, "png")
    app.draft["content"]["tools"] = [{"name": "Bun", "url": "https://bun.sh", "icon": url, "note": ""}]
    gh = FakeGitHub()
    app.gh = gh
    app.watch_delays = (0.05, 0.05)
    app.publish()
    assert pump(app, lambda: getattr(app, "publish_dialog", None) is not None)
    app.publish_dialog.confirm()
    assert pump(app, lambda: ("content", "content/live.json") in gh.puts)
    assert ("content", "content/media/tools/bun.png") in gh.puts
    assert not any(p == "public/media/tools/bun.png" for _, p in gh.puts)


def ico_bytes():
    from io import BytesIO
    from PIL import Image
    b = BytesIO()
    Image.new("RGBA", (48, 48), (0, 104, 74, 255)).save(b, "ICO", sizes=[(16, 16), (48, 48)])
    return b.getvalue()


def test_preview_shows_an_icon_stored_as_ico(app):
    # Bug from Studio 1.1.0: MongoDB's icon was saved as an ICO, which Tk can't draw, so the letter showed instead.
    url = tool_icons.store_icon(app.tool_media_dir(), "mongodb", ico_bytes(), "ico")
    app.draft["content"]["tools"] = [{"name": "MongoDB", "url": "https://www.mongodb.com/", "icon": url, "note": ""}]
    app.show_tab("Tools")
    app._refresh_tools()
    app.update()
    assert app._tool_img is not None
    assert app.tool_info_lbl.cget("text").startswith("48×48 ICO")


def test_chosen_icon_file_is_saved_as_png(app, monkeypatch, tmp_path):
    import studio
    f = tmp_path / "mongo.ico"
    f.write_bytes(ico_bytes())
    app.draft["content"]["tools"] = [{"name": "MongoDB", "url": "https://www.mongodb.com/", "icon": "", "note": ""}]
    app.show_tab("Tools")
    app._refresh_tools()
    monkeypatch.setattr(studio.filedialog, "askopenfilename", lambda **kw: str(f))
    app.choose_tool_icon()
    assert app.draft["content"]["tools"][0]["icon"].startswith("/media/tools/mongodb.png?v=")


@pytest.fixture
def grouped_app(studio_home):
    draft = site_default()
    draft["layout"]["categories"] = copy.deepcopy(c.DEFAULT_CATEGORIES)
    draft["layout"]["sectionOrder"].insert(5, "tools")
    draft["content"]["toolGroups"] = [{"id": "dev", "label": "Development & AI"}, {"id": "db", "label": "Database & backend"}]
    draft["content"]["tools"] = [
        {"name": "Claude", "url": "https://claude.ai", "icon": "", "note": "", "group": "dev"},
        {"name": "MongoDB", "url": "https://www.mongodb.com/", "icon": "", "note": "", "group": "db"},
        {"name": "Figma", "url": "https://www.figma.com", "icon": "", "note": ""},
    ]
    a = open_studio(studio_home, draft)
    a.show_tab("Tools")
    a.update()
    yield a
    a.destroy()


def test_tools_are_listed_under_their_groups(grouped_app):
    assert grouped_app.tools_editor.rows() == [
        ("Development & AI", ["Claude"]), ("Database & backend", ["MongoDB"]), ("Other", ["Figma"])]


def test_picking_a_group_moves_the_tool(grouped_app):
    ed = grouped_app.tools_editor
    ed.select_tool(2)
    ed.group_cb.set("Database & backend")
    ed.group_cb.event_generate("<<ComboboxSelected>>")
    grouped_app.update()
    assert grouped_app.draft["content"]["tools"][2]["group"] == "db"
    assert ed.rows()[1] == ("Database & backend", ["MongoDB", "Figma"])
    ed.group_cb.set("No group")
    ed.group_cb.event_generate("<<ComboboxSelected>>")
    grouped_app.update()
    assert "group" not in grouped_app.draft["content"]["tools"][2]


def test_new_group_button(grouped_app, monkeypatch):
    import studio
    monkeypatch.setattr(studio.simpledialog, "askstring", lambda *a, **k: "Cloud & DevOps")
    grouped_app.tools_editor.new_group()
    assert grouped_app.draft["content"]["toolGroups"][-1] == {"id": "cloud-devops", "label": "Cloud & DevOps"}
    assert ("Cloud & DevOps", []) in grouped_app.tools_editor.rows()


def test_deleting_a_group_keeps_its_tools(grouped_app, monkeypatch):
    import studio
    monkeypatch.setattr(studio.messagebox, "askyesno", lambda *a, **k: True)
    ed = grouped_app.tools_editor
    ed.select_group("dev")
    ed.delete_selected()
    assert [g["id"] for g in grouped_app.draft["content"]["toolGroups"]] == ["db"]
    assert len(grouped_app.draft["content"]["tools"]) == 3
    assert ed.rows() == [("Database & backend", ["MongoDB"]), ("Other", ["Claude", "Figma"])]


def test_arrows_move_a_selected_group(grouped_app):
    ed = grouped_app.tools_editor
    ed.select_group("db")
    ed.move_selected(-1)
    assert [g["id"] for g in grouped_app.draft["content"]["toolGroups"]] == ["db", "dev"]


def test_new_tool_joins_the_selected_tools_group(grouped_app, monkeypatch):
    monkeypatch.setattr(tool_icons, "fetch_icon", lambda url, **kw: ("Postgres", PNG, "png", (1, 1)))
    grouped_app.tools_editor.select_tool(1)  # MongoDB, in Database & backend
    tool = grouped_app.add_tool("https://www.postgresql.org")
    assert tool["group"] == "db"
    assert grouped_app.tools_editor.rows()[1] == ("Database & backend", ["MongoDB", "www.postgresql.org"])


def test_editing_a_field_renames_the_row(grouped_app):
    ed = grouped_app.tools_editor
    ed.select_tool(0)
    w = ed.widgets["name"][0]
    w.delete(0, "end")
    w.insert(0, "Claude Code")
    ed._changed()
    assert grouped_app.draft["content"]["tools"][0]["name"] == "Claude Code"
    assert ed.rows()[0] == ("Development & AI", ["Claude Code"])


LINES = ("VS Code = https://code.visualstudio.com = My everyday code editor = Development & AI\n"
         "Postgres | https://www.postgresql.org | Relational database | Database & backend\n"
         "Docker\thttps://www.docker.com\tContainers\tCloud & DevOps\n"
         "Claude = https://claude.ai\n"
         "Notion = notes")


def test_add_many_previews_then_adds_and_fetches_every_icon(grouped_app, monkeypatch):
    monkeypatch.setattr(tool_icons, "fetch_icon", lambda url, **kw: (None, PNG, "png", (1, 1)))
    grouped_app.open_add_many()
    d = grouped_app.add_many_dialog
    d.text.insert("1.0", LINES)
    d.refresh()
    assert d.summary_lbl.cget("text") == "3 to add · 1 new group · 1 already in your list · 1 line to fix"
    assert d.add_btn.cget("text") == "Add 3 tools"
    assert [d.tree.item(i, "values")[0] for i in d.tree.get_children()] == ["✓", "✓", "✓", "–", "!"]
    d.confirm()
    assert not d.winfo_exists()
    tools = grouped_app.draft["content"]["tools"]
    assert [t["name"] for t in tools] == ["Claude", "VS Code", "MongoDB", "Postgres", "Figma", "Docker"]
    assert grouped_app.draft["content"]["toolGroups"][-1]["label"] == "Cloud & DevOps"
    assert pump(grouped_app, lambda: all(t.get("icon") for t in tools if t["name"] in ("VS Code", "Postgres", "Docker")))
    assert pump(grouped_app, lambda: any(t["label"] == "Fetching icons" and t["state"] == "done" for t in grouped_app.tasks))


def test_add_many_button_is_disabled_until_something_can_be_added(grouped_app):
    grouped_app.open_add_many()
    d = grouped_app.add_many_dialog
    d.refresh()
    assert str(d.add_btn.cget("state")) == "disabled"
    d.text.insert("1.0", "Notion = notes")
    d.refresh()
    assert str(d.add_btn.cget("state")) == "disabled"
    d.destroy()


def test_one_icon_failing_doesnt_stop_the_others(grouped_app, monkeypatch):
    def fetch(url, **kw):
        if "bad" in url:
            raise tool_icons.IconError("Couldn't find an icon on bad.test. Use Choose icon file… instead.")
        return (None, PNG, "png", (1, 1))
    monkeypatch.setattr(tool_icons, "fetch_icon", fetch)
    added = grouped_app.add_many(__import__("bulk").parse("A = https://bad.test\nB = https://good.test",
                                                          grouped_app.draft["content"]))
    assert pump(grouped_app, lambda: not grouped_app.icon_queue.busy)
    assert not added[0].get("icon") and added[1].get("icon")
    assert any("bad.test" in e[2] for e in grouped_app.errors)


def test_save_draft_waits_for_the_icons(grouped_app, monkeypatch):
    import threading
    gate = threading.Event()
    monkeypatch.setattr(tool_icons, "fetch_icon", lambda url, **kw: (gate.wait(5), (None, PNG, "png", (1, 1)))[1])
    gh = FakeGitHub()
    grouped_app.gh = gh
    grouped_app.add_many(__import__("bulk").parse("Slow = https://slow.test", grouped_app.draft["content"]))
    assert grouped_app.icon_queue.busy
    grouped_app.push_draft()
    grouped_app.update()
    assert not gh.puts
    gate.set()
    assert pump(grouped_app, lambda: any(p == "content/draft.json" for _, p in gh.puts))
    assert ("content", "content/media/tools/slow.png") in gh.puts
