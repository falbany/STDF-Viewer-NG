# NG#4 CI Simplification Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Collapse the packaging pipeline to the ProFiles shape — `ci.yml`, a self-contained Briefcase-only `release.yml` on the three `-latest` runners, and a Windows PR dry-run — while parking PyInstaller in `build.yml.disabled` and fixing the Linux `.deb` dependency so its clean-container smoke test passes.

**Architecture:** `ci.yml` keeps the quality gates on `ubuntu-latest` and stays reusable via `workflow_call`. `release.yml` has explicit `windows`, `macos` and `linux` jobs (no matrix, no OS-conditional steps) that package, bundle-check and smoke-test one installer each, followed by a draft `release` job that requires all three files. `build-windows.yml` repeats the Windows packaging steps on pull requests, named from the derived version. PyInstaller's workflow is renamed out of `.github/workflows`, its code stays untouched; `briefcase.yml` is deleted. Tests in `tests/test_release_contract.py` pin the active workflows' contract as text/shell blocks.

**Tech Stack:** GitHub Actions, uv, Briefcase 0.4.8+, hatch-vcs, pytest 9, bash/pwsh steps.

**Spec:** `docs/superpowers/specs/2026-12-16-ng4-ci-simplification-design.md`

## Global Constraints

- Active workflows are exactly `ci.yml`, `release.yml`, `build-windows.yml`. `.github/workflows/build.yml` becomes `.github/workflows/build.yml.disabled`; `.github/workflows/briefcase.yml` is deleted.
- Every `runs-on` in an active workflow is `ubuntu-latest`, `windows-latest` or `macos-latest`. No Intel Mac (`macos-15-intel`) or `x86_64` leg.
- Active action pins stay: `actions/checkout@v7`, `astral-sh/setup-uv@v8.2.0`, `actions/upload-artifact@v7`, `actions/download-artifact@v4`, `softprops/action-gh-release@v3`.
- Release installer names, no `64bit`: `STDF-Viewer-<tag>-macos-arm64.dmg`, `STDF-Viewer-<tag>-windows-x64.msi`, `STDF-Viewer-<tag>-linux-amd64.deb`. Release artifacts: `STDF_Viewer_windows`, `STDF_Viewer_macos`, `STDF_Viewer_linux`; PR dry-run artifact: `STDF-Viewer-windows-msi`, installer `STDF-Viewer-<derived version>-windows-x64.msi`.
- Release trigger is `push` on tags `["v*"]`; `release` job has `needs: [windows, macos, linux]`, downloads `pattern: STDF_Viewer_*` with `merge-multiple: true`, fails on any missing installer with `::error::missing installer: <name>`, writes `checksums.txt`, and uses `draft: true`, `generate_release_notes: true`, `fail_on_unmatched_files: true`, `files: dist/*`. No warning/fallback branch and no `continue-on-error`.
- Quality gate commands and coverage floor (`--cov=deps/exporter --cov-fail-under=95`) are unchanged; only the runner becomes `ubuntu-latest`.
- `pyproject.toml` `[tool.briefcase.app.stdf_viewer.linux].system_runtime_requires` gains `"libgssapi-krb5-2"` in sorted position. The Linux smoke test runs `ubuntu:$distro` where `distro` comes from `. /etc/os-release` `VERSION_ID`.
- PyInstaller stays in the repo: `build_tools/`, `.spec` files, `pyinstaller` dev dependency and `scripts/frozen_check.py modules`/`py_installer` helpers are untouched.
- Docs updated: `README.md`, `README_CN.md`, `docs/ng/RELEASING.md`, `CHANGELOG.md`; spec status becomes APPROVED.

## Review Focus

- A release where one platform's installer is missing or only a `64bit` PyInstaller name is present: the `release` job must fail with `::error::missing installer: <expected name>` and never draft with gaps — pinned by `TestTheInstallersAReleaseGets::test_a_missing_installer_fails_the_release` and `test_the_pyinstaller_names_cannot_stand_in_for_them`.
- A release leg deriving a version different from its tag (shallow checkout, edited tracked file): each of the three jobs must fail before packaging — pinned by `TestTheVersionOfAReleaseBuild::test_a_release_build_must_derive_its_tag`.
- `ubuntu-latest` moving to a new Ubuntu release: the clean-container smoke test must follow the runner's `/etc/os-release` rather than a hard-coded image — pinned by `TestTheWorkflows::test_the_linux_smoke_test_uses_the_runners_ubuntu_version`.
- PyInstaller (or a pinned image / Intel leg) sneaking back into an active workflow: active workflow set, runner labels and absence of `pyinstaller`/`intel`/`x86_64` are asserted — pinned by `TestTheWorkflows`.
- Docs still advertising an Intel `.dmg`, `64bit` fallback installers, the two-family release, or old badges — pinned by `TestTheDocumentation`.

