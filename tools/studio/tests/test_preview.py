"""Preview draft shows the site code that's on GitHub now, even when a preview is already running."""
import subprocess

import pytest

import studio
from test_ui_tools import app, pump  # noqa: F401  (the app fixture opens Studio on a draft)


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def commit(repo, text):
    (repo / "page.txt").write_text(text)
    git("add", ".", cwd=repo)
    git("commit", "-q", "-m", text, cwd=repo)


@pytest.fixture
def origin(tmp_path):
    repo = tmp_path / "origin"
    repo.mkdir()
    git("init", "-q", "-b", "main", cwd=repo)
    git("config", "user.email", "test@example.com", cwd=repo)
    git("config", "user.name", "Test", cwd=repo)
    commit(repo, "v1")
    return repo


@pytest.fixture
def preview(origin, studio_home, monkeypatch):
    studio.configure_paths(studio_home)
    p = studio.Preview({**studio.DEFAULT_SETTINGS, "site_repo_url": origin.as_uri()}, lambda msg: None)
    monkeypatch.setattr(p, "install_deps", lambda: None)
    return p


class RunningProc:
    pid = 0

    def poll(self):
        return None


def test_sync_code_says_whether_the_site_code_changed(preview, origin):
    assert preview.sync_code() is True          # first copy
    assert preview.sync_code() is False         # nothing new
    commit(origin, "v2")
    assert preview.sync_code() is True
    assert (studio.SITE_DIR / "page.txt").read_text() == "v2"


def test_a_running_preview_restarts_when_new_code_arrives(preview, origin, monkeypatch):
    preview.sync_code()
    preview.proc = RunningProc()
    stopped = []
    monkeypatch.setattr(preview, "stop", lambda: stopped.append(True))
    assert preview.refresh_code() is False and stopped == []
    commit(origin, "v2")
    assert preview.refresh_code() is True and stopped == [True]


def test_preview_draft_refreshes_the_code_even_while_a_preview_runs(app, monkeypatch):
    # Regression (2026-12-04): after Sync from dev, Preview draft kept serving the old code
    # because it only fetched code when no preview was running.
    calls = []

    class FakePreview:
        url = "http://127.0.0.1:4321/"
        running = True
        check_tools = staticmethod(lambda: None)
        refresh_code = staticmethod(lambda: calls.append("refresh") or True)
        sync_code = staticmethod(lambda: calls.append("sync") or True)
        write_content = staticmethod(lambda data: calls.append("content") or "ok")
        start = staticmethod(lambda: calls.append("start"))

    app.preview = FakePreview()
    monkeypatch.setattr(studio.webbrowser, "open", lambda url: None)
    app.open_preview()
    assert pump(app, lambda: "start" in calls)
    assert calls[0] == "refresh" and calls.index("refresh") < calls.index("content") < calls.index("start")


def test_restart_waits_until_the_old_preview_lets_go_of_its_port(preview, origin, monkeypatch):
    preview.sync_code()
    preview.proc = RunningProc()
    monkeypatch.setattr(preview, "stop", lambda: setattr(preview, "proc", None))
    answers = iter([200, 200])
    probes = []

    def get(url, timeout):
        probes.append(url)
        code = next(answers, None)
        if code is None:
            raise studio.requests.ConnectionError("refused")
        return type("R", (), {"status_code": code})()

    monkeypatch.setattr(studio.requests, "get", get)
    monkeypatch.setattr(studio.time, "sleep", lambda s: None)
    commit(origin, "v2")
    assert preview.refresh_code() is True
    assert len(probes) == 3  # answered twice, then refused: the port is free
