"""The resume's download name: same rule as the site's resumeFileName(), and the Resume tab field that sets it."""
import io
import json

import pytest
from pypdf import PdfWriter

import resume_pdf
from fakes import open_studio, site_default


@pytest.mark.parametrize("name, custom, expected", [
    ("Dray McFarlane", "", "Dray-McFarlane-Resume.pdf"),
    ("Dray McFarlane", None, "Dray-McFarlane-Resume.pdf"),
    ("Deonaundray O'Brien", "", "Deonaundray-OBrien-Resume.pdf"),
    ("!!!", "", "Resume-Resume.pdf"),
    ("Dray McFarlane", "Dray McFarlane CV", "Dray McFarlane CV.pdf"),
    ("Dray McFarlane", "resume.PDF", "resume.PDF"),
    ("Dray McFarlane", "a/b:c?*", "abc.pdf"),
    ("Dray McFarlane", "  My   Resume. ", "My Resume.pdf"),
    ("Dray McFarlane", "   ", "Dray-McFarlane-Resume.pdf"),
    ("Dray McFarlane", ".pdf", "Dray-McFarlane-Resume.pdf"),
    ("Dray McFarlane", 'a\\b"c<d>e|f\u0000\u001f\u007f', "abcdef.pdf"),
    ("Dray McFarlane", "My\t\nResume", "MyResume.pdf"),
    ("Dray McFarlane", "My\u00a0\u00a0Resume", "My Resume.pdf"),
    ("Dray McFarlane", "...   ", "Dray-McFarlane-Resume.pdf"),
    ("Dray McFarlane", "..pdf", "..pdf"),
])
def test_download_name_matches_the_site(name, custom, expected):
    assert resume_pdf.download_name(name, custom) == expected


def blank_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    w.write(out)
    return out.getvalue()


def open_with_resume(studio_home, draft):
    studio_home.mkdir(parents=True, exist_ok=True)
    (studio_home / "resume-draft.pdf").write_bytes(blank_pdf())
    app = open_studio(studio_home, draft)
    app.show_tab("Resume")
    app.update()
    return app


@pytest.fixture
def app(studio_home):
    a = open_with_resume(studio_home, site_default())
    yield a
    a.destroy()


def saved_draft(studio_home) -> dict:
    return json.loads((studio_home / "draft.json").read_text(encoding="utf-8"))


def test_typing_a_download_name_saves_it_in_the_draft(app, studio_home):
    app.resume_name_var.set("Dray McFarlane CV")
    app.update()
    assert app.draft["content"]["resumeFileName"] == "Dray McFarlane CV"
    assert saved_draft(studio_home)["content"]["resumeFileName"] == "Dray McFarlane CV"
    assert "Downloads as: Dray McFarlane CV.pdf" in app.resume_info.cget("text")


def test_clearing_the_download_name_goes_back_to_the_default(app, studio_home):
    app.resume_name_var.set("Dray McFarlane CV")
    app.resume_name_var.set("   ")
    app.update()
    assert "resumeFileName" not in app.draft["content"]
    assert "resumeFileName" not in saved_draft(studio_home)["content"]
    assert "Downloads as: Dray-McFarlane-Resume.pdf" in app.resume_info.cget("text")


def test_resume_tab_shows_the_saved_download_name(studio_home):
    draft = site_default()
    draft["content"]["resumeFileName"] = "Saved Name"
    a = open_with_resume(studio_home, draft)
    try:
        assert a.resume_name_var.get() == "Saved Name"
        assert "Downloads as: Saved Name.pdf" in a.resume_info.cget("text")
    finally:
        a.destroy()
