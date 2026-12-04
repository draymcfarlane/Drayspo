"""
Drayspo Studio - a small desktop editor for drayspo.com.

How it works (no server needed):
  * Your content lives in the Drayspo repo on a separate "content" branch:
      content/draft.json  - what you are working on (never shipped)
      content/live.json   - what the site is built from (written only by Publish)
  * Preview runs the real site on http://127.0.0.1:<port> using your local draft.
  * Publish copies draft -> live and starts the "Publish to drayspo.com" workflow.
  * Now playing (Apple Music) is written to a one-commit "now-playing" branch that
    the site reads every minute, so songs never trigger a rebuild.

Security: every write goes through the GitHub API with a fine-grained token that
only you hold (stored in your OS keychain, never on disk), and Studio refuses to
connect unless that token belongs to the repo owner and can push to the repo.
"""

from __future__ import annotations

import asyncio
import base64
import copy
import datetime as dt
import hashlib
import json
import os
import platform
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.parse
import webbrowser
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import keyring
import requests

import categories
import paths
import resume_pdf
import bulk
from sidebar import Sidebar
import shortcuts
import tool_icons
import toolgroups
import update_ui
import updater
import versioning
from splash import Splash

APP = "Drayspo Studio"
KEYRING_SERVICE = "drayspo-studio"
STUDIO_VERSION = paths.read_version()
HOME = SETTINGS_FILE = DRAFT_FILE = RESUME_DRAFT = PHOTO_DIR = STATE_FILE = SITE_DIR = Path()


def configure_paths(home: Path) -> None:
    """Point every data file at `home` (your %USERPROFILE%\\.drayspo-studio)."""
    global HOME, SETTINGS_FILE, DRAFT_FILE, RESUME_DRAFT, PHOTO_DIR, STATE_FILE, SITE_DIR
    HOME = Path(home)
    SETTINGS_FILE, DRAFT_FILE, RESUME_DRAFT = HOME / "settings.json", HOME / "draft.json", HOME / "resume-draft.pdf"
    PHOTO_DIR, STATE_FILE, SITE_DIR = HOME / "media", HOME / "state.json", HOME / "site"


RESUME_DRAFT_PATH, RESUME_LIVE_PATH = "content/resume-draft.pdf", "content/resume.pdf"
OWNER_NAME = "Dray McFarlane"  # used when the content has no name
PHOTO_TYPES = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}
MAX_PHOTO = 6 * 1024 * 1024
configure_paths(paths.data_dir())

DEFAULT_SETTINGS = {
    "owner": "draymcfarlane",
    "repo": "Drayspo",
    "site_branch": "main",
    "content_branch": "content",
    "now_playing_branch": "now-playing",
    "publish_workflow": "publish.yml",
    "sync_workflow": "sync-upstream.yml",
    "live_url": "https://drayspo.com/",
    "preview_port": 4321,
    "browser_music": True,   # also pick up Apple Music playing in a browser (music.apple.com)
}

SECTION_LABELS = categories.SECTION_LABELS
# How Studio names sections (the site calls the hero "Home"; in Studio that's a category).
SECTION_NAMES = {**categories.SECTION_LABELS, "hero": "Hero"}

# Colors match the site's dark theme.
BG, PANEL, FIELD, TEXT, MUTED, PRIMARY, ACCENT = "#0B0B14", "#16131F", "#1E1B2B", "#F5F5F7", "#A9A6BC", "#7C3AED", "#F472B6"


# --------------------------------------------------------------------------- utilities

def load_json(path: Path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return copy.deepcopy(fallback)


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def dumps(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def fingerprint(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:60] or "post"


def estimate_minutes(text: str) -> int:
    return max(1, round(len(re.findall(r"\S+", text)) / 200))


def git_blob_sha(data: bytes) -> str:
    """The sha GitHub reports for a file with these bytes (skips re-uploading unchanged files)."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def find_resume_link(cfg: dict) -> dict | None:
    """Same rule as the site's findResumeLink(): a 'resume/cv/pdf' label or a .pdf URL."""
    for link in cfg.get("content", {}).get("links", []):
        if re.search(r"resume|cv|pdf", link.get("label", ""), re.I) or re.search(r"\.pdf($|\?)", link.get("url", ""), re.I):
            return link
    return None


def merge_missing(target, source, hidden_sections=None):
    """Add keys the site's code has but your content doesn't (e.g. after a Lovable change).
    New sections are added hidden, so nothing appears on the page until you switch it on."""
    added = []
    if not isinstance(target, dict) or not isinstance(source, dict):
        return added
    for k, v in source.items():
        if k not in target:
            target[k] = copy.deepcopy(v)
            added.append(k)
        elif isinstance(v, dict):
            added += [f"{k}.{a}" for a in merge_missing(target[k], v)]
    lay, slay = target.get("layout"), source.get("layout")
    if isinstance(lay, dict) and isinstance(slay, dict):
        src_order = slay.get("sectionOrder", [])
        for n, sid in enumerate(src_order):
            order = lay.setdefault("sectionOrder", [])
            if sid in order:
                continue
            before = next((p for p in reversed(src_order[:n]) if p in order), None)
            order.insert(order.index(before) + 1 if before else 0, sid)
            lay.setdefault("hiddenSections", []).append(sid)
            added.append(f"section {sid}")
    return added


def ensure_shape(cfg: dict) -> dict:
    """Fill in sections Studio edits, so older content still works."""
    c = cfg.setdefault("content", {})
    for key in ("experience", "projects", "skills", "links", "thoughts", "tools"):
        c.setdefault(key, [])
    music = c.setdefault("music", {})
    music.setdefault("playlistUrl", "")
    music.setdefault("playlistName", "")
    music.setdefault("nowPlaying", None)
    layout = cfg.setdefault("layout", {})
    layout.setdefault("sectionOrder", [])
    layout.setdefault("hiddenSections", [])
    known = set(layout["sectionOrder"]) | set(layout["hiddenSections"])
    categories.normalize(layout, known or None)
    return cfg


# --------------------------------------------------------------------------- GitHub API

class GitHubError(Exception):
    pass


class GitHub:
    """The small slice of the GitHub REST API that Studio needs."""

    def __init__(self, token: str, owner: str, repo: str):
        self.owner, self.repo = owner, repo
        self.s = requests.Session()
        self.s.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "drayspo-studio",
        })

    def _url(self, path: str) -> str:
        return f"https://api.github.com/repos/{self.owner}/{self.repo}{path}"

    def _req(self, method: str, url: str, ok=(200, 201, 204), **kw):
        r = self.s.request(method, url, timeout=20, **kw)
        if r.status_code not in ok:
            try:
                msg = r.json().get("message", r.text)
            except ValueError:
                msg = r.text
            raise GitHubError(f"{method} {url.split('/repos/')[-1]} -> {r.status_code}: {msg}")
        return r

    def verify_owner(self) -> str:
        """Only the repo owner, with push access, may connect."""
        me = self._req("GET", "https://api.github.com/user").json()["login"]
        if me.lower() != self.owner.lower():
            raise GitHubError(f"This token belongs to '{me}', not '{self.owner}'. Studio only accepts the owner's token.")
        repo = self._req("GET", self._url("")).json()
        if not repo.get("permissions", {}).get("push"):
            raise GitHubError("This token can't write to the repo. Give it Contents: Read and write.")
        return me

    def branch_exists(self, branch: str) -> bool:
        r = self.s.get(self._url(f"/branches/{urllib.parse.quote(branch)}"), timeout=20)
        if r.status_code == 404:
            return False
        if r.status_code != 200:
            raise GitHubError(f"Checking branch {branch} -> {r.status_code}")
        return True

    def get_json(self, branch: str, path: str):
        """Returns (data, sha) or (None, None) if the file doesn't exist."""
        r = self.s.get(self._url(f"/contents/{path}"), params={"ref": branch}, timeout=20)
        if r.status_code == 404:
            return None, None
        if r.status_code != 200:
            raise GitHubError(f"Reading {branch}:{path} -> {r.status_code}")
        body = r.json()
        raw = base64.b64decode(body["content"]).decode("utf-8")
        return json.loads(raw), body["sha"]

    def put_json(self, branch: str, path: str, data, sha: str | None, message: str) -> str:
        payload = {"message": message, "branch": branch,
                   "content": base64.b64encode(dumps(data).encode()).decode()}
        if sha:
            payload["sha"] = sha
        r = self._req("PUT", self._url(f"/contents/{path}"), json=payload)
        return r.json()["content"]["sha"]

    def get_bytes(self, branch: str, path: str):
        """Returns (bytes, sha) or (None, None). Works for files over 1 MB too."""
        r = self.s.get(self._url(f"/contents/{path}"), params={"ref": branch}, timeout=30)
        if r.status_code == 404:
            return None, None
        if r.status_code != 200:
            raise GitHubError(f"Reading {branch}:{path} -> {r.status_code}")
        sha = r.json()["sha"]
        raw = self.s.get(self._url(f"/contents/{path}"), params={"ref": branch}, timeout=60,
                         headers={"Accept": "application/vnd.github.raw+json"})
        if raw.status_code != 200:
            raise GitHubError(f"Downloading {branch}:{path} -> {raw.status_code}")
        return raw.content, sha

    def put_bytes(self, branch: str, path: str, data: bytes, message: str) -> None:
        """Upload a file unless GitHub already has exactly these bytes."""
        r = self.s.get(self._url(f"/contents/{path}"), params={"ref": branch}, timeout=30)
        sha = r.json().get("sha") if r.status_code == 200 else None
        if sha == git_blob_sha(data):
            return
        payload = {"message": message, "branch": branch, "content": base64.b64encode(data).decode()}
        if sha:
            payload["sha"] = sha
        self._req("PUT", self._url(f"/contents/{path}"), json=payload)

    def replace_branch(self, branch: str, files: dict[str, object], message: str) -> None:
        """Make `branch` a single parentless commit holding exactly `files`."""
        tree = []
        for path, data in files.items():
            blob = self._req("POST", self._url("/git/blobs"), json={"content": dumps(data), "encoding": "utf-8"}).json()
            tree.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
        t = self._req("POST", self._url("/git/trees"), json={"tree": tree}).json()
        c = self._req("POST", self._url("/git/commits"), json={"message": message, "tree": t["sha"], "parents": []}).json()
        r = self.s.patch(self._url(f"/git/refs/heads/{branch}"), json={"sha": c["sha"], "force": True}, timeout=20)
        if r.status_code in (404, 422):
            self._req("POST", self._url("/git/refs"), json={"ref": f"refs/heads/{branch}", "sha": c["sha"]})
        elif r.status_code != 200:
            raise GitHubError(f"Updating {branch} -> {r.status_code}: {r.text[:200]}")

    def list_tags(self, prefix: str) -> list[str]:
        r = self.s.get(self._url(f"/git/matching-refs/tags/{prefix}"), timeout=20)
        if r.status_code == 404:
            return []
        if r.status_code != 200:
            raise GitHubError(f"Listing tags -> {r.status_code}: {r.text[:200]}")
        return [x["ref"].removeprefix("refs/tags/") for x in r.json()]

    def compare_files(self, base: str, head: str) -> list[str]:
        data = self._req("GET", self._url(f"/compare/{base}...{head}")).json()
        return [f["filename"] for f in data.get("files") or []]

    def dispatch(self, workflow: str, ref: str) -> None:
        self._req("POST", self._url(f"/actions/workflows/{workflow}/dispatches"), json={"ref": ref})

    def latest_run(self, workflow: str):
        runs = self._req("GET", self._url(f"/actions/workflows/{workflow}/runs"), params={"per_page": 1}).json()
        return (runs.get("workflow_runs") or [None])[0]


# --------------------------------------------------------------------------- Apple Music

class NowPlayingReader:
    """Reads the current track from Apple Music on this computer."""

    def __init__(self):
        self.system = platform.system()
        self._mc = None
        self.seen_apps: list[str] = []
        self.allow_browser = True
        self._com = None
        self._com_ready = threading.local()
        if self.system == "Windows":
            try:  # iTunes for Windows doesn't report to Windows' media controls, so it's read through its own COM interface
                import pythoncom, win32com.client  # noqa: F401  (pywin32)
                self._com = (pythoncom, win32com.client)
            except ImportError:
                pass
            for mod in ("winrt.windows.media.control", "winsdk.windows.media.control"):
                try:
                    self._mc = __import__(mod, fromlist=["GlobalSystemMediaTransportControlsSessionManager"])
                    break
                except ImportError:
                    continue

    @property
    def supported(self) -> bool:
        return self.system == "Darwin" or self._mc is not None or self._com is not None

    def why_unsupported(self) -> str:
        if self.system == "Windows":
            return "Install the Windows media package: pip install -r requirements.txt"
        return "Now playing works on Windows (Apple Music app, iTunes or music.apple.com) and macOS (Music app)."

    def read(self):
        """Returns {'isPlaying', 'title', 'artist', 'album'} or None if nothing is open."""
        if self.system == "Darwin":
            return self._read_mac()
        if self.system != "Windows":
            return None
        found = asyncio.run(self._read_windows()) if self._mc is not None else []
        self.itunes_error = ""
        try:
            it = self._read_itunes()
        except Exception as e:  # iTunes busy (a dialog open, still starting): try again next time
            self.itunes_error, it = str(e), None
        if it:
            found.insert(len([f for f in found if f["source"] == "app"]), it)
            if "iTunes" not in self.seen_apps:
                self.seen_apps = sorted(self.seen_apps + ["iTunes"])
        # Whatever is actually playing wins (apps before browsers); otherwise the first paused one.
        return next((f for f in found if f["isPlaying"]), found[0] if found else None)

    def _itunes_running(self) -> bool:
        """Asking COM for iTunes would launch it, so only connect when it's already open."""
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq iTunes.exe", "/NH"], capture_output=True, text=True,
                             timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return "itunes.exe" in out.lower()

    def _read_itunes(self):
        if self._com is None or not self._itunes_running():
            return None
        pythoncom, client = self._com
        if not getattr(self._com_ready, "done", False):
            pythoncom.CoInitialize()  # once per thread that talks to iTunes
            self._com_ready.done = True
        app = client.Dispatch("iTunes.Application")
        try:
            track = app.CurrentTrack
            if track is None:
                return None
            # PlayerState: 0 stopped, 1 playing, 2 fast-forward, 3 rewind
            return {"isPlaying": int(app.PlayerState) in (1, 2, 3), "title": track.Name or "", "artist": track.Artist or "",
                    "album": track.Album or "", "source": "app", "app": "iTunes"}
        finally:
            del app  # let go straight away, so quitting iTunes never warns that a script is using it

    def _read_mac(self):
        script = ('if application "Music" is running then\n'
                  'tell application "Music"\n'
                  'if player state is stopped then return "stopped"\n'
                  'return (player state as text) & "\\n" & name of current track & "\\n" & artist of current track & "\\n" & album of current track\n'
                  'end tell\nend if\nreturn "stopped"')
        out = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=10).stdout.strip()
        if not out or out == "stopped":
            return None
        state, title, artist, album = (out.split("\n") + ["", "", "", ""])[:4]
        return {"isPlaying": state == "playing", "title": title, "artist": artist, "album": album}

    async def _read_windows(self):
        mgr = await self._mc.GlobalSystemMediaTransportControlsSessionManager.request_async()
        every = list(mgr.get_sessions())
        # Remember which other apps are playing media, so Studio can say what it sees.
        self.seen_apps = sorted({friendly_app(x.source_app_user_model_id or "") for x in every})
        app_ids = lambda x: (x.source_app_user_model_id or "").lower()
        apps = [x for x in every if any(k in app_ids(x) for k in ("applemusic", "itunes"))]
        browsers = [x for x in every if any(k in app_ids(x) for k in BROWSERS)] if self.allow_browser else []
        result = []
        for group, source in ((apps, "app"), (browsers, "browser")):
            found = []
            for x in group:
                props = await x.try_get_media_properties_async()
                playing = int(x.get_playback_info().playback_status) == 4  # 4 = Playing
                found.append({"isPlaying": playing, "title": props.title or "", "artist": props.artist or "",
                              "album": props.album_title or "", "source": source,
                              "app": friendly_app(x.source_app_user_model_id or "")})
            if source == "browser":
                # Music sites (like music.apple.com) report an album; videos and most other tabs don't.
                found = [f for f in found if f["album"] and f["artist"] and f["title"]]
            result += found
        return result


BROWSERS = ("brave", "chrome", "msedge", "firefox", "opera", "vivaldi")


def friendly_app(app_id: str) -> str:
    """'AppleInc.AppleMusicWin_nzyj5cx40ttqa!App' -> 'Apple Music', 'Brave.exe' -> 'Brave'."""
    low = app_id.lower()
    for key, name in (("applemusic", "Apple Music"), ("itunes", "iTunes"), ("spotify", "Spotify"), ("brave", "Brave"),
                      ("chrome", "Chrome"), ("msedge", "Edge"), ("firefox", "Firefox"), ("vlc", "VLC")):
        if key in low:
            return name
    return re.sub(r"[_!].*$", "", app_id.split("\\")[-1]).removesuffix(".exe") or "another app"


_art_cache: dict[str, tuple[str, str]] = {}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def lookup_track(title: str, artist: str, strict: bool = False) -> tuple[str, str]:
    """Album art and Apple Music link from Apple's public search API (no login).
    strict: only use a result whose artist matches (for music playing in a browser), so a
    look-alike song never supplies the wrong artwork. No match means no artwork, not no sync."""
    key = f"{artist}|{title}|{strict}".lower()
    if key in _art_cache:
        return _art_cache[key]
    result: tuple[str, str] = ("", "")
    try:
        r = requests.get("https://itunes.apple.com/search",
                         params={"term": f"{artist} {title}", "entity": "song", "limit": 5}, timeout=10)
        hits = r.json().get("results") or []
        want = _norm(artist)
        for hit in hits:
            got = _norm(hit.get("artistName", ""))
            if strict and not (want and got and (want in got or got in want)):
                continue
            result = ((hit.get("artworkUrl100") or "").replace("100x100bb", "600x600bb"), hit.get("trackViewUrl") or "")
            break
    except (requests.RequestException, ValueError):
        return result  # don't cache a network failure; try again for the next song
    _art_cache[key] = result
    return result


