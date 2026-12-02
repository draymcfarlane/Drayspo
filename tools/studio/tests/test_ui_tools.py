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
    monkeypatch.setattr(tool_icons, "fetch_icon", lambda url, **kw: ("GitHub", PNG, "png"))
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
