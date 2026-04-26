"""
Generates synthetic training data for the KabaddiIQ ML models.

Since real PKL match-by-match data isn't publicly available, we generate
realistic synthetic data based on actual team strength profiles.

Outputs go to backend/data/raw/:
  synthetic_match_results.csv    5,000 matches across 12 teams
  synthetic_team_stats.csv       12 teams x 10 seasons
  synthetic_match_sequences.csv  50,000 minute-by-minute snapshots
  synthetic_player_data.csv      500 players

Run:
    python generate_data.py
"""

import os
import numpy as np
import pandas as pd

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR  = os.path.join(BASE_DIR, "data", "raw")
os.makedirs(RAW_DIR, exist_ok=True)

RNG = np.random.default_rng(seed=2024)

# ── 12 PKL Teams with CLEARLY DIFFERENTIATED strength profiles ────────────────
# (avg_score_mu, avg_score_sigma, raid_sr_mu, tackle_sr_mu, win_rate_prior)
# Spread is intentionally wide so the RF has real signal to learn
TEAMS = {
    "Patna Pirates":         (42.0, 3.5, 0.58, 0.55, 0.72),
    "Dabang Delhi K.C.":     (40.5, 3.8, 0.55, 0.53, 0.68),
    "Puneri Paltan":         (39.0, 4.0, 0.53, 0.52, 0.64),
    "Jaipur Pink Panthers":  (37.5, 4.2, 0.51, 0.50, 0.60),
    "Bengal Warriors":       (36.0, 4.5, 0.49, 0.48, 0.55),
    "Bengaluru Bulls":       (34.5, 4.5, 0.47, 0.47, 0.50),
    "Haryana Steelers":      (33.0, 4.8, 0.45, 0.46, 0.45),
    "U Mumba":               (31.5, 5.0, 0.43, 0.44, 0.40),
    "Gujarat Fortunegiants": (30.0, 5.2, 0.41, 0.43, 0.36),
    "Tamil Thalaivas":       (28.5, 5.5, 0.39, 0.41, 0.32),
    "Telugu Titans":         (27.0, 5.8, 0.37, 0.39, 0.28),
    "U.P. Yoddha":           (25.5, 6.0, 0.35, 0.37, 0.24),
}
TEAM_NAMES = list(TEAMS.keys())
N_TEAMS    = len(TEAM_NAMES)


def _team_strength_score(team: str, season_strength: dict) -> float:
    """Composite strength score used to bias match outcomes."""
    mu, sigma, rsr, tsr, wr = season_strength[team]
    return mu * 0.5 + rsr * 30 + tsr * 20 + wr * 10


