"""Finds a website's own icon for the Tools section, checks it really is an image, and stores it as PNG."""
from __future__ import annotations

import hashlib
import io
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

MAX_ICON = 512 * 1024
MAX_SIDE = 256   # icons are scaled down to fit 256×256
SMALL = 48       # smaller than this, Studio also asks Google for a sharper copy
EXTS = ("png", "ico", "svg", "jpg", "webp", "gif")
# Some sites turn away anything that doesn't look like a browser, so Studio asks like one.
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
ACCEPT = "text/html,application/xhtml+xml,image/avif,image/webp,image/apng,image/*,*/*;q=0.8"
# The site's favicon as Google has it: used when the site itself won't hand one over.
GOOGLE = "https://www.google.com/s2/favicons?domain={host}&sz=128"


class IconError(Exception):
    """Shown to you as-is."""


class _Head(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[dict] = []
        self.og_name: str | None = None
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "link":
            self.links.append(a)
        elif tag == "meta" and a.get("property", "").lower() == "og:site_name" and a.get("content"):
            self.og_name = a["content"]
        elif tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def _clean_name(text: str) -> str | None:
    text = re.sub(r"\s+", " ", text or "").strip()
    text = re.split(r"\s+[·|\-–—:]\s+", text)[0].strip()
    return text or None


def _size(sizes: str, is_svg: bool) -> int:
    best = 0
    for part in (sizes or "").lower().split():
        if part == "any":
            best = max(best, 512 if is_svg else 0)
        m = re.match(r"(\d+)x(\d+)", part)
        if m:
            best = max(best, int(m[1]))
    return best


def parse_page(html: str, base_url: str) -> tuple[str | None, list[dict]]:
    p = _Head()
    try:
        p.feed(html or "")
    except Exception:
        pass
    cands = []
    for a in p.links:
        rels = a.get("rel", "").lower().split()
        if "mask-icon" in rels or not a.get("href") or not ({"icon", "apple-touch-icon", "apple-touch-icon-precomposed"} & set(rels)):
            continue
        url = urljoin(base_url, a["href"])
        typ = a.get("type", "").lower()
        rel = "apple-touch-icon" if any(r.startswith("apple-touch-icon") for r in rels) else "icon"
        is_svg = "svg" in typ or urlparse(url).path.lower().endswith(".svg")
        cands.append({"url": url, "rel": rel, "size": _size(a.get("sizes", ""), is_svg), "type": typ})
    return _clean_name(p.og_name or "") or _clean_name(p.title), cands


def _kind(c: dict) -> int:
    path = urlparse(c["url"]).path.lower()
    if c["rel"] == "apple-touch-icon" or "png" in c["type"] or path.endswith(".png"):
        return 0
    if "svg" in c["type"] or path.endswith(".svg"):
        return 1
    return 2


def rank(cands: list[dict]) -> list[dict]:
    return sorted(cands, key=lambda c: (_kind(c), -c["size"]))


def sniff(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] in (b"\x00\x00\x01\x00", b"\x00\x00\x02\x00"):
        return "ico"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    head = data[:1024].lstrip().lower()
    if (head.startswith(b"<svg") or head.startswith(b"<?xml")) and b"<svg" in head:
        return "svg" if _safe_svg(data) else None
    return None


_UNSAFE_SVG = re.compile(rb"<script|<foreignobject|javascript:|\son[a-z]+\s*=", re.I)


def _safe_svg(data: bytes) -> bool:
    """Icons are published on drayspo.com, so an SVG that could run script is refused."""
    return not _UNSAFE_SVG.search(data)


def _host(url: str) -> str:
    return urlparse(url if "//" in url else f"https://{url}").hostname or url


def _get(session, url: str, timeout: float):
    return session.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT, "Accept": ACCEPT})


