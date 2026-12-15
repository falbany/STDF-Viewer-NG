#!/usr/bin/env python3
"""Generate the branded WiX installer BMPs of STDF Viewer NG.

Outputs (committed to the repository — this script is provenance, not part of
any build):

- ``installer_background.bmp`` 493x312 — the welcome/finish dialog art
  (WiX ``WixUIDialogBmp``). A 164 px brand-gradient panel on the left with the
  STDF Viewer logo on a white tile; plain white on the right. WiX draws the
  dialog text from x≈173, so everything right of the panel stays free of art.
- ``installer_banner.bmp`` 493x58 — the top-strip art on banner pages
  (WiX ``WixUIBannerBmp``). White from x=0 to x=428 because WiX draws the black
  page title at x≈20; the brand-gradient block with the logo sits at x=429..492.

Both are drawn at 4x and LANCZOS-downsampled: WiX renders the 493x58 banner in
a 370x44 control, so the logo needs clean edges at that scale (and at 125–150 %
DPI).

WiX requires uncompressed 24-bit BMPs at exactly these sizes; Briefcase resolves
the ``installer_background``/``installer_banner`` config values with
``with_suffix(".bmp")`` against the project root.

Usage::

    uv run python packaging/windows/generate_bmps.py [--check]

``--check`` exits non-zero when the outputs are missing or older than this
script (dev convenience; CI never regenerates the BMPs).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[2]
LOGO = REPO_ROOT / "screenshots" / "stdfViewer.png"
BACKGROUND_OUT = Path(__file__).resolve().parent / "installer_background.bmp"
BANNER_OUT = Path(__file__).resolve().parent / "installer_banner.bmp"

# Brand colors, sampled from the logo: the violet of its banner, and the
# darker shade of the banner's folded end.
GRADIENT_TOP = (147, 13, 242)  # #930DF2
GRADIENT_BOTTOM = (68, 4, 112)  # #440470
WHITE = (255, 255, 255)

BACKGROUND_SIZE = (493, 312)  # WiX WixUIDialogBmp
BANNER_SIZE = (493, 58)  # WiX WixUIBannerBmp

# WiX text zones: the page title starts at x≈20 of 493 on banner pages, and the
# body text of the welcome/finish dialogs at x≈173.
PANEL_WIDTH = 164  # brand panel of the background; text starts at x≈173
BANNER_BRAND_X = 429  # brand block of the banner; the title box ends at x≈420
BANNER_BRAND_WIDTH = 64

# Render at 4x then downsample with LANCZOS for clean rounded edges.
SCALE = 4


def _lerp(start: int, end: int, t: float) -> int:
    """Linear interpolation between two channel values."""
    return round(start + (end - start) * t)


def _gradient(size: tuple[int, int], *, horizontal: bool) -> Image.Image:
    """The brand gradient, one line per column (or row)."""
    width, height = size
    gradient = Image.new("RGB", size)
    draw = ImageDraw.Draw(gradient)
    span = max((width if horizontal else height) - 1, 1)
    for step in range(span + 1):
        color = tuple(
            _lerp(a, b, step / span) for a, b in zip(GRADIENT_TOP, GRADIENT_BOTTOM)
        )
        if horizontal:
            draw.line([(step, 0), (step, height)], fill=color)
        else:
            draw.line([(0, step), (width, step)], fill=color)
    return gradient


def _tile(logo: Image.Image, size: int, radius: int, margin: int) -> Image.Image:
    """A white rounded tile carrying the logo, at SCALE× size."""
    side = size * SCALE
    tile = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(tile)
    draw.rounded_rectangle((0, 0, side - 1, side - 1), radius=radius * SCALE, fill=WHITE)
    mark = logo.copy()
    inner = (size - 2 * margin) * SCALE
    mark.thumbnail((inner, inner), Image.LANCZOS)
    tile.paste(mark, ((side - mark.width) // 2, (side - mark.height) // 2), mark)
    return tile


def generate_background(logo: Image.Image) -> Image.Image:
    """The 493x312 art: brand panel on the left, white dialog-text zone."""
    width, height = BACKGROUND_SIZE
    canvas = Image.new("RGB", (width * SCALE, height * SCALE), WHITE)
    panel = _gradient((PANEL_WIDTH * SCALE, height * SCALE), horizontal=False)
    canvas.paste(panel, (0, 0))

    tile = _tile(logo, size=104, radius=26, margin=16)
    canvas.paste(tile, ((PANEL_WIDTH - 104) // 2 * SCALE, (height - 104) // 2 * SCALE), tile)
    return canvas.resize(BACKGROUND_SIZE, Image.LANCZOS)


def generate_banner(logo: Image.Image) -> Image.Image:
    """The 493x58 banner: white title zone, brand block on the right."""
    width, height = BANNER_SIZE
    canvas = Image.new("RGB", (width * SCALE, height * SCALE), WHITE)
    block = _gradient((BANNER_BRAND_WIDTH * SCALE, height * SCALE), horizontal=True)
    canvas.paste(block, (BANNER_BRAND_X * SCALE, 0))

    tile = _tile(logo, size=34, radius=9, margin=6)
    canvas.paste(tile, (444 * SCALE, 12 * SCALE), tile)
    return canvas.resize(BANNER_SIZE, Image.LANCZOS)


def main(argv: list[str] | None = None) -> int:
    """Write (or verify) the installer BMPs; see the module docstring."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when outputs are missing or older than this script",
    )
    args = parser.parse_args(argv)

    outputs = (BACKGROUND_OUT, BANNER_OUT)
    if args.check:
        script_mtime = Path(__file__).stat().st_mtime
        for out in outputs:
            if not out.is_file() or out.stat().st_mtime < script_mtime:
                print(f"stale or missing: {out.relative_to(REPO_ROOT)}", file=sys.stderr)
                return 1
        return 0

    with Image.open(LOGO) as image:
        logo = image.convert("RGBA")
    generate_background(logo).save(BACKGROUND_OUT, format="BMP")
    generate_banner(logo).save(BANNER_OUT, format="BMP")
    for out in outputs:
        print(f"wrote {out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
