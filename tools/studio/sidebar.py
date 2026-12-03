"""Studio's sidebar: your site's categories fold open and closed, a guide line and a glowing dot mark the tab
you're on, and Settings sits at the bottom with your Studio version.

Categories and their sections are drawn on a Canvas (rounded highlight, guide line, chips), which scrolls with
the mouse wheel when the list is long. Settings and the version card are ordinary widgets below it.
"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

PANEL, FIELD, TEXT, MUTED, HEAD, PRIMARY = "#16131F", "#1E1B2B", "#F5F5F7", "#A9A6BC", "#8C88A3", "#7C3AED"
ROW_TEXT, HILITE, HOVER, GUIDE, GLOW = "#CFCCE0", "#2B1F47", "#1E1B2B", "#332E46", "#3D2A66"
WIDTH = 240
# Windows' own icon font (Fluent on Windows 11, MDL2 on 10): Categories, Resume, Advanced.
GLYPHS = {"Categories": "", "Resume": "", "Advanced": ""}
ICON_FONTS = ("Segoe Fluent Icons", "Segoe MDL2 Assets")


def _round_rect(cv: tk.Canvas, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
           x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class Sidebar(tk.Frame):
    CAT_H, ROW_H, INDENT = 32, 30, 18

    def __init__(self, master, on_select, on_toggle=None, on_check_updates=None, version: str = ""):
        super().__init__(master, bg=PANEL, width=WIDTH)
        self.pack_propagate(False)
        self.on_select, self.on_toggle, self.on_check = on_select, on_toggle, on_check_updates
        self.version = version
        self.model: list[dict] = []
        self.current: str | None = None
        self.open_state: dict[str, bool] = {}
        self.counts: dict[str, int] = {}
        self._drawn: list[dict] = []
        self._chips: dict[str, str] = {}

        self.f_cat = tkfont.Font(family="Segoe UI Semibold", size=10)
        self.f_row = tkfont.Font(family="Segoe UI", size=10)
        self.f_row_on = tkfont.Font(family="Segoe UI Semibold", size=10)
        self.f_small = tkfont.Font(family="Segoe UI Semibold", size=7)
        families = set(tkfont.families(self))
        self.icon_family = next((f for f in ICON_FONTS if f in families), None)

        # Settings and the version card stay at the bottom; categories fill and scroll above them.
        self.bottom = tk.Frame(self, bg=PANEL)
        self.bottom.pack(side="bottom", fill="x", padx=10, pady=(0, 12))
        self.cv = tk.Canvas(self, bg=PANEL, highlightthickness=0, width=WIDTH)
        self.cv.pack(side="top", fill="both", expand=True)
        wheel = lambda e: self.cv.yview_scroll(-1 if e.delta > 0 else 1, "units")
        self.cv.bind("<Enter>", lambda e: self.cv.bind_all("<MouseWheel>", wheel))
        self.cv.bind("<Leave>", lambda e: self.cv.unbind_all("<MouseWheel>"))
        self.cv.configure(yscrollincrement=12)
        self._build_bottom()

    # ---- bottom: Settings + version card
    def _build_bottom(self):
        tk.Frame(self.bottom, bg="#2A2638", height=1).pack(fill="x", padx=4, pady=(6, 8))
        tk.Label(self.bottom, text="SETTINGS", bg=PANEL, fg=HEAD, font=("Segoe UI Semibold", 8), anchor="w").pack(fill="x", padx=10, pady=(0, 4))
        self.settings_box = tk.Frame(self.bottom, bg=PANEL)
        self.settings_box.pack(fill="x")
        self._settings_rows: dict[str, tuple[tk.Frame, list[tk.Label]]] = {}
        # Where the app puts the "Update available" card, above the version card.
        self.update_slot = tk.Frame(self.bottom, bg=PANEL)
        self.update_slot.pack(fill="x")
        card = tk.Frame(self.bottom, bg=FIELD, padx=10, pady=8)
        card.pack(fill="x", pady=(10, 0))
        self.status_dot = tk.Canvas(card, width=8, height=8, bg=FIELD, highlightthickness=0)
        self._dot = self.status_dot.create_oval(0, 0, 8, 8, fill=MUTED, outline="")
        self.status_dot.pack(side="left", padx=(0, 8))
        self.status_lbl = tk.Label(card, text=f"Studio v{self.version}", bg=FIELD, fg=ROW_TEXT, font=("Segoe UI", 9), anchor="w")
        self.status_lbl.pack(side="left", fill="x", expand=True)
        self.check_lbl = tk.Label(card, text="Check", bg=FIELD, fg="#C4B5FD", font=("Segoe UI Semibold", 9), cursor="hand2")
        self.check_lbl.pack(side="right")
        self.check_lbl.bind("<Button-1>", lambda e: self.on_check and self.on_check())

    def set_status(self, text: str, color: str):
        self.status_lbl.configure(text=f"Studio v{self.version} · {text}" if text else f"Studio v{self.version}")
        self.status_dot.itemconfigure(self._dot, fill=color)

    def _render_settings(self, rows: list[dict]):
        for w in self.settings_box.winfo_children():
            w.destroy()
        self._settings_rows = {}
        for r in rows:
            tab = r["tab"]
            row = tk.Frame(self.settings_box, bg=PANEL, padx=10, pady=6, cursor="hand2")
            row.pack(fill="x", pady=1)
            parts = []
            if self.icon_family and tab in GLYPHS:
                parts.append(tk.Label(row, text=GLYPHS[tab], bg=PANEL, fg=HEAD, font=(self.icon_family, 11)))
                parts[-1].pack(side="left", padx=(0, 10))
            parts.append(tk.Label(row, text=r["label"], bg=PANEL, fg=ROW_TEXT, font=("Segoe UI", 10), anchor="w"))
            parts[-1].pack(side="left", fill="x", expand=True)
            for w in [row] + parts:
                w.bind("<Button-1>", lambda e, t=tab: self.click_tab(t))
            self._settings_rows[tab] = (row, parts)
        self._style_settings()

    def _style_settings(self):
        for tab, (row, parts) in self._settings_rows.items():
            on = tab == self.current
            bg = HILITE if on else PANEL
            row.configure(bg=bg)
            for p in parts:
                is_icon = p.cget("text") in GLYPHS.values()
                p.configure(bg=bg, fg=("#C4B5FD" if on else HEAD) if is_icon else ("#FFFFFF" if on else ROW_TEXT))
                if not is_icon:
                    p.configure(font=("Segoe UI Semibold", 10) if on else ("Segoe UI", 10))

    # ---- categories
    def render(self, model: list[dict], current_tab: str | None, open_state: dict[str, bool], counts: dict[str, int]):
        self.model, self.current, self.open_state, self.counts = model, current_tab, open_state, counts
        self._render_settings(next((g["rows"] for g in model if g["id"] == "__settings"), []))
        self._draw()

    def _is_open(self, gid: str) -> bool:
        return self.open_state.get(gid, gid != "__offsite")

    def _draw(self):
        cv = self.cv
        cv.delete("all")
        self._drawn, self._chips = [], {}
        y, x0, x1 = 8, 10, WIDTH - 10
        for g in self.model:
            if g["id"] == "__settings":
                continue
            gid, open_ = g["id"], self._is_open(g["id"])
            label = g["label"] + (" · hidden" if g.get("hidden") else "")
            active = any(r.get("tab") == self.current for r in g["rows"])
            tag = f"cat:{gid}"
            cv.create_rectangle(x0, y, x1, y + self.CAT_H, fill=PANEL, outline="", tags=(tag, "hover"))
            cx, cy = x0 + 12, y + self.CAT_H / 2
            pts = (cx - 3, cy - 4, cx + 3, cy, cx - 3, cy + 4) if not open_ else (cx - 4, cy - 2, cx, cy + 3, cx + 4, cy - 2)
            cv.create_line(*pts, fill=HEAD, width=2, capstyle="round", joinstyle="round", tags=(tag,))
            cv.create_text(x0 + 26, cy, text=label, anchor="w", font=self.f_cat,
                           fill="#FFFFFF" if active else (MUTED if g.get("hidden") or gid == "__offsite" else ROW_TEXT), tags=(tag,))
            cv.create_text(x1 - 8, cy, text=str(len(g["rows"])), anchor="e", font=self.f_row, fill=HEAD, tags=(tag,))
            cv.tag_bind(tag, "<Button-1>", lambda e, i=gid: self.click_category(i))
            self._drawn.append({"kind": "cat", "id": gid, "label": label})
            y += self.CAT_H
            if not open_:
                y += 2
                continue
            top = y
            if not g["rows"]:
                cv.create_text(x0 + 34, y + self.ROW_H / 2, text="No sections yet", anchor="w", font=self.f_row, fill=HEAD)
                self._drawn.append({"kind": "empty", "group": g["label"], "label": "No sections yet"})
                y += self.ROW_H
            for r in g["rows"]:
                y = self._draw_row(g, r, x0, x1, y)
            gx = x0 + 18
            cv.create_line(gx, top + 4, gx, y - 4, fill=GUIDE, width=1)
            cv.tag_raise("dot")
            y += 6
        cv.configure(scrollregion=(0, 0, WIDTH, y + 8))

    def _draw_row(self, g, r, x0, x1, y) -> int:
        cv, on = self.cv, r.get("tab") is not None and r.get("tab") == self.current
        auto = r["kind"] == "auto"
        name = r["label"] + (" · hidden" if r.get("hidden") else "")
        tag = f"tab:{r['tab']}" if r.get("tab") else f"auto:{r['label']}"
        left = x0 + 30
        bg = _round_rect(cv, left, y + 2, x1, y + self.ROW_H - 2, 8, fill=HILITE if on else PANEL, outline="", tags=(tag,))
        cy = y + self.ROW_H / 2
        if on:
            gx = x0 + 18
            cv.create_oval(gx - 7, cy - 7, gx + 7, cy + 7, fill=GLOW, outline="", tags=("dot",))
            cv.create_oval(gx - 4.5, cy - 4.5, gx + 4.5, cy + 4.5, fill=PRIMARY, outline="", tags=("dot",))
        fg = "#FFFFFF" if on else (MUTED if auto or r.get("hidden") else ROW_TEXT)
        cv.create_text(left + 10, cy, text=name, anchor="w", font=self.f_row_on if on else self.f_row, fill=fg, tags=(tag,))
        right = x1 - 8
        if auto:
            w = self.f_small.measure("AUTO") + 10
            _round_rect(cv, right - w, cy - 8, right, cy + 8, 5, fill="#12303A", outline="", tags=(tag,))
            cv.create_text(right - w / 2, cy, text="AUTO", font=self.f_small, fill="#7DD3FC", tags=(tag,))
            self._chips[r["label"]] = "AUTO"
        elif r.get("tab") in self.counts:
            n = str(self.counts[r["tab"]])
            cv.create_text(right, cy, text=n, anchor="e", font=self.f_row_on, fill="#DDD6FE" if on else HEAD, tags=(tag,))
            self._chips[r["label"]] = n
        if r.get("tab"):
            cv.tag_bind(tag, "<Button-1>", lambda e, t=r["tab"]: self.click_tab(t))
            if not on:
                cv.tag_bind(tag, "<Enter>", lambda e, b=bg: cv.itemconfigure(b, fill=HOVER))
                cv.tag_bind(tag, "<Leave>", lambda e, b=bg: cv.itemconfigure(b, fill=PANEL))
        self._drawn.append({"kind": "row", "group": g["label"], "label": self._row_label(r), "tab": r.get("tab")})
        return y + self.ROW_H

    @staticmethod
    def _row_label(r: dict) -> str:
        if r["kind"] == "auto":
            return f"{r['label']} · automatic"
        return r["label"] + (" · hidden" if r.get("hidden") else "")

    # ---- actions
    def click_category(self, gid: str):
        new = not self._is_open(gid)
        self.open_state[gid] = new
        if self.on_toggle:
            self.on_toggle(gid, new)
        self._draw()

    def click_tab(self, tab: str):
        self.on_select(tab)

    def set_current(self, tab: str | None):
        self.current = tab
        self._draw()
        self._style_settings()

    # ---- what's shown (for tests and the app)
    def rows(self) -> list[tuple[str, str]]:
        """Every row by its category, folded or not, as (category label, row label)."""
        out = []
        for g in self.model:
            if not g["rows"] and g["id"] != "__settings":
                out.append((g["label"], "No sections yet"))
            out += [(g["label"], self._row_label(r)) for r in g["rows"]]
        return out

    def visible_rows(self) -> list[tuple[str, str]]:
        return [(d["group"], d["label"]) for d in self._drawn if d["kind"] in ("row", "empty")]

    def category_labels(self) -> list[str]:
        return [d["label"] for d in self._drawn if d["kind"] == "cat"]

    def highlighted(self) -> str | None:
        return self.current

    def chips(self) -> dict[str, str]:
        return dict(self._chips)

    def texts(self) -> list[str]:
        out = []
        stack = [self]
        while stack:
            w = stack.pop()
            stack += w.winfo_children()
            try:
                t = w.cget("text")
            except tk.TclError:
                continue
            if t:
                out.append(str(t))
        return out
