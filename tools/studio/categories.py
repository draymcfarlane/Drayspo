"""Site categories: which sections go in which category, and the sidebar Studio builds from them.

Everything here works on the plain `layout` dict from the content file, so it is
shared by the Categories tab, the sidebar and the new-section prompt.
"""
from __future__ import annotations

import copy
import re

SECTION_IDS: tuple[str, ...] = (
    "hero", "about", "experience", "projects", "github", "tools", "music", "thoughts", "skills", "contact",
)
SECTION_LABELS: dict[str, str] = {
    "hero": "Home", "about": "About", "experience": "Experience", "projects": "Projects", "github": "GitHub",
    "tools": "Tools", "music": "Music", "thoughts": "Thoughts", "skills": "Skills", "contact": "Contact",
}
DEFAULT_CATEGORIES: list[dict] = [
    {"id": "home", "label": "Home", "sections": ["hero", "about", "experience", "skills"]},
    {"id": "work", "label": "Work", "sections": ["projects", "github", "tools"]},
    {"id": "personal", "label": "Personal", "sections": ["music", "thoughts"]},
    {"id": "contact", "label": "Contact", "sections": ["contact"]},
]
# Studio tab → the site section it edits.
TAB_SECTION: dict[str, str] = {
    "Profile": "about", "Hero card": "hero", "Experience": "experience", "Skills": "skills", "Projects": "projects",
    "Tools": "tools", "Thoughts": "thoughts", "Music": "music", "Contact": "contact",
}
SECTION_TAB: dict[str, str] = {s: t for t, s in TAB_SECTION.items()}
SETTINGS_TABS: tuple[str, ...] = ("Categories", "Resume", "Advanced")
# Sections with nothing to edit in Studio; shown as dim "automatic" rows.
AUTOMATIC: dict[str, str] = {"github": "GitHub"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def make_id(label: str, taken: set[str]) -> str:
    """An id for a new category: never a section id (that hash would mean the section)."""
    base = _slug(label) or "category"
    cand, n = base, 1
    while cand in taken or cand in SECTION_IDS:
        n += 1
        cand = f"{base}-{n}"
    return cand


def normalize(layout: dict, known=None) -> list[dict]:
    """Repair the categories in place so every known section is in exactly one category.

    known: the sections the site's code has (default: all). Others are left out, so the
    content never names a section the site's schema would reject."""
    known = [s for s in SECTION_IDS if known is None or s in set(known)]
    cats = layout.get("categories")
    if not isinstance(cats, list) or not cats:
        cats = copy.deepcopy(DEFAULT_CATEGORIES)
    seen: set[str] = set()
    out: list[dict] = []
    taken: set[str] = set()
    for raw in cats:
        if not isinstance(raw, dict):
            continue
        label = str(raw.get("label") or raw.get("id") or "Category")
        sections = []
        for s in raw.get("sections") or []:
            if s in known and s not in seen:
                seen.add(s)
                sections.append(s)
        cid = str(raw.get("id") or "")
        # A category may share an id with a section only when it holds that section.
        if not cid or cid != _slug(cid) or cid in taken or (cid in SECTION_IDS and cid not in sections):
            cid = make_id(label, taken)
        taken.add(cid)
        cat = {"id": cid, "label": label, "sections": sections}
        if raw.get("hidden") is True:
            cat["hidden"] = True
        out.append(cat)
    if not out:
        out = [dict(cat, sections=[s for s in cat["sections"] if s in known]) for cat in copy.deepcopy(DEFAULT_CATEGORIES)]
        seen = {s for cat in out for s in cat["sections"]}
    # A known section in no category is off the site: kept (and hidden), never dumped into the first category.
    hidden = layout.setdefault("hiddenSections", [])
    hidden += [s for s in known if s not in seen and s not in hidden]
    layout["categories"] = out
    layout["sectionOrder"] = flatten(layout)
    return out


def off_site(layout: dict) -> list[str]:
    """Sections taken off the site: in no category, kept in hiddenSections."""
    placed = set(flatten(layout))
    hidden = set(layout.get("hiddenSections", []))
    return [s for s in SECTION_IDS if s in hidden and s not in placed]


def take_off_site(layout: dict, sid: str) -> None:
    for cat in layout["categories"]:
        if sid in cat["sections"]:
            cat["sections"].remove(sid)
    hidden = layout.setdefault("hiddenSections", [])
    if sid not in hidden:
        hidden.append(sid)
    layout["sectionOrder"] = flatten(layout)


def add_section(layout: dict, sid: str, cid: str) -> None:
    """Put a section in a category: from another category (keeping Shown/Hidden) or back onto the site (shown)."""
    was_off = sid not in flatten(layout)
    move_section(layout, sid, cid)
    if was_off and sid in layout.get("hiddenSections", []):
        layout["hiddenSections"].remove(sid)


def _shown_others(layout: dict, cid: str) -> list[dict]:
    return [c for c in layout["categories"] if c["id"] != cid and not c.get("hidden")]


def set_category_hidden(layout: dict, cid: str, hidden: bool) -> None:
    cat = _find(layout, cid)
    if hidden:
        if not _shown_others(layout, cid):
            raise ValueError("Keep at least one category shown")
        cat["hidden"] = True
    else:
        cat.pop("hidden", None)


def site_menu(layout: dict) -> list[str]:
    """The labels in the site's menu: shown categories with at least one shown section."""
    hidden = set(layout.get("hiddenSections", []))
    return [c["label"] for c in layout["categories"]
            if not c.get("hidden") and any(s not in hidden for s in c["sections"])]


def flatten(layout: dict) -> list[str]:
    return [s for cat in layout.get("categories", []) for s in cat["sections"]]


def _find(layout: dict, cid: str) -> dict:
    for cat in layout["categories"]:
        if cat["id"] == cid:
            return cat
    raise KeyError(cid)


def category_of(layout: dict, sid: str) -> str:
    for cat in layout["categories"]:
        if sid in cat["sections"]:
            return cat["id"]
    return layout["categories"][0]["id"]


def add_category(layout: dict, label: str) -> dict:
    cat = {"id": make_id(label, {c["id"] for c in layout["categories"]}), "label": label.strip() or "New category",
           "sections": []}
    layout["categories"].append(cat)
    return cat


def rename_category(layout: dict, cid: str, label: str) -> None:
    _find(layout, cid)["label"] = label.strip() or _find(layout, cid)["label"]


def delete_category(layout: dict, cid: str, dest: str | None) -> None:
    """Delete a category. Its sections move to `dest`, or come off the site when dest is None."""
    if len(layout["categories"]) <= 1:
        raise ValueError("Keep at least one category")
    cat = _find(layout, cid)
    if not cat.get("hidden") and not _shown_others(layout, cid):
        raise ValueError("Keep at least one category shown")
    layout["categories"].remove(cat)
    if dest:
        _find(layout, dest)["sections"] += cat["sections"]
    else:
        hidden = layout.setdefault("hiddenSections", [])
        hidden += [s for s in cat["sections"] if s not in hidden]
    layout["sectionOrder"] = flatten(layout)


def move_category(layout: dict, cid: str, delta: int) -> None:
    cats = layout["categories"]
    i = cats.index(_find(layout, cid))
    j = i + delta
    if 0 <= j < len(cats):
        cats[i], cats[j] = cats[j], cats[i]
        layout["sectionOrder"] = flatten(layout)


def move_section(layout: dict, sid: str, to_cid: str, index: int | None = None) -> None:
    target = _find(layout, to_cid)
    for cat in layout["categories"]:
        if sid in cat["sections"]:
            cat["sections"].remove(sid)
    if index is None or index >= len(target["sections"]):
        target["sections"].append(sid)
    else:
        target["sections"].insert(max(0, index), sid)
    layout["sectionOrder"] = flatten(layout)


def _rows(sids: list[str], hidden: list[str], mark_hidden: bool = True) -> list[dict]:
    rows = []
    for sid in sids:
        if sid in SECTION_TAB:
            rows.append({"kind": "tab", "tab": SECTION_TAB[sid], "section": sid, "label": SECTION_TAB[sid],
                         "hidden": mark_hidden and sid in hidden})
        elif sid in AUTOMATIC:
            rows.append({"kind": "auto", "tab": None, "section": sid, "label": AUTOMATIC[sid],
                         "hidden": mark_hidden and sid in hidden})
    return rows


def sidebar_model(layout: dict, hidden: list[str]) -> list[dict]:
    """The sidebar: your categories, then "Not on the site" (only when something is off), then Settings."""
    groups = [{"id": cat["id"], "label": cat["label"], "hidden": bool(cat.get("hidden")),
               "rows": _rows(cat["sections"], hidden)} for cat in layout["categories"]]
    off = off_site(layout)
    if off:
        groups.append({"id": "__offsite", "label": "Not on the site", "hidden": False, "rows": _rows(off, hidden, False)})
    groups.append({"id": "__settings", "label": "Settings", "hidden": False, "rows": [
        {"kind": "tab", "tab": t, "section": None, "label": t, "hidden": False} for t in SETTINGS_TABS]})
    return groups
