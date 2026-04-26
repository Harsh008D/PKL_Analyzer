"""
Migration script — moves data from CSV/JSON files into Supabase.
Run this once after setting up your Supabase project.

Usage:
    python migrate.py              # run all pending migrations
    python migrate.py --rollback   # undo the last migration
    python migrate.py --status     # see what's been applied
"""
import os
import sys
import json
import hashlib
import shutil
import datetime
import argparse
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

BASE_DIR   = Path(__file__).parent
PROC_DIR   = BASE_DIR / "data" / "processed"
DATA_DIR   = BASE_DIR / ".." / "frontend" / "src" / "data"
BACKUP_DIR = BASE_DIR / "backups"


# ── Backup helpers ────────────────────────────────────────────────────────────

def create_backup() -> Path:
    ts = datetime.datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / ts
    backup_path.mkdir(parents=True, exist_ok=True)

    # Copy CSV files
    for csv_file in PROC_DIR.glob("*.csv"):
        shutil.copy2(csv_file, backup_path / csv_file.name)

    # Copy JSON credential files
    for json_file in DATA_DIR.glob("*.json"):
        shutil.copy2(json_file, backup_path / json_file.name)

    # Export current Supabase tables
    for table in ["teams", "players", "fixtures", "league_table"]:
        try:
            res = supabase.table(table).select("*").execute()
            (backup_path / f"{table}.json").write_text(json.dumps(res.data, indent=2))
        except Exception as e:
            logger.warning("Could not backup table %s: %s", table, e)

    logger.info("Backup created at %s", backup_path)
    return backup_path


def checksum(content: str) -> str:
    return hashlib.md5(content.encode()).hexdigest()


# ── schema_versions helpers ───────────────────────────────────────────────────

def ensure_schema_versions_table():
    """Create schema_versions table if it doesn't exist (via raw SQL through RPC or direct insert test)."""
    try:
        supabase.table("schema_versions").select("id").limit(1).execute()
    except Exception:
        logger.info("schema_versions table not found — please create it in Supabase SQL editor:")
        logger.info("""
CREATE TABLE IF NOT EXISTS schema_versions (
    id         SERIAL PRIMARY KEY,
    version    INT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    applied_at TIMESTAMPTZ DEFAULT now(),
    checksum   TEXT NOT NULL
);
        """)
        sys.exit(1)


def is_applied(version: int) -> bool:
    res = supabase.table("schema_versions").select("id").eq("version", version).execute()
    return len(res.data) > 0


def mark_applied(version: int, name: str, fn_checksum: str):
    supabase.table("schema_versions").insert({
        "version": version,
        "name": name,
        "checksum": fn_checksum,
    }).execute()


def get_last_applied() -> dict | None:
    res = supabase.table("schema_versions").select("*").order("version", desc=True).limit(1).execute()
    return res.data[0] if res.data else None


# ── Migration functions ───────────────────────────────────────────────────────

def migration_create_players_table():
    """
    Creates the players table in Supabase.
    NOTE: Run the SQL in rls_policies.sql in the Supabase SQL editor first.
    This migration just validates the table exists.
    """
    try:
        supabase.table("players").select("id").limit(1).execute()
        logger.info("players table exists ✓")
    except Exception:
        logger.error("players table not found. Run rls_policies.sql in Supabase SQL editor first.")
        raise


