# NG#4 — CI simplification: Briefcase-only releases on `-latest` runners — Design

Status: APPROVED by the maintainer on 2026-12-16 · Written 2026-12-16
Issue: [falbany/STDF-Viewer-NG#4](https://github.com/falbany/STDF-Viewer-NG/issues/4)
Related: [2026-12-14-ng3-ci-cd-design.md](2026-12-14-ng3-ci-cd-design.md) · Chosen approach: A

## 1. Intent

The NG#4 Briefcase packaging works, but the pipeline around it is too complicated: four
workflows, two packaging families, pinned runner images (`windows-2022`, `ubuntu-22.04`,
`ubuntu-26.04`, `macos-15`, `macos-15-intel`), and a release job that has to tolerate a failed
Briefcase run because PyInstaller is still the fallback.

This work brings the repository to the shape of the maintainer's ProFiles project
(`ci.yml`, `release.yml`, `build-windows.yml`, everything on `-latest` runners), makes
Briefcase the only active packaging path, drops the Intel Mac leg, and parks the PyInstaller
workflow without deleting it: Briefcase has not yet been proven by a real release, so the old
path must stay recoverable. It also fixes the Linux package so its clean-container smoke test
passes (the `.deb` currently lacks `libgssapi-krb5-2`).

## 2. Goals, non-goals, anti-goals

### Goals

| # | Goal |
|---|------|
| G1 | Three active workflows only: `ci.yml`, `release.yml`, `build-windows.yml`. |
| G2 | Every active job runs on `windows-latest`, `macos-latest` or `ubuntu-latest`; no other image is named. |
| G3 | `ci.yml` runs the same quality gates as today, on `ubuntu-latest`. |
| G4 | A `v…` tag builds three Briefcase installers (macOS arm64 `.dmg`, Windows x64 `.msi`, Linux amd64 `.deb`) on the three `-latest` images and prepares a draft release with those three files and `checksums.txt`. No PyInstaller installer appears in a release. |
| G5 | A pull request that can affect a Windows installer builds the `.msi` on `windows-latest`, installs it silently and starts the installed app once (ProFiles' `build-windows.yml` pattern). |
| G6 | No Intel Mac leg anywhere. |
| G7 | PyInstaller is deactivated by moving its workflow out of `.github/workflows`; `build_tools/`, the `.spec` files, the PyInstaller dev dependency and `scripts/frozen_check.py modules` stay in the repository so reactivation is a rename (plus restoring the workflow from history if edited). |
| G8 | The Linux `.deb` installs and starts on a clean container of the runner's Ubuntu version: `system_runtime_requires` gains `libgssapi-krb5-2` and any other library the clean-container smoke test reveals. |
| G9 | Tests, `README.md`, `README_CN.md`, `docs/ng/RELEASING.md` and `CHANGELOG.md` describe the new pipeline and contain no stale "two families", "fallback" or "Intel dmg" claims. |
| G10 | `tests/test_release_contract.py` pins the new contract and replaces the PyInstaller release-contract tests. |

### Non-goals

- Deleting PyInstaller code, `build_tools/`, the `.spec` files or the `pyinstaller` dev
  dependency.
- Publishing a release, code signing, notarization or a real release dry-run. Publishing
  stays a human click on the draft.
- Changing application code, installer contents or local `make` targets.
- Running quality gates on Windows or macOS; ProFiles runs them on Ubuntu only.
- Packaging on every push to `main` or on a weekly schedule. Packaging runs on pull requests
  (Windows dry-run only) and on tags (all three platforms).
- Intel Mac support.

### Anti-goals (a failure even if everything "runs")

- Any active workflow runs PyInstaller or uploads a PyInstaller installer.
- A release draft is created with a missing installer, or any of its files has `64bit` in its
  name.
- A workflow keeps the old "Briefcase failure is only a warning because PyInstaller is the
  fallback" logic.
- Reactivating PyInstaller needs code reconstructed rather than a rename.
- A pinned runner image remains in an active workflow.
- The Linux leg is green only because the smoke test is weakened or skipped instead of the
  package declaring the library it needs.
- Docs or tests still mention the Intel `.dmg`, the PyInstaller family in a release, or the
  old four-workflow layout as current.

## 3. Approaches

**A — ProFiles-shaped, PyInstaller parked** (chosen by the maintainer on 2026-12-16).
`ci.yml` quality only; `release.yml` self-contained with one job per platform; a new
`build-windows.yml` PR dry-run; `build.yml` renamed to `build.yml.disabled`; `briefcase.yml`
removed. Trade-off: the Windows packaging steps appear twice (release dry-run and release),
exactly as ProFiles duplicates them; accepted for readability.

**B — Smaller diff: keep reusable `briefcase.yml`, make `build.yml` manual-only.**
Rejected: keeps four workflow files and the release's reusable-workflow plumbing, and is not
the ProFiles shape the maintainer asked for.

## 4. What the pipeline looks like

### 4.1 `ci.yml`

- Triggers unchanged: `push` to `main`/`dev`, `pull_request`, `workflow_call`.
- Concurrency unchanged (cancel in progress on pull requests only).
- One job `quality` (`Quality gates`) on `ubuntu-latest`, steps unchanged: checkout, install
  Qt runtime libraries, set up uv, `uv sync --locked --dev`, pytest with exporter coverage
  floor 95, Ruff, Pylint (10.0), Pyright.
- Keeps `workflow_call` so `release.yml` can reuse it.

### 4.2 `release.yml`

- Trigger: `push` tags `v*` only. `permissions: contents: write`; concurrency
  `release-${{ github.ref }}`, `cancel-in-progress: false`.
- `guard` (`ubuntu-latest`): checkout with full history, run `scripts/release_guard.py` as
  today.
- `quality`: `uses: ./.github/workflows/ci.yml`.
- Three package jobs, each directly on its own `-latest` image (ProFiles style, no matrix,
  no `if: runner.os` case):
  - `windows` on `windows-latest`
  - `macos` on `macos-latest`
  - `linux` on `ubuntu-latest`
  - All `needs: [guard, quality]`. Common steps, matching today's Briefcase legs:
    1. checkout with `fetch-depth: 0`;
    2. `astral-sh/setup-uv` with cache;
    3. install dependencies and sync for the interpreter Briefcase will package
       (`uv python install 3.13` + venv on Windows/macOS; on Linux the system Python with
       `python3-dev python3-venv build-essential` plus the declared
       `system_runtime_requires` packages, `uv sync --python /usr/bin/python3 --locked --dev`,
       `UV_PYTHON=/usr/bin/python3`);
    4. build the `rust_stdf_helper` wheel into `packaging/wheels` with `uv build --wheel`,
       and assert exactly one wheel (and remove the generated `.gitignore`);
    5. read the derived version and fail if it does not equal the tag without `v`;
    6. `briefcase package <platform> ... --no-input --adhoc-sign` (`windows -p msi`,
       `macOS -p dmg`, `linux system -p deb`);
    7. `scripts/frozen_check.py bundle build`;
    8. platform smoke checks kept as today:
       - Windows: silent MSI install (`msiexec /qn ALLUSERS=1`), find the installed
         `STDF Viewer NG.exe`, `frozen_check.py start --seconds 15`.
       - macOS: mount the `.dmg`, copy `STDF Viewer NG.app` to `~/Applications`, start the
         `CFBundleExecutable` with `frozen_check.py start --seconds 15`.
       - Linux: `docker run --rm -v "$PWD/dist:/dist:ro" "ubuntu:$VERSION_ID"` (the
         runner's own Ubuntu version, read from `/etc/os-release`) installing
         `fonts-dejavu-core` and `/dist/*.deb`, then run `stdf_viewer` offscreen under
         `timeout -k 5 15` and require exit code 124;
    9. name the installer directly (no `uname` case), using the tag:
       `STDF-Viewer-<tag>-macos-arm64.dmg`, `STDF-Viewer-<tag>-windows-x64.msi`,
       `STDF-Viewer-<tag>-linux-amd64.deb`;
    10. upload artifact: `STDF_Viewer_windows`, `STDF_Viewer_macos`, `STDF_Viewer_linux`
        (retention 7 days, `if-no-files-found: error`).
- `release` (`Draft release`) on `ubuntu-latest`, `needs: [windows, macos, linux]`:
  - download artifacts with `actions/download-artifact@v4`, pattern `STDF_Viewer_*`,
    `merge-multiple: true`, into `dist`;
  - assert the three expected release filenames exist; print `::error::missing installer:
    …` and exit 1 on any gap (no `warning`/fallback branch);
  - `sha256sum STDF-Viewer-* > checksums.txt`;
  - `softprops/action-gh-release@v3` with `draft: true`, `generate_release_notes: true`,
    `fail_on_unmatched_files: true`, `files: dist/*`.
- Because `release` needs all three package jobs, any failing leg means no draft is prepared.

### 4.3 `build-windows.yml`

- Name: `Windows packaging dry-run`, mirroring ProFiles.
- Triggers: `pull_request` with path filter (`pyproject.toml`, `uv.lock`, `stdf_viewer/**`,
  `STDF-Viewer.py`, `deps/**`, `fonts/**`, `packaging/**`, `scripts/frozen_check.py`,
  `.github/workflows/build-windows.yml`) and `workflow_dispatch`.
- Concurrency `build-windows-${{ github.ref }}`, cancel in progress.
- One job on `windows-latest`: the Windows packaging steps of `release.yml` (sync, wheel,
  derived version, MSI, bundle check, silent install, start-once smoke), but the installer is
  named from the derived version (`STDF-Viewer-<derived version>-windows-x64.msi`, no
  `release-name` input) and uploaded as artifact `STDF-Viewer-windows-msi` (7 days).

### 4.4 Deactivated PyInstaller workflow

- `git mv .github/workflows/build.yml .github/workflows/build.yml.disabled`. GitHub only runs
  `.yml`/`.yaml` files directly in `.github/workflows`, so the file is ignored.
- The file content is left as-is; `briefcase.yml` is deleted (`git rm`).
- `build_tools/`, `scripts/frozen_check.py`'s `modules` mode and tests, and the `pyinstaller`
  dev dependency stay. `pyproject.toml`'s `[dependency-groups].dev` is not touched.
- Reactivating later = rename back (and, once the Briefcase-only release contract is
  permanent, re-add whatever release wiring is wanted at that time).

### 4.5 Linux package dependency fix

- Add `"libgssapi-krb5-2"` to `[tool.briefcase.app.stdf_viewer.linux].system_runtime_requires`
  in `pyproject.toml` (list stays sorted, as `tests/test_briefcase_config.py` asserts).
- The Linux leg's clean-container smoke test runs the container image matching the runner's
  `/etc/os-release` `VERSION_ID`, so a future `ubuntu-latest` migration cannot silently test
  against the wrong distribution.
- If the smoke test then reports another missing shared library, add that library's Debian
  package to `system_runtime_requires` and repeat; do not weaken the smoke test.

### 4.6 Tests, docs, changelog

- `tests/test_release_contract.py`: rewrite for the new contract. Cover:
  - the three installers built with Briefcase are named after the tag and pass the release
    job's presence check; a missing one fails the release job with `::error::missing installer`;
  - `release.yml` triggers on `v*` tags, has three `-latest` package jobs, `release` needs all
    three, and drafts with `draft: true`;
  - no active workflow mentions PyInstaller / `64bit`; `build.yml.disabled` exists and
    `.github/workflows/build.yml` does not;
  - every `runs-on` in active workflows is `windows-latest`, `macos-latest` or `ubuntu-latest`;
  - `build-windows.yml` names its MSI from the derived version on a PR;
  - existing checks that still apply: tag/version agreement, workflow-call key whitelist,
    `RELEASING.md` rerun advice.
- `tests/test_briefcase_config.py`: assert `libgssapi-krb5-2` is declared in
  `system_runtime_requires`.
- `README.md` / `README_CN.md`: badges for the active workflows only (drop `build` and
  `briefcase`; keep/add CI and Release); Bundles section notes PyInstaller is deactivated in
  CI while Briefcase proves parity; native installers section says Apple silicon only (no
  Intel); Download section lists the three Briefcase installers only and notes the Linux
  package is built on the runner's Ubuntu (currently 26.04).
- `docs/ng/RELEASING.md`: one family of three installers named after the tag, the same
  try-before-publish steps, note PyInstaller is parked, keep both mac rerun commands, state
  the run prepares the draft only once all three legs pass.
- `CHANGELOG.md` `[Unreleased]`: update the Briefcase entry (Apple silicon only; Briefcase is
  the only installer family in releases) and add the CI simplification / PyInstaller
  deactivation entry.

## 5. Calls made by the designer

- Keep the `quality` job in `release.yml` (calls `ci.yml`), even though ProFiles' release does
  not re-run checks; it is one line and a tag should not bypass the gates.
- Keep the install-and-start smoke checks inside the release package jobs and in the Windows
  PR dry-run; ProFiles' release does not smoke-test, but these are the parity proof NG#4
  needs.
- Keep the action pins the NG workflows already use (`actions/checkout@v7`,
  `astral-sh/setup-uv@v8.2.0`, `actions/upload-artifact@v7`, `actions/download-artifact@v4`,
  `softprops/action-gh-release@v3`); Dependabot keeps managing them.
- Keep the quality gates themselves unchanged (same commands, same coverage floor); only the
  runner image changes to `ubuntu-latest`.
- Artifact/step wording, comment text and test-helper structure are left to the builder.
