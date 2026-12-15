# Wheelhouse

The wheels Briefcase installs from this folder, on top of what it takes from
PyPI (`requirement_installer_args` in `pyproject.toml`). None of them is
committed.

## rust_stdf_helper

The compiled extension is built from `deps/rust_stdf_helper`. It is not on
PyPI, so a wheel must be built for the machine that packages the app:

```shell
make wheels    # uv build --wheel deps/rust_stdf_helper --out-dir packaging/wheels
```

uv builds it with the Rust toolchain on `PATH`, or with one it installs in a
temporary directory when there is none. Do not put an outdated toolchain there:
rustc 1.93 with the linker of Xcode 27 produces a binary that macOS refuses to
load (`mis-aligned LINKEDIT string pool`).

The file name carries the platform and the Python it was built with, for
example `rust_stdf_helper-1.4.2-cp313-cp313-macosx_11_0_arm64.whl`: rebuild it
for each platform and whenever the Python minor version changes.

`[project].dependencies` names `rust_stdf_helper` without a version. A missing
wheel therefore fails the install instead of fetching another package. The
other side of that: after rebuilding a wheel without changing its version,
`briefcase dev` keeps the copy it installed before. Run `make briefcase-clean`
to have it installed again.
