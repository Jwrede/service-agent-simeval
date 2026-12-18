import os
from pathlib import Path

import pytest

CAP = Path(__file__).resolve().parent.parent / "cap" / "node_modules" / ".bin" / "cds-serve"


@pytest.fixture(scope="session")
def cap_available():
    if not CAP.exists():
        if os.environ.get("SASE_REQUIRE_CAP"):
            pytest.fail("CAP not installed (npm ci in cap/)")
        pytest.skip("CAP not installed (npm ci in cap/)")