# --------------------------------------------------------------------------- local preview

# Studio has no console window, so the git and bun it runs shouldn't open one either.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Preview:
    """Runs the real site from a local copy of the repo, using your draft content."""

    def __init__(self, settings: dict, log):
        self.settings, self.log = settings, log
        self.proc: subprocess.Popen | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.settings['preview_port']}/"

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def _run(self, *cmd, cwd=None):
        self.log("$ " + " ".join(cmd))
        r = subprocess.run(list(cmd), cwd=cwd, capture_output=True, text=True, creationflags=NO_WINDOW)
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout).strip()[-1500:] or f"{cmd[0]} failed")
        return r.stdout

    def check_tools(self):
        missing = [t for t in ("git", "bun") if shutil.which(t) is None]
        if missing:
            raise RuntimeError("Preview needs " + " and ".join(missing) + " installed and on your PATH. See the README.")

    @property
    def repo_url(self) -> str:
        s = self.settings
        return s.get("site_repo_url") or f"https://github.com/{s['owner']}/{s['repo']}.git"

    def _head(self) -> str:
        if not (SITE_DIR / ".git").exists():
            return ""
        return self._run("git", "-C", str(SITE_DIR), "rev-parse", "HEAD").strip()

    def sync_code(self) -> bool:
        """Clone or fast-forward the site code (public repo, no token needed). True when the code changed."""
        s = self.settings
        before = self._head()
        if not before:
            SITE_DIR.parent.mkdir(parents=True, exist_ok=True)
            self._run("git", "clone", "--depth", "1", "--branch", s["site_branch"], self.repo_url, str(SITE_DIR))
        else:
            self._run("git", "-C", str(SITE_DIR), "fetch", "--depth", "1", "origin", s["site_branch"])
            self._run("git", "-C", str(SITE_DIR), "reset", "--hard", f"origin/{s['site_branch']}")
        self.install_deps()
        return self._head() != before

    def refresh_code(self) -> bool:
        """Bring the copy up to date with GitHub; a preview that's already running restarts on new code."""
        changed = self.sync_code()
        if changed and self.running:
            self.log("The site's code changed on GitHub, so the preview restarts with it.")
            self.stop()
            self._wait_until_closed()
        return changed

    def _wait_until_closed(self, tries: int = 40):
        """Wait until the old server stops answering, so the restart can take its port."""
        for _ in range(tries):
            try:
                requests.get(self.url, timeout=0.5)
            except requests.RequestException:
                return
            time.sleep(0.25)

    def install_deps(self):
        lock = SITE_DIR / "bun.lock"
        stamp = SITE_DIR / "node_modules" / ".studio-lock"
        lock_hash = hashlib.sha256(lock.read_bytes()).hexdigest() if lock.exists() else "none"
        if not stamp.exists() or stamp.read_text() != lock_hash:
            self._run("bun", "install", cwd=str(SITE_DIR))
            stamp.parent.mkdir(exist_ok=True)
            stamp.write_text(lock_hash)

    def validate(self, path: Path) -> str:
        script = SITE_DIR / "tools" / "content" / "validate.ts"
        if not script.exists():
            return "Skipped validation (tools/content/validate.ts isn't in the repo yet)."
        r = subprocess.run(["bun", str(script), str(path)], cwd=str(SITE_DIR), capture_output=True, text=True,
                           creationflags=NO_WINDOW)
        if r.returncode != 0:
            raise ValueError((r.stderr or r.stdout).strip())
        return r.stdout.strip()

    def write_content(self, data: dict) -> str:
        target = SITE_DIR / "src" / "config" / "default.json"
        tmp = HOME / "preview-check.json"
        save_json(tmp, data)
        msg = self.validate(tmp)
        save_json(target, data)  # the dev server hot-reloads this
        return msg

    def start(self):
        if self.running:
            return
        port = str(self.settings["preview_port"])
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | NO_WINDOW if os.name == "nt" else 0
        self.log(f"Starting preview on {self.url}")
        self.proc = subprocess.Popen(["bun", "run", "dev", "--host", "127.0.0.1", "--port", port, "--strictPort"],
                                     cwd=str(SITE_DIR), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                     creationflags=flags, start_new_session=os.name != "nt")
        for _ in range(120):
            if self.proc.poll() is not None:
                raise RuntimeError(f"The preview server stopped. Is port {port} already in use?")
            try:
                if requests.get(self.url, timeout=1).status_code < 500:
                    return
            except requests.RequestException:
                pass
            time.sleep(0.5)
        raise RuntimeError("The preview server didn't start within 60 seconds.")

    def stop(self):
        if not self.running:
            return
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True, creationflags=NO_WINDOW)
        else:
            import signal
            try:
                os.killpg(self.proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        self.proc = None


# --------------------------------------------------------------------------- widgets

class TagEntry(ttk.Frame):
    """Comma-separated tags with a live chip preview."""

    def __init__(self, master, on_change=None):
        super().__init__(master, style="Panel.TFrame")
        self.var = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.var)
        self.entry.pack(fill="x")
        self.chips = tk.Frame(self, bg=PANEL)
        self.chips.pack(fill="x", pady=(6, 0))
        self.on_change = on_change
        self.var.trace_add("write", lambda *_: self._changed())

    def get(self) -> list[str]:
        seen, out = set(), []
        for t in (p.strip() for p in self.var.get().split(",")):
            if t and t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
        return out

    def set(self, tags):
        self.var.set(", ".join(tags or []))

    def _changed(self):
        for w in self.chips.winfo_children():
            w.destroy()
        for t in self.get():
            tk.Label(self.chips, text=t, bg="#2A2250", fg=TEXT, padx=10, pady=2, font=("Segoe UI", 9)).pack(side="left", padx=(0, 6))
        if self.on_change:
            self.on_change()


class ListEditor(ttk.Frame):
    """A master/detail editor for a list of records (posts, projects, jobs, skills)."""

    def __init__(self, master, app, path: list[str], fields, title_key: str, new_item, sort_key=None, extra=None):
        super().__init__(master, style="TFrame")
        self.app, self.path, self.fields, self.title_key = app, path, fields, title_key
        self.new_item, self.sort_key = new_item, sort_key
        self.index: int | None = None
        self.loading = False

        left = ttk.Frame(self, style="TFrame")
        left.pack(side="left", fill="y", padx=(0, 16))
        # exportselection=False: otherwise reselecting a row takes the text selection away from the fields,
        # and Ctrl+A then Ctrl+C copies nothing.
        self.lb = tk.Listbox(left, width=34, height=22, bg=PANEL, fg=TEXT, selectbackground=PRIMARY,
                             highlightthickness=0, borderwidth=0, activestyle="none", font=("Segoe UI", 10),
                             exportselection=False)
        self.lb.pack(fill="y", expand=True)
        self.lb.bind("<<ListboxSelect>>", lambda e: self._select())
        bar = ttk.Frame(left, style="TFrame")
        bar.pack(fill="x", pady=(8, 0))
        ttk.Button(bar, text="Add", command=self._add).pack(side="left")
        ttk.Button(bar, text="Delete", command=self._delete).pack(side="left", padx=6)
        if not sort_key:
            ttk.Button(bar, text="↑", width=3, command=lambda: self._move(-1)).pack(side="left")
            ttk.Button(bar, text="↓", width=3, command=lambda: self._move(1)).pack(side="left", padx=4)

        self.form = ttk.Frame(self, style="Panel.TFrame", padding=18)
        self.form.pack(side="left", fill="both", expand=True)
        self.widgets = {}
        for row, (key, label, kind) in enumerate(fields):
            ttk.Label(self.form, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="nw", pady=6, padx=(0, 12))
            if kind == "multiline":
                w = tk.Text(self.form, height=9 if key == "body" else 4, wrap="word", bg=FIELD, fg=TEXT,
                            insertbackground=TEXT, relief="flat", font=("Segoe UI", 10), padx=8, pady=6)
                w.bind("<<Modified>>", lambda e, w=w: (w.edit_modified(False), self._changed()))
            elif kind == "tags":
                w = TagEntry(self.form, on_change=self._changed)
            elif kind == "int":
                w = ttk.Spinbox(self.form, from_=1, to=120, width=6, command=self._changed)
                w.bind("<KeyRelease>", lambda e: self._changed())
            else:
                w = ttk.Entry(self.form)
                w.bind("<KeyRelease>", lambda e: self._changed())
            w.grid(row=row, column=1, sticky="nsew", pady=6)
            self.widgets[key] = (w, kind)
        self.form.columnconfigure(1, weight=1)
        if extra:
            extra(self, len(fields))
        self.refresh()

    # data access
    def items(self) -> list:
        node = self.app.draft
        for p in self.path:
            node = node[p]
        return node

    def label(self, item) -> str:
        t = item.get(self.title_key) or "(untitled)"
        if "date" in item and item.get("date"):
            return f"{item['date'][:10]}  {t}"
        return t

    def refresh(self):
        if self.sort_key:
            self.items().sort(key=self.sort_key, reverse=True)
        self.lb.delete(0, "end")
        for it in self.items():
            self.lb.insert("end", self.label(it))
        if self.items():
            self.index = min(self.index or 0, len(self.items()) - 1)
            self.lb.selection_set(self.index)
            self._load(self.items()[self.index])
        else:
            self.index = None
            self._load({})

    def _select(self):
        sel = self.lb.curselection()
        if sel:
            self.index = sel[0]
            self._load(self.items()[self.index])

    def _load(self, item: dict):
        self.loading = True
        for key, (w, kind) in self.widgets.items():
            v = item.get(key, "")
            if kind == "multiline":
                w.delete("1.0", "end")
                w.insert("1.0", "\n".join(v) if isinstance(v, list) else str(v or ""))
            elif kind == "tags":
                w.set(v if isinstance(v, list) else [])
            else:
                w.delete(0, "end")
                w.insert(0, "" if v is None else str(v))
        self.loading = False

    def get_value(self, key):
        w, kind = self.widgets[key]
        if kind == "multiline":
            return w.get("1.0", "end").rstrip("\n")
        if kind == "tags":
            return w.get()
        return w.get().strip()

    def _changed(self):
        if self.loading:
            return
        if self.index is None:
            # Typing into an empty list starts a new item, so nothing typed is ever lost.
            if not any(self.get_value(k) for k in self.widgets):
                return
            new = self.new_item()
            self.items().insert(0, new)
            self.index = 0
            self.lb.insert(0, "")
            self.loading = True
            for key, (w, kind) in self.widgets.items():  # keep defaults (like today's date) for fields left blank
                if not self.get_value(key) and new.get(key) not in (None, "", []) and kind not in ("multiline", "tags"):
                    w.delete(0, "end")
                    w.insert(0, str(new[key]))
            self.loading = False
        item = self.items()[self.index]
        before_label, changed = self.label(item), False
        for key, (w, kind) in self.widgets.items():
            v = self.get_value(key)
            if kind == "int":
                try:
                    v = int(v)
                except ValueError:
                    continue
            if kind == "multiline" and key == "highlights":
                v = [line for line in v.split("\n") if line.strip()]
            if item.get(key, "" if kind not in ("tags",) else []) != v:
                item[key] = v
                changed = True
        if not changed:
            return  # e.g. Ctrl, arrows or Ctrl+A: nothing to save, and the text selection is left alone
        if self.label(item) != before_label:
            self.lb.delete(self.index)
            self.lb.insert(self.index, self.label(item))
            self.lb.selection_set(self.index)
        self.app.mark_dirty()

    def _add(self):
        self.items().insert(0, self.new_item())
        self.index = 0
        self.refresh()
        self.app.mark_dirty()

    def _delete(self):
        if self.index is None:
            return
        item = self.items()[self.index]
        if messagebox.askyesno(APP, f"Delete “{item.get(self.title_key) or 'this item'}”?"):
            self.items().pop(self.index)
            self.index = max(0, self.index - 1)
            self.refresh()
            self.app.mark_dirty()

    def _move(self, d: int):
        i, xs = self.index, self.items()
        if i is None or not (0 <= i + d < len(xs)):
            return
        xs[i], xs[i + d] = xs[i + d], xs[i]
        self.index = i + d
        self.refresh()
        self.app.mark_dirty()