---

### Task 1: Declare the missing Linux runtime library

**Files:**
- Modify: `pyproject.toml:214-240` (`[tool.briefcase.app.stdf_viewer.linux].system_runtime_requires`)
- Modify: `tests/test_briefcase_config.py:112-115` (`TestPlatforms.test_linux_declares_what_qt_loads_from_the_system`)

**Interfaces:**
- Consumes: existing `system_runtime_requires` list read by `tests/test_briefcase_config.py` and by the Linux CI leg's dependency install.
- Produces: `"libgssapi-krb5-2"` present in `system_runtime_requires`, sorted, so the clean-container `.deb` smoke test can find `libgssapi_krb5.so.2`.

- [ ] **Step 1: Add the missing library to the config test's expected set**

In `tests/test_briefcase_config.py`, change the `test_linux_declares_what_qt_loads_from_the_system` assertion set to include `"libgssapi-krb5-2"`:

```python
assert {"libgl1", "libfontconfig1", "libglib2.0-0", "libgssapi-krb5-2", "libxkbcommon-x11-0"} <= set(requires)
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `uv run pytest tests/test_briefcase_config.py::TestPlatforms::test_linux_declares_what_qt_loads_from_the_system -v`
Expected: FAIL — assertion fails because `"libgssapi-krb5-2"` is not in the declared list.

- [ ] **Step 3: Add the dependency to `pyproject.toml`**

Insert `"libgssapi-krb5-2",` between `"libglib2.0-0",` and `"libx11-6",` in `system_runtime_requires` so the list remains sorted.

- [ ] **Step 4: Run the test and confirm it passes**

Run: `uv run pytest tests/test_briefcase_config.py -v`
Expected: PASS (all briefcase config tests).

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml tests/test_briefcase_config.py
git commit -m "fix(ng): the Linux package declares libgssapi-krb5-2 (NG#4)"
```

---

### Task 2: New active workflows and the rewritten release contract tests

**Files:**
- Modify: `.github/workflows/ci.yml:18` (`runs-on: ubuntu-latest`)
- Create (rewrite): `.github/workflows/release.yml`
- Create: `.github/workflows/build-windows.yml`
- Rename: `.github/workflows/build.yml` → `.github/workflows/build.yml.disabled` (`git mv`, content unchanged)
- Delete: `.github/workflows/briefcase.yml` (`git rm`)
- Rewrite: `tests/test_release_contract.py`

**Interfaces:**
- Consumes: the job-level shell block anchors defined below (`for suffix in`…`done` in `release.yml`'s `release` job; `mkdir -p upload`…`ls -la upload` in each `Name the installer` step; `release_version=`…`fi` in each release job's version step; `scripts/frozen_check.py` and `scripts/release_guard.py` as today).
- Produces: workflow files with jobs `guard`, `quality`, `windows`, `macos`, `linux`, `release` in `release.yml`; single `quality` job in `ci.yml`; single `build` job in `build-windows.yml`; artifact names `STDF_Viewer_windows`, `STDF_Viewer_macos`, `STDF_Viewer_linux`, `STDF-Viewer-windows-msi`; test helpers/classes listed below.

- [ ] **Step 1: Rewrite `tests/test_release_contract.py` with the new contract tests**

Write the file with these helpers and tests (keep the imports `os`, `re`, `subprocess`, `textwrap`, `Path`, `pytest`):

