#!/usr/bin/env python3
"""Generate the PNG icons of STDF Viewer NG.

Briefcase picks an icon by appending the suffix of each target to the ``icon``
value of the app: ``stdf_viewer.icns`` on macOS and ``stdf_viewer.ico`` on
Windows are copies of the upstream icons (``build_tools/macos.icns`` and
``build_tools/windows.ico``), and this script derives the PNGs that the Linux
package installs from the logo, ``screenshots/stdfViewer.png``. The outputs are
committed: this script is their provenance, it is never run at build time.

Usage::

    uv run python packaging/icons/generate_icons.py [--check]

``--check`` exits non-zero when an output is missing or older than this script.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
LOGO = REPO_ROOT / "screenshots" / "stdfViewer.png"
ICON_DIR = Path(__file__).resolve().parent
# Briefcase asks for <icon>-<size>.png for each size its Linux template needs,
# and for <icon>.png when it does not name a size.
SIZES = (16, 32, 64, 128, 256, 512)


def outputs() -> tuple[tuple[Path, int], ...]:
    """The files to write, with the size of each one."""
    return ((ICON_DIR / "stdf_viewer.png", 512),) + tuple(
        (ICON_DIR / f"stdf_viewer-{size}.png", size) for size in SIZES
    )


def generate(source: Image.Image, size: int) -> Image.Image:
    """The logo as a square icon of ``size`` pixels."""
    icon = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    logo = source.copy()
    logo.thumbnail((size, size), Image.LANCZOS)
    icon.paste(logo, ((size - logo.width) // 2, (size - logo.height) // 2), logo)
    return icon


def main(argv: list[str] | None = None) -> int:
    """Write (or verify) the icons; see the module docstring."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when an output is missing or older than this script",
    )
    args = parser.parse_args(argv)

    files = outputs()
    if args.check:
        script_mtime = Path(__file__).stat().st_mtime
        for out, _ in files:
            if not out.is_file() or out.stat().st_mtime < script_mtime:
                print(f"stale or missing: {out.relative_to(REPO_ROOT)}", file=sys.stderr)
                return 1
        return 0

    with Image.open(LOGO) as image:
        source = image.convert("RGBA")
    for out, size in files:
        generate(source, size).save(out, format="PNG")
        print(f"wrote {out.relative_to(REPO_ROOT)} ({size}x{size})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
