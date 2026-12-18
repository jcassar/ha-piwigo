"""The frame card's JavaScript (visual editor, config handling), run with Node when it is installed.

Copyright (c) 2026 Cassar & Son Industries L.L.C.
SPDX-License-Identifier: GPL-3.0-or-later
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

import pytest

SCRIPT = Path(__file__).parent / "js" / "frame_card.test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_frame_card_js() -> None:
    result = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "FAIL" not in result.stdout
