from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI_ROOT = ROOT / "cli"

if str(CLI_ROOT) not in sys.path:
    sys.path.insert(0, str(CLI_ROOT))
