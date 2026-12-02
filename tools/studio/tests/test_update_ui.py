import time

import pytest

import paths
import updater
import versioning
from fakes import open_studio, site_default, texts_in


def pump(app, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        app.update()
        if cond():
            return True
        time.sleep(0.02)
    return False


def release(ver, body):
    names = [updater.asset_name(ver), updater.asset_name(ver) + ".sha256"]
    return {"tag_name": f"studio-v{ver}", "draft": False, "prerelease": False, "body": body,
            "html_url": f"https://github.com/draymcfarlane/Drayspo/releases/tag/studio-v{ver}",
            "assets": [{"name": n, "browser_download_url": f"https://dl/{n}"} for n in names]}


RELEASES = [release("1.2.0", "Tools tab notes."), release("1.1.1", "Faster preview.")]


@pytest.fixture
def app(studio_home, monkeypatch):
    import studio
    monkeypatch.setattr(studio, "STUDIO_VERSION", "1.1.0")
    a = open_studio(studio_home, site_default())
    yield a
    a.destroy()


def test_dialog_copy(app):
    from update_ui import UpdateDialog
    up = updater.find_update(RELEASES, "1.1.0")
    d = UpdateDialog(app, "1.1.0", up, on_update=lambda: None, on_later=lambda: None)
    app.update()
    texts = texts_in(d)
    assert "A new version is ready" in texts
    assert "Version 1.2.0 is out. You have version 1.1.0." in texts
    assert "What's new" in texts
    assert d.notes_text() == versioning.whats_new(up.notes, "1.1.0") == "Tools tab notes.\n\nFrom v1.1.1: Faster preview."
    assert {"UPDATE NOW", "Later", "Release page"} <= set(texts)
    d.destroy()


def test_check_updates_shows_card_and_bottom_label(app, monkeypatch):
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: RELEASES)
    app.check_updates()
    assert pump(app, lambda: app.available_update is not None)
    assert app.available_update.version == "1.2.0"
    assert app.bottom_update_lbl.cget("text") == "Version 1.2.0 is available."
    card = texts_in(app.update_card)
    assert "Update available" in card and "v1.2.0 is ready to install" in card
    assert app.update_dialog is not None and app.update_dialog.winfo_exists()


def test_later_does_not_reopen_for_same_version(app, monkeypatch):
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: RELEASES)
    app.check_updates()
    assert pump(app, lambda: app.update_dialog is not None)
    app.update_dialog.later()
    app.update()
    app.check_updates()
    assert pump(app, lambda: app.bottom_update_lbl.cget("text") == "Version 1.2.0 is available.")
    time.sleep(0.1)
    app.update()
    assert app.update_dialog is None


def test_check_updates_manual_up_to_date(app, monkeypatch):
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: [])
    app.check_updates(manual=True)
    assert pump(app, lambda: app.bottom_update_lbl.cget("text") == "Studio is up to date.")
    assert app.available_update is None


def test_update_flow_progress_and_failure(app, monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: RELEASES)
    monkeypatch.setattr(paths, "FROZEN", True)
    monkeypatch.setattr(paths, "install_dir", lambda: tmp_path)
    seen = []

    def fake_download(session, url, dest, progress):
        for done in (0, 50, 100):
            progress(done, 100)
            seen.append(done)
        raise updater.UpdateError("Checksum mismatch")
    monkeypatch.setattr(updater, "download", fake_download)
    finished = []
    monkeypatch.setattr(updater, "start_finish", lambda *a: finished.append(a))
    app.check_updates()
    assert pump(app, lambda: app.update_dialog is not None)
    app.update_dialog.update_now()
    assert pump(app, lambda: app.update_dialog.failed)
    assert seen == [0, 50, 100]
    assert "Checksum mismatch" in app.update_dialog.status_lbl.cget("text")
    assert app.update_dialog.update_btn.cget("text") == "Try again"
    assert finished == []
    assert any("Checksum mismatch" in e[2] for e in app.errors)


def test_source_mode_does_not_swap(app, monkeypatch):
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: RELEASES)
    monkeypatch.setattr(paths, "FROZEN", False)
    called = []
    monkeypatch.setattr(updater, "download", lambda *a, **k: called.append(a))
    app.check_updates()
    assert pump(app, lambda: app.update_dialog is not None)
    app.update_dialog.update_now()
    app.update()
    assert called == []
    assert app.update_dialog.status_lbl.cget("text") == \
        "You're running Studio from source. Use git pull in the Drayspo folder to update."


def test_update_failed_flag_reported_at_start(studio_home, monkeypatch):
    monkeypatch.setenv("DRAYSPO_UPDATE_FAILED", "1")
    a = open_studio(studio_home, site_default())
    try:
        assert any("The update couldn't be installed" in e[2] for e in a.errors)
    finally:
        a.destroy()


def test_update_waits_while_studio_is_busy(app, monkeypatch, tmp_path):
    # Review finding: UPDATE NOW closes Studio; doing that in the middle of a Publish could leave it half done.
    monkeypatch.setattr(updater, "fetch_releases", lambda *a, **k: RELEASES)
    monkeypatch.setattr(paths, "FROZEN", True)
    monkeypatch.setattr(paths, "install_dir", lambda: tmp_path)
    called = []
    monkeypatch.setattr(updater, "download", lambda *a, **k: called.append(a))
    app.check_updates()
    assert pump(app, lambda: app.update_dialog is not None)
    app.busy = True
    app.update_dialog.update_now()
    app.update()
    assert called == []
    assert "still working" in app.update_dialog.status_lbl.cget("text")
