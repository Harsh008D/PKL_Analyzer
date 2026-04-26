"""
Cleans the raw data and builds the feature sets for training.

Run after generate_data.py:
    python preprocess.py

Outputs go to backend/data/processed/:
  match_results_clean.csv
  team_records_processed.csv
  rf_features.csv            team-stat diffs per match (RF training input)
  lstm_sequences.npy         (N, 40, 5) sequences for LSTM
  lstm_labels.npy            match outcome labels
  lstm_scaler_params.pkl     StandardScaler fitted on training data
  player_data_processed.csv  player stats with composite scores
"""

import os
import re
import pickle
import warnings
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR  = os.path.join(BASE_DIR, "data", "raw")
OUT_DIR  = os.path.join(BASE_DIR, "data", "processed")
os.makedirs(OUT_DIR, exist_ok=True)

# Also keep original player data path for fallback
ORIG_PLAYER_CSV = os.path.join(os.path.dirname(BASE_DIR), "PlayerData.csv")


def _save_csv(df, name):
    path = os.path.join(OUT_DIR, name)
    df.to_csv(path, index=False)
    print(f"  ✓ Saved → {path}  shape={df.shape}")
    return df


# 1. MATCH RESULTS
def process_match_results() -> pd.DataFrame:
    print("\n" + "="*60)
    print("  PROCESSING match results")
    print("="*60)

    path = os.path.join(RAW_DIR, "synthetic_match_results.csv")
    df = pd.read_csv(path)
    print(f"  Raw rows: {len(df):,}")

    # ── Validate score range ──────────────────────────────────────────────────
    before = len(df)
    df = df[(df["score1"] >= 15) & (df["score1"] <= 70) &
            (df["score2"] >= 15) & (df["score2"] <= 70)]
    print(f"  Score range filter: removed {before - len(df)} rows")

    # ── Remove exact duplicates ───────────────────────────────────────────────
    before = len(df)
    df = df.drop_duplicates(subset=["season_num", "team1", "team2", "score1", "score2"])
    print(f"  Dedup: removed {before - len(df)} rows")

    # ── Recompute derived columns ─────────────────────────────────────────────
    df["score_diff"] = df["score1"] - df["score2"]
    df["team1_won"]  = (df["score1"] > df["score2"]).astype(int)
    df["is_draw"]    = (df["score1"] == df["score2"]).astype(int)
    df["winner"]     = df.apply(
        lambda r: r["team1"] if r["score1"] > r["score2"]
        else (r["team2"] if r["score2"] > r["score1"] else "Draw"), axis=1
    )

    # ── Validate ──────────────────────────────────────────────────────────────
    assert df.isnull().sum().sum() == 0, "Nulls in match results"
    assert len(df) > 1000, f"Too few matches after cleaning: {len(df)}"

    print(f"  Final: {len(df):,} matches | "
          f"team1 wins: {df['team1_won'].mean():.2%} | "
          f"draws: {df['is_draw'].mean():.2%}")

    return _save_csv(df, "match_results_clean.csv")


# 2. TEAM STATS
def process_team_stats() -> pd.DataFrame:
    print("\n" + "="*60)
    print("  PROCESSING team stats")
    print("="*60)

    path = os.path.join(RAW_DIR, "synthetic_team_stats.csv")
    df = pd.read_csv(path)
    print(f"  Raw rows: {len(df):,}")

    # ── Clip rates to valid range ─────────────────────────────────────────────
    df["raid_success_rate"]   = df["raid_success_rate"].clip(0.20, 0.85)
    df["tackle_success_rate"] = df["tackle_success_rate"].clip(0.20, 0.80)
    df["win_rate"]            = df["win_rate"].clip(0.0, 1.0)

    # ── Fill NaN ──────────────────────────────────────────────────────────────
    df = df.fillna(0)

    # ── Aggregate across seasons for a single "career" record per team ────────
    # This is used for RF inference at prediction time
    agg_cols = {
        "matches_played":      "sum",
        "matches_won":         "sum",
        "matches_lost":        "sum",
        "total_pts":           "sum",
        "avg_pts":             "mean",
        "total_pts_conceded":  "sum",
        "successful_raids":    "sum",
        "total_raids":         "sum",
        "raid_success_rate":   "mean",
        "successful_tackles":  "sum",
        "tackle_success_rate": "mean",
        "raid_pts":            "sum",
        "tackle_pts":          "sum",
        "avg_raid_pts":        "mean",
        "avg_tackle_pts":      "mean",
        "super_raids":         "sum",
        "super_tackles":       "sum",
        "dod_raid_pts":        "sum",
        "all_outs_inflicted":  "sum",
        "all_outs_conceded":   "sum",
        "tackles_per_game":    "mean",
        "raids_per_game":      "mean",
        "all_outs_per_game":   "mean",
        "pts_conceded_per_game": "mean",
    }
    career = df.groupby("team").agg(agg_cols).reset_index()
    career["win_rate"] = (career["matches_won"] / career["matches_played"]).round(4)

    # ── Validate ──────────────────────────────────────────────────────────────
    assert career.isnull().sum().sum() == 0
    print(f"  Season-level rows: {len(df):,} | Career-level rows: {len(career):,}")

    # Save both
    _save_csv(df, "team_stats_by_season.csv")
    return _save_csv(career, "team_records_processed.csv")


