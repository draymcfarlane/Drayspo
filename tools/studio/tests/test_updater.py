import hashlib
import io
import os
import shutil
import zipfile

import pytest

import updater as u


def rel(ver, assets=True, draft=False, pre=False, body=""):
    names = [f"DrayspoStudio-{ver}-win64.zip", f"DrayspoStudio-{ver}-win64.zip.sha256"] if assets else []
    return {"tag_name": f"studio-v{ver}", "draft": draft, "prerelease": pre, "body": body,
            "html_url": f"https://github.com/o/r/releases/tag/studio-v{ver}",
            "assets": [{"name": n, "browser_download_url": f"https://dl/{n}"} for n in names]}


def test_find_update_picks_newest_with_assets():
    releases = [rel("1.5", draft=True), rel("1.4", assets=False), rel("1.3", body="X"),
                rel("1.2", body="Y"), rel("1.0", body="Z"), {"tag_name": "site-v9.0", "assets": []}]
    up = u.find_update(releases, "1.1")
    assert up.version == "1.3"
    assert up.zip_url == "https://dl/DrayspoStudio-1.3-win64.zip"
    assert up.sha_url == "https://dl/DrayspoStudio-1.3-win64.zip.sha256"
    assert up.page_url.endswith("studio-v1.3")
    assert up.notes == {"1.3": "X", "1.2": "Y"}


def test_find_update_none_when_current():
    assert u.find_update([rel("1.0")], "1.0") is None


def test_find_update_ignores_old_three_number_releases():
    # studio-v1.1.0 and studio-v1.0.0 came before the switch to two numbers.
    assert u.find_update([rel("1.1.0"), rel("1.0.0")], "1.0") is None
    assert u.find_update([rel("1.1.0"), rel("1.1")], "1.0").version == "1.1"


class Stream:
    def __init__(self, chunks, length=None, fail_after=None):
        self.chunks, self.fail_after = chunks, fail_after
        self.headers = {"Content-Length": str(length if length is not None else sum(map(len, chunks)))}
        self.status_code = 200

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size=None):
        for i, c in enumerate(self.chunks):
            if self.fail_after is not None and i >= self.fail_after:
                raise ConnectionError("Connection reset")
            yield c

    def close(self):
        pass


class Session:
    def __init__(self, resp):
        self.resp = resp

    def get(self, url, stream=False, timeout=None, headers=None):
        return self.resp


def test_download_reports_progress(tmp_path):
    seen = []
    out = u.download(Session(Stream([b"ab", b"cd"])), "https://dl/x.zip", tmp_path / "x.zip", lambda d, t: seen.append((d, t)))
    assert out.read_bytes() == b"abcd"
    assert seen[-1] == (4, 4)


def test_download_interrupted_leaves_no_file(tmp_path):
    dest = tmp_path / "x.zip"
    with pytest.raises(u.UpdateError):
        u.download(Session(Stream([b"ab", b"cd"], fail_after=1)), "https://dl/x.zip", dest, lambda d, t: None)
    assert not dest.exists() and not (tmp_path / "x.zip.part").exists()


def test_download_short_read_rejected(tmp_path):
    with pytest.raises(u.UpdateError, match="incomplete"):
        u.download(Session(Stream([b"ab"], length=10)), "https://dl/x.zip", tmp_path / "x.zip", lambda d, t: None)
    assert not (tmp_path / "x.zip").exists()


def test_verify(tmp_path):
    f = tmp_path / "x.zip"
    f.write_bytes(b"hello")
    u.verify(f, hashlib.sha256(b"hello").hexdigest() + "  x.zip\n")
    with pytest.raises(u.UpdateError, match="didn't match"):
        u.verify(f, "0" * 64)


def make_zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)


def test_unpack_finds_exe_folder(tmp_path):
    z = tmp_path / "b.zip"
    make_zip(z, {"DrayspoStudio/DrayspoStudio.exe": b"exe", "DrayspoStudio/_internal/a.dll": b"dll"})
    root = u.unpack(z, tmp_path / "out")
    assert (root / "DrayspoStudio.exe").read_bytes() == b"exe"


def test_unpack_rejects_zip_slip(tmp_path):
    z = tmp_path / "evil.zip"
    make_zip(z, {"../../evil.txt": b"x", "DrayspoStudio.exe": b"e"})
    with pytest.raises(u.UpdateError):
        u.unpack(z, tmp_path / "out")
    assert not (tmp_path / "evil.txt").exists()