```python
ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
CI = WORKFLOWS / "ci.yml"
RELEASE = WORKFLOWS / "release.yml"
WINDOWS_DRY_RUN = WORKFLOWS / "build-windows.yml"
PARKED = WORKFLOWS / "build.yml.disabled"
PROCEDURE = ROOT / "docs" / "ng" / "RELEASING.md"

LEGS = [
    ("windows", "dist/STDF Viewer NG-0.0.1.msi", "windows-x64.msi"),
    ("macos", "dist/STDF Viewer NG-0.0.1.dmg", "macos-arm64.dmg"),
    ("linux", "dist/stdf_viewer-0.0.1.deb", "linux-amd64.deb"),
]
SUFFIXES = [leg[2] for leg in LEGS]
LATEST_RUNNERS = {"ubuntu-latest", "windows-latest", "macos-latest"}
ACTIVE_WORKFLOWS = [CI, RELEASE, WINDOWS_DRY_RUN]
```

Implement:
- `_jobText(path: Path, name: str) -> str`: lines after the job header `  {name}:` up to the next line matching `^  [A-Za-z_][\w-]*:$` (job header indentation two spaces), joined with `\n`.
- `_shellBlock(text: str, starts: str, ends: str) -> str`: same dedent behaviour as the current helper, operating on text.
- `_run(script: str, cwd: Path, **environment: str) -> subprocess.CompletedProcess[str]`: same `bash -e -o pipefail -c` runner as the current test file.
- `_namedReleaseInstaller(work, job, installer, release_name="v0.0.1")`: creates `work / installer`, runs the `mkdir -p upload`…`ls -la upload` block from `_jobText(RELEASE, job)` with `RELEASE_NAME=release_name`, asserts returncode 0, returns the single file name in `work/upload`.
- `_releaseCheck(dist, release_name="v0.0.1")`: runs the `for suffix in`…`done` block from `_jobText(RELEASE, "release")` in `dist` with `RELEASE_NAME=release_name`.

Tests:
- `TestTheInstallersAReleaseGets`:
  - `test_a_release_installer_is_named_after_its_tag` (parametrized over `LEGS`): `_namedReleaseInstaller` == `f"STDF-Viewer-v0.0.1-{suffix}"`.
  - `test_the_three_installers_of_a_tag_build_pass_the_release_job`: write `dist/STDF-Viewer-v0.0.1-<suffix>` for each `SUFFIXES`, `_releaseCheck` returncode 0 and `"::error" not in stdout`.
  - `test_a_missing_installer_fails_the_release` (parametrized over `SUFFIXES`): omit that file, returncode 1, stdout exactly `f"::error::missing installer: STDF-Viewer-v0.0.1-{missing}\n"`.
  - `test_the_pyinstaller_names_cannot_stand_in_for_them`: write `STDF-Viewer-v0.0.1-64bit-macOS-arm64.dmg`, `...-64bit-ubuntu.deb`, `...-64bit-win10.zip`, returncode 1 and stdout counts 3 occurrences of `"::error::missing installer: "`.
- `TestTheWorkflows`:
  - `test_only_the_three_active_workflows_remain`: active files (`suffix in {".yml", ".yaml"}`) in `WORKFLOWS` == `{"ci.yml", "release.yml", "build-windows.yml"}`.
  - `test_the_pyinstaller_workflow_is_parked_not_deleted`: `PARKED.is_file()`, `"pyinstaller"` in `PARKED` lowercased, `briefcase.yml` does not exist, and no active workflow contains `"pyinstaller"` lowercased.
  - `test_every_active_job_runs_on_a_latest_image`: every `runs-on:` value in active workflows is in `LATEST_RUNNERS` (set non-empty); no active workflow contains `"intel"` (lowercased) or `"x86_64"`.
  - `test_the_release_workflow_is_tag_triggered_and_drafts`: `release.yml` contains `'tags: ["v*"]'`, `"needs: [windows, macos, linux]"`, `"draft: true"`, `"fail_on_unmatched_files: true"`, `"pattern: STDF_Viewer_*"`; contains neither `"warning"` nor `"continue-on-error"`.
  - `test_the_linux_smoke_test_uses_the_runners_ubuntu_version`: `_jobText(RELEASE, "linux")` contains `". /etc/os-release"`, `'docker run --rm -v "$PWD/dist:/dist:ro" "ubuntu:$distro"'`, `"/dist/*.deb"`.
  - `test_the_windows_dry_run_builds_and_smoke_runs_the_msi_on_a_pr`: `build-windows.yml` contains `"pull_request:"`, `"workflow_dispatch:"`, `"briefcase package windows -p msi --no-input --adhoc-sign"`, `"msiexec.exe"`, `"scripts/frozen_check.py start"`.
  - `test_the_windows_dry_run_names_the_installer_after_the_derived_version`: with `version = "0.0.2.dev15+gedc464e41"` and a fake `dist/STDF Viewer NG-0.0.1.msi`, run the `mkdir -p upload`…`ls -la upload` block of `build-windows.yml` with `APP_VERSION=version`; produced file == `f"STDF-Viewer-{version}-windows-x64.msi"`.