class ToolsEditor(ttk.Frame):
    """Tools under your own groups: a folding list on the left, the selected tool's fields on the right.

    Selecting a group row lets the buttons work on the group (move, delete). Deleting a group never deletes
    its tools: they move to "Other"."""

    FIELDS = [("url", "Link", "text"), ("name", "Name", "text"), ("note", "Note (optional)", "text")]
    NO_GROUP, NEW_GROUP, OTHER = "No group", "New group…", "__other"

    def __init__(self, master, app, extra=None):
        super().__init__(master, style="TFrame")
        self.app = app
        self.index: int | None = None
        self.sel_group: str | None = None
        self.loading = False
        self._icons: dict[str, tk.PhotoImage] = {}
        self._labels: dict[str, str] = {}

        left = ttk.Frame(self, style="TFrame")
        left.pack(side="left", fill="y", padx=(0, 16))
        self.tree = ttk.Treeview(left, show="tree", selectmode="browse", height=18, style="Tools.Treeview")
        self.tree.column("#0", width=250, stretch=True)
        self.tree.tag_configure("group", foreground=MUTED, font=("Segoe UI Semibold", 9))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._select())
        self.tree.bind("<<TreeviewOpen>>", lambda e: self._remember_open(True))
        self.tree.bind("<<TreeviewClose>>", lambda e: self._remember_open(False))
        self.tree.bind("<Button-3>", self._group_menu)
        bar = ttk.Frame(left, style="TFrame")
        bar.pack(fill="x", pady=(8, 0))
        ttk.Button(bar, text="+ New group", command=self.new_group, padding=(8, 6)).pack(side="left")
        ttk.Button(bar, text="Delete", command=self.delete_selected, padding=(8, 6)).pack(side="left", padx=4)
        ttk.Button(bar, text="↑", width=2, command=lambda: self.move_selected(-1)).pack(side="left")
        ttk.Button(bar, text="↓", width=2, command=lambda: self.move_selected(1)).pack(side="left", padx=(4, 0))

        self.form = ttk.Frame(self, style="Panel.TFrame", padding=18)
        self.form.pack(side="left", fill="both", expand=True)
        self.widgets = {}
        for row, (key, label, kind) in enumerate(self.FIELDS):
            ttk.Label(self.form, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="nw", pady=6, padx=(0, 12))
            w = ttk.Entry(self.form)
            w.bind("<KeyRelease>", lambda e: self._changed())
            w.grid(row=row, column=1, sticky="nsew", pady=6)
            self.widgets[key] = (w, kind)
        r = len(self.FIELDS)
        ttk.Label(self.form, text="Group", style="Panel.TLabel").grid(row=r, column=0, sticky="nw", pady=6, padx=(0, 12))
        self.group_cb = ttk.Combobox(self.form, state="readonly", width=34)
        self.group_cb.grid(row=r, column=1, sticky="w", pady=6)
        self.group_cb.bind("<<ComboboxSelected>>", lambda e: self._group_picked())
        self.form.columnconfigure(1, weight=1)
        if extra:
            extra(self, r + 1)
        self.refresh()

    # ---- data
    def content(self) -> dict:
        return self.app.draft["content"]

    def items(self) -> list:
        return self.content().setdefault("tools", [])

    def current_group(self) -> str | None:
        """The group a new tool should join: the selected group, or the selected tool's group."""
        if self.sel_group and self.sel_group != self.OTHER:
            return self.sel_group
        if self.index is not None and self.index < len(self.items()):
            return toolgroups.group_of(self.content(), self.items()[self.index])
        return None

    def rows(self) -> list[tuple[str | None, list[str]]]:
        """(group label, tool names) as the list shows them; one (None, names) row when there are no groups."""
        out = []
        for iid in self.tree.get_children(""):
            if iid.startswith("g:"):
                out.append((self._labels[iid], [self.tree.item(ch, "text").strip() for ch in self.tree.get_children(iid)]))
            else:
                if not out or out[-1][0] is not None:
                    out.append((None, []))
                out[-1][1].append(self.tree.item(iid, "text").strip())
        return out

    # ---- drawing
    def _icon(self, tool: dict):
        icon = tool.get("icon") or ""
        if icon in self._icons:
            return self._icons[icon]
        img = ""
        path = tool_icons.local_path(self.app.tool_media_dir(), icon)
        if path and path.exists() and path.suffix.lower() != ".svg":
            try:
                from PIL import Image, ImageTk
                with Image.open(path) as im:
                    im = im.convert("RGBA")
                    im.thumbnail((18, 18), Image.LANCZOS)
                    img = ImageTk.PhotoImage(im, master=self)
            except Exception:
                img = ""
        self._icons[icon] = img
        return img

    def refresh(self):
        c = self.content()
        open_state = self.app.sync.setdefault("tool_groups_open", {})
        self.tree.delete(*self.tree.get_children(""))
        self._labels = {}
        has_groups = bool(toolgroups.groups(c))
        for g, idxs in toolgroups.grouped(c):
            parent = ""
            if has_groups:
                gid = g["id"] if g else self.OTHER
                label = g["label"] if g else "Other"
                parent = f"g:{gid}"
                self._labels[parent] = label
                self.tree.insert("", "end", iid=parent, text=f"{label.upper()}    {len(idxs)}",
                                 open=open_state.get(gid, True), tags=("group",))
            for i in idxs:
                tool = self.items()[i]
                self.tree.insert(parent, "end", iid=f"t:{i}", text="  " + (tool.get("name") or "(untitled)"),
                                 image=self._icon(tool))
        self.group_cb.configure(values=[g["label"] for g in toolgroups.groups(c)] + [self.NO_GROUP, self.NEW_GROUP])
        if self.sel_group and self.tree.exists(f"g:{self.sel_group}"):
            self.select_group(self.sel_group)
        elif self.items():
            self.select_tool(min(self.index or 0, len(self.items()) - 1))
        else:
            self.index = None
            self._load({})

    def select_tool(self, i: int):
        iid = f"t:{i}"
        parent = self.tree.parent(iid)
        if parent:
            self.tree.item(parent, open=True)
        self.index, self.sel_group = i, None
        self.tree.selection_set(iid)
        self.tree.see(iid)
        self._load(self.items()[i])

    def select_group(self, gid: str):
        iid = f"g:{gid}"
        self.index, self.sel_group = None, gid
        self.tree.selection_set(iid)
        self.tree.see(iid)
        self._load({})

    def _select(self):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        if iid.startswith("t:"):
            i = int(iid[2:])
            if i != self.index or self.sel_group:
                self.index, self.sel_group = i, None
                self._load(self.items()[i])
        elif iid[2:] != self.sel_group:
            self.index, self.sel_group = None, iid[2:]
            self._load({})

    def _load(self, item: dict):
        self.loading = True
        state = "normal" if self.index is not None else "disabled"
        for key, (w, _) in self.widgets.items():
            w.configure(state="normal")
            w.delete(0, "end")
            w.insert(0, str(item.get(key) or ""))
            w.configure(state=state)
        gid = toolgroups.group_of(self.content(), item) if item else None
        g = next((x for x in toolgroups.groups(self.content()) if x["id"] == gid), None)
        self.group_cb.set(g["label"] if g else (self.NO_GROUP if item else ""))
        self.group_cb.configure(state="readonly" if self.index is not None else "disabled")
        self.loading = False

    # ---- editing
    def _changed(self):
        if self.loading or self.index is None:
            return
        tool = self.items()[self.index]
        changed = False
        for key, (w, _) in self.widgets.items():
            v = w.get().strip()
            if tool.get(key, "") != v:
                tool[key] = v
                changed = True
        if changed:
            self.tree.item(f"t:{self.index}", text="  " + (tool.get("name") or "(untitled)"))
            self.app.mark_dirty()

    def _group_picked(self):
        if self.index is None:
            return
        c, v = self.content(), self.group_cb.get()
        if v == self.NEW_GROUP:
            label = simpledialog.askstring(APP, "Name of the new group", parent=self)
            if not label or not label.strip():
                return self._load(self.items()[self.index])
            gid = (toolgroups.find_group_by_label(c, label) or toolgroups.add_group(c, label))["id"]
        elif v == self.NO_GROUP:
            gid = None
        else:
            g = toolgroups.find_group_by_label(c, v)
            gid = g["id"] if g else None
        tool = self.items().pop(self.index)
        toolgroups.set_tool_group(tool, gid)
        self.index = toolgroups.insert_tool(c, tool)
        self.app.mark_dirty()
        self.refresh()

    def new_group(self):
        label = simpledialog.askstring(APP, "Name of the new group", parent=self)
        if not label or not label.strip():
            return
        try:
            g = toolgroups.add_group(self.content(), label)
        except ValueError as e:
            return messagebox.showinfo(APP, str(e))
        self.app.sync.setdefault("tool_groups_open", {})[g["id"]] = True
        self.app.mark_dirty()
        self.sel_group = g["id"]
        self.refresh()

    def rename_group(self, gid: str):
        g = next(x for x in toolgroups.groups(self.content()) if x["id"] == gid)
        label = simpledialog.askstring(APP, "New name for the group", initialvalue=g["label"], parent=self)
        if label and label.strip():
            toolgroups.rename_group(self.content(), gid, label)
            self.app.mark_dirty()
            self.refresh()

    def delete_selected(self):
        c = self.content()
        if self.sel_group:
            if self.sel_group == self.OTHER:
                return messagebox.showinfo(APP, "“Other” holds tools with no group, so it can't be deleted.")
            g = next(x for x in toolgroups.groups(c) if x["id"] == self.sel_group)
            n = sum(1 for t in self.items() if t.get("group") == g["id"])
            msg = f"Delete the group “{g['label']}”?" + (f"\n\nIts {n} tool{'s' if n != 1 else ''} stay, under Other." if n else "")
            if messagebox.askyesno(APP, msg):
                toolgroups.delete_group(c, g["id"])
                self.sel_group = None
                self.app.mark_dirty()
                self.refresh()
        elif self.index is not None:
            tool = self.items()[self.index]
            if messagebox.askyesno(APP, f"Delete “{tool.get('name') or 'this tool'}”?"):
                self.items().pop(self.index)
                self.index = max(0, self.index - 1) if self.items() else None
                self.app.mark_dirty()
                self.refresh()

    def move_selected(self, delta: int):
        c = self.content()
        if self.sel_group and self.sel_group != self.OTHER:
            toolgroups.move_group(c, self.sel_group, delta)
        elif self.index is not None:
            self.index = toolgroups.move_tool(c, self.index, delta)
        else:
            return
        self.app.mark_dirty()
        self.refresh()

    def _remember_open(self, is_open: bool):
        iid = self.tree.focus()
        if iid.startswith("g:"):
            self.app.sync.setdefault("tool_groups_open", {})[iid[2:]] = is_open
            self.app.save_state()

    def _group_menu(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid.startswith("g:") or iid == f"g:{self.OTHER}":
            return
        gid = iid[2:]
        self.select_group(gid)
        m = tk.Menu(self, tearoff=False, bg=PANEL, fg=TEXT, activebackground=PRIMARY, activeforeground="#FFFFFF")
        m.add_command(label="Rename…", command=lambda: self.rename_group(gid))
        m.add_command(label="Move up", command=lambda: self.move_selected(-1))
        m.add_command(label="Move down", command=lambda: self.move_selected(1))
        m.add_separator()
        m.add_command(label="Delete group…", command=self.delete_selected)
        try:
            m.tk_popup(event.x_root, event.y_root)
        finally:
            m.grab_release()


class IconQueue:
    """Fetches icons for many tools one at a time, off the UI thread, without blocking the rest of Studio.

    Progress shows as one "Fetching icons" task under Activity; a site with no icon is listed under Errors
    and the queue carries on. Save draft and Publish wait for the queue (wait_then)."""

    def __init__(self, app):
        self.app = app
        self.pending: list[dict] = []
        self.running = False
        self.done = self.total = self.failed = 0
        self.tid = None
        self._waiters: list = []
        self._lock = threading.Lock()

    @property
    def busy(self) -> bool:
        return self.running

    def add(self, tools: list[dict]):
        if not tools:
            return
        with self._lock:
            self.pending.extend(tools)
            self.total += len(tools)
            start = not self.running
            self.running = True
        if start:
            self.done = self.failed = 0
            self.tid = self.app.task_start("Fetching icons")
            threading.Thread(target=self._work, daemon=True).start()
        self.app.task_update(self.tid, f"{self.done} of {self.total}")

    def wait_then(self, fn):
        if self.running:
            self._waiters.append(fn)
        else:
            fn()

    def _work(self):
        media = self.app.tool_media_dir()
        while True:
            with self._lock:
                tool = self.pending.pop(0) if self.pending else None
            if tool is None:
                break
            url = tool.get("url", "")
            host = tool_icons._host(url)
            try:
                name, data, ext, _size = tool_icons.fetch_icon(url, timeout=10)
                auto = tool.get("name") in ("", host)
                slug = tool_icons.slug_for(name if auto and name else tool.get("name", ""), url)
                result, err = (name if auto else None, tool_icons.store_icon(media, slug, data, ext)), None
            except Exception as e:  # listed under Errors; the queue goes on
                result, err = None, e
            self.app.ui(lambda t=tool, r=result, e=err, h=host: self._one(t, r, e, h))
        self.app.ui(self._finished)

    def _one(self, tool, result, err, host):
        self.done += 1
        if err is not None:
            self.failed += 1
            self.app.add_error(f"Fetching the icon for {host}", err)
        else:
            name, icon = result
            if name:
                tool["name"] = name
            tool["icon"] = icon
            self.app.mark_dirty()
            self.app._refresh_tools()
        self.app.task_update(self.tid, f"{self.done} of {self.total}" + (f" · {self.failed} couldn't be found" if self.failed else ""))

    def _finished(self):
        # Runs on the UI thread after every result has been applied, so "busy" ends only once all icons are in.
        with self._lock:
            if self.pending:  # more were added while the worker was finishing
                threading.Thread(target=self._work, daemon=True).start()
                return
            self.running = False
        ok = self.done - self.failed
        self.app.task_done(self.tid, f"{ok} of {self.done} icons saved" + (f" · {self.failed} not found" if self.failed else ""))
        self.total = 0
        waiters, self._waiters = self._waiters, []
        for fn in waiters:
            fn()


class AddManyDialog(tk.Toplevel):
    """Add many tools at once: paste lines, check the preview, add."""

    def __init__(self, app):
        super().__init__(app, bg=PANEL)
        self.app = app
        self.title("Add many tools")
        self.transient(app)
        self.geometry("820x660")
        self.minsize(640, 520)
        wrap = ttk.Frame(self, style="Panel.TFrame", padding=20)
        wrap.pack(fill="both", expand=True)
        ttk.Label(wrap, text="Add many tools", style="Panel.TLabel", font=("Segoe UI Semibold", 15),
                  foreground=TEXT).pack(anchor="w")
        ttk.Label(wrap, style="Panel.TLabel", wraplength=760, justify="left",
                  text="One tool per line: Name = Link = Description = Group. Only the name and link are needed. "
                       "You can also put | or a tab between them, so rows copied from a spreadsheet work as they are. "
                       "A group that doesn't exist yet is created.").pack(anchor="w", pady=(6, 10))
        self.text = tk.Text(wrap, height=9, wrap="none", bg="#0F0D17", fg=TEXT, insertbackground=TEXT, relief="flat",
                            font=("Consolas", 10), padx=10, pady=8, undo=True)
        self.text.pack(fill="x")
        self.text.bind("<KeyRelease>", lambda e: self._later())
        self.text.bind("<<Paste>>", lambda e: self._later(), add="+")
        ttk.Label(wrap, text="Preview", style="Panel.TLabel", foreground=TEXT).pack(anchor="w", pady=(14, 6))
        self.tree = ttk.Treeview(wrap, columns=("mark", "name", "link", "group"), show="headings", height=9,
                                 style="Tools.Treeview")
        for col, label, width in (("mark", "", 34), ("name", "Name", 200), ("link", "Link", 250), ("group", "Group", 240)):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, stretch=col != "mark", anchor="center" if col == "mark" else "w")
        self.tree.tag_configure("dup", foreground=MUTED)
        self.tree.tag_configure("error", foreground="#FDE68A")
        self.tree.pack(fill="both", expand=True)
        bar = ttk.Frame(wrap, style="Panel.TFrame")
        bar.pack(fill="x", pady=(12, 0))
        self.summary_lbl = ttk.Label(bar, text="", style="Panel.TLabel")
        self.summary_lbl.pack(side="left")
        self.add_btn = ttk.Button(bar, text="Add tools", style="Accent.TButton", command=self.confirm)
        self.add_btn.pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right", padx=8)
        self.rows: list[dict] = []
        self._job = None
        self.refresh()
        self.text.focus_set()

    def _later(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(150, self.refresh)

    def refresh(self):
        self._job = None
        self.rows = bulk.parse(self.text.get("1.0", "end"), self.app.draft["content"])
        self.tree.delete(*self.tree.get_children())
        for r in self.rows:
            host = tool_icons._host(r["url"]) if r["url"] else ""
            if r["status"] == "add":
                group = (r["group_label"] or "No group") + ("  · NEW" if r["new_group"] else "")
                self.tree.insert("", "end", values=("✓", r["name"] or f"(from {host})", host, group))
            elif r["status"] == "duplicate":
                self.tree.insert("", "end", values=("–", r["name"] or host, host, r["message"]), tags=("dup",))
            else:
                self.tree.insert("", "end", values=("!", r["message"], "No link found on this line", "Fix the line or leave it out"),
                                 tags=("error",))
        n = sum(r["status"] == "add" for r in self.rows)
        self.summary_lbl.configure(text=bulk.summary(self.rows))
        self.add_btn.configure(text=f"Add {n} tool{'s' if n != 1 else ''}" if n else "Add tools",
                               state="normal" if n else "disabled")

    def confirm(self):
        self.refresh()
        if any(r["status"] == "add" for r in self.rows):
            self.app.add_many(self.rows)
            self.destroy()


# --------------------------------------------------------------------------- app

class PublishDialog(tk.Toplevel):
    """Publish to drayspo.com: confirm the version (suggested) and say what changed."""

    def __init__(self, master, suggestion: str, reason: str, last: str | None, on_publish):
        super().__init__(master, bg=PANEL)
        self.title("Publish to drayspo.com")
        self.transient(master)
        self.resizable(False, False)
        self.last, self.on_publish = last, on_publish
        body = tk.Frame(self, bg=PANEL, padx=24, pady=20)
        body.pack(fill="both", expand=True)
        tk.Label(body, text="Publish to drayspo.com", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 15)).pack(anchor="w")
        tk.Label(body, text="Saves your draft, marks it live and rebuilds the site. The version goes in the footer "
                            "and on the GitHub release.", bg=PANEL, fg=MUTED, wraplength=440, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 14))
        row = tk.Frame(body, bg=PANEL)
        row.pack(anchor="w")
        tk.Label(row, text="Version", bg=PANEL, fg=MUTED, font=("Segoe UI", 10)).pack(side="left")
        self.version_var = tk.StringVar(value=suggestion)
        e = ttk.Entry(row, textvariable=self.version_var, width=12)
        e.pack(side="left", padx=10)
        self.reason_lbl = tk.Label(body, text=reason, bg=PANEL, fg=MUTED, font=("Segoe UI", 9))
        self.reason_lbl.pack(anchor="w", pady=(6, 0))
        self.error_lbl = tk.Label(body, text="", bg=PANEL, fg="#FCA5A5", font=("Segoe UI", 9))
        self.error_lbl.pack(anchor="w")
        tk.Label(body, text="What changed (optional)", bg=PANEL, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(10, 4))
        self.notes = tk.Text(body, height=4, width=56, wrap="word", bg=FIELD, fg=TEXT, insertbackground=TEXT,
                             relief="flat", font=("Segoe UI", 10), padx=8, pady=6)
        self.notes.pack(anchor="w")
        btns = tk.Frame(body, bg=PANEL)
        btns.pack(anchor="e", pady=(16, 0))
        ttk.Button(btns, text="Cancel", command=self.destroy).pack(side="right")
        self.publish_btn = ttk.Button(btns, text="", style="Accent.TButton", command=self.confirm)
        self.publish_btn.pack(side="right", padx=8)
        self.version_var.trace_add("write", lambda *_: self._sync_button())
        self._sync_button()
        e.focus_set()
        e.bind("<Return>", lambda _e: self.confirm())

    def _sync_button(self):
        v = self.version_var.get().strip()
        self.publish_btn.configure(text=f"Publish v{v}" if v else "Publish")
        self.error_lbl.configure(text="")

    def confirm(self):
        v = self.version_var.get().strip().lstrip("v")
        err = versioning.validate_new(v, self.last)
        if err:
            self.error_lbl.configure(text=err)
            return
        notes = self.notes.get("1.0", "end").strip()
        self.destroy()
        self.on_publish(v, notes)


STARTUP_STEPS = ("Loading your settings and draft", "Connecting to GitHub", "Getting the latest content",
                 "Checking for updates", "Building the editor")
TAB_NAMES = ("Profile", "Hero card", "Experience", "Skills", "Projects", "Tools", "Thoughts", "Music", "Contact",
             "Categories", "Resume", "Advanced")