# 1. MATCH RESULTS  (5,000 matches)
def generate_match_results(n_matches: int = 5000) -> pd.DataFrame:
    print(f"\n[1] Generating {n_matches:,} match results with strength-driven outcomes...")

    rows = []
    match_id = 1
    matches_per_season = n_matches // 10

    for season in range(1, 11):
        # Each season: vary team strengths slightly (form fluctuation ±2 pts)
        season_strength = {}
        for team, (mu, sigma, rsr, tsr, wr) in TEAMS.items():
            form = RNG.normal(0, 2.0)
            season_strength[team] = (
                max(mu + form, 15),
                sigma,
                float(np.clip(rsr + RNG.normal(0, 0.02), 0.25, 0.75)),
                float(np.clip(tsr + RNG.normal(0, 0.02), 0.25, 0.70)),
                float(np.clip(wr  + RNG.normal(0, 0.05), 0.10, 0.95)),
            )

        season_matches = 0
        attempts = 0

        while season_matches < matches_per_season and attempts < matches_per_season * 5:
            attempts += 1
            t1, t2 = RNG.choice(TEAM_NAMES, size=2, replace=False)

            mu1, sig1, rsr1, tsr1, wr1 = season_strength[t1]
            mu2, sig2, rsr2, tsr2, wr2 = season_strength[t2]

            # ── Strength-biased score generation ──────────────────────────────
            # Stronger team gets higher mean score. The difference in means
            # directly determines how often the stronger team wins.
            score1 = int(np.clip(RNG.normal(mu1, sig1), 18, 65))
            score2 = int(np.clip(RNG.normal(mu2, sig2), 18, 65))

            # Raid success rates correlated with team strength
            match_rsr1 = float(np.clip(RNG.normal(rsr1, 0.04), 0.25, 0.80))
            match_rsr2 = float(np.clip(RNG.normal(rsr2, 0.04), 0.25, 0.80))
            match_tsr1 = float(np.clip(RNG.normal(tsr1, 0.03), 0.25, 0.75))
            match_tsr2 = float(np.clip(RNG.normal(tsr2, 0.03), 0.25, 0.75))

            # All-outs: weaker team concedes more
            strength_ratio = mu1 / max(mu2, 1)
            all_outs_t1 = int(RNG.poisson(max(0.5, 1.5 * strength_ratio)))
            all_outs_t2 = int(RNG.poisson(max(0.5, 1.5 / strength_ratio)))

            super_raids_t1 = int(RNG.poisson(rsr1 * 2))
            super_raids_t2 = int(RNG.poisson(rsr2 * 2))

            score_diff = score1 - score2
            if score1 > score2:
                winner, t1_won = t1, 1
            elif score2 > score1:
                winner, t1_won = t2, 0
            else:
                winner, t1_won = "Draw", 0

            rows.append({
                "match_id":        match_id,
                "season":          f"Season {season}",
                "season_num":      season,
                "team1":           t1,
                "team2":           t2,
                "score1":          score1,
                "score2":          score2,
                "score_diff":      score_diff,
                "winner":          winner,
                "team1_won":       t1_won,
                "is_draw":         int(score1 == score2),
                "raid_sr_t1":      round(match_rsr1, 4),
                "raid_sr_t2":      round(match_rsr2, 4),
                "tackle_sr_t1":    round(match_tsr1, 4),
                "tackle_sr_t2":    round(match_tsr2, 4),
                "all_outs_t1":     all_outs_t1,
                "all_outs_t2":     all_outs_t2,
                "super_raids_t1":  super_raids_t1,
                "super_raids_t2":  super_raids_t2,
                # Store true team strengths as ground truth for RF feature building
                "true_mu1":        round(mu1, 2),
                "true_mu2":        round(mu2, 2),
                "true_rsr1":       round(rsr1, 4),
                "true_rsr2":       round(rsr2, 4),
                "true_tsr1":       round(tsr1, 4),
                "true_tsr2":       round(tsr2, 4),
                "true_wr1":        round(wr1, 4),
                "true_wr2":        round(wr2, 4),
            })
            match_id += 1
            season_matches += 1

    df = pd.DataFrame(rows)
    path = os.path.join(RAW_DIR, "synthetic_match_results.csv")
    df.to_csv(path, index=False)

    # Report how well strength predicts outcome (sanity check)
    df["stronger_won"] = (
        ((df["true_mu1"] > df["true_mu2"]) & (df["team1_won"] == 1)) |
        ((df["true_mu2"] > df["true_mu1"]) & (df["team1_won"] == 0))
    ).astype(int)
    print(f"  ✓ {len(df):,} rows → {path}")
    print(f"  Win rate: {df['team1_won'].mean():.2%} team1 wins, "
          f"{df['is_draw'].mean():.2%} draws")
    print(f"  Stronger team won: {df['stronger_won'].mean():.2%} of matches "
          f"(target: ~65-70%)")
    return df