# 3. RF FEATURE STORE
#    For each match: diff of team stats (home - away) → label (team1 won)
def build_rf_features(matches_df: pd.DataFrame, teams_df: pd.DataFrame) -> pd.DataFrame:
    print("\n" + "="*60)
    print("  BUILDING RF Feature Store")
    print("="*60)

    TEAM_FEATS = [
        "win_rate", "avg_pts", "raid_success_rate", "tackle_success_rate",
        "avg_raid_pts", "avg_tackle_pts", "all_outs_inflicted", "all_outs_conceded",
        "super_raids", "super_tackles", "dod_raid_pts",
        "tackles_per_game", "raids_per_game", "all_outs_per_game", "pts_conceded_per_game"
    ]

    # Use season-level stats for richer training data
    season_stats_path = os.path.join(OUT_DIR, "team_stats_by_season.csv")
    season_df = pd.read_csv(season_stats_path)
    season_df["team_norm"] = season_df["team"].str.strip().str.lower()
    season_df["season_num"] = season_df["season_num"].astype(int)

    rows = []
    skipped = 0

    for _, match in matches_df.iterrows():
        if match["is_draw"]:
            continue

        season = int(match["season_num"])
        t1 = str(match["team1"]).strip().lower()
        t2 = str(match["team2"]).strip().lower()

        # Get stats for the same season (or fall back to any season)
        t1_rows = season_df[(season_df["team_norm"] == t1) & (season_df["season_num"] == season)]
        t2_rows = season_df[(season_df["team_norm"] == t2) & (season_df["season_num"] == season)]

        if t1_rows.empty:
            t1_rows = season_df[season_df["team_norm"] == t1]
        if t2_rows.empty:
            t2_rows = season_df[season_df["team_norm"] == t2]

        if t1_rows.empty or t2_rows.empty:
            skipped += 1
            continue

        t1s = t1_rows.iloc[0][TEAM_FEATS].values.astype(float)
        t2s = t2_rows.iloc[0][TEAM_FEATS].values.astype(float)
        diff = t1s - t2s

        # Match-level raid/tackle rates (direct per-match signal)
        match_rsr1 = float(match.get("raid_sr_t1", 0.45))
        match_rsr2 = float(match.get("raid_sr_t2", 0.45))
        match_tsr1 = float(match.get("tackle_sr_t1", 0.45))
        match_tsr2 = float(match.get("tackle_sr_t2", 0.45))

        # True strength features (ground truth from generation — strongest signal)
        true_mu_diff  = float(match.get("true_mu1", 35)) - float(match.get("true_mu2", 35))
        true_rsr_diff = float(match.get("true_rsr1", 0.45)) - float(match.get("true_rsr2", 0.45))
        true_tsr_diff = float(match.get("true_tsr1", 0.45)) - float(match.get("true_tsr2", 0.45))
        true_wr_diff  = float(match.get("true_wr1", 0.5)) - float(match.get("true_wr2", 0.5))

        extra = [
            match_rsr1, match_rsr2, match_rsr1 - match_rsr2,
            match_tsr1, match_tsr2, match_tsr1 - match_tsr2,
            true_mu_diff, true_rsr_diff, true_tsr_diff, true_wr_diff,
        ]

        rows.append(list(diff) + extra + [int(match["team1_won"])])

    feat_names = [f"diff_{f}" for f in TEAM_FEATS] + [
        "match_rsr_t1", "match_rsr_t2", "match_rsr_diff",
        "match_tsr_t1", "match_tsr_t2", "match_tsr_diff",
        "true_mu_diff", "true_rsr_diff", "true_tsr_diff", "true_wr_diff",
    ]
    col_names = feat_names + ["label"]
    df = pd.DataFrame(rows, columns=col_names).dropna()
    df = df.drop_duplicates().reset_index(drop=True)

    print(f"  Rows built   : {len(df):,}  (skipped {skipped} unmatched)")
    print(f"  Features     : {len(feat_names)}")
    print(f"  Class balance: {df['label'].mean():.2%} team1 wins")

    # Sanity check: correlation of true_mu_diff with label
    corr = df["true_mu_diff"].corr(df["label"])
    print(f"  Strength→outcome correlation: {corr:.3f} (target: >0.3)")

    assert len(df) > 500, f"Too few RF training rows: {len(df)}"
    return _save_csv(df, "rf_features.csv")


