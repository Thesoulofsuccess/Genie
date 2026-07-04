"""Import-path bootstrap so the Streamlit app runs without `pip install -e .`.

Streamlit executes `Home.py` / `pages/*.py` as scripts. Until the package is
installed editable, the `src/` root may not be on `sys.path`. Importing this
module (which every page does first) guarantees `import genie...` resolves.

Safe to delete once the project is always run from an installed environment.
"""
from __future__ import annotations

import sys
from pathlib import Path

# .../src/genie/app/_bootstrap.py -> ascend to the `src` directory.
_SRC_ROOT = Path(__file__).resolve().parents[2]
if str(_SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(_SRC_ROOT))