# 2. TEAM SEASON STATS  (12 teams × 10 seasons = 120 rows)
def generate_team_stats(match_df: pd.DataFrame) -> pd.DataFrame:
    print(f"\n[2] Generating team season stats from match results...")

    rows = []
    for season_num in range(1, 11):
        season_matches = match_df[match_df["season_num"] == season_num]

        for team in TEAM_NAMES:
            as_t1 = season_matches[season_matches["team1"] == team]
            as_t2 = season_matches[season_matches["team2"] == team]

            matches_played = len(as_t1) + len(as_t2)
            if matches_played == 0:
                continue

            # Wins
            wins = int(as_t1["team1_won"].sum()) + int(((as_t2["team1_won"] == 0) & (as_t2["is_draw"] == 0)).sum())
            draws = int(as_t1["is_draw"].sum()) + int(as_t2["is_draw"].sum())
            losses = matches_played - wins - draws

            # Scores
            pts_scored    = int(as_t1["score1"].sum()) + int(as_t2["score2"].sum())
            pts_conceded  = int(as_t1["score2"].sum()) + int(as_t2["score1"].sum())
            avg_pts       = round(pts_scored / matches_played, 2) if matches_played > 0 else 0

            # Raid stats
            rsr_vals = list(as_t1["raid_sr_t1"]) + list(as_t2["raid_sr_t2"])
            tsr_vals = list(as_t1["tackle_sr_t1"]) + list(as_t2["tackle_sr_t2"])
            raid_sr  = round(float(np.mean(rsr_vals)), 4) if rsr_vals else 0.45
            tackle_sr = round(float(np.mean(tsr_vals)), 4) if tsr_vals else 0.45

            # Derived counts (estimated from rates × matches)
            total_raids      = int(matches_played * RNG.integers(18, 28))
            successful_raids = int(total_raids * raid_sr)
            successful_tackles = int(matches_played * RNG.integers(8, 16))
            all_outs_inflicted = int(as_t1["all_outs_t1"].sum()) + int(as_t2["all_outs_t2"].sum())
            all_outs_conceded  = int(as_t1["all_outs_t2"].sum()) + int(as_t2["all_outs_t1"].sum())
            super_raids        = int(as_t1["super_raids_t1"].sum()) + int(as_t2["super_raids_t2"].sum())
            super_tackles      = int(RNG.poisson(matches_played * 0.8))
            dod_raid_pts       = int(RNG.poisson(matches_played * 2.5))

            raid_pts   = int(successful_raids * RNG.uniform(1.1, 1.4))
            tackle_pts = int(successful_tackles * RNG.uniform(1.0, 1.2))
            avg_raid_pts   = round(raid_pts / matches_played, 2)
            avg_tackle_pts = round(tackle_pts / matches_played, 2)

            win_rate = round(wins / matches_played, 4) if matches_played > 0 else 0

            rows.append({
                "season":              f"Season {season_num}",
                "season_num":          season_num,
                "team":                team,
                "matches_played":      matches_played,
                "matches_won":         wins,
                "matches_lost":        max(0, losses),
                "matches_drawn":       draws,
                "total_pts":           pts_scored,
                "avg_pts":             avg_pts,
                "total_pts_conceded":  pts_conceded,
                "successful_raids":    successful_raids,
                "total_raids":         total_raids,
                "raid_success_rate":   raid_sr,
                "successful_tackles":  successful_tackles,
                "tackle_success_rate": tackle_sr,
                "raid_pts":            raid_pts,
                "tackle_pts":          tackle_pts,
                "avg_raid_pts":        avg_raid_pts,
                "avg_tackle_pts":      avg_tackle_pts,
                "super_raids":         super_raids,
                "super_tackles":       super_tackles,
                "dod_raid_pts":        dod_raid_pts,
                "all_outs_inflicted":  all_outs_inflicted,
                "all_outs_conceded":   all_outs_conceded,
                "win_rate":            win_rate,
                "tackles_per_game":    round(successful_tackles / matches_played, 4),
                "raids_per_game":      round(successful_raids / matches_played, 4),
                "all_outs_per_game":   round(all_outs_inflicted / matches_played, 4),
                "pts_conceded_per_game": round(pts_conceded / matches_played, 4),
            })

    df = pd.DataFrame(rows)
    path = os.path.join(RAW_DIR, "synthetic_team_stats.csv")
    df.to_csv(path, index=False)
    print(f"  ✓ {len(df):,} rows → {path}")
    return df


