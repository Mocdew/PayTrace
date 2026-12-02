"""Start the PayTrace demo app.

Usage:  .venv/bin/python scripts/run_app.py   then open http://127.0.0.1:8000
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    uvicorn.run("paytrace.web.app:app", host="127.0.0.1", port=port)