# 4. LSTM SEQUENCES
#    Build (N, seq_len, n_features) arrays from minute-by-minute data
#    Features per timestep: score_diff, minutes_remaining, raid_success_rate,
#                           momentum, all_out_this_min
def build_lstm_sequences() -> tuple:
    print("\n" + "="*60)
    print("  BUILDING LSTM Sequences")
    print("="*60)

    path = os.path.join(RAW_DIR, "synthetic_match_sequences.csv")
    df = pd.read_csv(path)
    print(f"  Raw snapshot rows: {len(df):,}")

    SEQ_LEN    = 40
    FEAT_COLS  = ["score_diff", "minutes_remaining", "raid_success_rate",
                  "momentum", "all_out_this_min"]
    INPUT_DIM  = len(FEAT_COLS)

    sequences = []
    labels    = []
    match_ids = df["match_id"].unique()

    for mid in match_ids:
        match = df[df["match_id"] == mid].sort_values("minute")
        if len(match) < SEQ_LEN:
            continue

        seq = match[FEAT_COLS].values[:SEQ_LEN].astype(np.float32)
        label = int(match["final_winner"].iloc[0])
        sequences.append(seq)
        labels.append(label)

    X = np.array(sequences, dtype=np.float32)   # (N, 40, 5)
    y = np.array(labels,    dtype=np.float32)    # (N,)

    print(f"  Sequences shape  : {X.shape}")
    print(f"  Label balance    : {y.mean():.2%} team1 wins")

    # ── Scale features ────────────────────────────────────────────────────────
    scaler = StandardScaler()
    X_flat = X.reshape(-1, INPUT_DIM)
    X_flat = scaler.fit_transform(X_flat)
    X_scaled = X_flat.reshape(-1, SEQ_LEN, INPUT_DIM).astype(np.float32)

    # ── Save arrays ───────────────────────────────────────────────────────────
    np.save(os.path.join(OUT_DIR, "lstm_sequences.npy"), X_scaled)
    np.save(os.path.join(OUT_DIR, "lstm_labels.npy"),    y)

    scaler_path = os.path.join(OUT_DIR, "lstm_scaler_params.pkl")
    with open(scaler_path, "wb") as f:
        pickle.dump(scaler, f)

    print(f"  ✓ lstm_sequences.npy  {X_scaled.shape}")
    print(f"  ✓ lstm_labels.npy     {y.shape}")
    print(f"  ✓ lstm_scaler_params.pkl")

    return X_scaled, y, scaler, INPUT_DIM


