"""Run hostdev from the plugin folder, with no installation.

The package is in ``src/`` at the root of the plugin.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from hostdev.cli import main  # noqa: E402

sys.exit(main())
