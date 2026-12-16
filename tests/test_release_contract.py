"""What a release promises (NG#4): Briefcase is the only installer family, the three
installers a tag builds are the ones the release job accepts, every active job runs on
an `-latest` image, and the PyInstaller workflow is parked rather than deleted."""

import hashlib
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"
RELEASE = WORKFLOWS / "release.yml"
WINDOWS_DRY_RUN = WORKFLOWS / "build-windows.yml"
PARKED = WORKFLOWS / "build.yml.disabled"
PROCEDURE = ROOT / "docs" / "ng" / "RELEASING.md"

# each release leg: its job name, the installer Briefcase leaves in dist, and the end of
# the name the release job expects
LEGS = [
    ("windows", "dist/STDF Viewer NG-0.0.1.msi", "windows-x64.msi"),
    ("macos", "dist/STDF Viewer NG-0.0.1.dmg", "macos-arm64.dmg"),
    ("linux", "dist/stdf_viewer-0.0.1.deb", "linux-amd64.deb"),
]
SUFFIXES = [leg[2] for leg in LEGS]
LATEST_RUNNERS = {"ubuntu-latest", "windows-latest", "macos-latest"}
ACTIVE_WORKFLOWS = [CI, RELEASE, WINDOWS_DRY_RUN]
CHECK_END = '[ "$missing" -eq 0 ] || exit 1'


def _jobText(path: Path, name: str) -> str:
    """The lines of one job of ``path``, after its header up to the next job."""
    lines = path.read_text(encoding="utf-8").splitlines()
    first = lines.index(f"  {name}:") + 1
    end = next(
        (i for i in range(first, len(lines)) if re.match(r"^  [A-Za-z_][\w-]*:$", lines[i])),
        len(lines),
    )
    return "\n".join(lines[first:end])


def _shellBlock(text: str, starts: str, ends: str) -> str:
    """The lines of ``text``, from the one starting with ``starts`` to the one ``ends``."""
    lines = text.splitlines()
    first = next(i for i, line in enumerate(lines) if line.strip().startswith(starts))
    last = next(i for i in range(first, len(lines)) if lines[i].strip() == ends)
    return textwrap.dedent("\n".join(lines[first:last + 1])) + "\n"


def _bash() -> str:
    """Git Bash when Git is installed, since other bashes on Windows may lack coreutils."""
    git = shutil.which("git")
    if git:
        git_bash = Path(git).resolve().parent.parent / "bin" / "bash.exe"
        if git_bash.is_file():
            return str(git_bash)
    return shutil.which("bash") or "bash"


def _run(script: str, cwd: Path, **environment: str) -> subprocess.CompletedProcess[str]:
    """Run ``script`` the way GitHub runs the shell steps of a workflow."""
    return subprocess.run(
        [_bash(), "-e", "-o", "pipefail", "-c", script],
        cwd=cwd, env={**os.environ, **environment}, check=False, capture_output=True, text=True,
    )


def _namedReleaseInstaller(
    work: Path, job: str, installer: str, release_name: str = "v0.0.1"
) -> str:
    """The name the "Name the installer" step of ``job`` gives its installer."""
    target = work / installer
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"installer")
    result = _run(
        _shellBlock(_jobText(RELEASE, job), "mkdir -p upload", "ls -la upload"),
        work,
        RELEASE_NAME=release_name,
    )
    assert result.returncode == 0, result.stderr
    (produced,) = (work / "upload").iterdir()
    return produced.name


def _releaseCheck(
    workspace: Path, release_name: str = "v0.0.1"
) -> subprocess.CompletedProcess[str]:
    """The release job's check of the three installers and its checksum step."""
    return _run(
        _shellBlock(_jobText(RELEASE, "release"), "cd dist", "cat checksums.txt"),
        workspace,
        RELEASE_NAME=release_name,
    )


