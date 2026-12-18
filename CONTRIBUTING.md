# Contributing to STDF Viewer NG

Thank you for your interest in improving STDF Viewer NG. Bug reports, feature
requests and pull requests are all welcome.

STDF Viewer NG is a GPL-3.0-or-later fork of
[noonchen/STDF-Viewer](https://github.com/noonchen/STDF-Viewer). Please keep the
original author's credit intact and do not add code whose license is
incompatible with the GPLv3.

**Maintainer:** Florent Albany ([@falbany](https://github.com/falbany)) —
<florent.albany@gmail.com>

## Reporting a bug

1. Search the [existing issues](https://github.com/falbany/STDF-Viewer-NG/issues)
   to see whether the problem has already been reported.
2. Open a [bug report](https://github.com/falbany/STDF-Viewer-NG/issues/new?template=bug_report.yml)
   and fill in the form.
3. Attach the diagnostics the app can collect for you:
   - open **About** in the top-right corner of the main window;
   - click **debug** to show the debug panel;
   - click **Display Log File** to show the error logs; if the error is tied to
     a file, click **STDF Record Type Reader** and select that file;
   - click **Save Result** and attach the saved file to the issue.

If you can, attach the smallest `.stdf`/`.std` file that reproduces the problem.
STDF files often contain proprietary data: strip confidential information first
and never attach a customer file without permission.

For security vulnerabilities, please do not open a public issue. Mail the
maintainer at <florent.albany@gmail.com> instead.

## Suggesting a feature

Open a [feature request](https://github.com/falbany/STDF-Viewer-NG/issues/new?template=feature_request.yml)
describing the problem you want to solve, not only the solution you have in
mind. Usage context (type of analysis, file sizes, platform) helps a lot.

## Development setup

Prerequisites:

- Python 3.13+
- [uv](https://docs.astral.sh/uv/#installation)
- [Rust](https://www.rust-lang.org/tools/install) is optional: `uv` installs a
  toolchain by itself when it finds none.

Get a checkout and install the dependencies from the committed lock file:

```shell
git clone https://github.com/falbany/STDF-Viewer-NG.git
cd STDF-Viewer-NG
make install      # uv sync --locked --dev
make run          # uv run python STDF-Viewer.py
```

`make help` lists every target. Tests live in `tests/`; the GUI is in
`stdf_viewer/`, the Excel exporter in `deps/exporter/`, and the Rust STDF reader
in `deps/rust_stdf_helper/`.

### Native installers

The installers are built with Briefcase on their own platform (it cannot
cross-compile). Build the helper wheel first, then package:

```shell
make wheels                    # rust_stdf_helper wheel in packaging/wheels/
make briefcase-package-local   # macOS dmg, Windows msi or Linux deb
```

See `docs/ng/RELEASING.md` for the release procedure.

## Checks before opening a pull request

Run the same gates as the CI job **Quality gates** with one command:

```shell
make check
```

It runs:

- `pytest` with the coverage floor of 95 % on `deps/exporter`
- `ruff check deps/exporter`
- `pylint deps/exporter --fail-under=10.0`
- `pyright`

The lint and type gates are currently scoped to `deps/exporter`; everything
under `tests/` is run by pytest. New behaviour needs tests, and changes to the
exporter should keep the coverage floor and the 10.0 pylint score. A pull
request into `main` must pass **Quality gates** to be merged.

## Pull requests

- Branch from `main` and keep each pull request focused on one logical change.
- Write a clear description: what changed, why, and how you tested it. Link the
  issue it fixes (`Fixes #123`).
- Include screenshots or a short recording for visible UI changes.
- Add user-facing changes to the `[Unreleased]` section of `CHANGELOG.md`.
- Do **not** bump a version number: the version is derived from the git tag at
  release time. No file in the repository carries a typed version.
- Avoid unrelated reformatting so the diff stays reviewable.
- Merge history on `main` uses merge commits; the maintainer merges accepted
  pull requests.

## Coding guidelines

- Match the style of the surrounding code and the tool configuration in
  `pyproject.toml`.
- Keep UI work responsive: do not block the Qt event loop with long file reads
  or exports; reuse the existing workers/threads where possible.
- Prefer small, focused functions and keep the existing module boundaries.
- Keep `README.md` in sync when you add or change user-facing features.

## License

By contributing, you agree that your contributions are licensed under the
GNU General Public License v3.0 or later (GPL-3.0-or-later), the same license
as the rest of the project. See [LICENSE](LICENSE).