# 3. MINUTE-BY-MINUTE MATCH SEQUENCES  (50,000 snapshots from 1,250 matches)
#    Each match = 40 minutes = 40 rows
#    Features: match_id, minute, score_diff, minutes_remaining,
#              raid_success_rate, momentum, all_out_this_min, winner (label)
def generate_match_sequences(n_matches: int = 1250) -> pd.DataFrame:
    print(f"\n[3] Generating {n_matches:,} full match sequences "
          f"({n_matches * 40:,} minute snapshots)...")

    rows = []
    SEQ_LEN = 40

    for match_idx in range(n_matches):
        # Pick two teams with different strengths
        t1_name, t2_name = RNG.choice(TEAM_NAMES, size=2, replace=False)
        mu1, sig1, rsr1, tsr1, wr1 = TEAMS[t1_name]
        mu2, sig2, rsr2, tsr2, wr2 = TEAMS[t2_name]

        # Per-match strength variation
        t1_strength = float(np.clip(RNG.normal(mu1, sig1), 20, 55))
        t2_strength = float(np.clip(RNG.normal(mu2, sig2), 20, 55))
        t1_rsr = float(np.clip(RNG.normal(rsr1, 0.06), 0.20, 0.80))
        t2_rsr = float(np.clip(RNG.normal(rsr2, 0.06), 0.20, 0.80))

        score1, score2 = 0, 0
        prev_diff = 0

        for minute in range(1, SEQ_LEN + 1):
            mins_remaining = SEQ_LEN - minute

            # Points this minute (Poisson, ~0.9 pts/min)
            t1_pts = int(RNG.poisson(t1_strength / SEQ_LEN))
            t2_pts = int(RNG.poisson(t2_strength / SEQ_LEN))

            # All-out event (~4% chance per minute)
            all_out = 0
            if RNG.random() < 0.04:
                all_out = 1
                if score1 <= score2:
                    score1 = max(0, score1 - 2)
                    t1_pts += 2
                else:
                    score2 = max(0, score2 - 2)
                    t2_pts += 2

            score1 += t1_pts
            score2 += t2_pts

            score_diff = score1 - score2

            # Raid success rate drifts with momentum
            t1_rsr = float(np.clip(t1_rsr + RNG.normal(0, 0.008), 0.20, 0.80))

            # Momentum: change in score_diff vs previous minute
            momentum = float(np.clip((score_diff - prev_diff) / 4.0, -1.0, 1.0))
            prev_diff = score_diff

            rows.append({
                "match_id":          match_idx + 1,
                "team1":             t1_name,
                "team2":             t2_name,
                "minute":            minute,
                "score1":            score1,
                "score2":            score2,
                "score_diff":        score_diff,
                "minutes_remaining": mins_remaining,
                "raid_success_rate": round(t1_rsr * 100, 2),
                "momentum":          round(momentum, 4),
                "all_out_this_min":  all_out,
                "team1_winning":     int(score1 > score2),
            })

        # Final label for the match
        final_winner = 1 if score1 > score2 else 0
        # Backfill winner label for all rows of this match
        for r in rows[-(SEQ_LEN):]:
            r["final_winner"] = final_winner

    df = pd.DataFrame(rows)
    path = os.path.join(RAW_DIR, "synthetic_match_sequences.csv")
    df.to_csv(path, index=False)
    print(f"  ✓ {len(df):,} rows → {path}")
    print(f"  Final winner balance: {df.groupby('match_id')['final_winner'].first().mean():.2%} team1 wins")
    return df