class TestTheInstallersAReleaseGets:
    @pytest.mark.parametrize("job, installer, suffix", LEGS)
    def test_a_release_installer_is_named_after_its_tag(self, tmp_path, job, installer, suffix):
        name = _namedReleaseInstaller(tmp_path, job, installer)
        assert name == f"STDF-Viewer-v0.0.1-{suffix}"

    def test_the_three_installers_of_a_tag_build_pass_the_release_job(self, tmp_path):
        workspace = tmp_path / "workspace"
        dist = workspace / "dist"
        dist.mkdir(parents=True)
        for suffix in SUFFIXES:
            (dist / f"STDF-Viewer-v0.0.1-{suffix}").write_bytes(b"installer")
        result = _releaseCheck(workspace)
        assert result.returncode == 0, result.stdout
        assert "::error" not in result.stdout
        checksums = {}
        for line in (dist / "checksums.txt").read_text(encoding="utf-8").splitlines():
            digest, name = line.split(maxsplit=1)
            checksums[name.lstrip("*")] = digest
        assert checksums == {
            f"STDF-Viewer-v0.0.1-{suffix}": hashlib.sha256(b"installer").hexdigest()
            for suffix in SUFFIXES
        }

    @pytest.mark.parametrize("missing", SUFFIXES)
    def test_a_missing_installer_fails_the_release(self, tmp_path, missing):
        workspace = tmp_path / "workspace"
        dist = workspace / "dist"
        dist.mkdir(parents=True)
        for suffix in SUFFIXES:
            if suffix != missing:
                (dist / f"STDF-Viewer-v0.0.1-{suffix}").write_bytes(b"installer")
        result = _releaseCheck(workspace)
        assert result.returncode == 1
        assert result.stdout == f"::error::missing installer: STDF-Viewer-v0.0.1-{missing}\n"
        assert not (dist / "checksums.txt").exists()

    def test_the_pyinstaller_names_cannot_stand_in_for_them(self, tmp_path):
        """The check looks for the three Briefcase names; the parked family has "64bit" in the way."""
        workspace = tmp_path / "workspace"
        dist = workspace / "dist"
        dist.mkdir(parents=True)
        for name in (
            "STDF-Viewer-v0.0.1-64bit-macOS-arm64.dmg",
            "STDF-Viewer-v0.0.1-64bit-ubuntu.deb",
            "STDF-Viewer-v0.0.1-64bit-win10.zip",
        ):
            (dist / name).write_bytes(b"installer")
        result = _releaseCheck(workspace)
        assert result.returncode == 1
        assert result.stdout.count("::error::missing installer: ") == 3
        assert not (dist / "checksums.txt").exists()


class TestTheWorkflows:
    def test_only_the_three_active_workflows_remain(self):
        active = {
            path.name
            for path in WORKFLOWS.iterdir()
            if path.is_file() and path.suffix in {".yml", ".yaml"}
        }
        assert active == {"ci.yml", "release.yml", "build-windows.yml"}

    def test_the_pyinstaller_workflow_is_parked_not_deleted(self):
        assert PARKED.is_file()
        assert "pyinstaller" in PARKED.read_text(encoding="utf-8").lower()
        assert not (WORKFLOWS / "briefcase.yml").exists()
        for path in ACTIVE_WORKFLOWS:
            assert "pyinstaller" not in path.read_text(encoding="utf-8").lower(), path.name

    def test_every_active_job_runs_on_a_latest_image(self):
        runners = set()
        for path in ACTIVE_WORKFLOWS:
            text = path.read_text(encoding="utf-8")
            found = {
                line.split("runs-on:", 1)[1].split("#", 1)[0].strip()
                for line in text.splitlines()
                if line.strip().startswith("runs-on:")
            }
            assert found, path.name
            runners.update(found)
            assert "intel" not in text.lower(), path.name
            assert "x86_64" not in text, path.name
        assert runners <= LATEST_RUNNERS

    def test_the_release_workflow_is_tag_triggered_and_drafts(self):
        release = RELEASE.read_text(encoding="utf-8")
        assert 'tags: ["v*"]' in release
        assert "needs: [windows, macos, linux]" in release
        assert "draft: true" in release
        assert "fail_on_unmatched_files: true" in release
        assert "pattern: STDF_Viewer_*" in release
        assert "warning" not in release
        assert "continue-on-error" not in release

    def test_the_linux_smoke_test_uses_the_runners_ubuntu_version(self):
        linux = _jobText(RELEASE, "linux")
        assert ". /etc/os-release" in linux
        assert 'docker run --rm -v "$PWD/dist:/dist:ro" "ubuntu:$distro"' in linux
        assert "/dist/*.deb" in linux

    def test_the_windows_dry_run_builds_and_smoke_runs_the_msi_on_a_pr(self):
        text = WINDOWS_DRY_RUN.read_text(encoding="utf-8")
        assert "pull_request:" in text
        assert "paths:" in text
        assert "workflow_dispatch:" in text
        assert "briefcase package windows -p msi --no-input --adhoc-sign" in text
        assert "msiexec.exe" in text
        assert "scripts/frozen_check.py start" in text
        assert "name: STDF-Viewer-windows-msi" in text

    def test_the_windows_dry_run_names_the_installer_after_the_derived_version(self, tmp_path):
        version = "0.0.2.dev15+gedc464e41"
        target = tmp_path / "dist" / "STDF Viewer NG-0.0.1.msi"
        target.parent.mkdir()
        target.write_bytes(b"installer")
        result = _run(
            _shellBlock(_jobText(WINDOWS_DRY_RUN, "build"), "mkdir -p upload", "ls -la upload"),
            tmp_path,
            APP_VERSION=version,
        )
        assert result.returncode == 0, result.stderr
        (produced,) = (tmp_path / "upload").iterdir()
        assert produced.name == f"STDF-Viewer-{version}-windows-x64.msi"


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


