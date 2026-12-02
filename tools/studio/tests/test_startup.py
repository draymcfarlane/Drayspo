import sys
import threading
import time
from pathlib import Path

import pytest

import updater
from fakes import FakeGitHub, site_default


def pump(app, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


class RecorderSplash:
    steps: list = []

    def __init__(self, root, version, frames_dir):
        RecorderSplash.steps = []

    def step(self, n, total, text):
        RecorderSplash.steps.append(text)

    def finish(self, then):
        then()

    def destroy(self):
        pass


@pytest.fixture
def token(monkeypatch):
    import studio
    monkeypatch.setattr(studio.keyring, "get_password", lambda *a: "tok")
    monkeypatch.setattr(studio.keyring, "set_password", lambda *a: None)


def test_startup_steps_in_order(studio_home, monkeypatch, token):
    import studio
    gh = FakeGitHub(files={("main", "src/config/default.json"): site_default()})
    monkeypatch.setattr(studio, "GitHub", lambda *a: gh)
    monkeypatch.setattr(studio, "Splash", RecorderSplash)
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: [])
    app = studio.Studio(start_connect=True, startup_timeout=5)
    try:
        assert pump(app, lambda: app.revealed and len(RecorderSplash.steps) == 5)
        assert RecorderSplash.steps == ["Loading your settings and draft", "Connecting to GitHub",
                                        "Getting the latest content", "Checking for updates", "Building the editor"]
        assert app.gh is gh and not app.offline
        assert app.bottom_update_lbl.cget("text") == "Studio is up to date."
    finally:
        app.destroy()


def test_startup_offline_finishes(studio_home, monkeypatch, token):
    import studio
    never = threading.Event()

    class Hanging(FakeGitHub):
        def verify_owner(self):
            never.wait(30)
            return "draymcfarlane"
    monkeypatch.setattr(studio, "GitHub", lambda *a: Hanging())
    t0 = time.time()
    app = studio.Studio(start_connect=True, startup_timeout=1.0)
    try:
        assert pump(app, lambda: app.revealed, timeout=4)
        assert time.time() - t0 < 4
        assert app.offline is True
        assert pump(app, lambda: "offline" in app.banner.cget("text").lower(), timeout=2)
        assert app.state() == "normal"
    finally:
        never.set()
        app.destroy()


def test_splash_loads_frames(studio_home):
    import studio
    import paths
    from splash import Splash
    app = studio.Studio(start_connect=False)
    try:
        sp = Splash(app, "1.1.0", paths.resource("assets", "splash"))
        app.update()
        assert len(sp.frames) >= 12
        sp.step(2, 5, "Connecting to GitHub")
        assert sp.status_text() == "Connecting to GitHub…"
        assert sp.count_text() == "2 of 5"
        done = []
        sp.finish(lambda: done.append(True))
        assert pump(app, lambda: done, timeout=4)
    finally:
        app.destroy()


def test_self_test_exits_zero():
    import studio
    assert studio.main(["--self-test"]) == 0


def test_finish_update_argv_dispatches(monkeypatch, tmp_path):
    import studio
    calls = []
    monkeypatch.setattr(updater, "finish_update", lambda new, inst, pid, launch: calls.append((new, inst, pid)))
    assert studio.main(["--finish-update", str(tmp_path), "--wait-pid", "1"]) == 0
    assert calls == [(Path(sys.executable).resolve().parent, tmp_path, 1)]


def test_callbacks_scheduled_after_splash_always_run(studio_home):
    # Regression: the splash used to destroy itself inside its own after() callback; tkinter then
    # deleted a reused command name, so a callback scheduled in `then` (the main window's fade-in)
    # could silently never run and Studio stayed invisible.
    import studio
    import paths
    from splash import Splash
    app = studio.Studio(start_connect=False)
    try:
        for i in range(20):
            sp = Splash(app, "1.1.0", paths.resource("assets", "splash"))
            sp.t0 -= 5  # skip the minimum display time
            ran = []
            sp.finish(lambda: app.after(5, lambda: ran.append(True)))
            assert pump(app, lambda: ran, timeout=2), f"callback lost on round {i}"
    finally:
        app.destroy()


def test_new_section_prompt_waits_for_the_window(studio_home, monkeypatch, token):
    # Review finding: the "your site has a new section" dialog was opened while the main window
    # was still hidden behind the splash; on Windows that dialog is invisible and Studio hangs.
    import copy
    import json
    import categories
    import studio
    site = site_default()
    site["layout"]["sectionOrder"].insert(5, "tools")
    site["layout"]["categories"] = copy.deepcopy(categories.DEFAULT_CATEGORIES)
    draft = site_default()
    studio_home.mkdir(parents=True, exist_ok=True)
    (studio_home / "draft.json").write_text(json.dumps(draft))
    gh = FakeGitHub(files={("main", "src/config/default.json"): site, ("content", "content/draft.json"): draft,
                           ("content", "content/live.json"): draft})
    monkeypatch.setattr(studio, "GitHub", lambda *a: gh)
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: [])
    seen = []

    def ask(self, sid, cats, default):
        seen.append((sid, self.revealed))
        return True, default
    monkeypatch.setattr(studio.Studio, "_ask_new_section", ask)
    app = studio.Studio(start_connect=True, startup_timeout=5)
    try:
        assert pump(app, lambda: seen, timeout=6)
        assert seen == [("tools", True)]
        assert pump(app, lambda: ("Work", "Tools") in app.sidebar_rows(), timeout=2)
    finally:
        app.destroy()


def test_window_fits_a_small_screen(studio_home, monkeypatch):
    import studio
    monkeypatch.setattr(studio.Studio, "winfo_screenwidth", lambda self: 1366)
    monkeypatch.setattr(studio.Studio, "winfo_screenheight", lambda self: 768)
    app = studio.Studio(start_connect=False)
    try:
        app.update()
        size = app.geometry().split("+")[0]
        w, h = (int(x) for x in size.split("x"))
        assert w <= 1366 and h <= 768
        mw, mh = app.minsize()
        assert mw <= 1366 and mh <= 768
    finally:
        app.destroy()
