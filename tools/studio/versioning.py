"""Version numbers (two numbers: 1.0, 1.1, 2.0), release suggestions and changelog notes."""
from __future__ import annotations

import re
from typing import Iterable

_VERSION = re.compile(r"^v?(\d+)\.(\d+)$")

# Changes under these paths are content, not site code (only named in the suggestion's reason).
CODE_EXEMPT = ("tools/", "public/resume.pdf", "public/media/")


def parse(v: str) -> tuple[int, int]:
    """(major, minor) of "1.2" or "v1.2". Old three-number versions such as 1.1.0 are refused."""
    m = _VERSION.match((v or "").strip())
    if not m:
        raise ValueError(f"Not a version number: {v!r}")
    return int(m[1]), int(m[2])


def fmt(t: tuple[int, int]) -> str:
    return ".".join(str(n) for n in t)


def is_newer(a: str, b: str) -> bool:
    return parse(a) > parse(b)


def bump(v: str, part: str) -> str:
    major, minor = parse(v)
    if part == "major":
        return fmt((major + 1, 0))
    if part == "minor":
        return fmt((major, minor + 1))
    raise ValueError(f"Unknown part: {part}")


def latest(tags: Iterable[str], prefix: str) -> str | None:
    best = None
    for tag in tags:
        if not tag.startswith(prefix):
            continue
        try:
            t = parse(tag[len(prefix):])
        except ValueError:
            continue
        if best is None or t > best:
            best = t
    return fmt(best) if best else None


def suggest_site_version(last: str | None, changed_files: list[str]) -> tuple[str, str]:
    if not last:
        return "1.0", "First release"
    if any(not f.startswith(CODE_EXEMPT) for f in changed_files):
        return bump(last, "minor"), f"The site's code changed since v{last}"
    return bump(last, "minor"), f"Only content changed since v{last}"


def validate_new(v: str, last: str | None) -> str | None:
    try:
        parse(v)
    except ValueError:
        return "Use a version like 1.2 (two numbers)."
    if last and not is_newer(v, last):
        return f"The version must be greater than the last release, v{last}."
    return None


_HEADING = re.compile(r"^##\s+v?(\d+\.\d+)(?![.\d]).*$", re.M)


def changelog_sections(md: str) -> dict[str, str]:
    """Notes under each "## vX.Y" heading; a section ends at the next "## " heading of any kind."""
    out: dict[str, str] = {}
    starts = [m.start() for m in re.finditer(r"^##\s", md, re.M)] + [len(md)]
    for m in _HEADING.finditer(md):
        end = next(p for p in starts if p > m.start())
        out[m[1]] = md[m.end():end].strip()
    return out


def whats_new(notes: dict[str, str], installed: str) -> str:
    newer = [ver for ver in notes if is_newer(ver, installed)]
    newer.sort(key=parse, reverse=True)
    parts = []
    for i, ver in enumerate(newer):
        body = notes[ver].strip()
        parts.append(body if i == 0 else f"From v{ver}: {body}")
    return "\n\n".join(parts)
