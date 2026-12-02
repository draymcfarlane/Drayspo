import hashlib

import pytest

import tool_icons as ti

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
ICO = b"\x00\x00\x01\x00" + b"\x00" * 64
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
    assert ti.sniff(b"  <svg xmlns='http://www.w3.org/2000/svg'></svg>") == "svg"
    assert ti.sniff(b"<!doctype html><html>") is None


def test_fetch_uses_best_candidate():
    s = FakeSession({"https://github.com": Resp(200, PAGE.encode(), "https://github.com/"),
                     "https://github.com/apple-touch-icon.png": Resp(200, PNG)})
    assert ti.fetch_icon("https://github.com", session=s) == ("GitHub", PNG, "png")


def test_fetch_falls_back_to_favicon():
    s = FakeSession({"https://bun.sh": Resp(200, b"<title>Bun</title>", "https://bun.sh/"),
                     "https://bun.sh/favicon.ico": Resp(200, ICO)})
    assert ti.fetch_icon("https://bun.sh", session=s) == ("Bun", ICO, "ico")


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
