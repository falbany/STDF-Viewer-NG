"""What a release promises (NG#3): the installers the build names are the ones the release
job accepts, a release installer is named after its tag, and the procedure keeps both ways
of re-running a Mac leg that got no machine. NG#4 adds the Briefcase installers next to the
PyInstaller ones, and that they never hold a release back."""

import os
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / ".github" / "workflows" / "build.yml"
BRIEFCASE = ROOT / ".github" / "workflows" / "briefcase.yml"
RELEASE = ROOT / ".github" / "workflows" / "release.yml"
PROCEDURE = ROOT / "docs" / "ng" / "RELEASING.md"
# each leg: the runner's OS, what uname prints there, the installer before it is named,
# and the end of its name (design C12)
LEGS = [
    ("macOS", "arm64", "build_tools/STDF-Viewer-macos.dmg", "macOS-arm64.dmg"),
    ("macOS", "x86_64", "build_tools/STDF-Viewer-macos.dmg", "macOS-intel.dmg"),
    ("Linux", "x86_64", "build_tools/STDF-Viewer-emptyDEB.deb", "ubuntu.deb"),
    ("Windows", "x86_64", "STDF_Viewer_win.zip", "win10.zip"),
]
LEG_NAMES = ["macOS-arm64", "macOS-intel", "ubuntu", "win10"]
# NG#4: the same for the Briefcase legs, named after a tag without "64bit"
BRIEFCASE_LEGS = [
    ("macOS", "arm64", "dist/STDF Viewer NG-0.0.1.dmg", "macos-arm64.dmg"),
    ("macOS", "x86_64", "dist/STDF Viewer NG-0.0.1.dmg", "macos-x86_64.dmg"),
    ("Linux", "x86_64", "dist/stdf_viewer-0.0.1.deb", "linux-amd64.deb"),
    ("Windows", "x86_64", "dist/STDF Viewer NG-0.0.1.msi", "windows-x64.msi"),
]
BRIEFCASE_NAMES = ["macos-arm64", "macos-x86_64", "linux", "windows"]


def _shellBlock(path: Path, starts: str, ends: str) -> str:
    """The lines of a workflow file, from the one starting with ``starts`` to the one ``ends``."""
    lines = path.read_text(encoding="utf-8").splitlines()
    first = next(i for i, line in enumerate(lines) if line.strip().startswith(starts))
    last = next(i for i in range(first, len(lines)) if lines[i].strip() == ends)
    return textwrap.dedent("\n".join(lines[first:last + 1])) + "\n"


def _run(script: str, cwd: Path, **environment: str) -> subprocess.CompletedProcess[str]:
    """Run ``script`` the way GitHub runs the shell steps of a workflow."""
    return subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", script],
        cwd=cwd, env={**os.environ, **environment}, check=False, capture_output=True, text=True,
    )


def _namedInstaller(
    work: Path, runner_os: str, machine: str, installer: str, workflow: Path = BUILD, **names: str
) -> str:
    """The name the "Name the installer" step of ``workflow`` gives one leg's installer."""
    (work / installer).parent.mkdir(parents=True, exist_ok=True)
    (work / installer).write_bytes(b"installer")
    fake_bin = work / "bin"
    fake_bin.mkdir(exist_ok=True)
    (fake_bin / "uname").write_text(f'#!/bin/sh\necho "{machine}"\n')
    (fake_bin / "uname").chmod(0o755)
    result = _run(
        _shellBlock(workflow, "mkdir -p upload", "ls -la upload"),
        work,
        PATH=f"{fake_bin}{os.pathsep}{os.environ['PATH']}",
        RUNNER_OS=runner_os,
        **names,
    )
    assert result.returncode == 0, result.stderr
    (produced,) = (work / "upload").iterdir()
    return produced.name


def _releaseJob(dist: Path) -> subprocess.CompletedProcess[str]:
    """The release job's check of the four PyInstaller installers, in the folder it downloads them to."""
    return _run(_shellBlock(RELEASE, "for suffix in", "done"), dist)


BRIEFCASE_CHECK_END = '[ "$level" = "warning" ] || [ "$missing" = 0 ] || exit 1'


def _briefcaseCheck(dist: Path, result: str) -> subprocess.CompletedProcess[str]:
    """The release job's check of the four Briefcase installers, for the outcome of that build."""
    return _run(_shellBlock(RELEASE, "level=warning", BRIEFCASE_CHECK_END), dist, BRIEFCASE_RESULT=result)


