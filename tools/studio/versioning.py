"""Version numbers (x.y.z), release suggestions and changelog notes."""
from __future__ import annotations

import re
from typing import Iterable

_SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")

# Changes under these paths are content, not site code: they only earn a patch bump.
CODE_EXEMPT = ("tools/", "public/resume.pdf", "public/media/")


def parse(v: str) -> tuple[int, int, int]:
    m = _SEMVER.match((v or "").strip())
    if not m:
        raise ValueError(f"Not a version number: {v!r}")
    return int(m[1]), int(m[2]), int(m[3])


def fmt(t: tuple[int, int, int]) -> str:
    return ".".join(str(n) for n in t)


def is_newer(a: str, b: str) -> bool:
    return parse(a) > parse(b)


def bump(v: str, part: str) -> str:
    major, minor, patch = parse(v)
    if part == "major":
        return fmt((major + 1, 0, 0))
    if part == "minor":
        return fmt((major, minor + 1, 0))
    if part == "patch":
        return fmt((major, minor, patch + 1))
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
        return "1.0.0", "First release"
    if any(not f.startswith(CODE_EXEMPT) for f in changed_files):
        return bump(last, "minor"), f"The site's code changed since v{last}"
    return bump(last, "patch"), f"Only content changed since v{last}"


def validate_new(v: str, last: str | None) -> str | None:
    try:
        parse(v)
    except ValueError:
        return "Use a version like 1.2.3 (x.y.z)."
    if last and not is_newer(v, last):
        return f"The version must be greater than the last release, v{last}."
    return None


_HEADING = re.compile(r"^##\s+v?(\d+\.\d+\.\d+)\b.*$", re.M)


def changelog_sections(md: str) -> dict[str, str]:
    out: dict[str, str] = {}
    matches = list(_HEADING.finditer(md))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(md)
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
