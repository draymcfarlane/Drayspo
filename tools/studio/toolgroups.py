"""Your own groups for the Tools section: content.toolGroups is the ordered list, and each tool names one by id.

Nothing here deletes a tool: deleting a group leaves its tools ungrouped ("Other" on the site).
"""
from __future__ import annotations

import re


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-") or "group"


def groups(content: dict) -> list[dict]:
    """The groups in order. Reading never adds the key to older content."""
    return content.get("toolGroups") or []


def _find(content: dict, gid: str) -> dict:
    for g in groups(content):
        if g["id"] == gid:
            return g
    raise KeyError(gid)


def add_group(content: dict, label: str) -> dict:
    label = (label or "").strip()
    if not label:
        raise ValueError("Give the group a name")
    gs = content.setdefault("toolGroups", [])
    taken = {g["id"] for g in gs}
    base = _slug(label)
    gid, n = base, 1
    while gid in taken:
        n += 1
        gid = f"{base}-{n}"
    g = {"id": gid, "label": label}
    gs.append(g)
    return g


def rename_group(content: dict, gid: str, label: str) -> None:
    if (label or "").strip():
        _find(content, gid)["label"] = label.strip()


def move_group(content: dict, gid: str, delta: int) -> None:
    gs = groups(content)
    i = gs.index(_find(content, gid))
    j = i + delta
    if 0 <= j < len(gs):
        gs[i], gs[j] = gs[j], gs[i]


def delete_group(content: dict, gid: str) -> None:
    gs = groups(content)
    gs.remove(_find(content, gid))
    for tool in content.get("tools", []):
        if tool.get("group") == gid:
            tool.pop("group", None)


def set_tool_group(tool: dict, gid: str | None) -> None:
    if gid:
        tool["group"] = gid
    else:
        tool.pop("group", None)


def group_of(content: dict, tool: dict) -> str | None:
    """The tool's group id, or None when it has none or names a group that no longer exists."""
    gid = tool.get("group")
    return gid if gid and any(g["id"] == gid for g in groups(content)) else None


def grouped(content: dict) -> list[tuple[dict | None, list[int]]]:
    """(group, tool indexes) in display order: every group, then None ("Other") for the rest, if any."""
    tools = content.get("tools", [])
    gs = groups(content)
    if not gs:
        return [(None, list(range(len(tools))))]
    out = [(g, [i for i, tl in enumerate(tools) if tl.get("group") == g["id"]]) for g in gs]
    rest = [i for i, tl in enumerate(tools) if group_of(content, tl) is None]
    if rest:
        out.append((None, rest))
    return out


def _same_group(content: dict, index: int) -> list[int]:
    tools = content.get("tools", [])
    gid = group_of(content, tools[index])
    return [i for i, tl in enumerate(tools) if group_of(content, tl) == gid]


def move_tool(content: dict, index: int, delta: int) -> int:
    """Swap a tool with its neighbour in the same group. Returns its new index."""
    tools = content.get("tools", [])
    peers = _same_group(content, index)
    k = peers.index(index) + delta
    if not 0 <= k < len(peers):
        return index
    j = peers[k]
    tools[index], tools[j] = tools[j], tools[index]
    return j


def insert_tool(content: dict, tool: dict) -> int:
    """Put a tool after the last tool of its group (or at the end). Returns its index."""
    tools = content.setdefault("tools", [])
    gid = group_of(content, tool)
    last = max((i for i, tl in enumerate(tools) if group_of(content, tl) == gid), default=None)
    at = len(tools) if last is None else last + 1
    tools.insert(at, tool)
    return at


def find_group_by_label(content: dict, label: str) -> dict | None:
    key = (label or "").strip().lower()
    return next((g for g in groups(content) if g["label"].strip().lower() == key), None)
