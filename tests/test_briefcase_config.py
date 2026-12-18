"""Briefcase configuration of the native installers (NG#4).

Every value pinned here was verified against the Briefcase 0.4.x source; see the
comments next to ``[tool.briefcase]`` in pyproject.toml.
"""

import importlib.util
import re
import runpy
import sys
import tomllib
import types
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
CONFIG = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
BRIEFCASE = CONFIG["tool"]["briefcase"]
APP_NAME = "stdf_viewer"
APP = BRIEFCASE["app"][APP_NAME]
ICON = ROOT / APP["icon"]

# the PNG sizes Briefcase's Linux template asks for
PNG_SIZES = (16, 32, 64, 128, 256, 512)
BMP_SIZES = {"installer_background": (493, 312), "installer_banner": (493, 58)}
# the zones WiX draws its own text on, which must stay white
WHITE_ZONES = {"installer_background": (170, 0, 493, 312), "installer_banner": (0, 0, 425, 58)}


def _bmp(role: str) -> Image.Image:
    return Image.open((ROOT / APP["windows"][role]).with_suffix(".bmp"))


def _darkest(image: Image.Image, box: tuple[int, int, int, int]) -> int:
    """The darkest channel value of a region of an RGB image."""
    return min(low for low, _ in image.crop(box).getextrema())


class TestTheVersionStaysTheTag:
    def test_briefcase_is_told_nothing_it_can_derive(self):
        for key in ("version", "author", "author_email"):
            assert key not in BRIEFCASE
        assert CONFIG["project"]["dynamic"] == ["version"]

    def test_the_project_supplies_what_briefcase_reads(self):
        assert CONFIG["project"]["authors"][0]["name"]
        assert "hatch-vcs" in CONFIG["build-system"]["requires"]


class TestIdentity:
    def test_project(self):
        assert BRIEFCASE["project_name"] == "STDF-Viewer-NG"
        assert BRIEFCASE["bundle"] == "org.stdfviewer.ng"
        assert BRIEFCASE["url"] == "https://github.com/falbany/STDF-Viewer-NG"

    def test_license_is_an_spdx_expression_with_its_file(self):
        # Briefcase 0.4.8 refuses a configuration without a PEP 639 license
        assert BRIEFCASE["license"] == "GPL-3.0-or-later"
        assert BRIEFCASE["license-files"] == ["LICENSE"]
        assert (ROOT / "LICENSE").is_file()

    def test_the_app_is_named_apart_from_upstream(self):
        assert APP["formal_name"] == "STDF Viewer NG"
        assert APP["description"]
        assert APP["long_description"].strip()  # the deb backend builds nothing without it


class TestWhatIsPackaged:
    def test_sources_keep_the_layout_the_app_reads(self):
        # copied by leaf name: the package Briefcase insists on, the root script,
        # then deps/ and fonts/ next to them
        assert APP["sources"] == ["stdf_viewer", "STDF-Viewer.py", "deps", "fonts"]
        for source in APP["sources"]:
            assert (ROOT / source).exists(), source
        # Briefcase refuses sources whose last path part is not the app name, and duplicates
        leaves = [source.rsplit("/", 1)[-1] for source in APP["sources"]]
        assert len(leaves) == len(set(leaves)) and leaves.count(APP_NAME) == 1

    def test_what_the_wheel_leaves_out_is_pruned_from_the_bundle(self):
        # Briefcase 0.4.x has no `exclude` key: pruning is a glob run on the bundle
        wheel_excludes = CONFIG["tool"]["hatch"]["build"]["targets"]["wheel"]["exclude"]
        assert APP["cleanup_paths"] == [f"**/app/{path}" for path in wheel_excludes]
        for path in wheel_excludes:
            assert (ROOT / path).is_dir(), path

    def test_the_dependencies_are_the_project_s(self):
        # [project].dependencies are prepended to the app's requires by Briefcase
        assert "requires" not in APP
        assert "rust_stdf_helper" in CONFIG["project"]["dependencies"]

    def test_the_wheel_of_the_compiled_extension_is_found(self):
        assert APP["requirement_installer_args"] == ["--find-links", "./packaging/wheels"]
        # a relative argument is resolved against the project only where the path exists
        assert (ROOT / "packaging" / "wheels").is_dir()