- `TestTheVersionOfAReleaseBuild`:
  - `test_a_release_build_must_derive_its_tag` (parametrized over jobs `windows`, `macos`, `linux` and `("0.0.1", True)` / `("0.0.2.dev0+g1a2b3c4", False)`): script `f"app_version='{version}'\n" + _shellBlock(_jobText(RELEASE, job), "release_version=", "fi")`, run with `RELEASE_NAME="v0.0.1"`; `(returncode == 0) is accepted`, and `("::error::" in stdout) is not accepted`.
- `KEYS_OF_A_WORKFLOW_CALL` and `_workflowCalls(path)` kept from the old file unchanged; `test_only_the_release_calls_the_quality_workflow` asserts `"workflow_call:"` in `ci.yml`, `set(_workflowCalls(RELEASE)) == {"quality"}`, `_workflowCalls(CI) == {}`, `_workflowCalls(WINDOWS_DRY_RUN) == {}`, and each `quality` call's keys are a subset of `KEYS_OF_A_WORKFLOW_CALL`.

- [ ] **Step 2: Run the contract tests to confirm they fail**

Run: `uv run pytest tests/test_release_contract.py -v`
Expected: FAIL (old workflows still active; old file had PyInstaller tests).

- [ ] **Step 3: Move and delete the old workflows**

```bash
git mv .github/workflows/build.yml .github/workflows/build.yml.disabled
git rm .github/workflows/briefcase.yml
```

Do not edit the moved `build.yml.disabled` content.

- [ ] **Step 4: Update `ci.yml` runner**

In `.github/workflows/ci.yml`, change `runs-on: ubuntu-22.04` to `runs-on: ubuntu-latest`. Keep triggers, concurrency, `workflow_call`, steps and labels unchanged.

- [ ] **Step 5: Write `.github/workflows/release.yml`**

Use `name: Release installers`, `on: push: tags: ["v*"]`, `permissions: contents: write`, `concurrency: group: release-${{ github.ref }}`, `cancel-in-progress: false`, built from the current `briefcase.yml` steps, with this exact job structure and critical blocks:

- `guard` (`name: Guard (tag)`, `runs-on: ubuntu-latest`): checkout with `fetch-depth: 0`; step `Verify the tag` with `env: TAG: ${{ github.ref_name }}` running `at_head="$(git describe --tags --exact-match HEAD 2>/dev/null || true)"` then `python3 scripts/release_guard.py "$TAG" "$at_head"`.
- `quality`: `uses: ./.github/workflows/ci.yml`.
- `windows` (`name: Windows installer`, `needs: [guard, quality]`, `runs-on: windows-latest`)
- `macos` (`name: macOS installer`, `needs: [guard, quality]`, `runs-on: macos-latest`)
- `linux` (`name: Linux installer`, `needs: [guard, quality]`, `runs-on: ubuntu-latest`)
- `release` (`name: Draft release`, `needs: [windows, macos, linux]`, `runs-on: ubuntu-latest`)

Each platform job has these steps, in order:
1. `actions/checkout@v7` with `fetch-depth: 0` and the existing full-history comment.
2. `astral-sh/setup-uv@v8.2.0` with `enable-cache: true`.
3. `Install dependencies` (`shell: bash`): Windows/macOS run `uv python install 3.13`, `uv venv`, `uv sync --locked --dev`, and `uv run --no-sync python -c "import sys; print('Python', sys.version)"`. Linux keeps the current `requires=...` apt install block (including `python3-dev python3-venv build-essential $requires`), `uv sync --python /usr/bin/python3 --locked --dev`, `echo "UV_PYTHON=/usr/bin/python3" >> "$GITHUB_ENV"`, and the same python print.
4. `Build the wheel of the compiled extension` (`shell: bash`) exactly as current `briefcase.yml`: `interpreter="$(uv run --no-sync python -c 'import sys; print(sys.executable)')"`, `uv build --python "$interpreter" --wheel deps/rust_stdf_helper --out-dir packaging/wheels`, `rm -f packaging/wheels/.gitignore`, and `test "$(ls packaging/wheels/*.whl | wc -l)" -eq 1` (plus the listing).
5. `Read the application version` (`id: version`, `shell: bash`, `env: RELEASE_NAME: ${{ github.ref_name }}`) with exactly:

```bash
app_version="$(uv run --no-sync python -c 'import deps._version; print(deps._version.__version__)')"
echo "app_version=$app_version" >> "$GITHUB_OUTPUT"
echo "application version: $app_version"
release_version="${RELEASE_NAME#v}"
if [[ "$app_version" != "$release_version" ]]; then
  echo "::error::tag $RELEASE_NAME says $release_version but the build derived $app_version (is the history complete?)"
  exit 1
fi
```

6. `Package the <platform> installer` (`shell: bash`): Windows `uv run --no-sync briefcase package windows -p msi --no-input --adhoc-sign`; macOS `uv run --no-sync briefcase package macOS -p dmg --no-input --adhoc-sign`; Linux `uv run --no-sync briefcase package linux system -p deb --no-input --adhoc-sign`.
7. `NG's modules are inside the bundle` (`shell: bash` for Windows, default otherwise): `uv run --no-sync python scripts/frozen_check.py bundle build`.
8. The current platform smoke step:
   - Windows (`shell: pwsh`): the current `Install the MSI silently and start the app once` step verbatim (msiexec, find `STDF Viewer NG.exe`, `uv run --no-sync python scripts/frozen_check.py start "$exe" --seconds 15`).
   - macOS: the current `Install from the dmg and start the app once` step verbatim (hdiutil mount/copy/detach, PlistBuddy CFBundleExecutable, `frozen_check.py start ... --seconds 15`).
   - Linux (`shell: bash`): the current clean-container step, with the image derived from the runner:

```bash
distro="$(. /etc/os-release && echo "$VERSION_ID")"
docker run --rm -v "$PWD/dist:/dist:ro" "ubuntu:$distro" sh -ec '
  apt-get update -qq
  apt-get install -y -qq fonts-dejavu-core /dist/*.deb
  code=0
  QT_QPA_PLATFORM=offscreen timeout -k 5 15 stdf_viewer >/tmp/app.log 2>&1 || code=$?
  if [ "$code" -ne 124 ]; then cat /tmp/app.log; echo "the app ended with $code"; exit 1; fi
  echo "the app was still running after 15 s"'
```

   (Keep the surrounding explanatory comment.)
9. `Name the installer` (`shell: bash`, `env: RELEASE_NAME: ${{ github.ref_name }}`):

```bash
mkdir -p upload
mv dist/*.msi "upload/STDF-Viewer-${RELEASE_NAME}-windows-x64.msi"
ls -la upload
```

and the same shape for macOS (`mv dist/*.dmg "upload/STDF-Viewer-${RELEASE_NAME}-macos-arm64.dmg"`) and Linux (`mv dist/*.deb "upload/STDF-Viewer-${RELEASE_NAME}-linux-amd64.deb"`).
10. `Upload installer` (`actions/upload-artifact@v7`): `path: upload/`, `if-no-files-found: error`, `retention-days: 7`; names `STDF_Viewer_windows`, `STDF_Viewer_macos`, `STDF_Viewer_linux`.

The `release` job:
- `actions/download-artifact@v4` with `pattern: STDF_Viewer_*`, `path: dist`, `merge-multiple: true`.
- Step `Check the installers and write checksums.txt` with `env: RELEASE_NAME: ${{ github.ref_name }}` and:

```bash
cd dist
for suffix in macos-arm64.dmg windows-x64.msi linux-amd64.deb; do
  installer="STDF-Viewer-${RELEASE_NAME}-${suffix}"
  [ -f "$installer" ] || { echo "::error::missing installer: $installer"; exit 1; }
done
ls -la
sha256sum STDF-Viewer-* > checksums.txt
cat checksums.txt
```

- `softprops/action-gh-release@v3` with `draft: true`, `generate_release_notes: true`, `fail_on_unmatched_files: true`, `files: dist/*` and the existing pre-release comment (drop it if only full releases are wanted? keep `draft: true` only as specified; do not add `prerelease:`).
- Comments in the file must not contain the words `warning` or `continue-on-error` (the contract test asserts their absence).

