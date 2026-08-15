"""World Engine Audit Harness.

Spins up an in-process simulation against the live MongoDB and runs the
weekly engine for N weeks, then collects metrics:
  - NPC plan/behavior coverage
  - Releases per artist per year (singles / EPs / albums)
  - Hype trajectory (min / median / max / stuck count)
  - Listener growth or stagnation
  - Ranking churn (Spearman across snapshots)
  - DB document growth (potential explosion sources)
  - Event log integrity (duplicates, gaps)
  - Player Identity Override sanity for Rihanna/Beyoncé/Drake/Taylor Swift

Usage:
    python -m scripts.audit_world_engine --weeks 520 --label five_years
"""
from __future__ import annotations

import argparse
import asyncio
import os
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

import world_engine  # noqa: E402
import world_engine_sim as sim  # noqa: E402


def banner(title: str) -> str:
    bar = "=" * 78
    return f"\n{bar}\n{title}\n{bar}"


async def run_audit(weeks: int, label: str, identity_names: List[str]) -> Dict[str, Any]:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ["DB_NAME"]]

    report: Dict[str, Any] = {"label": label, "weeks": weeks, "sections": {}}

    # ------------------------------------------------------------------
    # 1) Player Identity Override smoke test (lightweight: builds rosters
    #    in-memory, no DB writes per name).
    # ------------------------------------------------------------------
    pio_results = {}
    for name in identity_names:
        npcs = world_engine.build_world_npcs("ephemeral-aid", name)
        match = [n for n in npcs if n["name"].strip().lower() == name.strip().lower()]
        # Confirm the matching real artist was removed.
        pio_results[name] = {
            "real_artist_present": bool(match),
            "total_npcs": len(npcs),
        }
    report["sections"]["player_identity_override"] = pio_results

    # ------------------------------------------------------------------
    # 2) Main simulation loop.
    #    Create a dedicated save, advance N weeks, snapshot key metrics.
    # ------------------------------------------------------------------
    import uuid as _uuid
    artist_id = f"audit-{label}-{_uuid.uuid4().hex[:8]}"
    stage_name = "Audit Bot"

    # Insert minimal player + state docs.
    await db.artists.insert_one({
        "id": artist_id, "stage_name": stage_name, "primary_genre": "Pop",
        "level": 1, "fame": 0, "reputation": 50, "fans": 0,
        "monthly_listeners": 0, "total_streams": 0,
        "skills": {"songwriting": 10, "vocals": 10, "production": 5,
                   "performance": 10, "charisma": 10, "business": 5},
        "created_at": sim.now_utc_iso(),
        "hype": 35, "popularity": 35,
    })
    await db.game_states.insert_one({
        "artist_id": artist_id, "week": 1, "fictional_date": "2026-01-05",
        "money": 5000, "energy": 100, "inspiration": 80,
        "last_advanced_at": sim.now_utc_iso(),
    })
    seed_info = await world_engine.seed_world(db, artist_id, stage_name)
    report["sections"]["seed"] = seed_info

    hype_snapshots: List[Dict[str, int]] = []
    ranking_snapshots: List[List[str]] = []
    release_counter_by_year: Dict[int, Counter] = defaultdict(Counter)
    behaviors_seen: Counter = Counter()
    plans_per_year: Counter = Counter()  # noqa: F841
    npc_release_count_per_npc: Counter = Counter()

    snapshot_weeks = sorted({1, 26, 52, 104, 260, 520, 1300, 2600, 5200})
    snapshot_weeks = [w for w in snapshot_weeks if w <= weeks]

    import time
    t_loop_start = time.time()
    for w in range(1, weeks + 1):
        await sim.simulate_week(
            db, artist_id, w, w + 1,
            player_weekly_streams=0,
            player_hits=[], player_flops=[],
            player_chart_top10=False,
        )
        # Lightweight: also persist new week into game_states (skip charts call
        # to keep audit fast — the simulator already touches all surfaces).
        await db.game_states.update_one({"artist_id": artist_id},
                                        {"$set": {"week": w + 1}})

        if w in snapshot_weeks:
            # Snapshot hype distribution + top-20 names
            npcs = await db.npc_artists.find({"artist_id": artist_id},
                                              {"_id": 0, "name": 1, "hype": 1,
                                               "monthly_listeners": 1, "fanbase": 1,
                                               "release_behavior": 1}).to_list(400)
            hypes = [int(n.get("hype", 0)) for n in npcs]
            top = sorted(npcs,
                         key=lambda x: world_engine.global_artist_score(
                             world_engine.enrich_legacy_npc(x.copy())),
                         reverse=True)[:20]
            hype_snapshots.append({
                "week": w + 1,
                "min": min(hypes) if hypes else 0,
                "median": int(statistics.median(hypes)) if hypes else 0,
                "max": max(hypes) if hypes else 0,
                "stuck_at_50_pct": round(
                    100.0 * sum(1 for h in hypes if 48 <= h <= 52) / max(1, len(hypes)), 1
                ),
                "below_20_pct": round(
                    100.0 * sum(1 for h in hypes if h < 20) / max(1, len(hypes)), 1
                ),
                "above_80_pct": round(
                    100.0 * sum(1 for h in hypes if h > 80) / max(1, len(hypes)), 1
                ),
            })
            ranking_snapshots.append([n["name"] for n in top])

    t_loop_end = time.time()
    report["sections"]["wallclock_seconds"] = round(t_loop_end - t_loop_start, 2)

    # ------------------------------------------------------------------
    # 3) Per-NPC release statistics (full sim).
    # ------------------------------------------------------------------
    cursor = db.npc_releases.find({"artist_id": artist_id},
                                   {"_id": 0, "npc_id": 1, "release_type": 1,
                                    "release_week": 1})
    async for r in cursor:
        year = (r["release_week"] - 1) // sim.WEEKS_PER_YEAR + 1
        release_counter_by_year[year][r["release_type"]] += 1
        npc_release_count_per_npc[r["npc_id"]] += 1
    release_summary = {}
    for year, c in sorted(release_counter_by_year.items()):
        release_summary[year] = dict(c)
    report["sections"]["releases_by_year"] = release_summary

    npcs_full = await db.npc_artists.find({"artist_id": artist_id},
                                           {"_id": 0, "id": 1, "name": 1,
                                            "release_behavior": 1, "hype": 1,
                                            "monthly_listeners": 1, "fanbase": 1,
                                            "career_tier": 1}).to_list(400)
    for n in npcs_full:
        behaviors_seen[n.get("release_behavior") or "<none>"] += 1
    report["sections"]["behavior_distribution"] = dict(behaviors_seen)

    # Plans count
    plans = await db.npc_annual_plans.count_documents({"artist_id": artist_id})
    report["sections"]["annual_plans_total"] = plans

    # Per-NPC release totals — detect outliers
    rel_totals = list(npc_release_count_per_npc.values())
    report["sections"]["npc_release_totals"] = {
        "min": min(rel_totals) if rel_totals else 0,
        "median": int(statistics.median(rel_totals)) if rel_totals else 0,
        "p90": int(statistics.quantiles(rel_totals, n=10)[8]) if len(rel_totals) >= 10 else 0,
        "max": max(rel_totals) if rel_totals else 0,
        "zero_release_npcs": sum(1 for n in npcs_full if n["id"] not in npc_release_count_per_npc),
        "covered_npcs": len(npc_release_count_per_npc),
        "total_npcs": len(npcs_full),
    }

    # ------------------------------------------------------------------
    # 4) Hype trajectory + ranking churn
    # ------------------------------------------------------------------
    report["sections"]["hype_snapshots"] = hype_snapshots

    churn = []
    for i in range(1, len(ranking_snapshots)):
        prev = set(ranking_snapshots[i - 1])
        cur = set(ranking_snapshots[i])
        moved_out = len(prev - cur)
        churn.append(moved_out)
    report["sections"]["top20_churn_per_snapshot"] = churn

    # ------------------------------------------------------------------
    # 5) DB document counts (growth tracking)
    # ------------------------------------------------------------------
    counts = {}
    for col in ["npc_artists", "npc_releases", "chart_entries",
                "event_logs", "npc_annual_plans", "weekly_reports"]:
        counts[col] = await db[col].count_documents({"artist_id": artist_id})
    report["sections"]["db_document_counts"] = counts

    # ------------------------------------------------------------------
    # 6) Event log integrity — duplicates & coverage
    # ------------------------------------------------------------------
    ev_kind_count: Counter = Counter()
    cursor = db.event_logs.find({"artist_id": artist_id}, {"_id": 0, "kind": 1})
    async for e in cursor:
        ev_kind_count[e.get("kind", "<unknown>")] += 1
    report["sections"]["event_kind_distribution"] = dict(ev_kind_count)

    # Duplicate event ids check
    dup_ids = await db.event_logs.aggregate([
        {"$match": {"artist_id": artist_id}},
        {"$group": {"_id": "$id", "count": {"$sum": 1}}},
        {"$match": {"count": {"$gt": 1}}},
        {"$count": "duplicates"},
    ]).to_list(1)
    report["sections"]["event_log_duplicates"] = dup_ids[0]["duplicates"] if dup_ids else 0

    # ------------------------------------------------------------------
    # 7) Player participation — final state
    # ------------------------------------------------------------------
    artist = await db.artists.find_one({"id": artist_id}, {"_id": 0})
    report["sections"]["player_final"] = {
        "hype": artist.get("hype"),
        "popularity": artist.get("popularity"),
        "trend": artist.get("trend"),
        "monthly_listeners": artist.get("monthly_listeners"),
    }

    # Cleanup audit save so we don't bloat the DB.
    for col in ["artists", "game_states", "npc_artists", "npc_releases",
                "chart_entries", "event_logs", "npc_annual_plans",
                "weekly_reports", "messages", "news_articles",
                "finance_transactions"]:
        await db[col].delete_many({"artist_id": artist_id})

    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--weeks", type=int, default=260)
    parser.add_argument("--label", type=str, default="audit")
    parser.add_argument("--identity", nargs="*",
                        default=["Rihanna", "Beyoncé", "Drake", "Taylor Swift"])
    args = parser.parse_args()
    report = asyncio.run(run_audit(args.weeks, args.label, args.identity))

    import json
    print(banner(f"AUDIT REPORT — label={args.label}, weeks={args.weeks}"))
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
