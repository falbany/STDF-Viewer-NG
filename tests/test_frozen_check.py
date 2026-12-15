"""scripts.frozen_check — the guards a build leg runs on its packaged app (NG#3, NG#4)."""

import os
import sys
import time

import pytest

from scripts import frozen_check

LISTING = (
    " 1, 17, 1023, 'PIL'\n"
    " 0, 1040, 6536, 'PIL.Image'\n"
    " 0, 7576, 10272, 'deps.exporter.generator'\n"
    " 3, 90, 511, 'pyi_rth_pkgutil'\n"
    " lib-dynload/_sqlite3.cpython-313-x86_64-linux-gnu.so\n"
)
COMPLETE = "".join(f" 0, 1, 2, '{name}'\n" for name in frozen_check.REQUIRED_MODULES)


def _sleeper(code: str) -> list[str]:
    return [sys.executable, "-c", code]


class TestMissingModules:
    def test_missing_modules_names_what_is_absent(self):
        assert frozen_check.missingModules(LISTING, ("PIL.Image", "deps.temperature")) == ("deps.temperature",)

    def test_nothing_missing(self):
        assert frozen_check.missingModules(LISTING, ("PIL.Image", "deps.exporter.generator")) == ()

    def test_a_mere_package_entry_does_not_count(self):
        assert frozen_check.missingModules(" 1, 17, 1023, 'deps'\n", ("deps.temperature",)) == ("deps.temperature",)

    def test_a_complete_listing_has_nothing_missing(self):
        assert frozen_check.missingModules(COMPLETE) == ()


class TestModuleNames:
    def test_quoted_names_are_modules_and_bare_paths_are_not(self):
        names = frozen_check.moduleNames(LISTING)
        assert {"PIL", "PIL.Image", "deps.exporter.generator", "pyi_rth_pkgutil"} <= names
        assert not any("lib-dynload" in name for name in names)


class TestStartOnce:
    def test_an_app_that_stays_up_passes_and_is_stopped(self, tmp_path):
        pid_file = tmp_path / "pid"
        code = f"import os, time, pathlib; pathlib.Path({str(pid_file)!r}).write_text(str(os.getpid())); time.sleep(60)"
        frozen_check.startOnce(_sleeper(code), seconds=0.5)
        pid = int(pid_file.read_text())
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.1)
        pytest.fail("the app was left running")

    def test_an_app_that_exits_early_fails_with_code_and_output(self):
        with pytest.raises(frozen_check.FrozenCheckError) as raised:
            frozen_check.startOnce(_sleeper("import sys; print('boom'); sys.exit(3)"), seconds=0.5)
        message = str(raised.value)
        assert "3" in message and "boom" in message

    def test_a_missing_executable_fails_clearly(self, tmp_path):
        with pytest.raises(frozen_check.FrozenCheckError, match="nope"):
            frozen_check.startOnce([str(tmp_path / "nope")], seconds=0.5)

    def test_the_app_runs_with_the_offscreen_qt_platform(self, tmp_path):
        seen = tmp_path / "env.txt"
        code = f"import os, time, pathlib; pathlib.Path({str(seen)!r}).write_text(os.environ.get('QT_QPA_PLATFORM', '')); time.sleep(60)"
        frozen_check.startOnce(_sleeper(code), seconds=0.5)
        assert seen.read_text() == "offscreen"


class TestFindBundle:
    def test_the_app_and_its_packages_are_found_wherever_the_template_put_them(self, tmp_path):
        holder = tmp_path / "build/stdf_viewer/macos/app/STDF Viewer NG.app/Contents/Resources"
        (holder / "app").mkdir(parents=True)
        (holder / "app_packages").mkdir()
        found = frozen_check.findBundle(tmp_path / "build")
        assert found == (holder / "app", holder / "app_packages")

    def test_nothing_under_the_directory_is_an_error(self, tmp_path):
        with pytest.raises(frozen_check.FrozenCheckError, match="found none"):
            frozen_check.findBundle(tmp_path)

    def test_two_bundles_are_an_error(self, tmp_path):
        for name in ("first", "second"):
            (tmp_path / name / "app").mkdir(parents=True)
            (tmp_path / name / "app_packages").mkdir()
        with pytest.raises(frozen_check.FrozenCheckError, match="found 2"):
            frozen_check.findBundle(tmp_path)

    def test_packages_without_the_app_sources_beside_them_do_not_count(self, tmp_path):
        (tmp_path / "elsewhere" / "app_packages").mkdir(parents=True)
        with pytest.raises(frozen_check.FrozenCheckError, match="found none"):
            frozen_check.findBundle(tmp_path)

    def test_a_relative_directory_gives_absolute_paths(self, tmp_path, monkeypatch):
        # CI names "build": what the modules load from is compared with these
        monkeypatch.chdir(tmp_path)
        (tmp_path / "build" / "x" / "app").mkdir(parents=True)
        (tmp_path / "build" / "x" / "app_packages").mkdir()
        appDir, appPackagesDir = frozen_check.findBundle("build")
        assert (appDir, appPackagesDir) == (tmp_path / "build/x/app", tmp_path / "build/x/app_packages")
        assert appDir.is_absolute()


