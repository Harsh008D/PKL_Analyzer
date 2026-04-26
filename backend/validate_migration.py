"""
Checks that the migration ran correctly — row counts, FK integrity,
NULL constraints, value ranges, and auth user creation.

Usage:
    python validate_migration.py
"""
import os
import sys
import json
import logging
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

if not SUPABASE_URL or not SUPABASE_KEY:
    logger.error("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set")
    sys.exit(1)

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

BASE_DIR = Path(__file__).parent
PROC_DIR = BASE_DIR / "data" / "processed"
DATA_DIR = BASE_DIR / ".." / "frontend" / "src" / "data"

results = []


def check(name: str, passed: bool, detail: str = ""):
    status = "PASS" if passed else "FAIL"
    results.append({"check": name, "status": status, "detail": detail})
    icon = "✓" if passed else "✗"
    logger.info("%s [%s] %s %s", icon, status, name, f"— {detail}" if detail else "")


# ── 1. Row count checks ───────────────────────────────────────────────────────

def check_row_counts():
    csv_path = PROC_DIR / "player_data_processed.csv"
    if not csv_path.exists():
        check("Player CSV exists", False, "player_data_processed.csv not found")
        return

    csv_count = len(pd.read_csv(csv_path))
    db_res = supabase.table("players").select("id", count="exact").execute()
    db_count = db_res.count or len(db_res.data)

    check(
        "Player row count matches CSV",
        db_count >= csv_count,
        f"CSV={csv_count}, DB={db_count}",
    )

    teams_res = supabase.table("teams").select("id", count="exact").execute()
    check("Teams table has rows", (teams_res.count or len(teams_res.data)) > 0,
          f"teams={teams_res.count or len(teams_res.data)}")


# ── 2. Foreign key integrity ──────────────────────────────────────────────────

def check_fk_integrity():
    players_res = supabase.table("players").select("id, name, team_id").execute()
    teams_res   = supabase.table("teams").select("id").execute()
    team_ids    = {t["id"] for t in teams_res.data}

    orphans = [
        p["name"] for p in players_res.data
        if p["team_id"] and p["team_id"] not in team_ids
    ]
    check(
        "No orphaned player team_id references",
        len(orphans) == 0,
        f"{len(orphans)} orphans" if orphans else "all FK valid",
    )


# ── 3. NULL constraint checks ─────────────────────────────────────────────────

def check_null_constraints():
    players_res = supabase.table("players").select("id, name, position").execute()

    null_names     = [p["id"] for p in players_res.data if not p.get("name")]
    null_positions = [p["id"] for p in players_res.data if not p.get("position")]

    check("No NULL player names",     len(null_names) == 0,     f"{len(null_names)} nulls")
    check("No NULL player positions", len(null_positions) == 0, f"{len(null_positions)} nulls")


# ── 4. Value range checks ─────────────────────────────────────────────────────

def check_value_ranges():
    players_res = supabase.table("players").select(
        "name, successful_raid_pct, tackle_success_rate, overall_score"
    ).execute()

    bad_raid_pct = [
        p["name"] for p in players_res.data
        if not (0 <= float(p.get("successful_raid_pct") or 0) <= 100)
    ]
    bad_tackle_pct = [
        p["name"] for p in players_res.data
        if not (0 <= float(p.get("tackle_success_rate") or 0) <= 100)
    ]
    bad_overall = [
        p["name"] for p in players_res.data
        if float(p.get("overall_score") or 0) < 0
    ]

    check("Raid pct in [0,100]",    len(bad_raid_pct) == 0,   f"{len(bad_raid_pct)} out of range")
    check("Tackle pct in [0,100]",  len(bad_tackle_pct) == 0, f"{len(bad_tackle_pct)} out of range")
    check("Overall score >= 0",     len(bad_overall) == 0,    f"{len(bad_overall)} negative")


# ── 5. Auth user checks ───────────────────────────────────────────────────────

def check_auth_users():
    player_creds_path = DATA_DIR / "player_credentials.json"
    coach_creds_path  = DATA_DIR / "coach_credentials.json"

    if not player_creds_path.exists() and not coach_creds_path.exists():
        check("Auth credential files exist", False, "JSON files not found")
        return

    total_expected = 0
    if player_creds_path.exists():
        total_expected += len(json.loads(player_creds_path.read_text()))
    if coach_creds_path.exists():
        total_expected += len(json.loads(coach_creds_path.read_text()))

    try:
        users_res = supabase.auth.admin.list_users()
        total_users = len(users_res) if isinstance(users_res, list) else 0
        check(
            "Auth users created",
            total_users >= total_expected,
            f"expected>={total_expected}, found={total_users}",
        )
    except Exception as e:
        check("Auth users check", False, str(e))


# ── Report ────────────────────────────────────────────────────────────────────

def print_report():
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    print("\n" + "=" * 60)
    print(f"  Migration Validation Report: {passed} PASS / {failed} FAIL")
    print("=" * 60)
    for r in results:
        icon = "✓" if r["status"] == "PASS" else "✗"
        print(f"  {icon} {r['check']:<45} {r['detail']}")
    print("=" * 60 + "\n")

    report_path = BASE_DIR / "validation_report.json"
    report_path.write_text(json.dumps(results, indent=2))
    logger.info("Report saved to %s", report_path)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    logger.info("Starting migration validation...")
    check_row_counts()
    check_fk_integrity()
    check_null_constraints()
    check_value_ranges()
    check_auth_users()
    print_report()