class Studio(tk.Tk):
    def __init__(self, start_connect: bool = True, startup_timeout: float = 8.0):
        super().__init__()
        if start_connect:
            self.withdraw()  # the splash shows while Studio loads
        configure_paths(paths.data_dir())
        self.revealed = not start_connect
        self.offline = False
        self.splash = None
        self._finishing = False
        self._after_reveal: list = []
        self.title(f"{APP} v{STUDIO_VERSION}")
        shortcuts.install(self, on_save=lambda: self.push_draft())  # Ctrl+A/C/X/V/Z in every field, Ctrl+S saves
        self.icon_queue = IconQueue(self)
        self._set_icon()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1460, sw - 40)}x{min(900, sh - 80)}")
        self.minsize(min(1220, sw - 40), min(720, sh - 80))
        self.configure(bg=BG)
        HOME.mkdir(parents=True, exist_ok=True)
        self.current_tab = "Profile"
        self.available_update: updater.Update | None = None
        self.update_dialog: update_ui.UpdateDialog | None = None
        self._dismissed_update: str | None = None
        self._side_index: list[tuple[str, str]] = []
        self.settings = {**DEFAULT_SETTINGS, **load_json(SETTINGS_FILE, {})}
        self.sync = load_json(STATE_FILE, {})  # remote shas and fingerprints
        self.draft: dict = ensure_shape(load_json(DRAFT_FILE, {}))
        self.gh: GitHub | None = None
        self.preview = Preview(self.settings, self.log)
        self.np_reader = NowPlayingReader()
        self.np_on = False
        self.np_last = None
        self.busy = False
        self.watch_delays = (8, 15)  # seconds before the first and between later checks of a GitHub run
        self.publish_dialog = None
        self.tasks: list[dict] = []
        self.errors: list[tuple[str, str, str]] = []
        self._task_seq = 0
        self._spin = 0
        self._ui_q: queue.Queue = queue.Queue()
        self._drain_ui()
        self._style()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._after_update_start()
        if start_connect:
            self.splash = Splash(self, STUDIO_VERSION, paths.resource("assets", "splash"))
            self.after(60, lambda: self.startup(startup_timeout))
            self.after(120_000, self.periodic_sync)

    # ---------------------------------------------------------------- look
    def _set_icon(self):
        here = paths.app_dir()
        try:
            if os.name == "nt" and (here / "studio.ico").exists():
                self.iconbitmap(default=str(here / "studio.ico"))
            elif (here / "studio.png").exists():
                self._icon = tk.PhotoImage(master=self, file=str(here / "studio.png"))
                self.iconphoto(True, self._icon)
        except tk.TclError:
            pass

    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        base = ("Segoe UI", 10)
        s.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD, font=base, bordercolor=PANEL)
        s.configure("TFrame", background=BG)
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=TEXT)
        s.configure("Panel.TLabel", background=PANEL, foreground=MUTED)
        s.configure("Muted.TLabel", background=BG, foreground=MUTED)
        s.configure("H.TLabel", background=BG, foreground=TEXT, font=("Segoe UI Semibold", 15))
        s.configure("TButton", background=FIELD, foreground=TEXT, padding=(12, 6), borderwidth=0)
        s.map("TButton", background=[("active", "#2A2638")])
        s.configure("Accent.TButton", background=PRIMARY, foreground="#FFFFFF")
        s.map("Accent.TButton", background=[("active", "#6D28D9")])
        s.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT, borderwidth=0, padding=6)
        s.configure("TSpinbox", fieldbackground=FIELD, foreground=TEXT, arrowcolor=TEXT, borderwidth=0)
        s.configure("TCheckbutton", background=PANEL, foreground=TEXT)
        s.map("TCheckbutton", background=[("active", PANEL)])
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=BG, foreground=MUTED, padding=(16, 8), borderwidth=0)
        s.map("TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", TEXT)])
        s.configure("Hidden.TNotebook", background=BG, borderwidth=0, tabmargins=0, bordercolor=BG, lightcolor=BG, darkcolor=BG)
        s.configure("TEntry", bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD)
        s.configure("TCheckbutton", indicatorbackground=FIELD, indicatorforeground=TEXT)
        s.configure("Vertical.TScrollbar", background=FIELD, troughcolor=BG, bordercolor=BG, arrowcolor=MUTED,
                    lightcolor=FIELD, darkcolor=FIELD)
        s.layout("Hidden.TNotebook.Tab", [])
        s.configure("Tools.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=28,
                    borderwidth=0, font=("Segoe UI", 10))
        s.map("Tools.Treeview", background=[("selected", "#2B1F47")], foreground=[("selected", "#FFFFFF")])
        s.layout("Tools.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT, arrowcolor=TEXT,
                    bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD, padding=5)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)])

    def _build(self):
        top = ttk.Frame(self, padding=(18, 14))
        top.pack(fill="x")
        self._top = top
        ttk.Label(top, text="Drayspo Studio", style="H.TLabel").pack(side="left")
        self.conn_lbl = ttk.Label(top, text="Not connected", style="Muted.TLabel")
        self.conn_lbl.pack(side="left", padx=16)
        ttk.Button(top, text="Publish", style="Accent.TButton", command=self.publish).pack(side="right")
        ttk.Button(top, text="Preview draft", command=self.open_preview).pack(side="right", padx=8)
        ttk.Button(top, text="View live site", command=lambda: webbrowser.open(self.settings["live_url"])).pack(side="right", padx=(8, 0))
        ttk.Button(top, text="Save draft to GitHub", command=self.push_draft).pack(side="right")
        sync = tk.Menubutton(top, text="Sync ▾", bg=FIELD, fg=TEXT, activebackground="#2A2638", activeforeground=TEXT,
                             relief="flat", bd=0, padx=14, pady=6, font=("Segoe UI", 10))
        menu = tk.Menu(sync, tearoff=False, bg=PANEL, fg=TEXT, activebackground=PRIMARY, activeforeground="#FFFFFF")
        menu.add_command(label="Pull latest content", command=lambda: self.pull(force=True))
        menu.add_command(label="Sync from dev", command=self.sync_from_lovable)
        sync.configure(menu=menu)
        sync.pack(side="right", padx=8)

        self.logbox = tk.Text(self, height=4, bg=PANEL, fg=MUTED, relief="flat", font=("Consolas", 9), padx=10, pady=6)
        self.logbox.pack(side="bottom", fill="x", padx=18, pady=(0, 14))
        bottom = ttk.Frame(self, padding=(18, 8))
        bottom.pack(side="bottom", fill="x")
        self.status = ttk.Label(bottom, text="", style="Muted.TLabel")
        self.status.pack(side="left")
        self.check_btn = ttk.Button(bottom, text="Check for updates", command=lambda: self.check_updates(manual=True))
        self.check_btn.pack(side="right")
        self.bottom_update_lbl = ttk.Label(bottom, text="", style="TLabel")
        self.bottom_update_lbl.pack(side="right", padx=12)

        # Confirmation / failure banner, shown for a few seconds when something finishes.
        self.banner = tk.Label(self, text="", anchor="w", padx=16, pady=8, font=("Segoe UI Semibold", 10))
        self._banner_job = None

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=18)
        self._build_sidebar(body)
        self._build_activity(body)
        self.nb = ttk.Notebook(body, style="Hidden.TNotebook")
        self.nb.pack(side="left", fill="both", expand=True)
        self.tabs = {}
        for name in TAB_NAMES:
            f = ttk.Frame(self.nb, padding=16)
            self.nb.add(f, text=name)
            self.tabs[name] = f
        self.build_tabs()

    # ---------------------------------------------------------------- sidebar
    def _build_sidebar(self, parent):
        self.side = Sidebar(parent, on_select=self.show_tab, on_toggle=self._sidebar_toggled,
                            on_check_updates=lambda: self.check_updates(manual=True), version=STUDIO_VERSION)
        self.side.pack(side="left", fill="y", padx=(0, 14))
        self.update_card = update_ui.UpdateCard(self.side.update_slot)  # shown when an update is available
        self.update_card.pack(fill="x")

    def rebuild_sidebar(self):
        """Your categories, folding, with Settings and the version card at the bottom."""
        lay = self.draft["layout"]
        model = categories.sidebar_model(lay, lay.get("hiddenSections", []))
        self._tool_count = len(self.draft["content"].get("tools", []))
        self.side.render(model, getattr(self, "current_tab", None), self.sync.setdefault("sidebar_open", {}),
                         {"Tools": self._tool_count})

    def _sidebar_toggled(self, gid: str, is_open: bool):
        self.sync.setdefault("sidebar_open", {})[gid] = is_open
        self.save_state()

    def sidebar_rows(self) -> list[tuple[str, str]]:
        return self.side.rows()

    def show_tab(self, name: str):
        self.current_tab = name
        self.nb.select(self.tabs[name])
        self.side.set_current(name)

    # ---------------------------------------------------------------- activity panel
    def _build_activity(self, parent):
        side = tk.Frame(parent, bg=PANEL, width=340)
        side.pack(side="right", fill="y", padx=(14, 0))
        side.pack_propagate(False)
        head = tk.Frame(side, bg=PANEL)
        head.pack(fill="x", padx=14, pady=(14, 6))
        tk.Label(head, text="Activity", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 12)).pack(side="left")
        self.act_summary = tk.Label(head, text="Idle", bg=PANEL, fg=MUTED, font=("Segoe UI", 9))
        self.act_summary.pack(side="right")
        # Errors are pinned to the bottom so they're always visible; tasks fill the space above.
        self.err_box = tk.Text(side, height=8, wrap="word", bg="#1C1222", fg="#FCA5A5", relief="flat",
                               font=("Segoe UI", 9), padx=10, pady=8, state="disabled")
        self.err_box.pack(side="bottom", fill="x", padx=14, pady=(8, 14))
        eh = tk.Frame(side, bg=PANEL)
        eh.pack(side="bottom", fill="x", padx=14)
        self.err_title = tk.Label(eh, text="Errors", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 12))
        self.err_title.pack(side="left")
        tk.Button(eh, text="Clear", command=self.clear_errors, bg=FIELD, fg=MUTED, relief="flat", padx=10,
                  activebackground="#2A2638", activeforeground=TEXT, bd=0).pack(side="right")
        tk.Frame(side, bg="#2A2638", height=1).pack(side="bottom", fill="x", padx=14, pady=8)
        self.act_list = tk.Frame(side, bg=PANEL)
        self.act_list.pack(fill="both", expand=True, padx=8)
        self._render_errors()
        self._render_tasks()
        self.after(140, self._tick)

    def task_start(self, label: str) -> int:
        """Show a running task (spinner). Safe from any thread; returns its id."""
        self._task_seq += 1
        tid = self._task_seq

        def add():
            self.tasks.insert(0, {"id": tid, "label": label, "state": "running", "detail": "",
                                  "started": time.strftime("%H:%M:%S"), "ended": ""})
            del self.tasks[14:]
            self._render_tasks()
        self.ui(add)
        return tid

    def _task_set(self, tid: int, **changes):
        def apply():
            for t in self.tasks:
                if t["id"] == tid:
                    t.update(changes)
            self._render_tasks()
        self.ui(apply)

    def task_update(self, tid: int, detail: str):
        self._task_set(tid, detail=detail)

    def task_done(self, tid: int, detail: str = "Done"):
        self._task_set(tid, state="done", detail=detail, ended=time.strftime("%H:%M:%S"))

    def task_fail(self, tid: int, label: str, err) -> None:
        self._task_set(tid, state="failed", detail="Failed. See Errors below.", ended=time.strftime("%H:%M:%S"))
        self.add_error(label, err)

    HINTS = [
        ("dispatches", "403", "Fix: your GitHub token needs Actions: Read and write (Settings › Developer settings › Fine-grained tokens)."),
        ("contents", "403", "Fix: your GitHub token needs Contents: Read and write for the Drayspo repo."),
        ("", "401", "Fix: your GitHub token has expired or was revoked. Create a new one; Studio asks for it on next start."),
        ("Max retries", "", "Fix: Studio couldn't reach GitHub. Check your internet connection and try again."),
        ("needs git", "", "Fix: install Git and Bun (see the README), then try Preview draft again."),
    ]

    def add_error(self, where: str, err) -> None:
        msg = str(err)
        for a, b, hint in self.HINTS:
            if a.lower() in msg.lower() and b in msg:
                msg = f"{msg}\n{hint}"
                break

        def add():
            self.errors.insert(0, (time.strftime("%H:%M:%S"), where, msg))
            del self.errors[30:]
            self._render_errors()
        self.ui(add)
        self.log(f"Error ({where}): {err}")

    def clear_errors(self):
        self.errors.clear()
        self._render_errors()

    def _render_errors(self):
        n = len(self.errors)
        self.err_title.configure(text=f"Errors ({n})" if n else "Errors", fg="#FCA5A5" if n else TEXT)
        self.err_box.configure(state="normal")
        self.err_box.delete("1.0", "end")
        if not n:
            self.err_box.insert("end", "No errors.")
            self.err_box.configure(fg=MUTED)
        else:
            self.err_box.configure(fg="#FCA5A5")
            for when, where, msg in self.errors:
                self.err_box.insert("end", f"{when}  {where}\n{msg}\n\n")
        self.err_box.configure(state="disabled")

    ICONS = {"done": ("✓", "#34D399"), "failed": ("✕", "#F87171")}
    SPIN = "◐◓◑◒"

    def _render_tasks(self):
        for w in self.act_list.winfo_children():
            w.destroy()
        self._spinners = []
        if not self.tasks:
            tk.Label(self.act_list, text="Nothing running. Actions you take show up here.", bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 9), wraplength=300, justify="left").pack(anchor="w", padx=6, pady=4)
        for t in self.tasks[:8]:
            row = tk.Frame(self.act_list, bg=PANEL)
            row.pack(fill="x", pady=3)
            icon, color = self.ICONS.get(t["state"], (self.SPIN[self._spin % 4], ACCENT))
            ic = tk.Label(row, text=icon, bg=PANEL, fg=color, font=("Segoe UI Symbol", 12), width=2)
            ic.pack(side="left", anchor="n", padx=(4, 6))
            if t["state"] == "running":
                self._spinners.append(ic)
            txt = tk.Frame(row, bg=PANEL)
            txt.pack(side="left", fill="x", expand=True)
            tk.Label(txt, text=t["label"], bg=PANEL, fg=TEXT, font=("Segoe UI", 10), anchor="w",
                     wraplength=260, justify="left").pack(anchor="w")
            when = t["ended"] or t["started"]
            sub = f"{t['detail'] or ('Working…' if t['state'] == 'running' else '')}  ·  {when}"
            tk.Label(txt, text=sub, bg=PANEL, fg=color if t["state"] != "running" else MUTED, font=("Segoe UI", 9),
                     anchor="w", wraplength=260, justify="left").pack(anchor="w")
        running = sum(1 for t in self.tasks if t["state"] == "running")
        self.act_summary.configure(text=f"{running} running" if running else "Idle", fg=ACCENT if running else MUTED)

    def _tick(self):
        self._spin += 1
        for ic in getattr(self, "_spinners", []):
            try:
                ic.configure(text=self.SPIN[self._spin % 4])
            except tk.TclError:
                pass
        self.after(140, self._tick)

    def flash(self, text: str, kind: str = "ok"):
        """A short confirmation (✓, green) or failure (✕, red) banner under the toolbar."""
        def show():
            bg, fg = {"ok": ("#0F2E24", "#6EE7B7"), "error": ("#3A1420", "#FCA5A5"), "info": ("#1E1B2B", TEXT)}[kind]
            self.banner.configure(text=text, bg=bg, fg=fg)
            self.banner.pack_forget()
            self.banner.pack(fill="x", padx=18, pady=(0, 10), after=self._top)
            if self._banner_job:
                self.after_cancel(self._banner_job)
            self._banner_job = self.after(5000 if kind != "error" else 9000, self.banner.pack_forget)
        self.ui(show)

    def build_tabs(self):
        for f in self.tabs.values():
            for w in f.winfo_children():
                w.destroy()
        self._profile_tab(self.tabs["Profile"])
        self._contact_tab(self.tabs["Contact"])
        self._categories_tab(self.tabs["Categories"])
        today = lambda: dt.date.today().isoformat()
        ListEditor(self.tabs["Thoughts"], self, ["content", "thoughts"],
                   [("title", "Title", "text"), ("date", "Date (YYYY-MM-DD)", "text"),
                    ("readMinutes", "Minutes to read", "int"), ("tags", "Tags (comma separated)", "tags"),
                    ("excerpt", "Excerpt", "multiline"), ("body", "Post", "multiline")],
                   "title", lambda: {"id": f"post-{int(time.time())}", "title": "New thought", "date": today(),
                                     "excerpt": "", "body": "", "tags": [], "readMinutes": 1},
                   sort_key=lambda p: p.get("date", ""), extra=self._thought_extras).pack(fill="both", expand=True)
        ListEditor(self.tabs["Projects"], self, ["content", "projects"],
                   [("name", "Name", "text"), ("description", "Description", "multiline"),
                    ("tech", "Tech tags", "tags"), ("url", "Link", "text"), ("repo", "Repo", "text")],
                   "name", lambda: {"name": "New project", "description": "", "tech": [], "url": "", "repo": ""}).pack(fill="both", expand=True)
        ListEditor(self.tabs["Experience"], self, ["content", "experience"],
                   [("role", "Role", "text"), ("company", "Company", "text"), ("start", "Start", "text"),
                    ("end", "End", "text"), ("highlights", "Highlights (one per line)", "multiline")],
                   "role", lambda: {"company": "", "role": "New role", "start": "", "end": "Present", "highlights": []}).pack(fill="both", expand=True)
        ListEditor(self.tabs["Skills"], self, ["content", "skills"],
                   [("category", "Category", "text"), ("items", "Skills (comma separated)", "tags")],
                   "category", lambda: {"category": "New category", "items": []}).pack(fill="both", expand=True)
        self._tools_tab(self.tabs["Tools"])
        self._music_tab(self.tabs["Music"])
        self._resume_tab(self.tabs["Resume"])
        self._hero_tab(self.tabs["Hero card"])
        self._advanced_tab(self.tabs["Advanced"])
        self.rebuild_sidebar()
        if self.current_tab not in self.tabs:
            self.current_tab = "Profile"
        self.show_tab(self.current_tab)
        self.update_status()

    def _thought_extras(self, editor: ListEditor, row: int):
        def est():
            n = estimate_minutes(editor.get_value("body"))
            w, _ = editor.widgets["readMinutes"]
            w.delete(0, "end")
            w.insert(0, str(n))
            editor._changed()

        def fix_id():
            if editor.index is None:
                return
            item = editor.items()[editor.index]
            item["id"] = f"{item.get('date', '')[:10]}-{slugify(item.get('title', ''))}".strip("-")
            self.mark_dirty()
            self.log(f"Post link set to #thoughts/{item['id']}")

        bar = ttk.Frame(editor.form, style="Panel.TFrame")
        bar.grid(row=row, column=1, sticky="w", pady=(10, 0))
        ttk.Button(bar, text="Estimate minutes from post", command=est).pack(side="left")
        ttk.Button(bar, text="Set link from title", command=fix_id).pack(side="left", padx=8)

    def _field(self, parent, row, label, getter, setter, multiline=False):
        ttk.Label(parent, text=label, style="Panel.TLabel").grid(row=row, column=0, sticky="nw", pady=6, padx=(0, 12))
        if multiline:
            w = tk.Text(parent, height=7, wrap="word", bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat",
                        font=("Segoe UI", 10), padx=8, pady=6)
            w.insert("1.0", getter())

            def on_mod(e):
                w.edit_modified(False)
                setter(w.get("1.0", "end").rstrip("\n"))
                self.mark_dirty()
            w.bind("<<Modified>>", on_mod)
            w.edit_modified(False)
        else:
            var = tk.StringVar(value=getter())
            w = ttk.Entry(parent, textvariable=var)
            var.trace_add("write", lambda *_: (setter(var.get()), self.mark_dirty()))
        w.grid(row=row, column=1, sticky="ew", pady=6)
        return w

    def _profile_tab(self, f):
        p = ttk.Frame(f, style="Panel.TFrame", padding=18)
        p.pack(fill="both", expand=True)
        c = self.draft["content"]
        for i, (k, label) in enumerate([("name", "Name"), ("title", "Title"), ("tagline", "Tagline")]):
            self._field(p, i, label, lambda k=k: c.get(k, ""), lambda v, k=k: c.__setitem__(k, v))
        self._field(p, 5, "About", lambda: c.get("about", ""), lambda v: c.__setitem__("about", v), multiline=True)
        colors = self.draft.get("theme", {}).get("colors", {})
        ttk.Label(p, text="Theme colors", style="Panel.TLabel").grid(row=6, column=0, sticky="nw", pady=10)
        row = ttk.Frame(p, style="Panel.TFrame")
        row.grid(row=6, column=1, sticky="w", pady=10)
        for key in ("primary", "secondary", "accent", "background", "text"):
            if key not in colors:
                continue
            btn = tk.Button(row, text=key, bg=colors[key], fg="#FFFFFF" if key != "text" else BG, relief="flat",
                            padx=12, pady=4, activebackground=colors[key])

            def pick(key=key, btn=btn):
                rgb, hx = colorchooser.askcolor(color=colors[key], title=f"{key} color")
                if hx:
                    colors[key] = hx.upper()
                    btn.configure(bg=hx, activebackground=hx)
                    self.mark_dirty()
            btn.configure(command=pick)
            btn.pack(side="left", padx=(0, 8))
        p.columnconfigure(1, weight=1)

    def _contact_tab(self, f):
        c = self.draft["content"]
        p = ttk.Frame(f, style="Panel.TFrame", padding=18)
        p.pack(fill="x")
        for i, (k, label) in enumerate([("email", "Email"), ("location", "Location")]):
            self._field(p, i, label, lambda k=k: c.get(k, ""), lambda v, k=k: c.__setitem__(k, v))
        p.columnconfigure(1, weight=1)
        ttk.Label(f, text="Links (GitHub, LinkedIn, your resume…). The GitHub section reads your GitHub link.",
                  style="Muted.TLabel").pack(anchor="w", pady=(14, 8))
        ListEditor(f, self, ["content", "links"], [("label", "Label", "text"), ("url", "URL", "text")],
                   "label", lambda: {"label": "New link", "url": ""}).pack(fill="both", expand=True)

    # ---------------------------------------------------------------- tools
    def tool_media_dir(self) -> Path:
        return HOME / "media"

    def _tools_tab(self, f):
        ttk.Label(f, text="Tools you use. Paste a link and Studio grabs that site's icon. They go live when you Publish.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 10))
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(0, 10))
        self.tool_url_var = tk.StringVar()
        e = ttk.Entry(bar, textvariable=self.tool_url_var, width=48)
        e.pack(side="left")
        e.bind("<Return>", lambda _e: self._add_tool_from_bar())
        ttk.Button(bar, text="+ Add tool", style="Accent.TButton", command=self._add_tool_from_bar).pack(side="left", padx=8)
        ttk.Button(bar, text="Add many…", command=self.open_add_many).pack(side="left")
        self._tool_fetched: dict[int, str] = {}
        self.tools_editor = ToolsEditor(f, self, extra=self._tool_extras)
        self.tools_editor.pack(fill="both", expand=True)
        self.tools_editor.tree.bind("<<TreeviewSelect>>", lambda e: self._update_tool_preview(), add="+")
        self._update_tool_preview()

    def _tool_extras(self, editor: ListEditor, row: int):
        ttk.Label(editor.form, text="Icon", style="Panel.TLabel").grid(row=row, column=0, sticky="nw", pady=(14, 6), padx=(0, 12))
        box = ttk.Frame(editor.form, style="Panel.TFrame")
        box.grid(row=row, column=1, sticky="w", pady=(14, 6))
        self.tool_icon_lbl = tk.Label(box, width=64, height=64, bg="#334155", fg="#FFFFFF", font=("Segoe UI Semibold", 20))
        self.tool_icon_lbl.pack(side="left")
        right = ttk.Frame(box, style="Panel.TFrame")
        right.pack(side="left", padx=14)
        self.tool_info_lbl = ttk.Label(right, text="", style="Panel.TLabel", wraplength=150, justify="left")
        self.tool_info_lbl.pack(anchor="w")
        btns = ttk.Frame(right, style="Panel.TFrame")
        btns.pack(anchor="w", pady=(8, 0))
        ttk.Button(btns, text="Refresh icon", command=self._refresh_selected_icon).pack(anchor="w", fill="x")
        ttk.Button(btns, text="Choose icon file…", command=self.choose_tool_icon).pack(anchor="w", fill="x", pady=(6, 0))
        url_w, _ = editor.widgets["url"]
        url_w.bind("<FocusOut>", lambda e: self._tool_url_committed(), add="+")

    def _selected_tool(self) -> dict | None:
        ed = getattr(self, "tools_editor", None)
        if not ed or ed.index is None or not ed.items():
            return None
        return ed.items()[ed.index]

    def _refresh_tools(self):
        ed = getattr(self, "tools_editor", None)
        if ed is not None and ed.winfo_exists():
            ed.refresh()
            self._update_tool_preview()

    def _update_tool_preview(self):
        if not getattr(self, "tool_icon_lbl", None) or not self.tool_icon_lbl.winfo_exists():
            return
        tool = self._selected_tool() or {}
        path = tool_icons.local_path(self.tool_media_dir(), tool.get("icon", ""))
        self._tool_img = None
        if path and path.exists():
            if path.suffix.lower() != ".svg":
                try:
                    from PIL import Image, ImageTk
                    with Image.open(path) as im:
                        if im.format == "ICO":
                            im = im.ico.getimage(max(im.ico.sizes(), key=lambda s: s[0] * s[1]))
                        im = im.convert("RGBA")
                        im.thumbnail((64, 64), Image.LANCZOS)
                        self._tool_img = ImageTk.PhotoImage(im, master=self)
                except Exception:
                    self._tool_img = None
            try:
                info = tool_icons.icon_info(path)
            except Exception:
                info = f"{path.suffix[1:].upper()} icon"
        else:
            info = "No icon yet. The site shows the name's first letter."
        letter = (tool.get("name") or "?")[:1].upper()
        if self._tool_img:
            self.tool_icon_lbl.configure(image=self._tool_img, text="", width=64, height=64)
        else:
            self.tool_icon_lbl.configure(image="", text=letter, width=3, height=1)
        self.tool_info_lbl.configure(text=info)

    def _add_tool_from_bar(self):
        url = self.tool_url_var.get().strip()
        if url:
            self.tool_url_var.set("")
            self.add_tool(url)

    def open_add_many(self):
        d = getattr(self, "add_many_dialog", None)
        if d is not None and d.winfo_exists():
            return d.lift()
        self.add_many_dialog = AddManyDialog(self)

    def add_many(self, rows: list[dict]) -> list[dict]:
        """Add the previewed tools, then fetch their icons in the background."""
        added = bulk.apply(rows, self.draft["content"])
        if added:
            self.mark_dirty()
            self._refresh_tools()
            self.log(f"Added {len(added)} tools from Add many")
            self.icon_queue.add(added)
        return added

    def add_tool(self, url: str, name: str = "", note: str = "") -> dict:
        url = url.strip()
        tool = {"name": name.strip() or tool_icons._host(url), "url": url, "icon": "", "note": note}
        ed = getattr(self, "tools_editor", None)
        toolgroups.set_tool_group(tool, ed.current_group() if ed is not None and ed.winfo_exists() else None)
        at = toolgroups.insert_tool(self.draft["content"], tool)
        if ed is not None:
            ed.index, ed.sel_group = at, None
        self.mark_dirty()
        self._refresh_tools()
        self.fetch_tool_icon(tool, auto_name=not name.strip())
        return tool

    def _tool_url_committed(self):
        tool = self._selected_tool()
        if tool and tool.get("url") and self._tool_fetched.get(id(tool)) != tool["url"]:
            self.fetch_tool_icon(tool, auto_name=not tool.get("name") or tool.get("name") == tool_icons._host(tool["url"]))

    def _refresh_selected_icon(self):
        tool = self._selected_tool()
        if tool and tool.get("url"):
            self.fetch_tool_icon(tool)

    def fetch_tool_icon(self, tool: dict, auto_name: bool = False):
        url = tool.get("url", "").strip()
        if not url:
            return
        host = tool_icons._host(url)
        media = self.tool_media_dir()
        self._tool_fetched[id(tool)] = url

        def go():
            name, data, ext, _size = tool_icons.fetch_icon(url, timeout=10)
            slug = tool_icons.slug_for(name if (auto_name or not tool.get("name")) and name else tool.get("name", ""), url)
            return name, tool_icons.store_icon(media, slug, data, ext)

        def done(res):
            name, icon = res
            if auto_name and name and tool.get("name") in ("", host):
                tool["name"] = name
            tool["icon"] = icon
            self.mark_dirty()
            self._refresh_tools()
        self.run_bg(f"Fetching the icon for {host}", go, done, ok=f"Icon for {host} saved", quiet=True)

    def choose_tool_icon(self):
        tool = self._selected_tool()
        if not tool:
            return messagebox.showinfo(APP, "Add or select a tool first.")
        path = filedialog.askopenfilename(title="Choose an icon",
                                          filetypes=[("Icons", "*.png *.ico *.svg *.jpg *.jpeg *.webp *.gif")])
        if not path:
            return
        data = Path(path).read_bytes()
        ext = tool_icons.sniff(data)
        if not ext:
            return messagebox.showerror(APP, "That file isn't a PNG, ICO, SVG, JPG, WebP or GIF image.")
        if len(data) > tool_icons.MAX_ICON:
            return messagebox.showerror(APP, "That icon is over 512 KB. Pick a smaller one (256×256 is plenty).")
        try:
            data, ext, _size = tool_icons.to_png(data, ext)
        except tool_icons.IconError as e:
            return messagebox.showerror(APP, str(e))
        slug = tool_icons.slug_for(tool.get("name", ""), tool.get("url", ""))
        tool["icon"] = tool_icons.store_icon(self.tool_media_dir(), slug, data, ext)
        self.mark_dirty()
        self._refresh_tools()

    def tool_icon_files(self) -> list[tuple[str, bytes]]:
        """(file name, bytes) of every tool icon the draft uses."""
        out = []
        for t in self.draft.get("content", {}).get("tools", []):
            p = tool_icons.local_path(self.tool_media_dir(), t.get("icon", ""))
            if p and p.exists():
                out.append((p.name, p.read_bytes()))
        return out

    # ---------------------------------------------------------------- categories
    def _after_layout_change(self):
        lay = self.draft["layout"]
        categories.normalize(lay, set(lay["sectionOrder"]) | set(lay["hiddenSections"]))
        self.mark_dirty()
        self.rebuild_sidebar()
        self._categories_tab(self.tabs["Categories"])

    def cat_add(self, label: str | None = None):
        if label is None:
            label = simpledialog.askstring(APP, "Name of the new category", parent=self)
        if label and label.strip():
            categories.add_category(self.draft["layout"], label.strip())
            self._after_layout_change()

    def cat_rename(self, cid: str, label: str):
        if label.strip():
            categories.rename_category(self.draft["layout"], cid, label)
            self._after_layout_change()

    def cat_delete(self, cid: str):
        """Delete a category, after asking where its sections go (another category, or off the site)."""
        lay = self.draft["layout"]
        cat = next(x for x in lay["categories"] if x["id"] == cid)
        if len(lay["categories"]) <= 1:
            return messagebox.showinfo(APP, "Keep at least one category")
        dest = self._ask_delete_dest(cat)
        if dest is False:
            return
        try:
            categories.delete_category(lay, cid, dest)
        except ValueError as e:
            return messagebox.showinfo(APP, str(e))
        self._after_layout_change()

    def _ask_delete_dest(self, cat: dict):
        """Category id for the deleted category's sections, None for off the site, False when you cancel."""
        others = [x for x in self.draft["layout"]["categories"] if x["id"] != cat["id"]]
        if not cat["sections"]:
            return None if messagebox.askyesno(APP, f"Delete the empty “{cat['label']}” category?", parent=self) else False
        win = tk.Toplevel(self, bg=PANEL, padx=20, pady=18)
        win.title("Delete category")
        win.transient(self)
        n = len(cat["sections"])
        tk.Label(win, text=f"Delete “{cat['label']}”? Where should its {n} section{'s' if n != 1 else ''} go?",
                 bg=PANEL, fg=TEXT, font=("Segoe UI", 10)).pack(anchor="w")
        names = [x["label"] for x in others] + ["Not on the site (keep them in Studio)"]
        cb = ttk.Combobox(win, state="readonly", values=names, width=40)
        cb.current(0)
        cb.pack(anchor="w", pady=(10, 14))
        result = {"v": False}

        def ok():
            i = cb.current()
            result["v"] = others[i]["id"] if i < len(others) else None
            win.destroy()
        bar = tk.Frame(win, bg=PANEL)
        bar.pack(fill="x")
        ttk.Button(bar, text="Delete category", style="Accent.TButton", command=ok).pack(side="right")
        ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right", padx=8)
        win.grab_set()
        self.wait_window(win)
        return result["v"]

    def cat_take_off(self, sid: str):
        categories.take_off_site(self.draft["layout"], sid)
        self._after_layout_change()

    def cat_add_section(self, sid: str, cid: str):
        categories.add_section(self.draft["layout"], sid, cid)
        self._after_layout_change()

    def cat_set_hidden(self, cid: str, hidden: bool):
        try:
            categories.set_category_hidden(self.draft["layout"], cid, hidden)
        except ValueError as e:
            return messagebox.showinfo(APP, str(e))
        self._after_layout_change()

    def cat_add_choices(self, cid: str) -> list[tuple[str, str | None]]:
        """(section, category it's in now) for + Add section: off-site sections first, then the others."""
        lay = self.draft["layout"]
        out: list[tuple[str, str | None]] = [(sid, None) for sid in categories.off_site(lay)]
        for cat in lay["categories"]:
            if cat["id"] != cid:
                out += [(sid, cat["label"]) for sid in cat["sections"]]
        return out

    def cat_menu_labels(self) -> list[str]:
        return categories.site_menu(self.draft["layout"])

    def cat_move(self, cid: str, delta: int):
        categories.move_category(self.draft["layout"], cid, delta)
        self._after_layout_change()

    def cat_move_section(self, sid: str, to_cid: str, index: int | None = None):
        categories.move_section(self.draft["layout"], sid, to_cid, index)
        self._after_layout_change()

    def cat_section_step(self, sid: str, delta: int):
        lay = self.draft["layout"]
        cid = categories.category_of(lay, sid)
        secs = next(x for x in lay["categories"] if x["id"] == cid)["sections"]
        i = secs.index(sid)
        if 0 <= i + delta < len(secs):
            categories.move_section(lay, sid, cid, i + delta)
            self._after_layout_change()

    def cat_toggle_hidden(self, sid: str, hidden: bool):
        hs = self.draft["layout"]["hiddenSections"]
        if hidden and sid not in hs:
            hs.append(sid)
        elif not hidden and sid in hs:
            hs.remove(sid)
        self._after_layout_change()

    @staticmethod
    def _section_name(sid: str) -> str:
        return categories.SECTION_TAB.get(sid) or categories.AUTOMATIC.get(sid) or SECTION_NAMES.get(sid, sid)

    def _menu(self, parent, text: str, **kw) -> tuple[tk.Menubutton, tk.Menu]:
        mb = tk.Menubutton(parent, text=text, bg=kw.pop("bg", FIELD), fg=kw.pop("fg", TEXT), relief="flat", bd=0,
                           padx=10, pady=4, activebackground="#2A2638", activeforeground=TEXT, cursor="hand2", **kw)
        m = tk.Menu(mb, tearoff=False, bg=PANEL, fg=TEXT, activebackground=PRIMARY, activeforeground="#FFFFFF")
        mb.configure(menu=m)
        return mb, m

    def _categories_tab(self, f):
        for w in f.winfo_children():
            w.destroy()
        lay = self.draft["layout"]
        intro = ttk.Label(f, text="Each category is its own page on drayspo.com and a pill in the site's menu. Every section "
                                  "sits in one category, or under Not on the site if you take it off. Taking a section off "
                                  "never deletes what you wrote: its tab stays in Studio.",
                          style="Muted.TLabel", wraplength=700, justify="left")
        intro.pack(anchor="w", fill="x", pady=(0, 10))
        intro.bind("<Configure>", lambda e: intro.configure(wraplength=max(300, e.width - 10)))
        strip = tk.Frame(f, bg=FIELD, padx=14, pady=10)
        strip.pack(fill="x", pady=(0, 6))
        tk.Label(strip, text="SITE MENU", bg=FIELD, fg="#8C88A3", font=("Segoe UI Semibold", 8)).pack(side="left", padx=(0, 12))
        for label in categories.site_menu(lay):
            tk.Label(strip, text=label, bg="#2A2638", fg="#CFCCE0", font=("Segoe UI Semibold", 9), padx=12, pady=4).pack(side="left", padx=3)
        ttk.Label(f, text="That's what visitors see. Hidden and empty categories are left out.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 12))

        canvas = tk.Canvas(f, bg=BG, highlightthickness=0)
        bar = ttk.Scrollbar(f, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        wheel = lambda e: canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        cats = lay["categories"]
        cards = [self._category_card(inner, cat, i, len(cats)) for i, cat in enumerate(cats)]
        cards.append(self._off_site_card(inner))
        add = ttk.Button(inner, text="+ New category", style="Accent.TButton", command=self.cat_add)

        def reflow(_e=None):
            width = max(canvas.winfo_width(), 300)
            ncol = max(1, width // 270)
            for i, card in enumerate(cards):
                card.grid(row=i // ncol, column=i % ncol, sticky="nsew", padx=(0, 12), pady=(0, 12))
            for col in range(ncol):
                inner.columnconfigure(col, weight=1, uniform="cat")
            add.grid(row=len(cards) // ncol + 1, column=0, sticky="w", pady=(4, 12))
            canvas.itemconfigure(win, width=width)
            canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.bind("<Configure>", reflow)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        reflow()

    def _category_card(self, parent, cat: dict, i: int, n: int) -> tk.Frame:
        lay = self.draft["layout"]
        hidden = bool(cat.get("hidden"))
        card = tk.Frame(parent, bg=FIELD, padx=12, pady=12, highlightthickness=1, highlightbackground="#262236")
        head = tk.Frame(card, bg=FIELD)
        head.pack(fill="x", pady=(0, 8))
        names = tk.Frame(head, bg=FIELD)
        names.pack(side="left", fill="x", expand=True)
        tk.Label(names, text=cat["label"], bg=FIELD, fg=MUTED if hidden else "#FFFFFF", font=("Segoe UI Semibold", 11),
                 anchor="w").pack(fill="x")
        tk.Label(names, text=f"drayspo.com/#{cat['id']}", bg=FIELD, fg="#8C88A3", font=("Segoe UI", 9), anchor="w").pack(fill="x")
        mb, m = self._menu(head, "⋯", bg="#262236")
        m.add_command(label="Rename…", command=lambda: self._rename_category(cat))
        m.add_command(label="Show on the site" if hidden else "Hide from the site",
                      command=lambda: self.cat_set_hidden(cat["id"], not hidden))
        if i > 0:
            m.add_command(label="Move left", command=lambda: self.cat_move(cat["id"], -1))
        if i < n - 1:
            m.add_command(label="Move right", command=lambda: self.cat_move(cat["id"], 1))
        m.add_separator()
        m.add_command(label="Delete…", command=lambda: self.cat_delete(cat["id"]))
        mb.pack(side="right")
        if hidden:
            tk.Label(head, text="HIDDEN", bg="#2A2638", fg="#CFCCE0", font=("Segoe UI Semibold", 7), padx=6, pady=2).pack(side="right", padx=6)
        for j, sid in enumerate(cat["sections"]):
            self._section_row(card, cat, sid, j, len(cat["sections"]), sid in lay["hiddenSections"])
        if not cat["sections"]:
            tk.Label(card, text="Empty. Add a section to show this category on the site.", bg=FIELD, fg=MUTED,
                     font=("Segoe UI", 9), wraplength=210, justify="left", anchor="w").pack(fill="x", pady=(0, 6))
        mb, m = self._menu(card, "+ Add section", fg="#C4B5FD", bg=FIELD)
        choices = self.cat_add_choices(cat["id"])
        off = [sid for sid, frm in choices if frm is None]
        if off:
            m.add_command(label="Not on the site", state="disabled")
            for sid in off:
                m.add_command(label=f"   {self._section_name(sid)}", command=lambda sid=sid: self.cat_add_section(sid, cat["id"]))
        moving = [(sid, frm) for sid, frm in choices if frm is not None]
        if moving:
            m.add_command(label="Move from another category", state="disabled")
            for sid, frm in moving:
                m.add_command(label=f"   {self._section_name(sid)}  ({frm})",
                              command=lambda sid=sid: self.cat_add_section(sid, cat["id"]))
        mb.pack(fill="x", pady=(6, 0))
        return card

    def _section_row(self, card, cat: dict, sid: str, j: int, n: int, hidden: bool):
        r = tk.Frame(card, bg=PANEL, padx=10, pady=5)
        r.pack(fill="x", pady=2)
        tk.Label(r, text=self._section_name(sid), bg=PANEL, fg=MUTED if hidden else TEXT, font=("Segoe UI", 10),
                 anchor="w").pack(side="left", fill="x", expand=True)
        if sid in categories.AUTOMATIC:
            tk.Label(r, text="AUTO", bg="#12303A", fg="#7DD3FC", font=("Segoe UI Semibold", 7), padx=5).pack(side="left", padx=4)
        tk.Button(r, text="● Hidden" if hidden else "● Shown", relief="flat", bd=0, highlightthickness=0, padx=8, pady=1,
                  cursor="hand2",
                  bg="#2A2638" if hidden else "#12352A", fg="#CFCCE0" if hidden else "#6EE7B7",
                  activebackground="#2A2638", font=("Segoe UI Semibold", 8),
                  command=lambda: self.cat_toggle_hidden(sid, not hidden)).pack(side="left", padx=4)
        mb, m = self._menu(r, "⋯", bg=PANEL, fg=MUTED)
        if j > 0:
            m.add_command(label="Move up", command=lambda: self.cat_section_step(sid, -1))
        if j < n - 1:
            m.add_command(label="Move down", command=lambda: self.cat_section_step(sid, 1))
        to = tk.Menu(m, tearoff=False, bg=PANEL, fg=TEXT, activebackground=PRIMARY, activeforeground="#FFFFFF")
        for other in self.draft["layout"]["categories"]:
            if other["id"] != cat["id"]:
                to.add_command(label=other["label"], command=lambda cid=other["id"]: self.cat_move_section(sid, cid))
        m.add_cascade(label="Move to", menu=to)
        m.add_separator()
        m.add_command(label="Take off the site", command=lambda: self.cat_take_off(sid))
        mb.pack(side="left")

    def _off_site_card(self, parent) -> tk.Frame:
        card = tk.Frame(parent, bg=FIELD, padx=12, pady=12, highlightthickness=1, highlightbackground="#3A3550")
        tk.Label(card, text="Not on the site", bg=FIELD, fg="#FFFFFF", font=("Segoe UI Semibold", 11), anchor="w").pack(fill="x")
        tk.Label(card, text="Kept in Studio, not shown anywhere", bg=FIELD, fg="#8C88A3", font=("Segoe UI", 9),
                 anchor="w").pack(fill="x", pady=(0, 8))
        off = categories.off_site(self.draft["layout"])
        for sid in off:
            r = tk.Frame(card, bg=PANEL, padx=10, pady=5)
            r.pack(fill="x", pady=2)
            tk.Label(r, text=self._section_name(sid), bg=PANEL, fg=MUTED, font=("Segoe UI", 10), anchor="w").pack(side="left", fill="x", expand=True)
            mb, m = self._menu(r, "Add to ▾", bg="#262236", fg="#C4B5FD")
            for cat in self.draft["layout"]["categories"]:
                m.add_command(label=cat["label"], command=lambda sid=sid, cid=cat["id"]: self.cat_add_section(sid, cid))
            mb.pack(side="left")
        if not off:
            tk.Label(card, text="Sections you take off land here.", bg=FIELD, fg=MUTED, font=("Segoe UI", 9),
                     anchor="w").pack(fill="x")
        return card

    def _rename_category(self, cat: dict):
        label = simpledialog.askstring(APP, "New name for the category", initialvalue=cat["label"], parent=self)
        if label and label.strip():
            self.cat_rename(cat["id"], label)

    def place_new_sections(self, target: dict, new_sections: list[str], site_default: dict | None, ask=None):
        """Put sections the site just gained into a category you pick, shown or hidden."""
        ask = ask or self._ask_new_section
        lay = target["layout"]
        categories.normalize(lay, set(lay["sectionOrder"]) | set(lay["hiddenSections"]))
        site_lay = copy.deepcopy((site_default or {}).get("layout") or {})
        site_cats = site_lay.get("categories") if isinstance(site_lay.get("categories"), list) else []
        ids = [x["id"] for x in lay["categories"]]
        for sid in new_sections:
            default = next((sc["id"] for sc in site_cats if sid in (sc.get("sections") or [])), None)
            default = default if default in ids else ids[0]
            show, cid = ask(sid, lay["categories"], default)
            categories.move_section(lay, sid, cid if cid in ids else default)
            hs = lay["hiddenSections"]
            if show and sid in hs:
                hs.remove(sid)
            elif not show and sid not in hs:
                hs.append(sid)

    def _ask_new_section(self, sid: str, cats: list[dict], default: str) -> tuple[bool, str]:
        win = tk.Toplevel(self, bg=PANEL)
        win.title(APP)
        win.transient(self)
        win.resizable(False, False)
        tk.Label(win, text=f"Your site has a new section: {SECTION_NAMES.get(sid, sid)}", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 12)).pack(anchor="w", padx=20, pady=(18, 10))
        show = tk.BooleanVar(value=True)
        ttk.Checkbutton(win, text="Show it on the page", variable=show).pack(anchor="w", padx=20)
        row = tk.Frame(win, bg=PANEL)
        row.pack(anchor="w", padx=20, pady=10)
        tk.Label(row, text="Category", bg=PANEL, fg=MUTED).pack(side="left")
        labels = [x["label"] for x in cats]
        choice = tk.StringVar(value=next(x["label"] for x in cats if x["id"] == default))
        ttk.Combobox(row, values=labels, textvariable=choice, state="readonly", width=24).pack(side="left", padx=10)
        ttk.Button(win, text="OK", style="Accent.TButton", command=win.destroy).pack(anchor="e", padx=20, pady=(0, 16))
        win.grab_set()
        self.wait_window(win)
        cid = next((x["id"] for x in cats if x["label"] == choice.get()), default)
        return bool(show.get()), cid

    def _music_tab(self, f):
        m = self.draft["content"]["music"]
        p = ttk.Frame(f, style="Panel.TFrame", padding=18)
        p.pack(fill="both", expand=True)
        self._field(p, 0, "Playlist link", lambda: m.get("playlistUrl", ""), lambda v: m.__setitem__("playlistUrl", v.strip()))
        self._field(p, 1, "Playlist name", lambda: m.get("playlistName", ""), lambda v: m.__setitem__("playlistName", v))
        ttk.Label(p, text="Paste a playlist link from Apple Music (Share › Copy Link).", style="Panel.TLabel").grid(row=2, column=1, sticky="w")
        ttk.Label(p, text="Now playing", style="Panel.TLabel").grid(row=3, column=0, sticky="nw", pady=(24, 6))
        np = ttk.Frame(p, style="Panel.TFrame")
        np.grid(row=3, column=1, sticky="ew", pady=(24, 6))
        self.np_btn = ttk.Button(np, text="Stop syncing" if self.np_on else "Start syncing music", style="Accent.TButton", command=self.toggle_now_playing)
        self.np_btn.pack(anchor="w")
        s0 = self.settings
        feed = f"https://raw.githubusercontent.com/{s0['owner']}/{s0['repo']}/{s0['now_playing_branch']}/now-playing.json"
        ttk.Button(np, text="View live feed", command=lambda: webbrowser.open(feed)).pack(anchor="w", pady=(8, 0))
        self.np_lbl = ttk.Label(np, text=(getattr(self, "_np_text", None) if self.np_on else None)
                                or "Off. Visitors see “Not listening right now”.", style="Panel.TLabel", justify="left")
        self.np_lbl.pack(anchor="w", pady=(8, 0))
        self.browser_var = tk.BooleanVar(value=bool(self.settings.get("browser_music", True)))
        self.np_reader.allow_browser = self.browser_var.get()

        def set_browser():
            self.settings["browser_music"] = self.np_reader.allow_browser = self.browser_var.get()
            save_json(SETTINGS_FILE, self.settings)
        ttk.Checkbutton(np, text="Also pick up Apple Music in a browser (music.apple.com in Brave, Chrome or Edge)",
                        variable=self.browser_var, command=set_browser).pack(anchor="w", pady=(10, 0))
        if not self.np_reader.supported:
            self.np_btn.state(["disabled"])
            self.np_lbl.configure(text=self.np_reader.why_unsupported())
        s = self.settings
        url = f"https://raw.githubusercontent.com/{s['owner']}/{s['repo']}/{s['now_playing_branch']}/now-playing.json"
        if m.get("nowPlayingUrl") != url:
            m["nowPlayingUrl"] = url
        ttk.Label(p, text="Songs go live within a few minutes without rebuilding the site. Only the current\n"
                          "song is kept, so your listening history isn't stored.", style="Panel.TLabel").grid(row=4, column=1, sticky="w", pady=(10, 0))
        p.columnconfigure(1, weight=1)

    # ---------------------------------------------------------------- hero card
    def holo(self) -> dict:
        h = self.draft["content"].setdefault("holo", {})
        for k, v in (("photoUrl", "/dray-profile.png"), ("cutout", False), ("label", "Drayspo · ID"),
                     ("stamp", "KY · 2025"), ("credential", "BSc CS · CAPM")):
            h.setdefault(k, v)
        return h

    def photo_file(self) -> Path | None:
        """The local draft photo the hero card points at, if it's one Studio manages."""
        m = re.match(r"^/media/(holo-photo\.(?:png|jpg|webp))", self.holo().get("photoUrl", ""))
        return PHOTO_DIR / m.group(1) if m else None

    def _hero_tab(self, f):
        h = self.holo()
        p = ttk.Frame(f, style="Panel.TFrame", padding=18)
        p.pack(fill="both", expand=True)
        for i, (k, label) in enumerate([("label", "Top left label"), ("stamp", "Top right stamp"), ("credential", "Credential badge")]):
            self._field(p, i, label, lambda k=k: h.get(k, ""), lambda v, k=k: h.__setitem__(k, v))
        ttk.Label(p, text="Photo", style="Panel.TLabel").grid(row=3, column=0, sticky="nw", pady=(18, 6))
        box = ttk.Frame(p, style="Panel.TFrame")
        box.grid(row=3, column=1, sticky="w", pady=(18, 6))
        self.photo_info = ttk.Label(box, text="", style="Panel.TLabel", justify="left")
        self.photo_info.pack(anchor="w")
        bar = ttk.Frame(box, style="Panel.TFrame")
        bar.pack(anchor="w", pady=(10, 0))
        ttk.Button(bar, text="Choose photo…", style="Accent.TButton", command=self.choose_photo).pack(side="left")
        self.cutout_var = tk.BooleanVar(value=bool(h.get("cutout")))

        def set_cutout():
            h["cutout"] = self.cutout_var.get()
            self.mark_dirty()
        ttk.Checkbutton(bar, text="Transparent cutout (no background)", variable=self.cutout_var,
                        command=set_cutout).pack(side="left", padx=12)
        ttk.Label(p, text="PNG, JPG or WebP, up to 6 MB. A PNG with a transparent background is detected as a cutout.\n"
                          "Like everything else, the new photo goes live when you Publish.",
                  style="Panel.TLabel").grid(row=4, column=1, sticky="w", pady=(10, 0))
        p.columnconfigure(1, weight=1)
        self.refresh_photo_info()

    def refresh_photo_info(self):
        if not hasattr(self, "photo_info"):
            return
        f = self.photo_file()
        if f and f.exists():
            self.photo_info.configure(text=f"Using your uploaded photo ({f.stat().st_size // 1024} KB).")
        else:
            self.photo_info.configure(text=f"Using the site's photo: {self.holo().get('photoUrl')}")

    def choose_photo(self):
        path = filedialog.askopenfilename(title="Choose your hero photo",
                                          filetypes=[("Images", "*.png *.jpg *.jpeg *.webp")])
        if not path:
            return
        data = Path(path).read_bytes()
        ext = next((e for sig, e in PHOTO_TYPES.items() if data.startswith(sig)), None)
        if ext == ".webp" and data[8:12] != b"WEBP":
            ext = None
        if not ext:
            return messagebox.showerror(APP, "That file isn't a PNG, JPG or WebP image.")
        if len(data) > MAX_PHOTO:
            return messagebox.showerror(APP, "That photo is over 6 MB. Export a smaller version (about 1200 px tall is plenty).")
        PHOTO_DIR.mkdir(parents=True, exist_ok=True)
        for old in PHOTO_DIR.glob("holo-photo.*"):
            old.unlink()
        (PHOTO_DIR / f"holo-photo{ext}").write_bytes(data)
        h = self.holo()
        h["photoUrl"] = f"/media/holo-photo{ext}?v={resume_pdf.short_hash(data)}"
        # PNG colour type 6 (RGBA) or 4 (grey + alpha) means it has transparency.
        h["cutout"] = ext == ".png" and len(data) > 25 and data[25] in (4, 6)
        self.cutout_var.set(h["cutout"])
        self.mark_dirty()
        self.refresh_photo_info()
        self.log(f"New hero photo ready ({Path(path).name}{', cutout' if h['cutout'] else ''}). Check it with Preview draft, then Publish.")

    def site_assets(self) -> list[tuple[str, bytes]]:
        """Files the draft needs on the site: (path under public/, bytes)."""
        out = []
        if RESUME_DRAFT.exists():
            out.append(("resume.pdf", RESUME_DRAFT.read_bytes()))
        f = self.photo_file()
        if f and f.exists():
            out.append((f"media/{f.name}", f.read_bytes()))
        out += [(f"media/tools/{name}", blob) for name, blob in self.tool_icon_files()]
        return out

    # ---------------------------------------------------------------- resume
    def owner_name(self) -> str:
        return (self.draft.get("content", {}).get("name") or "").strip() or OWNER_NAME

    def adopt_resume(self, data: bytes, source: str | None):
        """Store a resume as the local draft. The site's original gets cleaned on first run."""
        if source == "site":
            try:
                data = resume_pdf.clean_resume(data, self.owner_name())
                self.log("Cleaned the site's resume: title set to your name, Word and work labels removed.")
            except resume_pdf.ResumeError as e:
                self.log(f"Kept the site's resume as it is: {e}")
        RESUME_DRAFT.write_bytes(data)
        self.point_link_at(data)

    def point_link_at(self, data: bytes):
        """Point the resume link at this exact version, so browsers never serve an old copy."""
        link = find_resume_link(self.draft)
        if link is None:
            link = {"label": "Resume PDF", "url": ""}
            self.draft["content"].setdefault("links", []).append(link)
        url = f"/resume.pdf?v={resume_pdf.short_hash(data)}"
        if link.get("url") != url:
            link["url"] = url
            self.mark_dirty()

    def _resume_tab(self, f):
        p = ttk.Frame(f, style="Panel.TFrame", padding=18)
        p.pack(fill="both", expand=True)
        ttk.Label(p, text="The PDF visitors download. Its title is set to your name.",
                  style="Panel.TLabel").pack(anchor="w")
        row = ttk.Frame(p, style="Panel.TFrame")
        row.pack(anchor="w", fill="x", pady=(14, 0))
        ttk.Label(row, text="Download name", style="Panel.TLabel").pack(side="left", padx=(0, 12))
        content = self.draft["content"]
        self.resume_name_var = tk.StringVar(value=content.get("resumeFileName", ""))
        ttk.Entry(row, textvariable=self.resume_name_var, width=40).pack(side="left")
        self.resume_name_var.trace_add("write", lambda *_: self.set_resume_name(self.resume_name_var.get()))
        ttk.Label(p, text=f"Leave it empty to use “{resume_pdf.download_name(self.owner_name())}”. “.pdf” is added for you.",
                  style="Panel.TLabel").pack(anchor="w", pady=(4, 0))
        self.resume_info = ttk.Label(p, text="", style="Panel.TLabel", justify="left")
        self.resume_info.pack(anchor="w", pady=(14, 14))
        bar = ttk.Frame(p, style="Panel.TFrame")
        bar.pack(anchor="w")
        ttk.Button(bar, text="Choose new resume PDF…", style="Accent.TButton", command=self.choose_resume).pack(side="left")
        ttk.Button(bar, text="Open draft resume", command=self.open_resume).pack(side="left", padx=8)
        ttk.Label(p, text="New resumes are a draft until you Publish. Preview draft shows it.",
                  style="Panel.TLabel").pack(anchor="w", pady=(14, 0))
        self.refresh_resume_info()

    def refresh_resume_info(self):
        if not hasattr(self, "resume_info"):
            return
        if not RESUME_DRAFT.exists():
            self.resume_info.configure(text="No resume yet. Connect to GitHub to load the current one, or choose a PDF.")
            return
        try:
            info = resume_pdf.inspect(RESUME_DRAFT.read_bytes())
        except Exception as e:
            self.resume_info.configure(text=f"The draft resume can't be read: {e}")
            return
        name = self.owner_name()
        found = name.split()[-1].lower() in info["text"].lower()
        file_name = resume_pdf.download_name(name, self.draft["content"].get("resumeFileName"))
        self.resume_info.configure(text=(
            f"Title: {info['title'] or '(none)'}\n"
            f"Pages: {info['pages']}   ·   Size: {info['bytes'] // 1024} KB\n"
            f"Downloads as: {file_name}\n"
            f"{'✓ Your name appears in the resume' if found else '⚠ Your name was not found in the text'}"))

    def set_resume_name(self, value: str):
        """Save the download name in the draft; an empty one means the site's default."""
        content = self.draft["content"]
        value = value.strip()
        if value:
            content["resumeFileName"] = value
        else:
            content.pop("resumeFileName", None)
        self.mark_dirty()
        self.refresh_resume_info()

    def choose_resume(self):
        path = filedialog.askopenfilename(title="Choose your resume", filetypes=[("PDF files", "*.pdf")])
        if not path:
            return
        try:
            data = resume_pdf.clean_resume(Path(path).read_bytes(), self.owner_name())
        except resume_pdf.ResumeError as e:
            return messagebox.showerror(APP, str(e))
        except Exception as e:
            return messagebox.showerror(APP, f"That PDF couldn't be read: {e}")
        RESUME_DRAFT.write_bytes(data)
        self.point_link_at(data)
        self.refresh_resume_info()
        self.log(f"New resume ready ({Path(path).name}). Check it with Preview draft, then Publish.")

    def open_resume(self):
        if not RESUME_DRAFT.exists():
            return
        if os.name == "nt":
            os.startfile(RESUME_DRAFT)  # type: ignore[attr-defined]
        else:
            webbrowser.open(RESUME_DRAFT.as_uri())

    def _advanced_tab(self, f):
        ttk.Label(f, text="Everything in one place. Edit carefully. Preview checks it before anything can ship.",
                  style="Muted.TLabel").pack(anchor="w", pady=(0, 8))
        self.raw = tk.Text(f, wrap="none", bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                           font=("Consolas", 10), padx=10, pady=8)
        self.raw.pack(fill="both", expand=True)
        self.raw.insert("1.0", dumps(self.draft))
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(8, 0))

        def apply():
            try:
                data = json.loads(self.raw.get("1.0", "end"))
            except ValueError as e:
                messagebox.showerror(APP, f"That isn't valid JSON:\n{e}")
                return
            self.draft = ensure_shape(data)
            self.mark_dirty()
            self.build_tabs()
            self.show_tab("Advanced")
        ttk.Button(bar, text="Apply JSON", command=apply).pack(side="left")
        inst = paths.install_dir()
        if inst and updater.can_roll_back(inst):
            ttk.Button(bar, text="Roll back to the previous version", command=self.roll_back_studio).pack(side="right")

    # ---------------------------------------------------------------- updates
    def _after_update_start(self):
        """Tidy up after an update, and say so if the last one didn't install."""
        inst = paths.install_dir()
        if inst:
            updater.cleanup(inst)
        if os.environ.pop("DRAYSPO_UPDATE_FAILED", None):
            self.add_error("Updating Studio", f"The update couldn't be installed. Studio is still on v{STUDIO_VERSION}.")

    def _release_session(self):
        return self.gh.s if self.gh is not None else requests.Session()

    def check_updates(self, manual: bool = False):
        """Look for a newer Studio on GitHub Releases. Safe to call from the UI thread."""
        s = self.settings
        tid = self.task_start("Checking for Studio updates") if manual else None

        def work():
            try:
                found = updater.find_update(updater.fetch_releases(self._release_session(), s["owner"], s["repo"]),
                                            STUDIO_VERSION)
            except Exception as e:
                if tid:
                    self.task_fail(tid, "Checking for Studio updates", e)
                else:
                    self.log(f"Couldn't check for Studio updates: {e}")
                return
            self.ui(lambda: self._show_update(found, manual, tid))
        threading.Thread(target=work, daemon=True).start()

    def periodic_update_check(self):
        self.check_updates()
        self.after(6 * 3600 * 1000, self.periodic_update_check)

    def _show_update(self, found, manual: bool, tid):
        self.available_update = found
        if not found:
            self.bottom_update_lbl.configure(text="Studio is up to date.")
            self.side.set_status("up to date", "#34D399")
            self.update_card.hide()
            if tid:
                self.task_done(tid, f"Studio is up to date (v{STUDIO_VERSION})")
            return
        self.bottom_update_lbl.configure(text=f"Version {found.version} is available.")
        self.side.set_status(f"v{found.version} is available", PRIMARY)
        self.update_card.show_available(found.version, self.open_update_dialog, self.open_update_dialog)
        if tid:
            self.task_done(tid, f"v{found.version} is available")
        if manual or found.version != self._dismissed_update:
            self.open_update_dialog()

    def open_update_dialog(self):
        if not self.available_update:
            return
        if self.update_dialog is not None and self.update_dialog.winfo_exists():
            self.update_dialog.lift()
            return

        def later():
            self._dismissed_update = self.available_update.version if self.available_update else None
            self.update_dialog = None
        self.update_dialog = update_ui.UpdateDialog(self, STUDIO_VERSION, self.available_update,
                                                    on_update=self.start_update, on_later=later)

    def start_update(self):
        up, dlg = self.available_update, self.update_dialog
        if not up or dlg is None:
            return
        if not paths.FROZEN:
            dlg.info("You're running Studio from source. Use git pull in the Drayspo folder to update.")
            return
        if self.busy:
            dlg.info("Studio is still working on something (see Activity). Try again when it's done.")
            return
        inst = paths.install_dir()
        dlg.busy(True)

        def progress(pct: int, text: str):
            def show():
                if dlg.winfo_exists():
                    dlg.set_progress(pct, text)
                self.update_card.show_progress(pct)
            self.ui(show)

        progress(2, "Saving your draft…")
        save_json(DRAFT_FILE, self.draft)
        self.preview.stop()
        np_was_on = self.np_on
        self.np_on = False

        def work():
            session = requests.Session()
            try:
                if np_was_on and self.gh:
                    self._np_push({"isPlaying": False})
                zip_path = inst / "_update" / updater.asset_name(up.version)

                def dl(done, total):
                    pct = int(done * 100 / total) if total else 0
                    progress(5 + int(pct * 0.8), f"Downloading… {pct}%")
                updater.download(session, up.zip_url, zip_path, dl)
                progress(90, "Checking the download…")
                sha = session.get(up.sha_url, timeout=30)
                sha.raise_for_status()
                updater.verify(zip_path, sha.text)
                progress(95, "Unpacking…")
                new_dir = updater.unpack(zip_path, inst / "_update" / up.version)
                progress(100, "Installing… Studio opens again in a few seconds.")

                def finish():
                    updater.start_finish(new_dir, inst)
                    self.on_close()
                self.ui(lambda: self.after(1200, finish))
            except Exception as e:
                def failed(e=e):
                    if dlg.winfo_exists():
                        dlg.fail(f"{e}")
                    self.update_card.show_available(up.version, self.open_update_dialog, self.open_update_dialog)
                    self.add_error("Updating Studio", e)
                self.ui(failed)
        threading.Thread(target=work, daemon=True).start()

    def roll_back_studio(self):
        inst = paths.install_dir()
        if not inst or not updater.can_roll_back(inst):
            return
        if not messagebox.askyesno(APP, "Go back to the previous version of Studio?\n\nStudio closes and reopens."):
            return
        try:
            staged = updater.prepare_roll_back(inst)
        except updater.UpdateError as e:
            return self.add_error("Rolling back Studio", e)
        save_json(DRAFT_FILE, self.draft)
        updater.start_finish(staged, inst)
        self.on_close()

    # ---------------------------------------------------------------- state
    def ui(self, fn):
        """Run fn on the UI thread. Safe to call from any thread."""
        self._ui_q.put(fn)

    def _drain_ui(self):
        try:
            while True:
                self._ui_q.get_nowait()()
        except queue.Empty:
            pass
        self.after(50, self._drain_ui)

    def log(self, msg: str):
        def w():
            self.logbox.insert("end", f"{time.strftime('%H:%M:%S')}  {msg}\n")
            self.logbox.see("end")
        self.ui(w)

    def mark_dirty(self):
        save_json(DRAFT_FILE, self.draft)
        self.update_status()
        if getattr(self, "side", None) is not None and len(self.draft["content"].get("tools", [])) != getattr(self, "_tool_count", None):
            self.rebuild_sidebar()  # keeps the Tools count in the sidebar right

    def update_status(self):
        fp = fingerprint(self.draft)
        parts = []
        parts.append("Draft saved on GitHub" if fp == self.sync.get("remote_draft_fp") else "Draft has changes not saved to GitHub")
        parts.append("matches the live site" if fp == self.sync.get("live_fp") else "differs from the live site")
        if self.preview.running:
            parts.append(f"preview at {self.preview.url}")
        self.status.configure(text="  ·  ".join(parts))

    def save_state(self):
        save_json(STATE_FILE, self.sync)

    def run_bg(self, label: str, fn, done=None, ok: str | None = None, quiet: bool = False):
        """Run network or build work off the UI thread, shown in the Activity panel.
        ok: the ✓ message when it succeeds (also flashed as a banner unless quiet)."""
        if self.busy:
            self.flash("Still working on the last action. It's listed under Activity.", "info")
            return
        self.busy = True
        self.configure(cursor="watch")
        self.log(label + "…")
        tid = self.task_start(label)

        def worker():
            try:
                result = fn()
                err = None
            except Exception as e:  # shown to you, never swallowed
                result, err = None, e

            def finish():
                self.busy = False
                self.configure(cursor="")
                if err:
                    self.task_fail(tid, label, err)
                    self.flash(f"✕  {label} failed. Details are under Errors.", "error")
                else:
                    msg = ok(result) if callable(ok) else ok
                    self.task_done(tid, msg or "Done")
                    if msg and not quiet:
                        self.flash(f"✓  {msg}")
                    if done:
                        done(result)
                self.update_status()
            self.ui(finish)
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------------- connect & sync
    # ---------------------------------------------------------------- start-up
    def _splash_step(self, n: int):
        sp = self.splash
        try:
            if sp is not None and (not hasattr(sp, "winfo_exists") or sp.winfo_exists()):
                sp.step(n, len(STARTUP_STEPS), STARTUP_STEPS[n - 1])
        except tk.TclError:
            pass

    def startup(self, timeout: float = 8.0):
        """Load behind the splash: draft, GitHub, latest content, updates, then the editor.
        GitHub gets `timeout` seconds in total; after that Studio opens offline and keeps trying."""
        s = self.settings
        self._splash_step(1)
        token = keyring.get_password(KEYRING_SERVICE, f"{s['owner']}/{s['repo']}")
        if not token:
            self._finish_startup()
            self.after(300, self.connect)  # first run: ask for the token in the main window
            self.after(2000, self.periodic_update_check)
            return
        results: dict = {}

        def work():
            try:
                gh = GitHub(token.strip(), s["owner"], s["repo"])
                self.ui(lambda: self._splash_step(2))
                results["gh"] = (gh, gh.verify_owner())
                self.ui(lambda: self._splash_step(3))
                results["remote"] = self._fetch_remote(gh)
                self.ui(lambda: self._splash_step(4))
                session = getattr(gh, "s", None) or requests.Session()
                results["update"] = updater.find_update(updater.fetch_releases(session, s["owner"], s["repo"]),
                                                        STUDIO_VERSION)
            except Exception as e:
                results["error"] = e
            self.ui(lambda: self._startup_results(results))
        threading.Thread(target=work, daemon=True).start()
        self.after(int(timeout * 1000), self._startup_deadline)

    def _startup_results(self, results: dict):
        s = self.settings
        if "gh" in results:
            gh, login = results["gh"]
            self.gh = gh
            self.conn_lbl.configure(text=f"Connected as {login} to {s['owner']}/{s['repo']}")
            if self.offline:
                self.offline = False
                self.flash("✓  Connected to GitHub.")
        if "remote" in results:
            # After the window is visible: applying it can ask about sections the site just gained.
            self._finish_startup(then=lambda: self._apply_remote(results["remote"], force=False,
                                                                 local_changes=self._has_local_changes()))
        err = results.get("error")
        if err is not None:
            if isinstance(err, GitHubError) and "gh" not in results:
                try:
                    keyring.delete_password(KEYRING_SERVICE, f"{s['owner']}/{s['repo']}")
                except Exception:
                    pass
            self.add_error("Starting up", err)
        if "update" in results:
            found = results["update"]
            self._finish_startup(then=lambda: self._show_update(found, manual=False, tid=None))
        else:
            self._finish_startup()
        self.after(6 * 3600 * 1000, self.periodic_update_check)

    def _startup_deadline(self):
        if self._finishing or self.revealed:
            return
        self.offline = True
        self.conn_lbl.configure(text="Offline. Still trying GitHub…")
        self._finish_startup(then=lambda: self.flash("You're offline. Studio will keep trying GitHub in the background.", "info"))

    def _finish_startup(self, then=None):
        if then is not None:
            if self.revealed:
                then()
            else:
                self._after_reveal.append(then)
        if self._finishing or self.revealed:
            return
        self._finishing = True
        self._splash_step(5)
        self.build_tabs()

        def reveal():
            self.revealed = True
            self.splash = None
            self.deiconify()
            self._fade_in(0.0)
            for fn in self._after_reveal:
                fn()
            self._after_reveal = []
        if self.splash is not None:
            self.splash.finish(reveal)
        else:
            reveal()

    def _fade_in(self, alpha: float):
        try:
            self.attributes("-alpha", min(1.0, alpha))
        except tk.TclError:
            return
        if alpha < 1.0:
            self.after(20, lambda: self._fade_in(round(alpha + 0.1, 2)))

    def _has_local_changes(self) -> bool:
        return fingerprint(self.draft) != self.sync.get("remote_draft_fp") and DRAFT_FILE.exists()

    def connect(self):
        s = self.settings
        token = keyring.get_password(KEYRING_SERVICE, f"{s['owner']}/{s['repo']}")
        if not token:
            token = simpledialog.askstring(
                APP, f"Paste your GitHub fine-grained token for {s['owner']}/{s['repo']}.\n\n"
                     "Repository access: only this repo.\nPermissions: Contents (read and write), Actions (read and write).\n\n"
                     "It's stored in your system keychain, not in a file.", show="•", parent=self)
            if not token:
                self.conn_lbl.configure(text="Not connected. Editing locally only.")
                return
        gh = GitHub(token.strip(), s["owner"], s["repo"])

        def go():
            login = gh.verify_owner()
            keyring.set_password(KEYRING_SERVICE, f"{s['owner']}/{s['repo']}", token.strip())
            return login

        def ok(login):
            self.gh = gh
            self.conn_lbl.configure(text=f"Connected as {login} to {s['owner']}/{s['repo']}")
            self.pull(force=False)

        def fail_wrap():
            try:
                return go()
            except GitHubError:
                keyring_delete()
                raise

        def keyring_delete():
            try:
                keyring.delete_password(KEYRING_SERVICE, f"{s['owner']}/{s['repo']}")
            except Exception:
                pass
        self.run_bg("Connecting to GitHub", fail_wrap, ok)

    def _fetch_remote(self, gh=None):
        """Read draft and live from the content branch, creating it on first run."""
        gh, s = gh or self.gh, self.settings
        if not gh.branch_exists(s["content_branch"]):
            seed, _ = gh.get_json(s["site_branch"], "src/config/default.json")
            if seed is None:
                raise GitHubError("Couldn't find src/config/default.json on main to start from.")
            seed = ensure_shape(seed)
            gh.replace_branch(s["content_branch"], {"content/draft.json": seed, "content/live.json": seed},
                              "Start content branch from the current site")
            self.log("Created the content branch from the current site.")
        draft, dsha = gh.get_json(s["content_branch"], "content/draft.json")
        live, lsha = gh.get_json(s["content_branch"], "content/live.json")
        site_default, _ = gh.get_json(s["site_branch"], "src/config/default.json")
        resume, source = None, None
        for branch, path, src in ((s["content_branch"], RESUME_DRAFT_PATH, "draft"),
                                  (s["content_branch"], RESUME_LIVE_PATH, "live"),
                                  (s["site_branch"], "public/resume.pdf", "site")):
            resume, _ = gh.get_bytes(branch, path)
            if resume:
                source = src
                break
        photo = None
        m = re.match(r"^/media/(holo-photo\.(?:png|jpg|webp))", ((draft or {}).get("content", {}).get("holo") or {}).get("photoUrl", ""))
        if m and not (PHOTO_DIR / m.group(1)).exists():
            blob, _ = gh.get_bytes(s["content_branch"], f"content/{m.group(1)}")
            if blob:
                photo = (m.group(1), blob)
        icons = []
        for t in ((draft or {}).get("content", {}).get("tools") or []):
            p = tool_icons.local_path(self.tool_media_dir(), t.get("icon", ""))
            if p and not p.exists():
                blob, _ = gh.get_bytes(s["content_branch"], f"content/media/tools/{p.name}")
                if blob:
                    icons.append((p, blob))
        return draft, dsha, live, lsha, site_default, (resume, source), photo, icons

    def pull(self, force: bool):
        if not self.gh:
            return messagebox.showinfo(APP, "Connect to GitHub first.")
        local_changes = self._has_local_changes()
        self.run_bg("Checking GitHub for the latest content", self._fetch_remote,
                    lambda res: self._apply_remote(res, force, local_changes), ok="Up to date with GitHub", quiet=not force)

    def _apply_remote(self, res, force: bool, local_changes: bool):
        draft, dsha, live, lsha, site_default, (resume, source), photo, icons = res
        for path, blob in icons:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(blob)
        if photo:
            PHOTO_DIR.mkdir(parents=True, exist_ok=True)
            (PHOTO_DIR / photo[0]).write_bytes(photo[1])
        self.sync.update({"draft_sha": dsha, "live_sha": lsha,
                           "remote_draft_fp": fingerprint(ensure_shape(copy.deepcopy(draft))) if draft else None,
                           "live_fp": fingerprint(ensure_shape(copy.deepcopy(live))) if live else None})
        self.save_state()
        if draft is None:
            return
        if site_default:
            if local_changes and not force:
                added = merge_missing(self.draft, site_default)
            else:
                added = merge_missing(draft, site_default)
            if added:
                self.log("New from the site's code: " + ", ".join(added))
                target = self.draft if (local_changes and not force) else draft
                new_sections = [a.split(" ", 1)[1] for a in added if a.startswith("section ")]
                if new_sections:
                    self.place_new_sections(target, new_sections, site_default)
                if local_changes and not force:
                    self.mark_dirty()
                    self.build_tabs()
        if local_changes and not force:
            if resume and not RESUME_DRAFT.exists():
                self.adopt_resume(resume, source)
            self.log("You have local changes, so the GitHub draft wasn't loaded. Use Pull latest to replace them.")
            return
        if local_changes and force and not messagebox.askyesno(APP, "Replace your local changes with the draft on GitHub?"):
            return
        self.draft = ensure_shape(draft)
        save_json(DRAFT_FILE, self.draft)
        if resume:
            self.adopt_resume(resume, source)  # the site's original is cleaned on first run
        self.build_tabs()
        self.log("Loaded the latest draft from GitHub.")

    def periodic_sync(self):
        """Every 2 minutes, pick up edits made elsewhere (only when you have none here)."""
        if self.gh and not self.busy and fingerprint(self.draft) == self.sync.get("remote_draft_fp"):
            self.pull(force=False)
        self.after(120_000, self.periodic_sync)

    def push_draft(self):
        if not self.gh:
            return messagebox.showinfo(APP, "Connect to GitHub first.")
        if self.icon_queue.busy:
            self.flash("Waiting for icons… Your draft is saved to GitHub as soon as they're in.", "info")
            return self.icon_queue.wait_then(self.push_draft)
        s, data = self.settings, copy.deepcopy(self.draft)
        f = self.photo_file()
        photo = (f.name, f.read_bytes()) if f and f.exists() else None
        icons = self.tool_icon_files()

        def go():
            for name, blob in icons:
                self.gh.put_bytes(s["content_branch"], f"content/media/tools/{name}", blob, "Update tool icon from Studio")
            if RESUME_DRAFT.exists():
                self.gh.put_bytes(s["content_branch"], RESUME_DRAFT_PATH, RESUME_DRAFT.read_bytes(), "Update draft resume from Studio")
            if photo:
                self.gh.put_bytes(s["content_branch"], f"content/{photo[0]}", photo[1], "Update draft photo from Studio")
            _, sha = self.gh.get_json(s["content_branch"], "content/draft.json")
            return self.gh.put_json(s["content_branch"], "content/draft.json", data, sha, "Update draft from Studio")

        def done(sha):
            self.sync.update({"draft_sha": sha, "remote_draft_fp": fingerprint(data)})
            self.save_state()
            self.log("Draft saved to GitHub. It's not live until you Publish.")
        self.run_bg("Saving draft to GitHub", go, done, ok="Draft saved to GitHub. It isn't live until you Publish.")

    # ---------------------------------------------------------------- preview & publish
    def open_preview(self):
        data = copy.deepcopy(self.draft)
        assets = self.site_assets()

        def go():
            self.preview.check_tools()
            # Always fetch: after Sync from dev, a preview that's already open must pick up the new code.
            self.preview.refresh_code()
            msg = self.preview.write_content(data)
            for rel, blob in assets:
                target = SITE_DIR / "public" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(blob)
            self.log(msg)
            self.preview.start()
            return self.preview.url

        def done(url):
            webbrowser.open(url)
            self.log(f"Preview open at {url}. Press Preview draft again after edits to refresh it.")
        self.run_bg("Preparing draft preview", go, done, ok=lambda url: f"Preview ready at {url}")

    def publish(self):
        """Suggest the next site version, let you confirm it, then publish."""
        if not self.gh:
            return messagebox.showinfo(APP, "Connect to GitHub first.")
        if self.icon_queue.busy:
            self.flash("Waiting for icons… Publish opens as soon as they're in.", "info")
            return self.icon_queue.wait_then(self.publish)
        self.run_bg("Checking the last release", self._suggest_version, self._open_publish_dialog, quiet=True)

    def _suggest_version(self) -> tuple[str | None, str, str]:
        s = self.settings
        try:
            last = versioning.latest(self.gh.list_tags("site-v"), "site-v")
            files = self.gh.compare_files(f"site-v{last}", s["site_branch"]) if last else []
            ver, reason = versioning.suggest_site_version(last, files)
        except Exception as e:
            self.log(f"Couldn't check the last release: {e}")
            last = (self.draft.get("release") or {}).get("version")
            try:
                ver = versioning.bump(last, "minor") if last else "1.0"
            except ValueError:
                last, ver = None, "1.0"
            reason = "Couldn't check GitHub, so this is the next number after your last release"
        return last, ver, reason

    def _open_publish_dialog(self, res):
        last, ver, reason = res
        if self.publish_dialog is not None and self.publish_dialog.winfo_exists():
            self.publish_dialog.destroy()
        self.publish_dialog = PublishDialog(self, ver, reason, last, on_publish=self._publish_version)

    def _publish_version(self, version: str, notes: str):
        release = {"version": version, "date": dt.date.today().isoformat()}
        if notes.strip():
            release["notes"] = notes.strip()
        self.draft["release"] = release
        self.mark_dirty()
        s, data = self.settings, copy.deepcopy(self.draft)
        assets = self.site_assets()

        def go():
            if RESUME_DRAFT.exists():
                pdf = RESUME_DRAFT.read_bytes()
                self.gh.put_bytes(s["content_branch"], RESUME_DRAFT_PATH, pdf, "Update draft resume from Studio")
                self.gh.put_bytes(s["content_branch"], RESUME_LIVE_PATH, pdf, "Publish resume from Studio")
                # Keep the repo itself showing the published resume: public/ for GitHub today,
                # the sync overlay so Lovable's copy never replaces it on the next sync.
                for path in ("public/resume.pdf", "tools/upstream-sync/overlay/public/resume.pdf"):
                    self.gh.put_bytes(s["site_branch"], path, pdf, "Update resume (published from Studio)")
            for rel, blob in assets:
                if rel.startswith("media/tools/"):
                    self.gh.put_bytes(s["content_branch"], f"content/{rel}", blob, "Publish tool icon from Studio")
                    continue
                if not rel.startswith("media/"):
                    continue
                self.gh.put_bytes(s["content_branch"], f"content/{rel.split('/')[-1]}", blob, "Update draft photo from Studio")
                for path in (f"public/{rel}", f"tools/upstream-sync/overlay/public/{rel}"):
                    self.gh.put_bytes(s["site_branch"], path, blob, "Update hero photo (published from Studio)")
            _, dsha = self.gh.get_json(s["content_branch"], "content/draft.json")
            dsha = self.gh.put_json(s["content_branch"], "content/draft.json", data, dsha, "Update draft from Studio")
            _, lsha = self.gh.get_json(s["content_branch"], "content/live.json")
            lsha = self.gh.put_json(s["content_branch"], "content/live.json", data, lsha, "Publish from Studio")
            self._dispatched_at = dt.datetime.now(dt.timezone.utc)
            self.gh.dispatch(s["publish_workflow"], s["site_branch"])
            return dsha, lsha

        def done(res):
            fp = fingerprint(data)
            self.sync.update({"draft_sha": res[0], "live_sha": res[1], "remote_draft_fp": fp, "live_fp": fp})
            self.save_state()
            self.log(f"Publishing v{version}. It usually takes 1–2 minutes.")
            self.watch_publish(version)
        self.run_bg(f"Publishing v{version}", go, done, ok="Content saved and published. drayspo.com is rebuilding…", quiet=True)

    def watch_publish(self, version: str):
        """Follow the build this publish started until drayspo.com is updated and released (or it fails)."""
        self.watch_run(self.settings["publish_workflow"], f"Building drayspo.com v{version}",
                       ok=f"Released v{version} · drayspo.com is updated",
                       banner=f"✓  Published v{version}. drayspo.com is updated.")

    def sync_from_lovable(self):
        """Run 'Sync from upstream': bring the dev environment's latest code into main (content and the live site don't change)."""
        if not self.gh:
            return messagebox.showinfo(APP, "Connect to GitHub first.")
        if not messagebox.askyesno(APP, "Bring the latest design and code from your dev environment into your repo?\n\n"
                                        "This runs “Sync from upstream”. Your content and the live site don't change "
                                        "until you use Preview draft and Publish."):
            return
        s = self.settings

        def go():
            self._dispatched_at = dt.datetime.now(dt.timezone.utc)
            self.gh.dispatch(s["sync_workflow"], s["site_branch"])

        def done(_):
            self.watch_run(s["sync_workflow"], "Syncing from dev",
                           ok="The latest dev changes are on main",
                           banner="✓  Synced from dev. Use Preview draft to see the changes, then Publish to put them live.",
                           then=lambda: self.ui(lambda: self.pull(force=False)))
        self.run_bg("Starting Sync from upstream", go, done, ok="Sync started on GitHub", quiet=True)

    def watch_run(self, workflow: str, label: str, ok: str, banner: str, then=None):
        """Follow the GitHub Actions run we just started, in the Activity panel."""
        tid = self.task_start(label)
        since = getattr(self, "_dispatched_at", dt.datetime.now(dt.timezone.utc)) - dt.timedelta(seconds=20)

        def loop():
            try:
                follow()
            except Exception as e:  # never leave a spinner running forever
                self.task_fail(tid, label, e)

        def follow():
            for i in range(48):  # up to ~12 minutes
                time.sleep(self.watch_delays[0] if i == 0 else self.watch_delays[1])
                run = self.gh.latest_run(workflow)
                created = run.get("created_at") if run else None
                if not run or (created and dt.datetime.fromisoformat(created.replace("Z", "+00:00")) < since):
                    self.task_update(tid, "Waiting for GitHub to start…")
                    continue
                if run["status"] != "completed":
                    self.task_update(tid, run["status"].replace("_", " ").capitalize() + "…")
                    continue
                if run["conclusion"] == "success":
                    self.task_done(tid, ok)
                    self.flash(banner)
                    self.log(ok + ".")
                    if then:
                        then()
                else:
                    self.task_fail(tid, label, f"The {workflow} run ended with '{run['conclusion']}'. Details: {run['html_url']}")
                    self.flash(f"✕  {label} failed. Details are under Errors.", "error")
                return
            self.task_fail(tid, label, "Timed out waiting for GitHub. Check the Actions tab.")
        threading.Thread(target=loop, daemon=True).start()

    # ---------------------------------------------------------------- now playing
    def toggle_now_playing(self):
        if not self.gh:
            return messagebox.showinfo(APP, "Connect to GitHub first.")
        self.np_on = not self.np_on
        self.np_btn.configure(text="Stop syncing" if self.np_on else "Start syncing music")
        if self.np_on:
            self.np_status("Looking for Apple Music or iTunes…")
            threading.Thread(target=self._np_loop, daemon=True).start()
        else:
            threading.Thread(target=lambda: self._np_push({"isPlaying": False}), daemon=True).start()
            self.np_status("Off. Visitors see “Not listening right now”.")

    def np_status(self, text: str):
        """Show what the sync is doing under the button (safe from any thread)."""
        if getattr(self, "_np_text", None) == text:
            return
        self._np_text = text
        self.ui(lambda: self.np_lbl.configure(text=text))

    def _np_push(self, payload: dict):
        label = "Sending song to your site" if payload.get("isPlaying") else "Telling your site you stopped listening"
        tid = self.task_start(label)
        payload = {"isPlaying": False, "title": "", "artist": "", "album": "", "artworkUrl": "", "url": "", **payload,
                   "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        try:
            self.gh.replace_branch(self.settings["now_playing_branch"], {"now-playing.json": payload}, "Now playing")
            self.np_last = payload
            self.log(f"Sent to your site: {payload['title']} · {payload['artist']}" if payload["isPlaying"]
                     else "Sent to your site: not listening right now")
            self.task_done(tid, f"♫ {payload['title']} · {payload['artist']}" if payload["isPlaying"] else "Shows “Not listening right now”")
            return True
        except Exception as e:
            self.task_fail(tid, label, e)
            self.np_status(f"Couldn't update your site: {e}")
            return False

    def _np_loop(self):
        paused_since = None
        last_key = None
        last_beat = 0.0
        while self.np_on:
            try:
                t = self.np_reader.read()
            except Exception as e:
                if str(e) != getattr(self, "_np_last_err", ""):
                    self._np_last_err = str(e)
                    self.add_error("Reading what’s playing", e)
                t = None
            now = time.time()
            if t and t["isPlaying"] and t["title"]:
                paused_since = None
                key = (t["title"], t["artist"])
                if key != last_key or now - last_beat > 600:  # refresh every 10 min so it never looks stale
                    art, url = lookup_track(t["title"], t["artist"], strict=t.get("source") == "browser")
                    where = (f" (Apple Music in {t['app']})" if t.get("source") == "browser"
                             else " (iTunes)" if t.get("app") == "iTunes" else "")
                    payload = {k: v for k, v in t.items() if k not in ("source", "app")}
                    if self._np_push({**payload, "isPlaying": True, "artworkUrl": art, "url": url}):
                        last_key, last_beat = key, now
                        self.np_status(f"♫ Live: {t['title']} · {t['artist']}{where}\nSent to your site at {time.strftime('%H:%M')}. "
                                       "Visitors see it within a few minutes.")
            else:
                paused_since = paused_since or now
                if t:
                    self.np_status(f"Paused: {t['title'] or 'Apple Music'}"
                                   + ("" if last_key is None else "  (your site switches to “Not listening” after 90 seconds)"))
                else:
                    others = [a for a in self.np_reader.seen_apps if a not in ("Apple Music", "iTunes")]
                    if self.np_reader.allow_browser and others:
                        others = [f"{a} (no music with an album playing)" for a in others]
                    self.np_status("Waiting for music. Open Apple Music (the app or music.apple.com) or iTunes and press play."
                                   + (f"\nOther media seen: {', '.join(others)} (not synced)." if others else ""))
                if last_key is not None and now - paused_since > 90:
                    if self._np_push({"isPlaying": False}):
                        last_key = None
            time.sleep(5)

    # ---------------------------------------------------------------- close
    def on_close(self):
        if self.np_on and self.gh:
            self.np_on = False
            self._np_push({"isPlaying": False})
        self.preview.stop()
        save_json(DRAFT_FILE, self.draft)
        self.destroy()


def self_test() -> int:
    """Open Studio hidden with a throwaway data folder, build every tab and the splash, then close.
    Used by the release build to prove the exe starts."""
    import tempfile
    import traceback
    os.environ["DRAYSPO_STUDIO_HOME"] = tempfile.mkdtemp(prefix="drayspo-selftest-")
    try:
        app = Studio(start_connect=False)
        app.withdraw()
        sp = Splash(app, STUDIO_VERSION, paths.resource("assets", "splash"))
        if not sp.frames:
            raise RuntimeError("The splash frames are missing from the build.")
        sp.step(1, len(STARTUP_STEPS), "Self-test")
        app.update()
        sp.destroy()
        app.build_tabs()
        for name in TAB_NAMES:
            app.show_tab(name)
        app.update()
        app.destroy()
        return 0
    except Exception:
        text = traceback.format_exc()
        try:
            (Path(tempfile.gettempdir()) / "drayspo-selftest-error.log").write_text(text, encoding="utf-8")
            if sys.stderr:
                sys.stderr.write(text)
        except Exception:
            pass
        return 1


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--finish-update" in argv:
        install = Path(argv[argv.index("--finish-update") + 1])
        pid = int(argv[argv.index("--wait-pid") + 1]) if "--wait-pid" in argv else None
        updater.finish_update(Path(sys.executable).resolve().parent, install, pid, updater.launch_exe)
        return 0
    if "--self-test" in argv:
        return self_test()
    if sys.version_info < (3, 10):
        print("Drayspo Studio needs Python 3.10 or newer.")
        return 1
    paths.extend_path()
    if os.name == "nt":
        # Its own taskbar identity, so Windows shows Studio's icon instead of Python's.
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Drayspo.Studio")
            # Held while Studio runs, so the installer (AppMutex=DrayspoStudioRunning) asks you to close Studio first.
            globals()["_INSTALL_MUTEX"] = ctypes.windll.kernel32.CreateMutexW(None, False, "DrayspoStudioRunning")
        except Exception:
            pass
    try:
        Studio().mainloop()
    except Exception:
        # Studio runs without a console window, so a crash at start-up is written down and shown.
        import traceback
        HOME.mkdir(parents=True, exist_ok=True)
        log = HOME / "studio-error.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(APP, f"Drayspo Studio couldn't start.\n\nDetails were saved to:\n{log}")
        except Exception:
            pass
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
