"""Build the simulated world into the data folder: both databases and the shortcut lists the app shows.

``scripts/build_world.py`` calls this and prints a summary. The Vercel entry point calls it on a cold start,
because Vercel keeps no files between starts (it takes under a second).
"""
from __future__ import annotations

import json

from paytrace import db
from paytrace.sim.world import WorldBuilder


def build(seed: int = 7):
    """Write paytrace.db, ground_truth.db and the shortcut lists. Returns (world, visible, truth, stats)."""
    world = WorldBuilder(seed=seed).build()
    visible = db.create_fresh(db.VISIBLE_DB, db.VISIBLE_SCHEMA)
    truth = db.create_fresh(db.TRUTH_DB, db.TRUTH_SCHEMA)
    stats = world.write(visible, truth)

    # Shortcut lists for the app: IDs and the customer's/supplier's story only - no answers.
    cases = truth.execute("SELECT * FROM truth_showcase").fetchall()
    (db.DATA_DIR / "demo_shortcuts.json").write_text(json.dumps(
        [dict(txn_id=c["txn_id"], title=c["title"], story=c["story"]) for c in cases], indent=1))
    protect = truth.execute("SELECT * FROM truth_protect_showcase").fetchall()
    (db.DATA_DIR / "protect_shortcuts.json").write_text(json.dumps(
        [dict(feature=c["feature"], ref=c["ref"], title=c["title"], story=c["story"]) for c in protect], indent=1))
    return world, visible, truth, stats