def migration_seed_players_from_csv():
    """Reads player_data_processed.csv and inserts rows into players table."""
    csv_path = PROC_DIR / "player_data_processed.csv"
    if not csv_path.exists():
        logger.warning("player_data_processed.csv not found — skipping player seed")
        return

    df = pd.read_csv(csv_path)
    logger.info("Seeding %d players from CSV...", len(df))

    # Build team name → id map
    teams_res = supabase.table("teams").select("id, name").execute()
    team_map = {t["name"].strip().lower(): t["id"] for t in teams_res.data}

    success, failed = 0, 0
    batch = []

    for _, row in df.iterrows():
        team_name = str(row.get("team", "")).strip()
        team_id = team_map.get(team_name.lower())
        if not team_id:
            logger.warning("Team not found for player %s (team: %s)", row.get("name"), team_name)

        record = {
            "name":                  str(row.get("name", "")),
            "position":              str(row.get("position", "Raider")),
            "team_id":               team_id,
            "nationality":           str(row.get("nationality", "India")),
            "height":                str(row.get("height_cm", "")),
            "weight":                str(row.get("weight_kg", "")),
            "born":                  str(row.get("age", "")),
            "matches_played":        int(row.get("match_played", 0) or 0),
            "points":                int(row.get("points", 0) or 0),
            "career_best_points":    int(row.get("career_best_points", 0) or 0),
            "not_out_pct":           float(row.get("not_out_percentage", 0) or 0),
            "raids":                 int(row.get("raids", 0) or 0),
            "successful_raids":      int(row.get("successful_raids", 0) or 0),
            "unsuccessful_raids":    int(row.get("unsuccessful_raids", 0) or 0),
            "empty_raids":           int(row.get("empty_raid", 0) or 0),
            "successful_raid_pct":   float(row.get("successful_raid_percentage", 0) or 0),
            "raid_touch_points":     int(row.get("raid_touch_points", 0) or 0),
            "raid_bonus_points":     int(row.get("raid_bonus_points", 0) or 0),
            "total_raid_points":     int(row.get("total_raid_points", 0) or 0),
            "super_raids":           int(row.get("super_raids", 0) or 0),
            "super_10s":             int(row.get("super_10s", 0) or 0),
            "tackles":               int(row.get("tackles", 0) or 0),
            "successful_tackles":    int(row.get("successful_tackles", 0) or 0),
            "unsuccessful_tackles":  int(row.get("unsuccessful_tackles", 0) or 0),
            "tackle_bonus_points":   int(row.get("tackle_bonus_points", 0) or 0),
            "tackle_success_rate":   float(row.get("tackle_success_rate", 0) or 0),
            "super_tackles":         int(row.get("super_tackles", 0) or 0),
            "high_5s":               int(row.get("high_5s", 0) or 0),
            "overall_score":         float(row.get("overall_score", 0) or 0),
            "raider_score":          float(row.get("raider_score", 0) or 0),
            "defender_score":        float(row.get("defender_score", 0) or 0),
            "points_per_match":      float(row.get("points_per_match", 0) or 0),
            "raids_per_match":       float(row.get("raids_per_match", 0) or 0),
        }
        batch.append(record)

        if len(batch) >= 50:
            try:
                supabase.table("players").upsert(batch, on_conflict="name,team_id").execute()
                success += len(batch)
            except Exception as e:
                logger.error("Batch insert failed: %s", e)
                failed += len(batch)
            batch = []

    if batch:
        try:
            supabase.table("players").upsert(batch, on_conflict="name,team_id").execute()
            success += len(batch)
        except Exception as e:
            logger.error("Final batch insert failed: %s", e)
            failed += len(batch)

    logger.info("Players seeded: %d success, %d failed", success, failed)


