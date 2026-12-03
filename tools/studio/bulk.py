"""Add many tools at once: one per line, Name = Link = Description = Group.

`|` or a tab can stand in for `=`, so rows copied from a spreadsheet paste as they are. Only the name and
the link are needed. A link may contain `=` of its own when the separators have spaces around them.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

import toolgroups

_LINK = re.compile(r"^(https?://\S+|[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?)$", re.I)
_URL_IN = re.compile(r"https?://\S+", re.I)
_SPACED_EQ = re.compile(r"\s+=\s*|\s*=\s+")


def norm_url(url: str) -> str:
    """Same tool, same key: no scheme, no www., no trailing slash, host in lower case."""
    u = url if "//" in url else f"https://{url}"
    p = urlparse(u.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    path = p.path.rstrip("/")
    return host + path + (f"?{p.query}" if p.query else "")


def _fields(line: str) -> list[str]:
    if "\t" in line:
        parts = line.split("\t")
    elif "|" in line:
        parts = line.split("|")
    elif _SPACED_EQ.search(line):
        parts = _SPACED_EQ.split(line)
    elif "=" in line:
        parts = line.split("=")
    else:
        parts = [line]
    return [p.strip() for p in parts]


def _split(line: str) -> tuple[str, str, str, str] | None:
    """(name, url, note, group) or None when the line has no link."""
    fields = _fields(line)
    for i, f in enumerate(fields):
        if _LINK.match(f):
            url = f if "//" in f else f"https://{f}"
            name = next((x for x in fields[:i] if x), "")
            rest = fields[i + 1:] + ["", ""]
            return name, url, rest[0], rest[1]
    if len(fields) == 1:  # "Name https://link" with no separator
        m = _URL_IN.search(fields[0])
        if m:
            return fields[0].replace(m[0], "").strip(), m[0], "", ""
    return None


def parse(text: str, content: dict) -> list[dict]:
    rows: list[dict] = []
    known = {norm_url(t.get("url", "")) for t in content.get("tools", []) if t.get("url")}
    seen: dict[str, int] = {}
    new_groups: set[str] = set()
    for n, raw in enumerate((text or "").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        got = _split(line)
        if not got:
            rows.append({"line": n, "status": "error", "name": line[:40], "url": "", "note": "", "group_label": "",
                         "new_group": False, "message": f"Line {n}: no link found"})
            continue
        name, url, note, group = got
        row = {"line": n, "status": "add", "name": name, "url": url, "note": note, "group_label": group,
               "new_group": False, "message": ""}
        key = norm_url(url)
        if key in known:
            row.update(status="duplicate", message="Already in your list")
        elif key in seen:
            row.update(status="duplicate", message=f"Same link as line {seen[key]}")
        else:
            seen[key] = n
            gkey = group.strip().lower()
            if gkey and not toolgroups.find_group_by_label(content, group) and gkey not in new_groups:
                new_groups.add(gkey)
                row["new_group"] = True
        rows.append(row)
    return rows


def apply(rows: list[dict], content: dict) -> list[dict]:
    """Add the rows marked "add", creating their groups first-seen first. Returns the new tools."""
    added = []
    for r in rows:
        if r["status"] != "add":
            continue
        gid = None
        if r["group_label"].strip():
            g = toolgroups.find_group_by_label(content, r["group_label"]) or toolgroups.add_group(content, r["group_label"])
            gid = g["id"]
        host = (urlparse(r["url"]).hostname or r["url"])
        tool = {"name": r["name"] or host, "url": r["url"], "icon": "", "note": r["note"]}
        toolgroups.set_tool_group(tool, gid)
        toolgroups.insert_tool(content, tool)
        added.append(tool)
    return added


def summary(rows: list[dict]) -> str:
    if not rows:
        return "Paste your tools above, one per line."
    add = sum(r["status"] == "add" for r in rows)
    groups = sum(r["new_group"] for r in rows)
    dup = sum(r["status"] == "duplicate" for r in rows)
    bad = sum(r["status"] == "error" for r in rows)
    parts = [f"{add} to add" if add else "Nothing to add"]
    if groups:
        parts.append(f"{groups} new group{'s' if groups != 1 else ''}")
    if dup:
        parts.append(f"{dup} already in your list")
    if bad:
        parts.append(f"{bad} line{'s' if bad != 1 else ''} to fix")
    return " · ".join(parts)
