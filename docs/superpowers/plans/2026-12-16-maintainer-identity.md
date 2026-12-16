# Maintainer Identity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Present Florent Albany (`falbany`) as maintainer of STDF-Viewer-NG in the About box, READMEs, and package metadata, with Noon Chen credited below as original author.

**Architecture:** Copy-only change across the About dialog builder, the two READMEs, the DEB control file, `pyproject.toml`, `cspell.json`, and `CHANGELOG.md`. One new test module, `tests/test_maintainer_identity.py`, pins every user-facing string so the change cannot silently regress.

**Tech Stack:** Python 3.13, PyQt5 `QMessageBox`, pytest, TOML (`tomllib`), Markdown.

**Spec:** `docs/superpowers/specs/2026-12-16-maintainer-identity-design.md`

## Global Constraints

- Maintainer display string: `Florent Albany (falbany)`; email: `florent.albany@gmail.com`.
- Original author display string: `Noon Chen (noonchen)`; upstream repo link: `https://github.com/noonchen/STDF-Viewer`.
- NG repo link: `https://github.com/falbany/STDF-Viewer-NG`; issues: `https://github.com/falbany/STDF-Viewer-NG/issues`.
- Do not modify upstream `Author: noonchen` / `Copyright (c) ... noonchen` source headers, vendored trees, historical `docs/`, or released `CHANGELOG.md` entries.
- `[project].authors` in `pyproject.toml` stays as-is (Florent first); only add `maintainers`.
- README/README_CN files are UTF-8; tests read them with `encoding="utf-8"`.
- Existing `Disclaimer: ...` text in `onAbout` is kept verbatim.

## Review Focus

- `.format()` on the RichText About string must not choke on literal braces or new placeholders; the About test calls the real `onAbout` and would raise on malformed markup.
- New `tr()` keys (`Maintainer`, `Original author`, `Original project`) have no Chinese translation; untranslated labels must render as English without error. The About test exercises `tr` identity fallback.
- Adding identity lines must not break existing documentation contract tests (`tests/test_release_contract.py`, `tests/test_briefcase_config.py`, `tests/test_update_check.py`); the final full-suite run pins this.
- The DEB `Maintainer:` field must remain one `Name <email>` line valid for dpkg; the packaging test asserts the exact line.
- Chinese README must keep its encoding and the `遇到问题？` / `鸣谢` structure while getting the new links.

---

### Task 1: About box identity

**Files:**
- Create: `tests/test_maintainer_identity.py`
- Modify: `STDF-Viewer.py:540-580` (`MyWindow.onAbout`)

**Interfaces:**
- Consumes: module globals `Version`, `getIcon`, `QMessageBox`, `Qt` already in `STDF-Viewer.py`; `main_window_module` fixture from `tests/conftest.py`.
- Produces: `tests/test_maintainer_identity.py` with fixture `about_box` (captures the about dialog) reused by later tasks' file only as an independent test module.

- [ ] **Step 1: Write the failing test**

Create `tests/test_maintainer_identity.py`:

```python
"""The project names Florent Albany (falbany) as maintainer, crediting the
original author, Noon Chen (noonchen), below (design:
docs/superpowers/specs/2026-12-16-maintainer-identity-design.md)."""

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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_maintainer_identity.py -v`
Expected: FAIL — `test_names_the_maintainer_above_the_original_author` and `test_links_the_ng_repo_and_credits_upstream` fail on missing identity strings.

- [ ] **Step 3: Implement `onAbout` in `STDF-Viewer.py`**

Replace the `setText` and `setInformativeText` calls inside `MyWindow.onAbout` with:

```python
        msgBox.setText(
            "<span style='color:#930DF2;font-size:20px'>STDF Viewer NG</span>"
            "<br>{0}: {1}"
            "<br>{2}: Florent Albany (falbany)"
            "<br>{3}: florent.albany@gmail.com"
            "<br>{4}: Noon Chen (noonchen)<br>".format(
                self.tr("Version"),
                Version,
                self.tr("Maintainer"),
                self.tr("Email"),
                self.tr("Original author"),
            )
        )
        msgBox.setInformativeText(
            "{0}:"
            "<br><a href='https://github.com/falbany/STDF-Viewer-NG'>STDF-Viewer-NG</a>"
            "<br><br>{1}:"
            "<br><a href='https://github.com/noonchen/STDF-Viewer'>noonchen/STDF-Viewer</a>"
            "<br><br><span style='font-size:10px'>{2}</span>".format(
                self.tr("For instructions, please refer to the ReadMe in the repo"),
                self.tr("Original project"),
                self.tr(
                    "Disclaimer: This free app is licensed under GPL 3.0, "
                    "you may use it free of charge but WITHOUT ANY WARRANTY, "
                    "it might contians bugs so use it at your own risk."
                ),
            )
        )
```