def to_png(data: bytes, ext: str) -> tuple[bytes, str, tuple[int, int]]:
    """(bytes, ext, (w, h)) ready to store: PNG for any picture (an ICO keeps its largest size, anything over
    256×256 is scaled down, transparency is kept); an SVG is returned as it is."""
    if ext == "svg":
        return data, "svg", (0, 0)
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(data))
        if img.format == "ICO":
            img = img.ico.getimage(max(img.ico.sizes(), key=lambda s: s[0] * s[1]))
        img.load()
        img = img.convert("RGBA")
        if max(img.size) > MAX_SIDE:
            img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, "PNG", optimize=True)
        return out.getvalue(), "png", img.size
    except Exception as e:
        raise IconError("That file isn't a picture Studio can read.") from e


def _try(session, url: str, timeout: float):
    """(bytes, ext, size) when url gives a usable picture, else None."""
    try:
        r = _get(session, url, timeout)
    except Exception:
        return None
    data = r.content or b""
    if r.status_code != 200 or len(data) > MAX_ICON:
        return None
    ext = sniff(data)
    if not ext:
        return None
    try:
        return to_png(data, ext)
    except IconError:
        return None


def icon_info(path: Path) -> str:
    """The line under the preview, e.g. "64×64 PNG · 6 KB"."""
    path = Path(path)
    if path.suffix.lower() == ".svg":
        return "SVG icon · shows on the site"
    from PIL import Image
    with Image.open(path) as im:
        w, h = im.size
    return f"{w}×{h} {path.suffix[1:].upper()} · {max(1, path.stat().st_size // 1024)} KB"


def fetch_icon(url: str, session=None, timeout: float = 10) -> tuple[str | None, bytes, str, tuple[int, int]]:
    """(site name, icon bytes, extension, (w, h)) for a tool's link.

    Tries the icons the page lists (largest PNG first), then the site's /favicon.ico, then Google's copy of
    the site's favicon. An icon smaller than 48px is swapped for Google's if Google has a bigger one."""
    if session is None:
        import requests
        session = requests.Session()
    url = url.strip()
    if "//" not in url:
        url = f"https://{url}"
    host = _host(url)
    page, page_error = None, None
    try:
        page = _get(session, url, timeout)
    except Exception as e:
        page_error = e
    base = (getattr(page, "url", None) or url) if page is not None else url
    ok_page = page is not None and page.status_code == 200
    name, cands = parse_page(page.text if ok_page else "", base)
    origin = f"{urlparse(base).scheme or 'https'}://{urlparse(base).netloc or host}"
    best, tried = None, set()
    for icon_url in [c["url"] for c in rank(cands)] + [f"{origin}/favicon.ico"]:
        if icon_url in tried:
            continue
        tried.add(icon_url)
        best = _try(session, icon_url, timeout)
        if best:
            break
    if best is None or (best[1] != "svg" and max(best[2]) < SMALL):
        google = _try(session, GOOGLE.format(host=host), timeout)
        if google and (best is None or max(google[2]) > max(best[2])):
            best = google
    if best:
        return (name, *best)
    if page_error is not None:
        raise IconError(f"Couldn't reach {host}: {page_error}") from page_error
    raise IconError(f"Couldn't find an icon on {host}. Use Choose icon file… instead.")


def slug_for(name: str, url: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    if not s:
        host = _host(url)
        s = re.sub(r"[^a-z0-9]+", "-", re.sub(r"^www\.", "", host.lower())).strip("-")
    return s or "tool"


def store_icon(media_dir: Path, slug: str, data: bytes, ext: str) -> str:
    folder = Path(media_dir) / "tools"
    folder.mkdir(parents=True, exist_ok=True)
    for other in EXTS:
        if other != ext:
            (folder / f"{slug}.{other}").unlink(missing_ok=True)
    (folder / f"{slug}.{ext}").write_bytes(data)
    return f"/media/tools/{slug}.{ext}?v={hashlib.sha256(data).hexdigest()[:8]}"


def local_path(media_dir: Path, icon_url: str) -> Path | None:
    m = re.match(r"^/media/tools/([a-z0-9-]+\.(?:%s))(?:\?.*)?$" % "|".join(EXTS), icon_url or "")
    return Path(media_dir) / "tools" / m[1] if m else None