class TestTheInstallersAReleaseGets:
    def test_the_four_installers_of_a_tag_build_pass_the_release_job(self, tmp_path):
        dist = tmp_path / "dist"
        dist.mkdir()
        for runner_os, machine, installer, _ in LEGS:
            name = _namedInstaller(tmp_path / f"leg-{runner_os}-{machine}", runner_os, machine, installer,
                                   APP_VERSION="0.0.1", RELEASE_NAME="v0.0.1")
            (dist / name).write_bytes(b"installer")
        result = _releaseJob(dist)
        assert result.returncode == 0, result.stdout
        assert "::error" not in result.stdout

    @pytest.mark.parametrize("runner_os, machine, installer, suffix", LEGS, ids=LEG_NAMES)
    def test_a_release_installer_is_named_after_its_tag(self, tmp_path, runner_os, machine, installer, suffix):
        name = _namedInstaller(tmp_path, runner_os, machine, installer, APP_VERSION="0.0.1", RELEASE_NAME="v0.0.1")
        assert name == f"STDF-Viewer-v0.0.1-64bit-{suffix}"

    @pytest.mark.parametrize("runner_os, machine, installer", [leg[:3] for leg in LEGS], ids=LEG_NAMES)
    def test_any_other_build_is_named_after_the_derived_version(self, tmp_path, runner_os, machine, installer):
        version = "0.0.0.dev721+g1a2b3c4"
        name = _namedInstaller(tmp_path, runner_os, machine, installer, APP_VERSION=version, RELEASE_NAME="")
        assert name.startswith(f"STDF-Viewer-{version}-64bit-")


class TestTheBriefcaseInstallers:
    @pytest.mark.parametrize("runner_os, machine, installer, suffix", BRIEFCASE_LEGS, ids=BRIEFCASE_NAMES)
    def test_a_release_installer_is_named_after_its_tag(self, tmp_path, runner_os, machine, installer, suffix):
        name = _namedInstaller(tmp_path, runner_os, machine, installer, workflow=BRIEFCASE,
                               APP_VERSION="0.0.1", RELEASE_NAME="v0.0.1")
        assert name == f"STDF-Viewer-v0.0.1-{suffix}"

    @pytest.mark.parametrize("runner_os, machine, installer, suffix", BRIEFCASE_LEGS,
                             ids=BRIEFCASE_NAMES)
    def test_any_other_build_is_named_after_the_derived_version(self, tmp_path, runner_os, machine, installer,
                                                                suffix):
        version = "0.0.0.dev721+g1a2b3c4"
        name = _namedInstaller(tmp_path, runner_os, machine, installer, workflow=BRIEFCASE,
                               APP_VERSION=version, RELEASE_NAME="")
        assert name == f"STDF-Viewer-{version}-{suffix}"

    def test_the_four_installers_of_a_tag_build_pass_the_release_job(self, tmp_path):
        dist = tmp_path / "dist"
        dist.mkdir()
        for runner_os, machine, installer, _ in BRIEFCASE_LEGS:
            name = _namedInstaller(tmp_path / f"leg-{runner_os}-{machine}", runner_os, machine, installer,
                                   workflow=BRIEFCASE, APP_VERSION="0.0.1", RELEASE_NAME="v0.0.1")
            (dist / name).write_bytes(b"installer")
        result = _briefcaseCheck(dist, "success")
        assert result.returncode == 0, result.stdout
        assert "::error" not in result.stdout

    def test_a_missing_one_fails_the_release_when_the_build_succeeded(self, tmp_path):
        dist = tmp_path / "dist"
        dist.mkdir()
        for runner_os, machine, installer, _ in BRIEFCASE_LEGS[1:]:
            name = _namedInstaller(tmp_path / f"leg-{runner_os}-{machine}", runner_os, machine, installer,
                                   workflow=BRIEFCASE, APP_VERSION="0.0.1", RELEASE_NAME="v0.0.1")
            (dist / name).write_bytes(b"installer")
        result = _briefcaseCheck(dist, "success")
        assert result.returncode == 1
        assert result.stdout == "::error::no Briefcase installer for macos-arm64.dmg\n"

    def test_the_pyinstaller_names_cannot_stand_in_for_them(self, tmp_path):
        """The check looks for the Briefcase names; a legacy installer has "64bit" in the way."""
        dist = tmp_path / "dist"
        dist.mkdir()
        for runner_os, machine, installer, _ in LEGS:
            name = _namedInstaller(tmp_path / f"leg-{runner_os}-{machine}", runner_os, machine, installer,
                                   APP_VERSION="0.0.1", RELEASE_NAME="v0.0.1")
            (dist / name).write_bytes(b"installer")
        result = _briefcaseCheck(dist, "success")
        assert result.returncode == 1
        assert result.stdout.count("::error::no Briefcase installer") == 4

    def test_a_failed_build_is_a_warning_while_the_pyinstaller_installers_are_the_fallback(self, tmp_path):
        dist = tmp_path / "dist"
        dist.mkdir()
        result = _briefcaseCheck(dist, "failure")
        assert result.returncode == 0, result.stdout
        assert result.stdout.count("::warning::no Briefcase installer") == 4
        assert "::error" not in result.stdout


