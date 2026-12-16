# Maintainer identity — design

- Repo: `falbany/STDF-Viewer-NG` (GPLv3 fork of `noonchen/STDF-Viewer`)
- Date: 2026-12-16

## Intent

The project now has a new maintainer: **Florent Albany (`falbany`)**,
`florent.albany@gmail.com`. The codebase still presents the original author,
Noon Chen, as the author/contact in user-facing places and in package metadata.
Update those places so the project is presented as maintained by Florent
Albany, with Noon Chen credited below as the original author.

## Non-goals

- Rewriting upstream source headers (`Author: noonchen`, `Copyright (c) ... noonchen`).
  Those record who wrote the code and are GPL attribution; they stay as-is.
- Rewriting historical docs under `docs/`, `CHANGELOG.md` entries already
  released, or the `cystdf`/`rust_stdf_helper` vendored trees.
- Changing the app name (`STDF Viewer NG` is already the Briefcase formal name).

## Changes

1. **`STDF-Viewer.py` → `MyWindow.onAbout`**
   - Heading: `STDF Viewer NG`.
   - Show:
     - `Version: V<...>`
     - `Maintainer: Florent Albany (falbany)`
     - `Email: florent.albany@gmail.com`
     - `Original author: Noon Chen (noonchen)`
   - Informative text links to the NG repo (`https://github.com/falbany/STDF-Viewer-NG`)
     and credits the upstream project (`https://github.com/noonchen/STDF-Viewer`).
   - New `tr()` keys (`Maintainer`, `Original author`): no `zh_CN` translation
     exists for them in the prebuilt `transSrc.py`, so Chinese UI falls back to
     English for those two labels (same as any untranslated string today).
2. **`README.md`**
   - Replace `Devloped by Noon Chen <chennoon233@foxmail.com>` with:
     - `**Maintainer:** Florent Albany ([falbany](https://github.com/falbany)) — <florent.albany@gmail.com>`
     - `**Original author:** Noon Chen ([noonchen](https://github.com/noonchen))`
   - "Having issues?" step 4 links the NG issue tracker.
   - Acknowledgements: `rust-stdf ← by Noon Chen` (drop the first-person "I'm the
     author", which now speaks for the maintainer).
3. **`README_CN.md`** — same two lines in Chinese, same issues link and
   `rust-stdf` attribution fix.
4. **`build_tools/STDF-Viewer-emptyDEB/DEBIAN/control`**
   - `Maintainer: Florent Albany <florent.albany@gmail.com>`.
5. **`pyproject.toml`**
   - Add `maintainers = [{name = "Florent Albany", email = "florent.albany@gmail.com"}]`.
   - Keep `authors` as-is (Florent first): Briefcase derives installer author
     metadata from it; original author credit lives in README/About.
   - Add a comment pointing at that credit.
6. **`cspell.json`** — allowlist `falbany`.
7. **`CHANGELOG.md`** — one `Changed` bullet under `[Unreleased]`: project is
   presented with Florent Albany as maintainer, Noon Chen credited as original
   author.

## Verification

- `uv run pytest` (existing contract tests cover pyproject, release contract,
  update check) stays green.
- Manual check of the About dialog text composition.