def build(dirpath, version):
    (dirpath / "_internal").mkdir(parents=True)
    (dirpath / "DrayspoStudio.exe").write_text(f"exe {version}")
    (dirpath / "_internal" / "VERSION").write_text(version)


def test_swap_in_keeps_previous(tmp_path):
    inst, new = tmp_path / "inst", tmp_path / "new"
    build(inst, "1.1.0")
    (inst / "install.json").write_text("{}")
    build(new, "1.2.0")
    u.swap_in(new, inst)
    assert (inst / "DrayspoStudio.exe").read_text() == "exe 1.2.0"
    assert (inst / "_previous" / "DrayspoStudio.exe").read_text() == "exe 1.1.0"
    assert (inst / "install.json").exists()
    assert u.can_roll_back(inst)


def test_swap_in_restores_on_failure(tmp_path, monkeypatch):
    inst, new = tmp_path / "inst", tmp_path / "new"
    build(inst, "1.1.0")
    build(new, "1.2.0")

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(shutil, "copytree", boom)
    with pytest.raises(u.UpdateError):
        u.swap_in(new, inst)
    assert (inst / "DrayspoStudio.exe").read_text() == "exe 1.1.0"
    assert (inst / "_internal" / "VERSION").read_text() == "1.1.0"


def test_roll_back_goes_through_finish_update(tmp_path):
    # The running build's files are locked on Windows, so a rollback is staged like an update.
    inst, new = tmp_path / "inst", tmp_path / "new"
    build(inst, "1.1.0")
    build(new, "1.2.0")
    u.swap_in(new, inst)
    staged = u.prepare_roll_back(inst)
    assert staged == inst / "_update" / "rollback"
    launched = []
    u.finish_update(staged, inst, None, launched.append)
    assert (inst / "DrayspoStudio.exe").read_text() == "exe 1.1.0"
    assert (inst / "_previous" / "DrayspoStudio.exe").read_text() == "exe 1.2.0"


def test_prepare_roll_back_without_previous(tmp_path):
    build(tmp_path / "inst", "1.1.0")
    with pytest.raises(u.UpdateError, match="no previous version"):
        u.prepare_roll_back(tmp_path / "inst")


def test_finish_update_launches_new_exe(tmp_path):
    inst, new = tmp_path / "inst", tmp_path / "inst" / "_update" / "1.2.0"
    build(inst, "1.1.0")
    build(new, "1.2.0")
    launched = []
    u.finish_update(new, inst, None, launched.append)
    assert launched == [inst / "DrayspoStudio.exe"]
    assert (inst / "DrayspoStudio.exe").read_text() == "exe 1.2.0"


def test_finish_update_failure_relaunches_old(tmp_path, monkeypatch):
    inst, new = tmp_path / "inst", tmp_path / "new"
    build(inst, "1.1.0")
    build(new, "1.2.0")
    monkeypatch.setattr(u, "swap_in", lambda *a: (_ for _ in ()).throw(u.UpdateError("nope")))
    launched = []
    u.finish_update(new, inst, None, launched.append)
    assert launched == [inst / "DrayspoStudio.exe"]
    assert os.environ.get("DRAYSPO_UPDATE_FAILED") == "1"
    monkeypatch.delenv("DRAYSPO_UPDATE_FAILED")


def test_cleanup_removes_update_folder(tmp_path):
    (tmp_path / "_update" / "1.2.0").mkdir(parents=True)
    u.cleanup(tmp_path)
    assert not (tmp_path / "_update").exists()


def test_swap_only_touches_studio_files(tmp_path, monkeypatch):
    # Review finding: if DrayspoStudio.exe is run from a folder with other files in it (say, the
    # Desktop), an update must not move them into _previous, where the next update deletes them.
    inst, new, newer = tmp_path / "inst", tmp_path / "new", tmp_path / "newer"
    build(inst, "1.1.0")
    (inst / "my-notes.txt").write_text("mine")
    (inst / "Photos").mkdir()
    build(new, "1.2.0")
    build(newer, "1.3.0")
    u.swap_in(new, inst)
    u.swap_in(newer, inst)
    assert (inst / "my-notes.txt").read_text() == "mine" and (inst / "Photos").is_dir()
    assert not (inst / "_previous" / "my-notes.txt").exists()

    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(shutil, "copytree", boom)
    with pytest.raises(u.UpdateError):
        u.swap_in(new, inst)
    assert (inst / "my-notes.txt").read_text() == "mine"
    assert (inst / "DrayspoStudio.exe").read_text() == "exe 1.3.0"