def test_the_release_workflow_hands_its_tag_to_both_builds():
    release = RELEASE.read_text(encoding="utf-8")
    assert release.count("release-name: ${{ github.ref_name }}") == 2
    for workflow in (BUILD, BRIEFCASE):
        text = workflow.read_text(encoding="utf-8")
        assert "release-name:" in text
        assert text.count("RELEASE_NAME: ${{ inputs.release-name }}") == 2


def test_the_briefcase_legs_never_hold_the_release_back():
    """The draft is prepared whatever the outcome of the Briefcase legs."""
    release = RELEASE.read_text(encoding="utf-8")
    assert "uses: ./.github/workflows/briefcase.yml" in release
    assert "needs: [build, briefcase]" in release
    assert "if: ${{ !cancelled() && needs.build.result == 'success' }}" in release
    assert "pattern: STDF_Viewer_*" in release  # both families: STDF_Viewer_<os> and STDF_Viewer_Briefcase_<os>


# The keys GitHub accepts on a job that calls a workflow. Any other one gets the
# whole file rejected ("Unexpected value 'continue-on-error'", NG#4), and a tag
# then starts no release at all.
KEYS_OF_A_WORKFLOW_CALL = {
    "name", "needs", "if", "uses", "with", "secrets", "permissions", "concurrency", "strategy",
}


def _workflowCalls(path: Path) -> dict[str, set[str]]:
    """The keys of each job of the workflow ``path`` that calls another workflow, by name."""
    keys: dict[str, set[str]] = {}
    job = None
    for line in path.read_text(encoding="utf-8").splitlines():
        content = line.strip()
        if not content or content.startswith("#"):
            continue
        if line.startswith("  ") and not line.startswith("   ") and content.endswith(":"):
            job = content[:-1]  # a job: two spaces in
            keys[job] = set()
        elif job is not None and line.startswith("    ") and not line.startswith("     "):
            keys[job].add(content.split(":", 1)[0])
    return {name: found for name, found in keys.items() if "uses" in found}


@pytest.mark.parametrize("workflow, callers", [
    (RELEASE, {"quality", "build", "briefcase"}),
    (BUILD, set()),
    (BRIEFCASE, set()),
], ids=["release", "build", "briefcase"])
def test_a_job_that_calls_a_workflow_carries_only_what_github_accepts(workflow, callers):
    calls = _workflowCalls(workflow)
    assert set(calls) == callers
    for name, found in calls.items():
        assert found <= KEYS_OF_A_WORKFLOW_CALL, f"{name} carries {sorted(found - KEYS_OF_A_WORKFLOW_CALL)}"


def test_a_pull_request_dry_runs_the_windows_leg_alone():
    """One leg on a pull request, the Windows one as in ProFiles; all four otherwise."""
    matrix = next(
        line for line in BRIEFCASE.read_text(encoding="utf-8").splitlines() if line.strip().startswith("os:")
    )
    assert "github.event_name == 'pull_request' && fromJSON('[\"windows-2022\"]')" in matrix
    assert 'fromJSON(\'["windows-2022", "ubuntu-26.04", "macos-15", "macos-15-intel"]\')' in matrix


class TestTheVersionOfAReleaseBuild:
    @pytest.mark.parametrize("workflow", [BUILD, BRIEFCASE], ids=["pyinstaller", "briefcase"])
    @pytest.mark.parametrize("version, release_name, accepted", [
        ("0.0.1", "v0.0.1", True),
        ("0.0.2.dev0+g1a2b3c4", "v0.0.1", False),
        ("0.0.0.dev721+g1a2b3c4", "", True),
    ], ids=["the tag", "the next version", "not a release"])
    def test_a_release_build_must_derive_its_tag(self, tmp_path, workflow, version, release_name, accepted):
        """The check at the end of "Read the application version", for one derived version."""
        script = f"app_version='{version}'\n" + _shellBlock(workflow, "release_version=", "fi")
        result = _run(script, tmp_path, RELEASE_NAME=release_name)
        assert (result.returncode == 0) is accepted
        assert ("::error::" in result.stdout) is not accepted


class TestTheReleasingProcedure:
    def test_it_keeps_both_ways_to_rerun_a_mac_leg_that_got_no_machine(self):
        procedure = PROCEDURE.read_text(encoding="utf-8")
        assert "`gh run rerun <id> --failed`" in procedure
        assert "gh run rerun <id>`" in procedure

    def test_it_asks_to_try_the_native_installers_before_they_ship(self):
        procedure = PROCEDURE.read_text(encoding="utf-8")
        for text in (
            "the PyInstaller installers, the fallback",
            "the native installers, built with Briefcase",
            "open a real `.stdf` file and export a workbook",
            "remove the family that is not shipped",
        ):
            assert text in procedure