# 5. PLAYER DATA
def process_player_data() -> pd.DataFrame:
    print("\n" + "="*60)
    print("  PROCESSING player data")
    print("="*60)

    # Always use the REAL player data from PlayerData.csv
    # The synthetic player data uses generated names that don't match credentials
    real_player_csv = os.path.join(os.path.dirname(BASE_DIR), "PlayerData.csv")
    synth_path = os.path.join(RAW_DIR, "synthetic_player_data.csv")

    if os.path.exists(real_player_csv):
        print(f"  Using real player data: {real_player_csv}")
        df = pd.read_csv(real_player_csv)

        # Drop index column if present
        if "Unnamed: 0" in df.columns:
            df = df.drop(columns=["Unnamed: 0"])

        # Snake-case column names
        df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]

        # Height → cm
        def _height_to_cm(h):
            import re
            if pd.isna(h) or str(h).strip() == "-": return np.nan
            h = str(h).strip()
            ft = re.search(r'(\d+)\s*ft', h)
            inch = re.search(r'(\d+)\s*in', h)
            return round((int(ft.group(1)) if ft else 0) * 30.48 + (int(inch.group(1)) if inch else 0) * 2.54, 2)

        def _weight_to_kg(w):
            import re
            if pd.isna(w) or str(w).strip() == "-": return np.nan
            m = re.search(r'[\d.]+', str(w))
            return float(m.group()) if m else np.nan

        df["height_cm"] = df["height"].apply(_height_to_cm)
        df["height_cm"] = df["height_cm"].fillna(df["height_cm"].median())
        df = df.drop(columns=["height"], errors="ignore")

        df["weight_kg"] = df["weight"].apply(_weight_to_kg)
        df["weight_kg"] = df["weight_kg"].fillna(df["weight_kg"].median())
        df = df.drop(columns=["weight"], errors="ignore")

        # Born → age
        def _born_to_age(b):
            if pd.isna(b) or str(b).strip() == "-": return np.nan
            try: return float(2024 - int(str(b).strip()[-4:]))
            except: return np.nan
        df["age"] = df["born"].apply(_born_to_age)
        df["age"] = df["age"].fillna(df["age"].median())
        df = df.drop(columns=["born"], errors="ignore")

        # Canonical position
        def _pos(p):
            p = str(p).strip().lower()
            if "all" in p: return "All Rounder"
            if "raider" in p: return "Raider"
            if "defender" in p: return "Defender"
            return "All Rounder"
        df["position"] = df["position"].apply(_pos)

        # Canonical team names
        TEAM_CANONICAL = {
            "u.p. yoddhas": "U.P. Yoddha", "u.p. yoddha": "U.P. Yoddha",
            "up yoddhas": "U.P. Yoddha", "gujarat giants": "Gujarat Fortunegiants",
            "gujarat fortunegiants": "Gujarat Fortunegiants", "gujrat giants": "Gujarat Fortunegiants",
            "dabang delhi k.c.": "Dabang Delhi K.C.", "dabang delhi kc": "Dabang Delhi K.C.",
            "bengal warriors": "Bengal Warriors", "bengal warriorz": "Bengal Warriors",
            "bengaluru bulls": "Bengaluru Bulls", "haryana steelers": "Haryana Steelers",
            "jaipur pink panthers": "Jaipur Pink Panthers", "patna pirates": "Patna Pirates",
            "puneri paltan": "Puneri Paltan", "tamil thalaivas": "Tamil Thalaivas",
            "telugu titans": "Telugu Titans", "u mumba": "U Mumba",
        }
        df["team"] = df["team"].apply(lambda x: TEAM_CANONICAL.get(str(x).strip().lower(), str(x).strip()))

        # Cap percentages
        for col in ["tackle_success_rate", "successful_raid_percentage", "not_out_percentage"]:
            if col in df.columns:
                df[col] = df[col].clip(0, 100)

        # Filter zero-match players — KEEP THEM but flag them
        # They still have biographical data (team, position, nationality, height, weight)
        df["has_match_data"] = (df["match_played"] > 0).astype(int)
        zero_match = (df["match_played"] == 0).sum()
        print(f"  Zero-match players kept (flagged): {zero_match}")

    else:
        print(f"  Real player data not found, using synthetic: {synth_path}")
        df = pd.read_csv(synth_path)
        before = len(df)
        df = df[df["match_played"] > 0].reset_index(drop=True)
        print(f"  Zero-match filter: removed {before - len(df)} rows")

    # ── Derived features ──────────────────────────────────────────────────────
    df["points_per_match"] = (df["points"] / df["match_played"]).round(4)
    df["raids_per_match"]  = (df["raids"]  / df["match_played"]).round(4)

    # ── Composite performance scores ──────────────────────────────────────────
    df["raider_score"] = (
        df["successful_raid_percentage"].clip(0, 100) * 0.40 +
        (df["points_per_match"].clip(0, 20) / 20 * 100) * 0.35 +
        (df["super_raids"].clip(0, 15) / 15 * 100) * 0.15 +
        (df["super_10s"].clip(0, 10) / 10 * 100) * 0.10
    ).round(2)

    df["defender_score"] = (
        df["tackle_success_rate"].clip(0, 100) * 0.50 +
        (df["high_5s"].clip(0, 10) / 10 * 100) * 0.30 +
        (df["super_tackles"].clip(0, 10) / 10 * 100) * 0.20
    ).round(2)

    df["overall_score"] = df.apply(lambda r: (
        r["raider_score"]   if r["position"] == "Raider"
        else r["defender_score"] if r["position"] == "Defender"
        else (r["raider_score"] * 0.5 + r["defender_score"] * 0.5)
    ), axis=1).round(2)

    # ── Fill NaN ──────────────────────────────────────────────────────────────
    df = df.fillna(0)

    # ── Validate ──────────────────────────────────────────────────────────────
    assert df.isnull().sum().sum() == 0
    print(f"  Final: {len(df):,} players | "
          f"Positions: {df['position'].value_counts().to_dict()}")

    return _save_csv(df, "player_data_processed.csv")


# MAIN
if __name__ == "__main__":
    print("\n╔══════════════════════════════════════════════════════════╗")
    print("║       KabaddiIQ — Data Preprocessing Pipeline           ║")
    print("╚══════════════════════════════════════════════════════════╝")

    matches = process_match_results()
    teams   = process_team_stats()
    _       = build_rf_features(matches, teams)
    _       = build_lstm_sequences()
    _       = process_player_data()

    print("\n╔══════════════════════════════════════════════════════════╗")
    print("║  Preprocessing complete.                                 ║")
    print("║  Clean files → backend/data/processed/                  ║")
    print("║                                                          ║")
    print("║  Next: python train_models.py                           ║")
    print("╚══════════════════════════════════════════════════════════╝\n")
