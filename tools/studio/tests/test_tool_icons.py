import hashlib
from io import BytesIO

import pytest
from PIL import Image

import tool_icons as ti


def png(size, color=(124, 58, 237, 255)):
    b = BytesIO()
    Image.new("RGBA", (size, size), color).save(b, "PNG")
    return b.getvalue()


def ico(sizes):
    b = BytesIO()
    Image.new("RGBA", (max(sizes), max(sizes)), (0, 0, 0, 255)).save(b, "ICO", sizes=[(n, n) for n in sizes])
    return b.getvalue()


def size_of(data):
    return Image.open(BytesIO(data)).size


PNG = png(180)
ICO = ico([16, 32, 48])
GOOGLE = "https://www.google.com/s2/favicons?domain={}&sz=128"
PAGE = """<!doctype html><html><head>
<title>GitHub · Build and ship software</title>
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">
<link rel="icon" type="image/png" sizes="32x32" href="https://cdn.example.com/fav-32.png">
<link rel="mask-icon" href="/pinned.svg" color="#000">
</head><body></body></html>"""


class Resp:
    def __init__(self, status=200, content=b"", url=""):
        self.status_code, self.content, self.url = status, content, url
        self.text = content.decode("utf-8", "replace")


class FakeSession:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, timeout=None, headers=None, **kw):
        self.calls.append(url)
        r = self.routes.get(url)
        if isinstance(r, Exception):
            raise r
        return r or Resp(404, b"", url)


def test_parse_page_finds_icons_and_name():
    name, cands = ti.parse_page(PAGE, "https://github.com/")
    assert name == "GitHub"
    urls = {c["url"] for c in cands}
    assert urls == {"https://github.com/apple-touch-icon.png", "https://cdn.example.com/fav-32.png"}


def test_parse_page_prefers_og_site_name():
    html = '<meta property="og:site_name" content="Lovable"><title>Lovable - Build apps</title>'
    assert ti.parse_page(html, "https://lovable.dev")[0] == "Lovable"


def test_rank_prefers_large_png():
    cands = [{"url": "a.ico", "rel": "icon", "size": 16, "type": ""},
             {"url": "b.svg", "rel": "icon", "size": 512, "type": "image/svg+xml"},
             {"url": "c.png", "rel": "apple-touch-icon", "size": 180, "type": ""},
             {"url": "d.png", "rel": "icon", "size": 32, "type": "image/png"}]
    assert [c["url"] for c in ti.rank(cands)] == ["c.png", "d.png", "b.svg", "a.ico"]


def test_sniff():
    assert ti.sniff(PNG) == "png"
    assert ti.sniff(ICO) == "ico"
    assert ti.sniff(b"\x00\x00\x01\x00" + b"\x00" * 8) == "ico"
    assert ti.sniff(b"  <svg xmlns='http://www.w3.org/2000/svg'></svg>") == "svg"
    assert ti.sniff(b"<!doctype html><html>") is None


def test_fetch_uses_best_candidate():
    s = FakeSession({"https://github.com": Resp(200, PAGE.encode(), "https://github.com/"),
                     "https://github.com/apple-touch-icon.png": Resp(200, PNG)})
    name, data, ext, size = ti.fetch_icon("https://github.com", session=s)
    assert (name, ext, size) == ("GitHub", "png", (180, 180))
    assert size_of(data) == (180, 180)
    assert GOOGLE.format("github.com") not in s.calls  # big enough already


def test_fetch_falls_back_to_favicon_and_makes_a_png():
    s = FakeSession({"https://bun.sh": Resp(200, b"<title>Bun</title>", "https://bun.sh/"),
                     "https://bun.sh/favicon.ico": Resp(200, ICO)})
    name, data, ext, size = ti.fetch_icon("https://bun.sh", session=s)
    assert (name, ext, size) == ("Bun", "png", (48, 48))
    assert data.startswith(b"\x89PNG")


def test_fetch_uses_google_when_the_site_turns_studio_away():
    s = FakeSession({"https://www.microsoft.com/power-platform": Resp(403, b"Forbidden"),
                     GOOGLE.format("www.microsoft.com"): Resp(200, png(128))})
    name, data, ext, size = ti.fetch_icon("https://www.microsoft.com/power-platform", session=s)
    assert (ext, size) == ("png", (128, 128))
    assert "https://www.microsoft.com/favicon.ico" in s.calls  # the site's own favicon is tried first


