"""Start the PayTrace web app.

Usage:  .venv/bin/python scripts/serve.py [--port 8000]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--reload", action="store_true")
    args = ap.parse_args()
    print(f"PayTrace running at http://{args.host}:{args.port}")
    uvicorn.run("paytrace.web.server:app", host=args.host, port=args.port, reload=args.reload)


if __name__ == "__main__":
    main()