- [ ] **Step 6: Write `.github/workflows/build-windows.yml`**

- `name: Windows packaging dry-run`.
- `on: pull_request: paths:` listing `pyproject.toml`, `uv.lock`, `stdf_viewer/**`, `STDF-Viewer.py`, `deps/**`, `fonts/**`, `packaging/**`, `scripts/frozen_check.py`, `.github/workflows/build-windows.yml`; plus `workflow_dispatch:`.
- `concurrency: group: build-windows-${{ github.ref }}`, `cancel-in-progress: true`.
- One `build` job on `windows-latest` with the Windows release steps (checkout `fetch-depth: 0`; setup-uv; `uv python install 3.13` / `uv venv` / `uv sync --locked --dev`; wheel build; bundle check; package `windows -p msi --no-input --adhoc-sign`; MSI silent install + `frozen_check.py start`), except:
  - `Read the application version` (`id: version`, `shell: bash`) outputs only `app_version` from `deps._version` (no `RELEASE_NAME`/tag check);
  - `Name the installer` (`shell: bash`, `env: APP_VERSION: ${{ steps.version.outputs.app_version }}`):

```bash
mkdir -p upload
mv dist/*.msi "upload/STDF-Viewer-${APP_VERSION}-windows-x64.msi"
ls -la upload
```

  - `Upload installer` artifact name `STDF-Viewer-windows-msi`, `path: upload/`, `if-no-files-found: error`, `retention-days: 7`.

- [ ] **Step 7: Run the contract tests and confirm they pass**

