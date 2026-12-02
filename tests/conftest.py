"""Shared setup: build the demo world once (it takes under a second) and load the agent once."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from paytrace import db  # noqa: E402

if not db.VISIBLE_DB.exists() or not db.TRUTH_DB.exists():
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_world.py")], check=True, stdout=subprocess.DEVNULL)


@pytest.fixture(scope="session")
def agent():
    from paytrace.agent import Investigator
    return Investigator()


@pytest.fixture(scope="session")
def protector(agent):
    from paytrace.protect import Protector
    return Protector(agent)


@pytest.fixture(scope="session")
def truth():
    """The answer key. Only the tests open it, never the agent."""
    return db.connect(db.TRUTH_DB)


@pytest.fixture(scope="session")
def held(truth):
    """The demo case where Paystack is holding a card payment for a risk review."""
    return truth.execute("SELECT txn_id FROM truth_showcase WHERE title = 'Card payment held by Paystack'").fetchone()[0]