Keep the rest of `onAbout` (title, icon, buttons, click handling) unchanged.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_maintainer_identity.py -v`
Expected: 2 passed.

- [ ] **Step 5: Commit**

```bash
git add STDF-Viewer.py tests/test_maintainer_identity.py
git commit -m "feat(ng): name the maintainer in the About box"
```

---

### Task 2: README and README_CN identity lines

**Files:**
- Modify: `tests/test_maintainer_identity.py` (append test class)
- Modify: `README.md:7`, `README.md:329`, `README.md:335`
- Modify: `README_CN.md:7`, `README_CN.md:322`, `README_CN.md:329`

**Interfaces:**
- Consumes: `ROOT` already defined in `tests/test_maintainer_identity.py`.
- Produces: nothing new for later tasks.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_maintainer_identity.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_maintainer_identity.py -k ReadmeIdentity -v`
Expected: FAIL on missing maintainer/original-author strings and stray legacy lines.

- [ ] **Step 3: Edit both READMEs**

`README.md` line 7 replacement:

```markdown
**Maintainer:** Florent Albany ([falbany](https://github.com/falbany)) — <florent.albany@gmail.com>

**Original author:** Noon Chen ([noonchen](https://github.com/noonchen))
```

`README.md` line 329 replacement:

```markdown
4. Click `Save Result` and create an issue on the [NG issue tracker](https://github.com/falbany/STDF-Viewer-NG/issues).
```

`README.md` line 335 replacement:

```markdown
 - [rust-stdf](https://github.com/noonchen/rust-stdf) <- by Noon Chen
```

`README_CN.md` line 7 replacement:

```markdown
**维护者：** Florent Albany ([falbany](https://github.com/falbany)) — <florent.albany@gmail.com>

**原作者：** Noon Chen ([noonchen](https://github.com/noonchen))
```

`README_CN.md` line 322 replacement:

```markdown
4. 点击`保存结果`保存结果，在 [NG issue 页面](https://github.com/falbany/STDF-Viewer-NG/issues) 创建 issue。
```

`README_CN.md` line 329 replacement:

```markdown
 - [rust-stdf](https://github.com/noonchen/rust-stdf) <- 作者：Noon Chen
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_maintainer_identity.py -k ReadmeIdentity -v`
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add README.md README_CN.md tests/test_maintainer_identity.py
git commit -m "docs(ng): name the maintainer and credit the original author in the READMEs"
```

---

### Task 3: Package and tooling metadata

**Files:**
- Modify: `tests/test_maintainer_identity.py` (append test class)
- Modify: `build_tools/STDF-Viewer-emptyDEB/DEBIAN/control:7`
- Modify: `pyproject.toml:5-7`
- Modify: `cspell.json` (`words` list)

**Interfaces:**
- Consumes: `ROOT`, `tomllib`, `json` (add imports at top of test module).
- Produces: nothing new for later tasks.

- [ ] **Step 1: Write the failing test**

Add `import json` and `import tomllib` to the imports of `tests/test_maintainer_identity.py`, then append:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_maintainer_identity.py -k PackagingIdentity -v`
Expected: FAIL on all three tests (old `Maintainer: Noon Chen`, missing `maintainers`, missing `falbany`).

- [ ] **Step 3: Apply the metadata edits**

`build_tools/STDF-Viewer-emptyDEB/DEBIAN/control` line 7:

```text
Maintainer: Florent Albany <florent.albany@gmail.com>
```

`pyproject.toml` directly below the `authors` block:

```toml
# Installer author metadata comes from `authors` (Briefcase reads it); the
# original author, Noon Chen (noonchen), is credited in README.md, README_CN.md
# and the About box.
maintainers = [
    {name = "Florent Albany", email = "florent.albany@gmail.com"},
]
```

`cspell.json`: add `"falbany",` to the `words` array (alphabetical spot near the other `f` words).

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_maintainer_identity.py -k PackagingIdentity -v`
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml cspell.json build_tools/STDF-Viewer-emptyDEB/DEBIAN/control tests/test_maintainer_identity.py
git commit -m "build(ng): name the maintainer in package metadata"
```

---

### Task 4: Changelog entry and full verification

**Files:**
- Modify: `tests/test_maintainer_identity.py` (append test class)
- Modify: `CHANGELOG.md:20-25` (`## [Unreleased]` → `### Changed`)

**Interfaces:**
- Consumes: `ROOT` in the test module.
- Produces: completed change set.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_maintainer_identity.py`:

```python
class TestChangelog:
    def test_unreleased_records_the_maintainer_change(self):
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        unreleased = changelog.split("## [0.0.1]")[0]
        assert "Florent Albany (falbany)" in unreleased
        assert "original author" in unreleased
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_maintainer_identity.py -k Changelog -v`
Expected: FAIL — current `[Unreleased]` does not mention the maintainer.

- [ ] **Step 3: Add the changelog bullet**

Under `## [Unreleased]` → `### Changed`, first bullet:

```markdown
- The project names Florent Albany (falbany) as its maintainer; Noon Chen
  remains credited as the original author.
```

- [ ] **Step 4: Run the new tests and the full suite**

Run: `uv run pytest tests/test_maintainer_identity.py -v`
Expected: all passed.

Run: `uv run pytest`
Expected: full suite passed (existing release-contract, briefcase-config and update-check tests stay green).

- [ ] **Step 5: Commit**

```bash
git add CHANGELOG.md tests/test_maintainer_identity.py
git commit -m "docs(ng): record the maintainer change in the changelog"
```
