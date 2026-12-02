import datetime as dt
import time

import pytest

from fakes import FakeGitHub, open_studio, site_default


def pump(app, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def app(studio_home):
    a = open_studio(studio_home, site_default())
    a.watch_delays = (0.05, 0.05)
    yield a
    a.destroy()


def open_dialog(app, gh):
    app.gh = gh
    app.publish()
    assert pump(app, lambda: getattr(app, "publish_dialog", None) is not None)
    return app.publish_dialog


def test_publish_suggests_minor_when_code_changed(app):
    d = open_dialog(app, FakeGitHub(tags=["site-v1.0.0"], compare=["src/x.tsx"]))
    assert d.version_var.get() == "1.1.0"
    assert d.reason_lbl.cget("text") == "The site's code changed since v1.0.0"
    assert d.publish_btn.cget("text") == "Publish v1.1.0"


def test_publish_suggests_first_release(app):
    d = open_dialog(app, FakeGitHub())
    assert d.version_var.get() == "1.0.0"
    assert d.reason_lbl.cget("text") == "First release"


def test_publish_rejects_lower_version(app):
    gh = FakeGitHub(tags=["site-v1.0.0"])
    d = open_dialog(app, gh)
    d.version_var.set("0.9.0")
    d.confirm()
    app.update()
    assert "greater than" in d.error_lbl.cget("text")
    assert d.winfo_exists()
    assert ("content", "content/live.json") not in gh.puts


def test_publish_writes_release_to_live(app):
    gh = FakeGitHub(tags=["site-v1.0.0"], compare=["public/resume.pdf"])
    d = open_dialog(app, gh)
    assert d.version_var.get() == "1.0.1"
    d.notes.insert("1.0", "New tools section")
    d.confirm()
    assert pump(app, lambda: ("content", "content/live.json") in gh.puts)
    live = gh.files[("content", "content/live.json")]
    assert live["release"] == {"version": "1.0.1", "date": dt.date.today().isoformat(), "notes": "New tools section"}
    assert app.draft["release"]["version"] == "1.0.1"
    assert gh.dispatched == ["publish.yml"]


def test_publish_follows_run_to_released(app):
    gh = FakeGitHub()
    d = open_dialog(app, gh)
    gh.runs.append({"status": "completed", "conclusion": "success", "html_url": "https://x",
                    "created_at": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=5)).isoformat()})
    d.confirm()
    assert pump(app, lambda: any("Released v1.0.0" in t["detail"] for t in app.tasks), timeout=8)