Run: `uv run pytest tests/test_release_contract.py -v`
Expected: PASS. (The `TestTheDocumentation` tests are added in Task 3; if you want this task's file green before docs, stop here and let Task 3 add them.)

- [ ] **Step 8: Commit**

```bash
git add .github/workflows tests/test_release_contract.py
git commit -m "ci(ng): Briefcase-only release on the latest runners, PyInstaller parked (NG#4)"
```

---

### Task 3: Update docs, changelog and their contract tests

**Files:**
- Modify: `README.md:3,103-122,359-366`
- Modify: `README_CN.md:3,99-111,355-360`
- Rewrite: `docs/ng/RELEASING.md`
- Modify: `CHANGELOG.md:8-29`
- Modify: `tests/test_release_contract.py` (add `TestTheDocumentation`)

**Interfaces:**
- Consumes: active workflow names and installer names from Task 2; `build.yml.disabled` from Task 2.
- Produces: docs/CHANGELOG aligned with the three-installer Briefcase-only release and the parked PyInstaller workflow; tests pinning the documentation.

- [ ] **Step 1: Add failing documentation tests**

Append to `tests/test_release_contract.py`:

```python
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
```

- [ ] **Step 2: Run the documentation tests to confirm they fail**

Run: `uv run pytest tests/test_release_contract.py::TestTheDocumentation -v`
Expected: FAIL on the old docs.

- [ ] **Step 3: Update `README.md`**

- Line 3 badges: keep CI and license; replace the removed `build`/`briefcase` badges with a release badge, e.g.
  `[![CI](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/ci.yml/badge.svg)](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/ci.yml)  [![release](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/release.yml/badge.svg)](https://github.com/falbany/STDF-Viewer-NG/actions/workflows/release.yml)  [![license](https://img.shields.io/github/license/falbany/STDF-Viewer-NG)](https://github.com/falbany/STDF-Viewer-NG/blob/main/LICENSE)`
- Bundle section: state PyInstaller is deactivated in CI while the native installers prove parity, but still buildable locally with `uv run pyinstaller build_tools/<os>.spec`.
- Native installers section: "a `.dmg` for macOS (Apple silicon)" — remove the Intel mention; keep own-system build requirement and `make briefcase-*` lines.
- Download section: list only the three Briefcase installers (`STDF-Viewer-<version>-macos-arm64.dmg`, `-windows-x64.msi`, `-linux-amd64.deb`), remove the PyInstaller family and all `64bit-*`/`macos-x86_64` names; keep signing confirmation text and "built on Ubuntu 26.04 and depends on the Python of that distribution" (or "the Ubuntu version of the runner, currently 26.04").

- [ ] **Step 4: Update `README_CN.md` the same way**

Same three areas (badges line 3; Bundle/原生安装包 sections lines ~99-111; Releases/下载 section lines ~355-360): remove `build.yml`/`briefcase.yml` badges and add `release.yml` badge, state PyInstaller is deactivated in CI while Briefcase proves parity, say macOS `.dmg` is Apple silicon only, and list only the three native installers with no `64bit`/`macos-x86_64` names.

- [ ] **Step 5: Rewrite `docs/ng/RELEASING.md`**

Keep steps 1-3 (merge green Quality gates, tag `v` + three numbers, bump `CHANGELOG.md` `[Unreleased]`, push tag to NG only). Update step 4 to name `macos-latest` and say the release is prepared only once all three installers are in, keeping both rerun commands exactly: `` `gh run rerun <id> --failed` `` and `` `gh run rerun <id>` ``. Rewrite step 5 to say the draft comes with the native installers built with Briefcase and `checksums.txt`, listing `STDF-Viewer-<tag>-macos-arm64.dmg`, `STDF-Viewer-<tag>-windows-x64.msi`, `STDF-Viewer-<tag>-linux-amd64.deb`; keep "Try each one before it ships: install it, launch the app, open a real `.stdf` file and export a workbook" and the unsigned-first-launch notes; mention the PyInstaller workflow is parked as `build.yml.disabled` and can be reactivated by renaming it back; replace "remove the family that is not shipped" with editing notes and clicking Publish; keep the Linux Ubuntu 26.04/Python dependency note and the fork-`dev` sync block.

- [ ] **Step 6: Update `CHANGELOG.md` `[Unreleased]`**

- Native installers Added bullet: Apple silicon only for macOS, and say they are the only installers a release ships.
- Changed: note CI runs on `-latest` runners and packages only with Briefcase; the PyInstaller workflow is deactivated as `.github/workflows/build.yml.disabled` until parity is proven, and Intel Mac builds are dropped.
- Fixed: the Linux `.deb` declares `libgssapi-krb5-2` so it starts on a clean Ubuntu system.
- Leave `[0.0.1]` history untouched.

- [ ] **Step 7: Run the tests and confirm they pass**

Run: `uv run pytest tests/test_release_contract.py tests/test_briefcase_config.py -v`
Expected: PASS.

- [ ] **Step 8: Commit**

```bash
git add README.md README_CN.md docs/ng/RELEASING.md CHANGELOG.md tests/test_release_contract.py
git commit -m "docs(ng): one Briefcase installer family on the latest runners (NG#4)"
```

---

### Task 4: Approve the spec, validate workflows and run the full gates

**Files:**
- Modify: `docs/superpowers/specs/2026-12-16-ng4-ci-simplification-design.md` (Status line)
- Track: `docs/superpowers/plans/2026-12-16-ng4-ci-simplification.md` (this plan)

**Interfaces:**
- Consumes: all previous tasks.
- Produces: spec marked APPROVED, YAML-validated workflows, full test/lint suite green, final commit.

- [ ] **Step 1: Mark the spec approved**

Change the spec Status line from `Status: DRAFT for maintainer approval · Written 2026-12-16` to `Status: APPROVED by the maintainer on 2026-12-16 · Written 2026-12-16`.

- [ ] **Step 2: Validate all workflow YAML files parse**

Run: `uv run --with pyyaml python -c "import pathlib, yaml; [yaml.safe_load(p.read_text(encoding='utf-8')) for p in pathlib.Path('.github/workflows').glob('*.yml')]; yaml.safe_load(pathlib.Path('.github/workflows/build.yml.disabled').read_text(encoding='utf-8')); print('workflow YAML ok')"`
Expected: `workflow YAML ok`.

- [ ] **Step 3: Run the full quality gates**

Run: `make check`
Expected: all tests pass (coverage >= 95% on `deps/exporter`), Ruff, Pylint (>= 10.0), Pyright all clean.

Also run: `uv run pytest tests/test_release_contract.py tests/test_briefcase_config.py -v`
Expected: PASS.

- [ ] **Step 4: Check the working tree contains no unintended changes**

Run: `git status --short`
Expected: only the spec status/plan files (and committed changes already clean).

- [ ] **Step 5: Commit**

```bash
git add docs/superpowers/specs/2026-12-16-ng4-ci-simplification-design.md docs/superpowers/plans/2026-12-16-ng4-ci-simplification.md
git commit -m "docs(ng): approve and plan the NG#4 CI simplification"
```
