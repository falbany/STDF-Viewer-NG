# Windows packaging resources

Support files for the Windows MSI built by Briefcase (NG#4). The installer's
behavior is configured in `pyproject.toml`
(`[tool.briefcase.app.stdf_viewer.windows]`); this directory holds the pieces
that cannot live there.

| File | Role |
| --- | --- |
| `generate_bmps.py` | Regenerates the branded installer BMPs (committed here). |
| `installer_background.bmp` | 493x312 art of the welcome and finish dialogs. |
| `installer_banner.bmp` | 493x58 art of the top strip on the other pages. |

There are no install scripts: STDF Viewer NG is a GUI application with no
command to add to PATH.

## Regenerating the installer art

`installer_background.bmp` (493x312, welcome dialog) and `installer_banner.bmp`
(493x58, page banner) are committed assets. They are **not** generated at build
time. To tweak them:

```shell
uv run python packaging/windows/generate_bmps.py          # regenerate
uv run python packaging/windows/generate_bmps.py --check  # staleness check
```

The art follows WiX's text-safe zones: the banner stays white left of x=429
(WiX draws the black page title at x=20) and the background stays white right
of x=169 (dialog text starts at x=173). Do not add art back into those zones.

Commit any regenerated BMP together with this script (the provenance record).