# 4. PLAYER PERFORMANCE DATA  (500 players across 12 teams, 3 seasons)
def generate_player_data(n_players: int = 500) -> pd.DataFrame:
    print(f"\n[4] Generating {n_players:,} player performance records...")

    POSITIONS = ["Raider", "Defender", "All Rounder"]
    POS_WEIGHTS = [0.35, 0.40, 0.25]

    rows = []
    for i in range(n_players):
        team = RNG.choice(TEAM_NAMES)
        position = RNG.choice(POSITIONS, p=POS_WEIGHTS)
        matches = int(RNG.integers(5, 22))

        # Position-specific stat profiles
        if position == "Raider":
            raids = int(RNG.poisson(matches * 18))
            succ_raids = int(raids * float(np.clip(RNG.normal(0.48, 0.10), 0.20, 0.80)))
            raid_pct = round(succ_raids / max(raids, 1) * 100, 2)
            points = int(succ_raids * RNG.uniform(1.1, 1.5))
            tackles = int(RNG.poisson(matches * 0.5))
            succ_tackles = int(tackles * float(np.clip(RNG.normal(0.35, 0.12), 0.10, 0.70)))
            tackle_pct = round(succ_tackles / max(tackles, 1) * 100, 2)
            super_raids = int(RNG.poisson(matches * 0.3))
            super_10s   = int(RNG.poisson(matches * 0.15))
            high_5s     = int(RNG.poisson(0.3))
            super_tackles = 0
        elif position == "Defender":
            raids = int(RNG.poisson(matches * 0.3))
            succ_raids = int(raids * float(np.clip(RNG.normal(0.30, 0.12), 0.05, 0.70)))
            raid_pct = round(succ_raids / max(raids, 1) * 100, 2)
            points = int(succ_raids * 1.1)
            tackles = int(RNG.poisson(matches * 5.5))
            succ_tackles = int(tackles * float(np.clip(RNG.normal(0.47, 0.10), 0.20, 0.75)))
            tackle_pct = round(succ_tackles / max(tackles, 1) * 100, 2)
            super_raids   = 0
            super_10s     = 0
            high_5s       = int(RNG.poisson(matches * 0.18))
            super_tackles = int(RNG.poisson(matches * 0.12))
            points += succ_tackles
        else:  # All Rounder
            raids = int(RNG.poisson(matches * 8))
            succ_raids = int(raids * float(np.clip(RNG.normal(0.42, 0.10), 0.15, 0.75)))
            raid_pct = round(succ_raids / max(raids, 1) * 100, 2)
            tackles = int(RNG.poisson(matches * 2.5))
            succ_tackles = int(tackles * float(np.clip(RNG.normal(0.42, 0.10), 0.15, 0.70)))
            tackle_pct = round(succ_tackles / max(tackles, 1) * 100, 2)
            points = int(succ_raids * 1.2 + succ_tackles * 0.8)
            super_raids   = int(RNG.poisson(matches * 0.12))
            super_10s     = int(RNG.poisson(matches * 0.05))
            high_5s       = int(RNG.poisson(matches * 0.08))
            super_tackles = int(RNG.poisson(matches * 0.05))

        not_out_pct = round(float(np.clip(RNG.normal(72, 15), 0, 100)), 2)
        career_best = int(points / matches * RNG.uniform(1.5, 2.5)) if matches > 0 else 0

        rows.append({
            "name":                       f"Player_{i+1:04d}",
            "position":                   position,
            "team":                       team,
            "match_played":               matches,
            "points":                     points,
            "career_best_points":         career_best,
            "not_out_percentage":         not_out_pct,
            "raids":                      raids,
            "successful_raids":           succ_raids,
            "unsuccessful_raids":         raids - succ_raids,
            "empty_raids":                max(0, raids - succ_raids - int(RNG.poisson(2))),
            "successful_raid_percentage": raid_pct,
            "raid_touch_points":          int(succ_raids * 0.85),
            "raid_bonus_points":          int(succ_raids * 0.15),
            "total_raid_points":          int(succ_raids * 1.1),
            "super_raids":                super_raids,
            "super_10s":                  super_10s,
            "tackles":                    tackles,
            "successful_tackles":         succ_tackles,
            "unsuccessful_tackles":       tackles - succ_tackles,
            "successful_tackles_per_match": round(succ_tackles / max(matches, 1), 2),
            "tackle_bonus_points":        int(succ_tackles * 0.1),
            "tackle_success_rate":        tackle_pct,
            "super_tackles":              super_tackles,
            "high_5s":                    high_5s,
        })

    df = pd.DataFrame(rows)
    path = os.path.join(RAW_DIR, "synthetic_player_data.csv")
    df.to_csv(path, index=False)
    print(f"  ✓ {len(df):,} rows → {path}")
    return df


if __name__ == "__main__":
    print("\nGenerating synthetic datasets...\n")

    match_df  = generate_match_results(n_matches=5000)
    team_df   = generate_team_stats(match_df)
    seq_df    = generate_match_sequences(n_matches=1250)
    player_df = generate_player_data(n_players=500)

    print("\nDone. Files saved to backend/data/raw/")
    print("Next step: python preprocess.py\n")
