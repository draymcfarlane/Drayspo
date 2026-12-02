"""Test doubles: a GitHub that keeps everything in dicts, and a helper that opens Studio on a draft."""
import copy
import json
from pathlib import Path

import pytest

# A fixed copy of the site's default content from before categories and Tools existed,
# so the tests don't change when the site's code does.
SITE_DEFAULT = json.loads((Path(__file__).resolve().parent / "fixtures" / "site-default-before-categories.json")
                          .read_text(encoding="utf-8"))


def site_default():
    return copy.deepcopy(SITE_DEFAULT)


class FakeGitHub:
    def __init__(self, files=None, tags=None, compare=None):
        self.files = files or {}          # (branch, path) -> json data or bytes
        self.puts = []                    # (branch, path) written, in order
        self.dispatched = []
        self.tags = tags or []
        self.compare = compare or []
        self.runs = []

    def verify_owner(self):
        return "draymcfarlane"

    def branch_exists(self, branch):
        return any(b == branch for b, _ in self.files)

    def get_json(self, branch, path):
        data = self.files.get((branch, path))
        return (copy.deepcopy(data), "sha-" + path) if data is not None else (None, None)

    def put_json(self, branch, path, data, sha, message):
        self.files[(branch, path)] = copy.deepcopy(data)
        self.puts.append((branch, path))
        return "sha-" + path

    def get_bytes(self, branch, path):
        data = self.files.get((branch, path))
        return (data, "sha") if isinstance(data, bytes) else (None, None)

    def put_bytes(self, branch, path, data, message):
        self.files[(branch, path)] = data
        self.puts.append((branch, path))

    def replace_branch(self, branch, files, message):
        for p, d in files.items():
            self.files[(branch, p)] = d

    def dispatch(self, workflow, ref):
        self.dispatched.append(workflow)

    def latest_run(self, workflow):
        return self.runs[-1] if self.runs else None

    def list_tags(self, prefix):
        return [t for t in self.tags if t.startswith(prefix)]

    def compare_files(self, base, head):
        return list(self.compare)


def all_widgets(w):
    out = [w]
    for child in w.winfo_children():
        out += all_widgets(child)
    return out


def texts_in(w):
    out = []
    for x in all_widgets(w):
        try:
            t = x.cget("text")
        except Exception:
            continue
        if t:
            out.append(str(t))
    return out


def open_studio(studio_home, draft=None, **kw):
    """Write `draft` as the local draft and open Studio without connecting."""
    import studio
    studio_home.mkdir(parents=True, exist_ok=True)
    if draft is not None:
        (studio_home / "draft.json").write_text(json.dumps(draft))
    try:
        app = studio.Studio(start_connect=False, **kw)
    except Exception as e:  # no display
        if "display" in str(e).lower():
            pytest.skip("needs a display (run under xvfb-run)")
        raise
    app.update()
    return app
