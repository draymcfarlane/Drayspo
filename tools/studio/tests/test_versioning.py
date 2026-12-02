import pytest

import paths
import versioning as v


def test_parse_accepts_leading_v():
    assert v.parse("v1.2.3") == (1, 2, 3)
    assert v.parse("1.2.3") == (1, 2, 3)


@pytest.mark.parametrize("bad", ["1.2", "abc", "1.2.3.4", "", "1.x.3"])
def test_parse_rejects_non_semver(bad):
    with pytest.raises(ValueError):
        v.parse(bad)


def test_is_newer_compares_numerically():
    assert v.is_newer("1.10.0", "1.9.9")
    assert not v.is_newer("1.2.3", "1.2.3")


def test_bump():
    assert v.bump("1.2.3", "minor") == "1.3.0"
    assert v.bump("1.2.3", "patch") == "1.2.4"
    assert v.bump("1.2.3", "major") == "2.0.0"


def test_latest_ignores_other_prefixes_and_bad_tags():
    assert v.latest(["site-v1.0.0", "site-v1.2.0", "studio-v9.0.0", "site-vX"], "site-v") == "1.2.0"
    assert v.latest([], "site-v") is None


def test_suggest_first_release():
    assert v.suggest_site_version(None, []) == ("1.0.0", "First release")


def test_suggest_patch_when_only_content_changed():
    ver, reason = v.suggest_site_version("1.2.3", ["tools/studio/x.py", "public/media/a.png", "public/resume.pdf"])
    assert ver == "1.2.4"
    assert reason == "Only content changed since v1.2.3"


def test_suggest_minor_when_code_changed():
    assert v.suggest_site_version("1.2.3", ["src/components/SideNav.tsx"]) == ("1.3.0", "The site's code changed since v1.2.3")


def test_validate_new():
    assert "greater than" in v.validate_new("1.2.3", "1.2.3")
    assert "x.y.z" in v.validate_new("abc", None)
    assert v.validate_new("1.0.0", None) is None
    assert v.validate_new("1.3.0", "1.2.3") is None


def test_changelog_sections():
    md = "# Changelog\n\n## 1.1.0 — 2026-12-02\nA\n\n## 1.0.0 — 2026-11-08\nB\n"
    assert v.changelog_sections(md) == {"1.1.0": "A", "1.0.0": "B"}


def test_whats_new_orders_newest_first_with_from_prefix():
    notes = {"1.2.0": "X", "1.1.1": "Y", "1.0.0": "Z"}
    assert v.whats_new(notes, "1.1.0") == "X\n\nFrom v1.1.1: Y"


def test_data_dir_follows_env(studio_home):
    assert paths.data_dir() == studio_home


def test_read_version(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: tmp_path)
    assert paths.read_version() == "0.0.0"
    (tmp_path / "VERSION").write_text("1.1.0\n")
    assert paths.read_version() == "1.1.0"


def test_source_mode_has_no_install_dir():
    assert paths.FROZEN is False
    assert paths.install_dir() is None


def test_extend_path_adds_bun_and_winget_dirs(tmp_path, monkeypatch):
    # The exe isn't started by start-studio.bat any more, so Studio adds Bun's folder itself (Preview needs it).
    bun = tmp_path / ".bun" / "bin"
    bun.mkdir(parents=True)
    links = tmp_path / "Local" / "Microsoft" / "WinGet" / "Links"
    links.mkdir(parents=True)
    monkeypatch.setenv("PATH", "/usr/bin")
    paths.extend_path(home=tmp_path, localappdata=str(tmp_path / "Local"))
    parts = paths.os.environ["PATH"].split(paths.os.pathsep)
    assert parts[:2] == [str(bun), str(links)] and parts[-1] == "/usr/bin"
    paths.extend_path(home=tmp_path, localappdata=str(tmp_path / "Local"))
    assert paths.os.environ["PATH"].split(paths.os.pathsep).count(str(bun)) == 1
