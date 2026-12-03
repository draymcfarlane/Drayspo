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