def migration_migrate_auth_users():
    """Creates Supabase Auth users from player_credentials.json and coach_credentials.json."""
    errors = []

    # Players
    player_creds_path = DATA_DIR / "player_credentials.json"
    if player_creds_path.exists():
        players = json.loads(player_creds_path.read_text())
        logger.info("Migrating %d player auth users...", len(players))
        for p in players:
            try:
                supabase.auth.admin.create_user({
                    "email": p["email"],
                    "password": p["password"],
                    "email_confirm": True,
                    "user_metadata": {
                        "role": "player",
                        "player_id": p.get("player_id"),
                        "display_name": p.get("name", p["email"]),
                    },
                })
            except Exception as e:
                msg = str(e)
                if "already been registered" in msg or "already exists" in msg:
                    logger.debug("Player %s already exists — skipping", p["email"])
                else:
                    logger.error("Failed to create player %s: %s", p["email"], e)
                    errors.append({"email": p["email"], "error": msg})

    # Coaches
    coach_creds_path = DATA_DIR / "coach_credentials.json"
    if coach_creds_path.exists():
        coaches = json.loads(coach_creds_path.read_text())
        logger.info("Migrating %d coach auth users...", len(coaches))
        for c in coaches:
            try:
                supabase.auth.admin.create_user({
                    "email": c["email"],
                    "password": c["password"],
                    "email_confirm": True,
                    "user_metadata": {
                        "role": "coach",
                        "team_id": c.get("team_id"),
                        "team_name": c.get("team_name"),
                        "display_name": c.get("name", c["email"]),
                    },
                })
            except Exception as e:
                msg = str(e)
                if "already been registered" in msg or "already exists" in msg:
                    logger.debug("Coach %s already exists — skipping", c["email"])
                else:
                    logger.error("Failed to create coach %s: %s", c["email"], e)
                    errors.append({"email": c["email"], "error": msg})

    if errors:
        error_path = BASE_DIR / "migration_errors.json"
        error_path.write_text(json.dumps(errors, indent=2))
        logger.warning("%d auth migration errors written to %s", len(errors), error_path)
    else:
        logger.info("All auth users migrated successfully ✓")


# ── Migration registry ────────────────────────────────────────────────────────

MIGRATIONS = [
    {"version": 1, "name": "create_players_table",  "fn": migration_create_players_table},
    {"version": 2, "name": "seed_players_from_csv", "fn": migration_seed_players_from_csv},
    {"version": 3, "name": "migrate_auth_users",    "fn": migration_migrate_auth_users},
]


# ── Runner ────────────────────────────────────────────────────────────────────

def run_migrations():
    ensure_schema_versions_table()
    backup_path = create_backup()
    logger.info("Backup at: %s", backup_path)

    applied = 0
    for m in MIGRATIONS:
        if is_applied(m["version"]):
            logger.info("Migration %d (%s) already applied — skipping", m["version"], m["name"])
            continue

        logger.info("Running migration %d: %s ...", m["version"], m["name"])
        fn_src = m["fn"].__doc__ or m["name"]
        cs = checksum(fn_src)
        try:
            m["fn"]()
            mark_applied(m["version"], m["name"], cs)
            logger.info("Migration %d complete ✓", m["version"])
            applied += 1
        except Exception as e:
            logger.error("Migration %d FAILED: %s", m["version"], e)
            logger.error("Rollback from backup: %s", backup_path)
            sys.exit(1)

    logger.info("Done. %d migration(s) applied.", applied)


def rollback_last():
    ensure_schema_versions_table()
    last = get_last_applied()
    if not last:
        logger.info("No migrations to rollback.")
        return
    logger.warning("Rolling back migration %d (%s)...", last["version"], last["name"])
    supabase.table("schema_versions").delete().eq("version", last["version"]).execute()
    logger.info("Removed schema_versions entry. Manual data cleanup may be required.")


def show_status():
    ensure_schema_versions_table()
    res = supabase.table("schema_versions").select("*").order("version").execute()
    applied_versions = {r["version"] for r in res.data}
    print("\nMigration Status:")
    print("-" * 50)
    for m in MIGRATIONS:
        status = "✓ applied" if m["version"] in applied_versions else "✗ pending"
        print(f"  v{m['version']:02d}  {m['name']:<35} {status}")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="KabaddiIQ Supabase Migration Tool")
    parser.add_argument("--rollback", action="store_true", help="Rollback last migration")
    parser.add_argument("--status",   action="store_true", help="Show migration status")
    args = parser.parse_args()

    if args.rollback:
        rollback_last()
    elif args.status:
        show_status()
    else:
        run_migrations()
