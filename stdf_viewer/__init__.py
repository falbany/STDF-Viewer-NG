"""Entry point of STDF-Viewer.

The application lives in ``STDF-Viewer.py``, whose hyphenated module name
cannot be referenced by a PEP 621 entry point, so the commands target this
package instead. It is a package, not a module, because Briefcase requires a
source named after the app: the stub of a packaged app, ``briefcase dev`` and
``python -m stdf_viewer`` all start it from ``stdf_viewer.__main__``.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType


def _load_main() -> ModuleType:
    """Import ``STDF-Viewer.py`` from the folder that holds this package."""
    script = Path(__file__).resolve().parent.with_name("STDF-Viewer.py")
    spec = importlib.util.spec_from_file_location("stdf_viewer_app", script)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    """Launch the GUI application."""
    _load_main().run()
