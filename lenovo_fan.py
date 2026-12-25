r"""Backward-compatible shim delegating to lenovo_ctl.cli.main."""

from pathlib import Path
import sys

try:
    from lenovo_ctl.cli.main import main
except ImportError:
    _src = str(Path(__file__).resolve().parent / "src")
    if _src not in sys.path:
        sys.path.insert(0, _src)
    from lenovo_ctl.cli.main import main


if __name__ == "__main__":
    raise SystemExit(main())
