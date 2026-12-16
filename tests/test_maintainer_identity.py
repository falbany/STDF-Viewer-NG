"""The project names Florent Albany (falbany) as maintainer, crediting the
original author, Noon Chen (noonchen), below (design:
docs/superpowers/specs/2026-12-16-maintainer-identity-design.md)."""

import json
import tomllib
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


class FakePixmap:
    def setDevicePixelRatio(self, ratio):
        pass


class FakeIcon:
    def pixmap(self, width, height):
        return FakePixmap()


class FakeAboutBox:
    shown = None

    class ButtonRole:
        ResetRole = "ResetRole"
        ApplyRole = "ApplyRole"
        NoRole = "NoRole"

    def __init__(self, parent):
        self.title = ""
        self.text = ""
        self.informative = ""
        self.buttons = []

    def setWindowTitle(self, title):
        self.title = title

    def setTextFormat(self, fmt):
        pass

    def setText(self, text):
        self.text = text

    def setInformativeText(self, text):
        self.informative = text

    def addButton(self, label, role):
        button = object()
        self.buttons.append(label)
        return button

    def exec_(self):
        FakeAboutBox.shown = self

    def clickedButton(self):
        return None

    def close(self):
        pass

    def setIconPixmap(self, pixmap):
        pass


@pytest.fixture()
def about_box(main_window_module, monkeypatch):
    FakeAboutBox.shown = None
    monkeypatch.setattr(main_window_module, "QMessageBox", FakeAboutBox)
    monkeypatch.setattr(main_window_module, "getIcon", lambda name: FakeIcon())
    main_window_module.MyWindow.onAbout(types.SimpleNamespace(tr=lambda s: s))
    return FakeAboutBox.shown


class TestAboutBox:
    def test_names_the_maintainer_above_the_original_author(self, about_box):
        assert "STDF Viewer NG" in about_box.text
        assert "Version: V" in about_box.text
        assert "Maintainer: Florent Albany (falbany)" in about_box.text
        assert "Email: florent.albany@gmail.com" in about_box.text
        assert "Original author: Noon Chen (noonchen)" in about_box.text
        assert about_box.text.index("Maintainer:") < about_box.text.index("Original author:")

    def test_links_the_ng_repo_and_credits_upstream(self, about_box):
        assert "https://github.com/falbany/STDF-Viewer-NG" in about_box.informative
        assert "https://github.com/noonchen/STDF-Viewer" in about_box.informative
        assert "noonchen/STDF_Viewer" not in about_box.informative
        assert "Disclaimer:" in about_box.informative


class TestReadmeIdentity:
    @pytest.mark.parametrize("name", ["README.md", "README_CN.md"])
    def test_names_the_maintainer_and_credits_the_original_author(self, name):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "Florent Albany (falbany)" in text
        assert "florent.albany@gmail.com" in text
        assert "Noon Chen (noonchen)" in text
        assert text.index("Florent Albany (falbany)") < text.index("Noon Chen (noonchen)")
        assert "Devloped by Noon Chen" not in text
        assert "作者：Noon Chen <chennoon233@foxmail.com>" not in text

    @pytest.mark.parametrize("name", ["README.md", "README_CN.md"])
    def test_links_the_ng_issue_tracker_and_attributes_rust_stdf(self, name):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "https://github.com/falbany/STDF-Viewer-NG/issues" in text
        assert "I'm the author" not in text
        assert "我是作者" not in text
        assert "by Noon Chen" in text or "作者：Noon Chen" in text


class TestPackagingIdentity:
    def test_deb_control_names_the_maintainer(self):
        control = (ROOT / "build_tools/STDF-Viewer-emptyDEB/DEBIAN/control").read_text(encoding="utf-8")
        assert "Maintainer: Florent Albany <florent.albany@gmail.com>" in control
        assert "Noon Chen" not in control

    def test_pyproject_names_the_maintainer_and_keeps_author_metadata(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        assert project["maintainers"] == [
            {"name": "Florent Albany", "email": "florent.albany@gmail.com"}
        ]
        assert project["authors"][0] == {
            "name": "Florent ALBANY",
            "email": "florent.albany@gmail.com",
        }

    def test_cspell_allows_falbany(self):
        words = json.loads((ROOT / "cspell.json").read_text(encoding="utf-8"))["words"]
        assert "falbany" in words


class TestChangelog:
    def test_unreleased_records_the_maintainer_change(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [0.0.1]")[0]
        assert "Florent Albany (falbany)" in unreleased
        assert "original author" in unreleased