def test_only_the_release_calls_the_quality_workflow():
    assert "workflow_call:" in CI.read_text(encoding="utf-8")
    calls = _workflowCalls(RELEASE)
    assert set(calls) == {"quality"}
    assert _workflowCalls(CI) == {}
    assert _workflowCalls(WINDOWS_DRY_RUN) == {}
    for name, keys in calls.items():
        assert keys <= KEYS_OF_A_WORKFLOW_CALL, f"{name} carries {sorted(keys - KEYS_OF_A_WORKFLOW_CALL)}"


class TestTheVersionOfAReleaseBuild:
    @pytest.mark.parametrize("job", ["windows", "macos", "linux"])
    def test_a_release_build_reads_its_version_before_it_packages(self, job):
        text = _jobText(RELEASE, job)
        assert text.index("name: Read the application version") < text.index("name: Package the ")

    @pytest.mark.parametrize("job", ["windows", "macos", "linux"])
    @pytest.mark.parametrize("version, accepted", [
        ("0.0.1", True),
        ("0.0.2.dev0+g1a2b3c4", False),
    ])
    def test_a_release_build_must_derive_its_tag(self, tmp_path, job, version, accepted):
        """The check at the end of "Read the application version", for one derived version."""
        script = f"app_version='{version}'\n" + _shellBlock(
            _jobText(RELEASE, job), "release_version=", "fi"
        )
        result = _run(script, tmp_path, RELEASE_NAME="v0.0.1")
        assert (result.returncode == 0) is accepted
        assert ("::error::" in result.stdout) is not accepted


class TestTheDocumentation:
    def test_installer_docs_name_only_the_three_briefcase_installers(self):
        for name in ("README.md", "README_CN.md", "docs/ng/RELEASING.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            assert "macos-x86_64" not in text, name
            assert "64bit-" not in text, name
            assert "macos-15-intel" not in text, name

    def test_readme_badges_point_only_at_active_workflows(self):
        for name in ("README.md", "README_CN.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            assert "build.yml/badge" not in text, name
            assert "briefcase.yml/badge" not in text, name
            assert "ci.yml/badge" in text and "release.yml/badge" in text, name

    def test_the_releasing_procedure_is_briefcase_only(self):
        procedure = PROCEDURE.read_text(encoding="utf-8")
        assert "the PyInstaller installers, the fallback" not in procedure
        for text in (
            "the native installers, built with Briefcase",
            "STDF-Viewer-<tag>-macos-arm64.dmg",
            "STDF-Viewer-<tag>-windows-x64.msi",
            "STDF-Viewer-<tag>-linux-amd64.deb",
            "open a real `.stdf` file and export a workbook",
            "build.yml.disabled",
        ):
            assert text in procedure

    def test_it_keeps_both_ways_to_rerun_a_mac_leg_that_got_no_machine(self):
        procedure = PROCEDURE.read_text(encoding="utf-8")
        assert "`gh run rerun <id> --failed`" in procedure
        assert "gh run rerun <id>`" in procedure