class TestPlatforms:
    def test_macos_is_built_natively_not_universally(self):
        assert APP["universal_build"] is False

    def test_std_and_stdf_files_open_with_the_app(self):
        # the singular `document_type` table is the one Briefcase 0.4.x binds
        assert set(APP["document_type"]) == {"std", "stdf"}
        assert "document_types" not in APP
        for extension, document in APP["document_type"].items():
            assert document["extension"] == extension and extension.isalnum()
            assert document["description"]
            assert document["url"].startswith("https://")
            assert document["icon"] == APP["icon"]

    def test_linux_declares_what_qt_loads_from_the_system(self):
        requires = APP["linux"]["system_runtime_requires"]
        assert requires == sorted(set(requires))
        assert {
            "libgl1", "libfontconfig1", "libglib2.0-0", "libgssapi-krb5-2", "libxkbcommon-x11-0"
        } <= set(requires)

    def test_the_linux_package_has_a_changelog_to_ship(self):
        # the system backend refuses to build without a file of one of these names
        # next to pyproject.toml, and ships it as the package's changelog
        names = ("CHANGELOG", "HISTORY", "NEWS", "RELEASES")
        found = [name + suffix for name in names for suffix in ("", ".md", ".rst", ".txt") if (ROOT / (name + suffix)).is_file()]
        assert found == ["CHANGELOG.md"]
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        assert text.startswith("# Changelog")
        assert re.search(r"^## \[\d+\.\d+\.\d+\] - \d{4}-\d{2}-\d{2}$", text, re.MULTILINE)


class TestIcons:
    def test_the_upstream_icons_are_present_for_macos_and_windows(self):
        # Briefcase takes the file of each platform's suffix, with no conversion
        for suffix in (".icns", ".ico"):
            icon = ICON.with_suffix(suffix)
            assert icon.is_file() and icon.stat().st_size > 0, suffix

    def test_the_png_sizes_the_linux_package_installs(self):
        for name, size in [("stdf_viewer.png", 512)] + [
            (f"stdf_viewer-{size}.png", size) for size in PNG_SIZES
        ]:
            with Image.open(ICON.with_name(name)) as image:
                assert image.size == (size, size), name


class TestWindowsInstaller:
    def test_the_scope_is_asked_at_install_time(self):
        windows = APP["windows"]
        assert "system_installer" not in windows  # unset: per-user or per-machine
        assert windows["create_desktop_shortcut"] is True

    def test_the_gui_app_puts_nothing_on_path(self):
        assert "install_option" not in APP["windows"]

    def test_the_last_page_launches_the_app_and_links_to_the_project(self):
        windows = APP["windows"]
        assert windows["installer_completion_launch_app"] is True
        for key in ("installer_completion_text", "uninstaller_completion_text"):
            assert "STDF Viewer NG" in windows[key]
        assert [(link["title"], link["url"]) for link in windows["installer_completion_urls"]] == [
            ("Documentation", "https://github.com/falbany/STDF-Viewer-NG#readme"),
            ("Releases", "https://github.com/falbany/STDF-Viewer-NG/releases"),
        ]

    @pytest.mark.parametrize("role", sorted(BMP_SIZES))
    def test_the_art_is_what_wix_expects(self, role):
        image = _bmp(role)
        assert (image.format, image.mode, image.size) == ("BMP", "RGB", BMP_SIZES[role])

    @pytest.mark.parametrize("role", sorted(WHITE_ZONES))
    def test_wix_draws_its_text_over_white(self, role):
        assert _darkest(_bmp(role).convert("RGB"), WHITE_ZONES[role]) >= 250

    @pytest.mark.parametrize("role, point", [
        ("installer_background", (10, 10)), ("installer_banner", (490, 28)),
    ])
    def test_the_brand_sits_where_wix_draws_nothing(self, role, point):
        red, green, blue = _bmp(role).convert("RGB").getpixel(point)
        assert blue > red > green  # violet


def test_briefcase_is_a_development_dependency():
    assert "briefcase>=0.4.8" in CONFIG["dependency-groups"]["dev"]


def test_the_start_point_of_a_briefcase_app_runs_the_app(monkeypatch):
    """The stub of a packaged app and ``briefcase dev`` run ``stdf_viewer`` as __main__."""
    calls = []
    # the package is imported, then its __main__ is executed as __main__
    loader = types.SimpleNamespace(
        create_module=lambda spec: None,
        exec_module=lambda module: setattr(module, "run", lambda: calls.append("run")),
    )
    fakeSpec = lambda name, script: importlib.util.spec_from_loader(name, loader)
    monkeypatch.setattr(importlib.util, "spec_from_file_location", fakeSpec)
    monkeypatch.setattr(sys, "argv", ["stdf_viewer"])
    runpy.run_module("stdf_viewer", run_name="__main__")
    assert calls == ["run"]