def test_tiny_icon_also_tries_google_and_keeps_the_bigger_one():
    page = b'<title>T</title><link rel="icon" href="/f16.png">'
    s = FakeSession({"https://tiny.test": Resp(200, page, "https://tiny.test/"),
                     "https://tiny.test/f16.png": Resp(200, png(16)),
                     GOOGLE.format("tiny.test"): Resp(200, png(128))})
    assert ti.fetch_icon("https://tiny.test", session=s)[3] == (128, 128)


def test_tiny_icon_kept_when_google_has_nothing():
    page = b'<title>T</title><link rel="icon" href="/f16.png">'
    s = FakeSession({"https://tiny.test": Resp(200, page, "https://tiny.test/"),
                     "https://tiny.test/f16.png": Resp(200, png(16))})
    assert ti.fetch_icon("https://tiny.test", session=s)[3] == (16, 16)


def test_html_masquerading_as_icon_rejected():
    html = Resp(200, b"<!doctype html><html><title>Oops</title></html>", "https://x.test/")
    s = FakeSession({"https://x.test": html, "https://x.test/favicon.ico": html})
    with pytest.raises(ti.IconError, match="Couldn't find an icon on x.test"):
        ti.fetch_icon("https://x.test", session=s)


def test_unreachable_site_reported():
    s = FakeSession({"https://down.test": OSError("Connection refused")})
    with pytest.raises(ti.IconError, match="Couldn't reach down.test"):
        ti.fetch_icon("https://down.test", session=s)


def test_oversize_rejected():
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (ti.MAX_ICON + 1)
    s = FakeSession({"https://big.test": Resp(200, b"<title>Big</title>", "https://big.test/"),
                     "https://big.test/favicon.ico": Resp(200, big)})
    with pytest.raises(ti.IconError):
        ti.fetch_icon("https://big.test", session=s)


def test_studio_asks_like_a_browser():
    assert ti.USER_AGENT.startswith("Mozilla/5.0") and "Chrome/" in ti.USER_AGENT


def test_to_png_keeps_the_largest_ico_size():
    data, ext, size = ti.to_png(ico([16, 32, 48]), "ico")
    assert (ext, size) == ("png", (48, 48)) and size_of(data) == (48, 48)


def test_to_png_scales_big_icons_down_to_256():
    data, ext, size = ti.to_png(png(512), "png")
    assert size == (256, 256) and size_of(data) == (256, 256)


def test_to_png_keeps_transparency():
    data, _, _ = ti.to_png(png(32, (0, 0, 0, 0)), "png")
    assert Image.open(BytesIO(data)).convert("RGBA").getpixel((5, 5))[3] == 0


def test_to_png_leaves_svg_alone():
    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><circle r='4'/></svg>"
    assert ti.to_png(svg, "svg") == (svg, "svg", (0, 0))


def test_to_png_refuses_what_it_cannot_read():
    with pytest.raises(ti.IconError):
        ti.to_png(b"\x00\x00\x01\x00garbage", "ico")


def test_icon_info(tmp_path):
    (tmp_path / "a.png").write_bytes(png(64))
    assert ti.icon_info(tmp_path / "a.png").startswith("64×64 PNG · ")
    (tmp_path / "b.svg").write_text("<svg/>")
    assert ti.icon_info(tmp_path / "b.svg") == "SVG icon · shows on the site"


def test_store_icon_replaces_other_ext_and_versions_url(tmp_path):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "github.ico").write_bytes(ICO)
    url = ti.store_icon(tmp_path, "github", PNG, "png")
    assert url == f"/media/tools/github.png?v={hashlib.sha256(PNG).hexdigest()[:8]}"
    assert not (tmp_path / "tools" / "github.ico").exists()
    assert ti.local_path(tmp_path, url) == tmp_path / "tools" / "github.png"
    assert ti.local_path(tmp_path, "https://elsewhere/x.png") is None


def test_slug_for():
    assert ti.slug_for("Oracle APEX", "https://apex.oracle.com") == "oracle-apex"
    assert ti.slug_for("", "https://www.bun.sh/docs") == "bun-sh"


@pytest.mark.parametrize("svg", [
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg"><a href="javascript:alert(1)"><circle r="4"/></a></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg"><foreignObject><div/></foreignObject></svg>',
])
def test_unsafe_svg_rejected(svg):
    # Review finding: icons are published on drayspo.com, so an SVG that can run script must not be accepted.
    assert ti.sniff(svg) is None
