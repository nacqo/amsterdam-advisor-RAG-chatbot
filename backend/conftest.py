"""Pytest bootstrap: put the backend directory on sys.path.

Lets the tests' top-level imports (``from tools import ...``) resolve no matter
which directory pytest is invoked from.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
