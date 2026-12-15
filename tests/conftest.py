import os
import sys
import tempfile
from pathlib import Path

# Point every path the panel uses at a scratch directory before any import.
_TMP = Path(tempfile.mkdtemp(prefix="ttpanel-test-"))
(_TMP / "tt").mkdir()
(_TMP / "panel").mkdir()
os.environ.update({
    "TT_DIR": str(_TMP / "tt"), "TT_PANEL_DIR": str(_TMP / "panel"),
    "TT_PANEL_PATH": "/proxybee", "TT_BEHIND_PROXY": "1", "TT_PANEL_PORT": "2053",
    "TT_GEO_LOOKUP": "0", "TT_LOG_FILE": str(_TMP / "tt.log"),
})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


@pytest.fixture
def tt_dir():
    import config
    return config.TT_DIR
