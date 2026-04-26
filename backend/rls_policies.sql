-- ============================================================
-- KabaddiIQ — Supabase Schema + Row Level Security Policies
-- Run this in the Supabase SQL Editor before running migrate.py
-- ============================================================

-- ── players table ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS players (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name                 TEXT NOT NULL,
    position             TEXT NOT NULL CHECK (position IN ('Raider', 'Defender', 'All Rounder')),
    team_id              UUID REFERENCES teams(id) ON DELETE SET NULL,
    nationality          TEXT,
    height               TEXT,
    weight               TEXT,
    born                 TEXT,
    matches_played       INT DEFAULT 0,
    points               INT DEFAULT 0,
    career_best_points   INT DEFAULT 0,
    not_out_pct          FLOAT DEFAULT 0,
    raids                INT DEFAULT 0,
    successful_raids     INT DEFAULT 0,
    unsuccessful_raids   INT DEFAULT 0,
    empty_raids          INT DEFAULT 0,
    successful_raid_pct  FLOAT DEFAULT 0,
    raid_touch_points    INT DEFAULT 0,
    raid_bonus_points    INT DEFAULT 0,
    total_raid_points    INT DEFAULT 0,
    super_raids          INT DEFAULT 0,
    super_10s            INT DEFAULT 0,
    tackles              INT DEFAULT 0,
    successful_tackles   INT DEFAULT 0,
    unsuccessful_tackles INT DEFAULT 0,
    tackles_per_match    FLOAT DEFAULT 0,
    tackle_bonus_points  INT DEFAULT 0,
    tackle_success_rate  FLOAT DEFAULT 0,
    super_tackles        INT DEFAULT 0,
    high_5s              INT DEFAULT 0,
    overall_score        FLOAT DEFAULT 0,
    raider_score         FLOAT DEFAULT 0,
    defender_score       FLOAT DEFAULT 0,
    points_per_match     FLOAT DEFAULT 0,
    raids_per_match      FLOAT DEFAULT 0,
    created_at           TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_players_team_id       ON players(team_id);
CREATE INDEX IF NOT EXISTS idx_players_position      ON players(position);
CREATE INDEX IF NOT EXISTS idx_players_overall_score ON players(overall_score DESC);

-- ── schema_versions table ────────────────────────────────────
CREATE TABLE IF NOT EXISTS schema_versions (
    id         SERIAL PRIMARY KEY,
    version    INT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    applied_at TIMESTAMPTZ DEFAULT now(),
    checksum   TEXT NOT NULL
);

-- ── Enable RLS on all tables ─────────────────────────────────
ALTER TABLE players      ENABLE ROW LEVEL SECURITY;
ALTER TABLE teams        ENABLE ROW LEVEL SECURITY;
ALTER TABLE fixtures     ENABLE ROW LEVEL SECURITY;
ALTER TABLE league_table ENABLE ROW LEVEL SECURITY;

-- ── players policies ─────────────────────────────────────────
-- Players can read only their own record
CREATE POLICY "players_self_read" ON players
    FOR SELECT
    USING (
        auth.uid() IS NOT NULL AND (
            -- Player reads own row (matched by player_id in user metadata)
            id::text = (auth.jwt() -> 'user_metadata' ->> 'player_id')
            OR
            -- Coaches read all players on their team
            team_id::text = (auth.jwt() -> 'user_metadata' ->> 'team_id')
            OR
            -- Service role bypasses (handled by backend using service key)
            auth.role() = 'service_role'
        )
    );

-- ── teams policies ────────────────────────────────────────────
-- All authenticated users can read teams
CREATE POLICY "teams_authenticated_read" ON teams
    FOR SELECT
    USING (auth.role() IN ('authenticated', 'service_role'));

-- ── fixtures policies ─────────────────────────────────────────
-- All authenticated users can read fixtures
CREATE POLICY "fixtures_authenticated_read" ON fixtures
    FOR SELECT
    USING (auth.role() IN ('authenticated', 'service_role'));

-- ── league_table policies ─────────────────────────────────────
-- All authenticated users can read league standings
CREATE POLICY "league_table_authenticated_read" ON league_table
    FOR SELECT
    USING (auth.role() IN ('authenticated', 'service_role'));

-- ── Enable Realtime on fixtures ───────────────────────────────
-- Run in Supabase Dashboard → Database → Replication → enable fixtures table
-- Or via SQL:
ALTER PUBLICATION supabase_realtime ADD TABLE fixtures;
ALTER PUBLICATION supabase_realtime ADD TABLE league_table;
