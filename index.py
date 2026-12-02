"""Vercel entry point: Vercel looks for `app` in this file.

Vercel keeps no files between starts and only lets the app write to /tmp, so the demo data is rebuilt there on
each cold start (under a second). Saved cases last only as long as that instance does.

Locally, keep using scripts/serve.py.
"""
import os

os.environ.setdefault("PAYTRACE_DATA_DIR", "/tmp/paytrace-data")

from paytrace import db  # noqa: E402
from paytrace.sim.build import build  # noqa: E402

# The shortcut list is written last, so its presence means a previous build finished.
if not (db.DATA_DIR / "protect_shortcuts.json").exists():
    build()

from paytrace.web.server import app  # noqa: E402,F401