class TestBundledModuleFailures:
    def _bundle(self, tmp_path):
        """A bundle holding a version module and a package called numpy."""
        sources = tmp_path / "app" / "deps"
        packages = tmp_path / "app_packages" / "numpy"
        sources.mkdir(parents=True)
        packages.mkdir(parents=True)
        (sources / "__init__.py").write_text("")
        (sources / "_version.py").write_text("__version__ = '1.2.3'\n")
        (packages / "__init__.py").write_text("")
        return tmp_path / "app", tmp_path / "app_packages"

    def test_what_the_bundle_holds_imports_from_it(self, tmp_path):
        assert frozen_check.bundledModuleFailures(*self._bundle(tmp_path), ("deps._version", "numpy")) == {}

    def test_a_module_that_is_not_in_the_bundle_is_reported_with_why(self, tmp_path):
        failures = frozen_check.bundledModuleFailures(*self._bundle(tmp_path), ("deps._version", "nope"))
        assert set(failures) == {"nope"} and "ModuleNotFoundError" in failures["nope"]

    def test_the_standard_library_does_not_count_as_bundled(self, tmp_path):
        failures = frozen_check.bundledModuleFailures(*self._bundle(tmp_path), ("os",))
        assert set(failures) == {"os"} and failures["os"].startswith("loaded from ")

    def test_the_environment_that_runs_the_check_lends_it_nothing(self, tmp_path):
        # pytest is installed in that environment; the bundle must not borrow it
        failures = frozen_check.bundledModuleFailures(*self._bundle(tmp_path), ("pytest",))
        assert "ModuleNotFoundError" in failures["pytest"]

    def test_the_checkout_the_check_runs_from_lends_it_nothing_either(self, tmp_path, monkeypatch):
        # without -P, the current directory comes first: run from the sources, `deps`
        # would be found there instead of in the bundle
        app, packages = self._bundle(tmp_path)
        checkout = tmp_path / "checkout"
        (checkout / "deps").mkdir(parents=True)
        (checkout / "deps" / "__init__.py").write_text("")
        (checkout / "deps" / "_version.py").write_text("__version__ = '0.0.0'\n")
        monkeypatch.chdir(checkout)
        assert frozen_check.bundledModuleFailures(app, packages, ("deps._version", "numpy")) == {}
        assert not list(tmp_path.rglob("__pycache__"))  # and the bundle is left as it was

    def test_the_names_cover_the_compiled_extension_and_the_entry_point(self):
        assert set(frozen_check.REQUIRED_MODULES) < set(frozen_check.BUNDLE_MODULES)
        assert {"rust_stdf_helper", "stdf_viewer", "numpy", "PyQt5.QtCore"} <= set(frozen_check.BUNDLE_MODULES)


class TestCommandLine:
    def test_modules_passes_when_everything_is_inside(self, capsys, monkeypatch):
        monkeypatch.setattr(frozen_check, "frozenModuleListing", lambda executable: COMPLETE)
        assert frozen_check.main(["modules", "dist/app"]) == 0
        assert "6 modules found inside dist/app" in capsys.readouterr().out

    def test_modules_fails_and_names_the_missing_ones(self, capsys, monkeypatch):
        monkeypatch.setattr(frozen_check, "frozenModuleListing", lambda executable: " 1, 17, 1023, 'PIL'\n")
        assert frozen_check.main(["modules", "dist/app"]) == 1
        out = capsys.readouterr().out
        assert out.startswith("::error::") and "deps._version" in out

    def test_bundle_passes_when_everything_imports_and_nothing_pruned_remains(self, tmp_path, capsys, monkeypatch):
        for name in ("app", "app_packages"):
            (tmp_path / name).mkdir()
        monkeypatch.setattr(frozen_check, "bundledModuleFailures", lambda appDir, appPackagesDir: {})
        assert frozen_check.main(["bundle", str(tmp_path)]) == 0
        assert f"{len(frozen_check.BUNDLE_MODULES)} modules import from {tmp_path / 'app_packages'}" in capsys.readouterr().out

    def test_bundle_names_what_does_not_import_and_what_should_have_been_removed(self, tmp_path, capsys, monkeypatch):
        for name in ("app", "app_packages", "app/deps/cystdf"):
            (tmp_path / name).mkdir(parents=True)
        monkeypatch.setattr(frozen_check, "bundledModuleFailures", lambda appDir, appPackagesDir: {"numpy": "ImportError: nope"})
        assert frozen_check.main(["bundle", str(tmp_path)]) == 1
        out = capsys.readouterr().out
        assert "::error::module does not import from the bundle: numpy (ImportError: nope)" in out
        assert "::error::shipped although cleanup_paths must remove it: app/deps/cystdf" in out

    def test_bundle_without_a_bundle_says_so(self, tmp_path, capsys):
        assert frozen_check.main(["bundle", str(tmp_path)]) == 1
        assert "::error::expected one Briefcase bundle" in capsys.readouterr().out

    def test_unknown_command_fails_with_usage(self, capsys):
        assert frozen_check.main([]) == 2
        assert frozen_check.main(["bundle"]) == 2
        assert "usage" in capsys.readouterr().out
