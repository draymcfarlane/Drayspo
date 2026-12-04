"""Guards for the GitHub workflows Studio relies on."""
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")
WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"


def steps(job: str) -> list[str]:
    doc = yaml.safe_load((WORKFLOWS / "publish.yml").read_text(encoding="utf-8"))
    return [s.get("name") or s.get("uses", "") for s in doc["jobs"][job]["steps"]]


def test_site_tests_run_before_published_content_replaces_the_defaults():
    # Regression (v1.0.1 publish failed): the site's unit tests read src/config/default.json as the
    # site's own defaults. Publishing copies your live.json over it, so the tests must run first.
    names = steps("build")
    assert names.index("Test") < names.index("Apply published content")
    assert names.index("Apply published content") < names.index("Build")


STUDIO = Path(__file__).resolve().parents[1]


def release_steps() -> dict[str, str]:
    doc = yaml.safe_load((WORKFLOWS / "release-studio.yml").read_text(encoding="utf-8"))
    return {s.get("name") or s.get("uses", ""): s.get("run", "") for s in doc["jobs"]["build"]["steps"]}


def test_publish_accepts_two_number_versions_only():
    text = (WORKFLOWS / "publish.yml").read_text(encoding="utf-8")
    assert "^[0-9]+\\.[0-9]+$" in text
    assert "^[0-9]+\\.[0-9]+\\.[0-9]+$" not in text


def test_release_reads_a_two_number_version_and_builds_the_setup_exe():
    runs = release_steps()
    assert "^\\d+\\.\\d+$" in runs["Read the version"]
    assert "iscc" in runs["Build the setup exe"].lower()
    assert "DrayspoStudio-$v-setup.exe" in runs["Create the release"]
    assert "DrayspoStudio-$v-win64.zip" in runs["Create the release"]  # Studio's own updater still uses the zip


def test_installer_is_per_user_and_installs_where_the_updater_looks():
    iss = (STUDIO / "installer" / "studio.iss").read_text(encoding="utf-8")
    for needle in ("PrivilegesRequired=lowest", "AppMutex=DrayspoStudioRunning",
                   r"DefaultDirName={localappdata}\Programs\Drayspo Studio", "Git.Git", "Oven-sh.Bun",
                   "--scope user", "postinstall"):
        assert needle in iss, needle
    assert ".drayspo-studio" not in iss  # uninstalling never touches your settings and drafts


def test_bat_installer_is_gone():
    assert not (STUDIO / "install-studio.bat").exists()
    assert not (STUDIO / "install-studio.ps1").exists()


def test_studio_holds_the_mutex_the_installer_checks():
    assert "DrayspoStudioRunning" in (STUDIO / "studio.py").read_text(encoding="utf-8")


def workflow(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))


def triggers(doc: dict) -> dict:
    # YAML 1.1 reads the bare key `on` as True.
    return doc.get("on", doc.get(True)) or {}


def test_sync_from_lovable_can_be_run_by_publish():
    on = triggers(workflow("sync-upstream.yml"))
    assert "workflow_call" in on
    assert "workflow_dispatch" in on and "schedule" in on


def test_publish_syncs_lovable_code_before_building():
    # Regression (site v1.0): Publish built main before Lovable's approved design had been synced.
    jobs = workflow("publish.yml")["jobs"]
    sync = jobs["sync"]
    assert sync["uses"] == "./.github/workflows/sync-upstream.yml"
    assert sync["permissions"]["contents"] == "write"
    assert sync["secrets"] == "inherit"
    assert jobs["build"]["needs"] == "sync"
    assert "!cancelled()" in jobs["build"]["if"]


def test_a_failed_sync_still_publishes_content_from_main():
    jobs = workflow("publish.yml")["jobs"]
    assert "Warn when the site code couldn't be synced" in steps("build")
    warn = next(s for s in jobs["build"]["steps"] if s.get("name") == "Warn when the site code couldn't be synced")
    assert "needs.sync.result" in warn["if"]
    # A failed ancestor would otherwise skip these jobs through the implicit success() check.
    assert "!cancelled()" in jobs["deploy"]["if"] and "needs.build.result == 'success'" in jobs["deploy"]["if"]
    assert "!cancelled()" in jobs["release"]["if"] and "needs.deploy.result == 'success'" in jobs["release"]["if"]
    assert "needs.build.outputs.version != ''" in jobs["release"]["if"]
