import os
import time
import pickle
import logging
import numpy as np
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from supabase import create_client, Client as Client_Supa
from dotenv import load_dotenv
import pandas as pd
from typing import List, Optional
from auth import get_current_user, require_coach, get_optional_user
from cache import (
    get_cached_players, set_cached_players, invalidate_players,
    get_cached_teams, set_cached_teams, invalidate_teams,
    get_metrics, record_query_time,
)

logger = logging.getLogger(__name__)

load_dotenv()

app = FastAPI(title="KabaddiIQ Analytics API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_KEY", "")

if SUPABASE_URL and SUPABASE_KEY:
    supabase: Client_Supa = create_client(SUPABASE_URL, SUPABASE_KEY)
else:
    supabase = None

# ---- MODELS ----
class MatchState(BaseModel):
    score_diff: int
    minutes_remaining: int
    raid_success_rate: float

class WinProbRequest(BaseModel):
    score_diff: Optional[int] = None
    minutes_remaining: Optional[int] = None
    raid_success_rate: Optional[float] = None
    sequence: Optional[List[MatchState]] = None

class TimeoutRequest(BaseModel):
    score_diff: int
    minutes_remaining: int
    raid_success_rate: float

class MatchOutcomeRequest(BaseModel):
    home_team_id: str
    away_team_id: str

class SubstitutionRequest(BaseModel):
    position: str
    current_player: Optional[str] = None
    team_id: Optional[str] = None   # team name to restrict recommendations to
    top_n: int = 5

class TacticalAdvicePlayer(BaseModel):
    name: str
    role: str
    pts: int = 0
    err: int = 0

class TacticalAdviceRequest(BaseModel):
    mode: str                                    # "macro" | "micro"
    minute: Optional[int] = 20                  # current match minute (1-40)
    # Macro fields
    own_raid: Optional[int] = 0
    own_def: Optional[int] = 0
    opp_raid: Optional[int] = 0
    opp_def: Optional[int] = 0
    # Micro fields
    players: Optional[List[TacticalAdvicePlayer]] = None

# ── ML Model Loading ──────────────────────────────────────────────────────────
MODEL_DIR  = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
PROC_DIR   = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "processed")
TEAM_CSV   = os.path.join(PROC_DIR, "team_records_processed.csv")

# ── Player performance data ───────────────────────────────────────────────────
_player_df = None

def _load_player_data():
    global _player_df
    if _player_df is not None:
        return
    player_csv = os.path.join(PROC_DIR, "player_data_processed.csv")
    if os.path.exists(player_csv):
        _player_df = pd.read_csv(player_csv)
        print(f"✓ Player data loaded ({len(_player_df)} players)")
    else:
        print("⚠ Player data not found — run preprocess.py first")

# Random Forest — pre-match outcome
_rf_model    = None
_rf_features = None
_team_stats  = None

def _load_rf():
    global _rf_model, _rf_features, _team_stats
    if _rf_model is not None:
        return
    rf_path   = os.path.join(MODEL_DIR, "rf_model.pkl")
    feat_path = os.path.join(MODEL_DIR, "rf_feature_names.pkl")
    if os.path.exists(rf_path) and os.path.exists(feat_path):
        with open(rf_path, "rb") as f:
            _rf_model = pickle.load(f)
        with open(feat_path, "rb") as f:
            _rf_features = pickle.load(f)
        if os.path.exists(TEAM_CSV):
            df = pd.read_csv(TEAM_CSV)
            df["team_norm"] = df["team"].str.strip().str.lower()
            _team_stats = df.set_index("team_norm")
        print("✓ Random Forest loaded")
    else:
        print("⚠ RF model not found — run train_models.py first")

# LSTM — live in-game win probability
_lstm_model  = None
_lstm_scaler = None
_lstm_cfg    = {}

def _load_lstm():
    global _lstm_model, _lstm_scaler, _lstm_cfg
    if _lstm_model is not None:
        return
    try:
        import torch
        import torch.nn as nn

        lstm_path   = os.path.join(MODEL_DIR, "lstm_model.pt")
        scaler_path = os.path.join(MODEL_DIR, "scaler.pkl")

        if not os.path.exists(lstm_path):
            print("⚠ LSTM model not found — run train_models.py first")
            return

        ckpt = torch.load(lstm_path, map_location="cpu", weights_only=False)
        _lstm_cfg = {
            "input_dim":     ckpt["input_dim"],
            "hidden_dim":    ckpt["hidden_dim"],
            "num_layers":    ckpt["num_layers"],
            "seq_len":       ckpt["seq_len"],
            "bidirectional": ckpt.get("bidirectional", False),
        }

        # Support both old unidirectional and new bidirectional architecture
        class KabaddiLSTM(nn.Module):
            def __init__(self, input_dim, hidden_dim, num_layers, bidirectional=False):
                super().__init__()
                self.bidirectional = bidirectional
                self.lstm = nn.LSTM(
                    input_dim, hidden_dim, num_layers,
                    batch_first=True, dropout=0.3,
                    bidirectional=bidirectional,
                )
                out_dim = hidden_dim * 2 if bidirectional else hidden_dim
                if bidirectional:
                    self.attn = nn.Linear(out_dim, 1)
                    self.head = nn.Sequential(
                        nn.Linear(out_dim, 64), nn.ReLU(),
                        nn.Dropout(0.2), nn.Linear(64, 32), nn.ReLU(),
                        nn.Linear(32, 1), nn.Sigmoid()
                    )
                else:
                    self.head = nn.Sequential(
                        nn.Linear(out_dim, 32), nn.ReLU(),
                        nn.Dropout(0.2), nn.Linear(32, 1), nn.Sigmoid()
                    )

            def forward(self, x):
                out, _ = self.lstm(x)
                if self.bidirectional:
                    import torch as _torch
                    attn_w = _torch.softmax(self.attn(out), dim=1)
                    ctx    = (attn_w * out).sum(dim=1)
                    return self.head(ctx).squeeze(1)
                else:
                    return self.head(out[:, -1, :]).squeeze(1)

        model = KabaddiLSTM(
            _lstm_cfg["input_dim"],
            _lstm_cfg["hidden_dim"],
            _lstm_cfg["num_layers"],
            _lstm_cfg["bidirectional"],
        )
        model.load_state_dict(ckpt["model_state"])
        model.eval()
        _lstm_model = model

        with open(scaler_path, "rb") as f:
            _lstm_scaler = pickle.load(f)

        bidir_label = "bidirectional" if _lstm_cfg["bidirectional"] else "unidirectional"
        val_acc  = ckpt.get("val_accuracy",  "?")
        test_acc = ckpt.get("test_accuracy", "?")
        if isinstance(val_acc, float):
            print(f"✓ LSTM loaded ({bidir_label}) — val_acc={val_acc:.3f} test_acc={test_acc:.3f}")
        else:
            print(f"✓ LSTM loaded ({bidir_label})")
    except Exception as e:
        print(f"⚠ LSTM load error: {e}")

# Load all at startup
_load_rf()
_load_lstm()
_load_player_data()


# ── LSTM inference helper ──────────────────────────────────────────────────────
def lstm_win_prob(sequence: list) -> float:
    """
    sequence: list of dicts with keys score_diff, minutes_remaining,
              raid_success_rate, momentum, all_out (optional)
    Returns: float probability 0-1 that team1 wins
    """
    if _lstm_model is None or _lstm_scaler is None:
        return _fallback_prob(sequence)

    import torch

    seq_len   = _lstm_cfg["seq_len"]
    input_dim = _lstm_cfg["input_dim"]  # 4 (old) or 5 (new with all_out feature)

    # Build feature matrix
    rows = []
    for s in sequence:
        momentum  = s.get("momentum", 0.0)
        all_out   = s.get("all_out", 0.0)
        row = [
            float(s["score_diff"]),
            float(s["minutes_remaining"]),
            float(s["raid_success_rate"]),
            float(momentum),
        ]
        if input_dim >= 5:
            row.append(float(all_out))
        rows.append(row[:input_dim])

    # Pad or truncate to seq_len
    if len(rows) < seq_len:
        pad_row = [0.0, float(seq_len - len(rows)), 50.0, 0.0, 0.0][:input_dim]
        pad = [pad_row] * (seq_len - len(rows))
        rows = pad + rows
    else:
        rows = rows[-seq_len:]

    arr = np.array(rows, dtype=np.float32)
    arr = _lstm_scaler.transform(arr)
    tensor = torch.tensor(arr).unsqueeze(0)  # (1, seq_len, input_dim)

    with torch.no_grad():
        prob = _lstm_model(tensor).item()

    return float(np.clip(prob, 0.05, 0.95))


def _fallback_prob(sequence: list) -> float:
    """Simple math fallback if model not loaded."""
    if not sequence:
        return 0.5
    s = sequence[-1]
    score_diff        = float(s.get("score_diff", 0))
    minutes_remaining = float(s.get("minutes_remaining", 40))
    raid_success_rate = float(s.get("raid_success_rate", 50))
    base = 50.0 + score_diff * 2
    base += (40 - minutes_remaining) * 0.5 * (1 if score_diff >= 0 else -1)
    base += (raid_success_rate - 50) * 0.3
    return float(np.clip(base, 5, 95) / 100)


# ── RF inference helper ────────────────────────────────────────────────────────
RF_FEAT_KEYS = [
    "win_rate", "avg_pts", "raid_success_rate", "tackle_success_rate",
    "avg_raid_pts", "avg_tackle_pts", "all_outs_inflicted", "all_outs_conceded",
    "super_raids", "super_tackles", "dod_raid_pts",
    "tackles_per_game", "raids_per_game", "all_outs_per_game", "pts_conceded_per_game"
]

def rf_predict_outcome(team1_name: str, team2_name: str):
    """
    Returns (predicted_winner_name, confidence_float)
    Falls back to weighted formula if model not loaded.
    """
    if _rf_model is None or _team_stats is None:
        return None, 0.5

    t1 = team1_name.strip().lower()
    t2 = team2_name.strip().lower()

    if t1 not in _team_stats.index or t2 not in _team_stats.index:
        return None, 0.5

    # Get available feature keys (handle old vs new feature sets)
    available = [f for f in RF_FEAT_KEYS if f in _team_stats.columns]
    t1_stats = _team_stats.loc[t1, available].values.astype(float)
    t2_stats = _team_stats.loc[t2, available].values.astype(float)
    diff = (t1_stats - t2_stats).reshape(1, -1)

    # New model may have extra match-level features — pad with zeros
    if hasattr(_rf_model, "n_features_in_"):
        n_expected = _rf_model.n_features_in_
    elif hasattr(_rf_model, "estimators_"):
        # VotingClassifier — check first estimator
        try:
            n_expected = _rf_model.estimators_[0].n_features_in_
        except Exception:
            n_expected = diff.shape[1]
    else:
        n_expected = diff.shape[1]

    if diff.shape[1] < n_expected:
        pad = np.zeros((1, n_expected - diff.shape[1]))
        diff = np.hstack([diff, pad])
    elif diff.shape[1] > n_expected:
        diff = diff[:, :n_expected]

    prob_t1 = _rf_model.predict_proba(diff)[0][1]
    winner  = team1_name if prob_t1 >= 0.5 else team2_name
    conf    = float(np.clip(max(prob_t1, 1 - prob_t1), 0.5, 0.95))
    return winner, conf


# ---- ENDPOINTS ----

@app.get("/api/teams")
def get_teams():
    cached = get_cached_teams()
    if cached is not None:
        return cached
    if not supabase:
        return []
    t0 = time.time()
    res = supabase.table("teams").select("*").execute()
    record_query_time((time.time() - t0) * 1000, "/api/teams")
    set_cached_teams(res.data)
    return res.data


@app.get("/api/metrics")
def get_api_metrics():
    """Returns cache hit rates, average query time, and error rate."""
    return get_metrics()

@app.get("/api/players/analysis")
def get_player_analysis(position: str = None, team: str = None, top_n: int = 20):
    """Returns player data with performance scores.
    Priority: Supabase players table → CSV fallback (pre-migration).
    """
    cache_key = f"players:{position or 'all'}:{team or 'all'}:{top_n}"
    cached = get_cached_players(cache_key)
    if cached is not None:
        return cached

    # ── Try Supabase first ────────────────────────────────────────────────────
    supabase_rows = []
    if supabase:
        try:
            t0 = time.time()
            query = supabase.table("players").select("*, teams(name)").order("overall_score", desc=True)
            if position:
                pos_map = {"raider": "Raider", "defender": "Defender", "all rounder": "All Rounder"}
                pos = pos_map.get(position.strip().lower(), position.strip())
                query = query.eq("position", pos)
            query = query.limit(top_n * 3 if team else top_n)  # fetch more when filtering by team
            res = query.execute()
            record_query_time((time.time() - t0) * 1000, "/api/players/analysis")
            supabase_rows = res.data or []
        except Exception as e:
            logger.warning("Supabase player query failed, falling back to CSV: %s", e)

    # ── If Supabase has data, use it ──────────────────────────────────────────
    if supabase_rows:
        if team:
            team_lower = team.strip().lower()
            supabase_rows = [
                r for r in supabase_rows
                if team_lower in (r.get("teams", {}) or {}).get("name", "").lower()
                or team_lower in (r.get("team_name") or "").lower()
            ]
        supabase_rows = supabase_rows[:top_n]

        result = []
        for row in supabase_rows:
            team_name = (row.get("teams") or {}).get("name") or row.get("team_name") or ""
            result.append({
                "name":                row.get("name", ""),
                "team":                team_name,
                "position":            row.get("position", ""),
                "nationality":         row.get("nationality", "India"),
                "height_cm":           round(float(row.get("height") or 0), 1),
                "weight_kg":           round(float(row.get("weight") or 0), 1),
                "age":                 int(row.get("born") or 0),
                "has_match_data":      1 if int(row.get("matches_played") or 0) > 0 else 0,
                "overall_score":       round(float(row.get("overall_score") or 0), 2),
                "raider_score":        round(float(row.get("raider_score") or 0), 2),
                "defender_score":      round(float(row.get("defender_score") or 0), 2),
                "points_per_match":    round(float(row.get("points_per_match") or 0), 2),
                "successful_raid_pct": round(float(row.get("successful_raid_pct") or 0), 2),
                "tackle_success_rate": round(float(row.get("tackle_success_rate") or 0), 2),
                "super_raids":         int(row.get("super_raids") or 0),
                "super_10s":           int(row.get("super_10s") or 0),
                "high_5s":             int(row.get("high_5s") or 0),
                "matches_played":      int(row.get("matches_played") or 0),
                "raids_per_match":     round(float(row.get("raids_per_match") or 0), 2),
                "total_points":        int(row.get("points") or 0),
                "career_best_points":  int(row.get("career_best_points") or 0),
                "not_out_percentage":  round(float(row.get("not_out_pct") or 0), 2),
                "total_raids":         int(row.get("raids") or 0),
                "successful_raids":    int(row.get("successful_raids") or 0),
                "unsuccessful_raids":  int(row.get("unsuccessful_raids") or 0),
                "empty_raids":         int(row.get("empty_raids") or 0),
                "raid_touch_points":   int(row.get("raid_touch_points") or 0),
                "raid_bonus_points":   int(row.get("raid_bonus_points") or 0),
                "total_raid_points":   int(row.get("total_raid_points") or 0),
                "total_tackles":       int(row.get("tackles") or 0),
                "successful_tackles":  int(row.get("successful_tackles") or 0),
                "unsuccessful_tackles":int(row.get("unsuccessful_tackles") or 0),
                "tackle_bonus_points": int(row.get("tackle_bonus_points") or 0),
                "super_tackles":       int(row.get("super_tackles") or 0),
            })
        set_cached_players(cache_key, result)
        return result

    # ── CSV fallback (players table empty / pre-migration) ────────────────────
    logger.info("Supabase players table empty — serving from CSV fallback")
    if _player_df is None:
        raise HTTPException(status_code=503, detail="Player data unavailable")

    df = _player_df.copy()
    if position:
        pos_map = {"raider": "Raider", "defender": "Defender", "all rounder": "All Rounder"}
        pos = pos_map.get(position.strip().lower(), position.strip())
        df = df[df["position"] == pos]
    if team:
        df = df[df["team"].str.lower().str.contains(team.strip().lower(), na=False)]
    df = df.sort_values("overall_score", ascending=False).head(top_n)

    result = []
    for _, row in df.iterrows():
        result.append({
            "name":                row["name"],
            "team":                row["team"],
            "position":            row["position"],
            "nationality":         row.get("nationality", "India"),
            "height_cm":           round(float(row.get("height_cm", 0) or 0), 1),
            "weight_kg":           round(float(row.get("weight_kg", 0) or 0), 1),
            "age":                 int(row.get("age", 0) or 0),
            "has_match_data":      int(row.get("has_match_data", 1)),
            "overall_score":       round(float(row["overall_score"]), 2),
            "raider_score":        round(float(row["raider_score"]), 2),
            "defender_score":      round(float(row["defender_score"]), 2),
            "points_per_match":    round(float(row["points_per_match"]), 2),
            "successful_raid_pct": round(float(row["successful_raid_percentage"]), 2),
            "tackle_success_rate": round(float(row["tackle_success_rate"]), 2),
            "super_raids":         int(row["super_raids"]),
            "super_10s":           int(row["super_10s"]),
            "high_5s":             int(row["high_5s"]),
            "matches_played":      int(row["match_played"]),
            "raids_per_match":     round(float(row["raids_per_match"]), 2),
            "total_points":        int(row["points"]),
            "career_best_points":  int(row["career_best_points"]),
            "not_out_percentage":  round(float(row["not_out_percentage"]), 2),
            "total_raids":         int(row["raids"]),
            "successful_raids":    int(row["successful_raids"]),
            "unsuccessful_raids":  int(row["unsuccessful_raids"]),
            "empty_raids":         int(row["empty_raid"]),
            "raid_touch_points":   int(row["raid_touch_points"]),
            "raid_bonus_points":   int(row["raid_bonus_points"]),
            "total_raid_points":   int(row["total_raid_points"]),
            "total_tackles":       int(row["tackles"]),
            "successful_tackles":  int(row["successful_tackles"]),
            "unsuccessful_tackles":int(row["unsuccessful_tackles"]),
            "tackle_bonus_points": int(row["tackle_bonus_points"]),
            "super_tackles":       int(row["super_tackles"]),
        })
    set_cached_players(cache_key, result)
    return result

@app.post("/api/predict/win-probability")
def predict_win_probability(req: WinProbRequest):
    """
    LSTM-powered live in-game win probability.
    Accepts either a full sequence of MatchState objects (preferred)
    or a single snapshot (score_diff, minutes_remaining, raid_success_rate).
    """
    if req.sequence is not None and len(req.sequence) > 0:
        seq = [
            {
                "score_diff":        s.score_diff,
                "minutes_remaining": s.minutes_remaining,
                "raid_success_rate": s.raid_success_rate,
                "momentum":          0.0,
            }
            for s in req.sequence
        ]
    else:
        seq = [{
            "score_diff":        req.score_diff        if req.score_diff        is not None else 0,
            "minutes_remaining": req.minutes_remaining if req.minutes_remaining is not None else 40,
            "raid_success_rate": req.raid_success_rate if req.raid_success_rate is not None else 50.0,
            "momentum":          0.0,
        }]

    home_win_prob = lstm_win_prob(seq)
    model_used    = "lstm" if _lstm_model is not None else "fallback_formula"

    return {
        "home_win_prob": round(home_win_prob, 4),
        "model":         model_used,
    }

@app.post("/api/predict/timeout")
def predict_timeout(req: TimeoutRequest):
    take_timeout = "Continue Play"
    reason = "Current momentum is acceptable"

    if req.minutes_remaining < 5 and req.score_diff < -3:
        take_timeout = "Take Timeout Now"
        reason = "You are trailing with little time left"
    elif req.raid_success_rate < 35:
        take_timeout = "Take Timeout Now"
        reason = "Raid success rate is critically low"

    return {
        "advice": take_timeout,
        "reason": reason
    }

@app.post("/api/predict/match-outcome")
def predict_match_outcome(req: MatchOutcomeRequest):
    """
    Random Forest pre-match outcome predictor.
    Uses team performance stats from team_records_processed.csv.
    Falls back to weighted formula if team names not in training data or Supabase unavailable.
    """
    # Resolve team names — try Supabase first, fall back to using IDs as names
    team_a_name = req.home_team_id
    team_b_name = req.away_team_id
    team_a_data = {}
    team_b_data = {}

    if supabase:
        team_a_res = supabase.table("teams").select("*").eq("id", req.home_team_id).limit(1).execute()
        team_b_res = supabase.table("teams").select("*").eq("id", req.away_team_id).limit(1).execute()
        if team_a_res.data:
            team_a_data = team_a_res.data[0]
            team_a_name = team_a_data.get("name", req.home_team_id)
        if team_b_res.data:
            team_b_data = team_b_res.data[0]
            team_b_name = team_b_data.get("name", req.away_team_id)

    # Try RF model first
    winner, confidence = rf_predict_outcome(team_a_name, team_b_name)
    model_used = "random_forest"

    # Fallback to weighted formula if RF couldn't match team names
    if winner is None:
        model_used = "weighted_formula"

        def calc_score(team):
            avg_pts  = float(team.get("avg_points_scored", 0))
            games    = max(float(team.get("games", 1)), 1)
            raids    = float(team.get("successful_raids", 0))
            tackles  = float(team.get("successful_tackles", 0))
            all_outs = float(team.get("all_outs_inflicted", 0))
            return (avg_pts * 0.4) + ((raids / games) * 0.3) + \
                   ((tackles / games) * 0.2) + ((all_outs / games) * 0.1)

        score_a = calc_score(team_a_data)
        score_b = calc_score(team_b_data)
        winner  = team_a_name if score_a >= score_b else team_b_name
        denom   = max(score_a, score_b)
        confidence = float(np.clip(abs(score_a - score_b) / denom if denom > 0 else 0.5, 0.5, 0.95))

    return {
        "predicted_winner": winner,
        "confidence":       round(confidence, 4),
        "model":            model_used,
    }


@app.post("/api/predict/tactical-advice")
def predict_tactical_advice(req: TacticalAdviceRequest):
    """
    LSTM-powered tactical advice for the Tactical Analysis module.

    Macro mode: uses own/opp raid+defence points + minute to build a match-state
                sequence, runs LSTM, then maps probability + context to advice.
    Micro mode: uses per-player pts/errors to identify key players, then also
                runs LSTM on the aggregate state for probability context.

    Returns:
        win_prob      – LSTM win probability (0-100 %)
        model         – "lstm" | "fallback_formula"
        advice        – primary tactical recommendation string
        secondary     – secondary observation string (may be empty)
        urgency       – "low" | "medium" | "high" | "critical"
    """
    minute = max(1, min(40, req.minute or 20))
    minutes_remaining = max(1, 40 - minute)

    if req.mode == "macro":
        own_raid = req.own_raid or 0
        own_def  = req.own_def  or 0
        opp_raid = req.opp_raid or 0
        opp_def  = req.opp_def  or 0

        # Zero-input guard
        if own_raid == 0 and own_def == 0 and opp_raid == 0 and opp_def == 0:
            return {
                "win_prob": None,
                "model": "none",
                "advice": "Data required before recommendation can be generated.",
                "secondary": "",
                "urgency": "low",
            }

        own_total  = own_raid + own_def
        opp_total  = opp_raid + opp_def
        score_diff = own_total - opp_total

        # Raid success rate: own raid pts as % of own total score
        raid_sr = round((own_raid / own_total) * 100, 1) if own_total > 0 else 50.0

        # Build a synthetic sequence up to current minute so LSTM has context
        # We interpolate score growth linearly across minutes played
        seq = []
        for m in range(1, minute + 1):
            frac = m / minute
            seq.append({
                "score_diff":        round(score_diff * frac),
                "minutes_remaining": max(1, 40 - m),
                "raid_success_rate": raid_sr,
                "momentum":          0.0,
            })

        prob = lstm_win_prob(seq)
        model_used = "lstm" if _lstm_model is not None else "fallback_formula"
        prob_pct = round(prob * 100, 1)

        # ── Advice logic driven by LSTM probability + context ──────────────
        # Momentum: compare prob at 75% through match vs now
        mid_idx = max(0, len(seq) // 2)
        mid_prob = lstm_win_prob(seq[:mid_idx]) if mid_idx > 0 else prob
        momentum_delta = prob - mid_prob  # positive = improving

        urgency = "low"
        advice  = ""
        secondary = ""

        if prob >= 0.70:
            urgency = "low"
            advice  = (
                f"Strong position at {prob_pct}% win probability. "
                "Slow the game down — reduce raid frequency and force the opponent into Do-or-Die raids."
            )
            if raid_sr < 45:
                secondary = f"Raid efficiency is low ({raid_sr:.0f}%). Rotate the lead raider to protect the lead."
        elif prob >= 0.55:
            urgency = "medium"
            if momentum_delta > 0.05:
                advice = (
                    f"Slight edge at {prob_pct}% and momentum is building. "
                    "Maintain raid pressure and keep the defensive chain tight."
                )
            else:
                advice = (
                    f"Marginal lead at {prob_pct}% but momentum is flat. "
                    "Increase raid aggression to extend the gap before the final phase."
                )
            if score_diff > 0 and minutes_remaining <= 10:
                secondary = f"Only {minutes_remaining} minutes left — protect the {score_diff}-point lead with disciplined defence."
        elif prob >= 0.40:
            urgency = "medium"
            advice = (
                f"Match is evenly contested at {prob_pct}%. "
                "Push for an all-out to swing momentum — target the weakest defender with your best raider."
            )
            if raid_sr < 40:
                secondary = f"Raid success rate is only {raid_sr:.0f}%. Switch to bonus-point focused raids to reduce risk."
                urgency = "high"
        elif prob >= 0.25:
            urgency = "high"
            advice = (
                f"Losing ground at {prob_pct}% win probability. "
                "Deploy aggressive 5-1 raiding splits and force opponent Do-or-Die raids immediately."
            )
            if minutes_remaining <= 8:
                secondary = f"Critical window — {minutes_remaining} minutes remaining. Consider calling a timeout to reset."
                urgency = "critical"
            else:
                secondary = f"Score deficit is {abs(score_diff)} points. An all-out would close the gap significantly."
        else:
            urgency = "critical"
            advice = (
                f"Critical deficit — win probability at {prob_pct}%. "
                "All-out attack required: maximum raid aggression, force every possible Do-or-Die situation."
            )
            secondary = (
                f"Down by {abs(score_diff)} with {minutes_remaining} minutes left. "
                "Call a timeout now to reorganise and reset player stamina."
            )

        return {
            "win_prob":  prob_pct,
            "model":     model_used,
            "advice":    advice,
            "secondary": secondary,
            "urgency":   urgency,
        }

    else:  # micro mode
        players = req.players or []
        if not players or all(p.pts == 0 and p.err == 0 for p in players):
            return {
                "win_prob": None,
                "model": "none",
                "advice": "Data required before recommendation can be generated.",
                "secondary": "",
                "urgency": "low",
            }

        # Aggregate state for LSTM
        total_pts  = sum(p.pts for p in players)
        total_err  = sum(p.err for p in players)
        score_diff = total_pts - total_err   # rough proxy
        raid_sr    = round((total_pts / max(total_pts + total_err, 1)) * 100, 1)

        seq = [{
            "score_diff":        score_diff,
            "minutes_remaining": minutes_remaining,
            "raid_success_rate": raid_sr,
            "momentum":          0.0,
        }]
        prob = lstm_win_prob(seq)
        model_used = "lstm" if _lstm_model is not None else "fallback_formula"
        prob_pct = round(prob * 100, 1)

        # Find key players
        top_scorer  = max(players, key=lambda p: p.pts)
        top_error   = max(players, key=lambda p: p.err)

        urgency   = "low"
        advice    = ""
        secondary = ""

        if top_error.err > top_scorer.pts:
            urgency = "critical"
            advice  = (
                f"{top_error.name} has {top_error.err} errors — more than the squad's top scorer. "
                "Substitute immediately to stop the bleeding."
            )
            secondary = (
                f"Win probability is {prob_pct}%. "
                f"Shift tactical focus to {top_scorer.name} ({top_scorer.pts} pts) as the primary threat."
            )
        elif top_scorer.pts >= 5:
            urgency = "low"
            advice  = (
                f"{top_scorer.name} is dominating the {top_scorer.role.lower()} phase with {top_scorer.pts} points. "
                "Channel all tactical focus through them — give them maximum raiding opportunities."
            )
            if top_error.err >= 3:
                secondary = (
                    f"Watch {top_error.name} — {top_error.err} errors is a warning sign. "
                    "Consider rotating them before fatigue compounds."
                )
                urgency = "medium"
        elif top_error.err >= 3:
            urgency = "medium"
            advice  = (
                f"{top_error.name} is showing fatigue with {top_error.err} errors. "
                "Issue a tactical warning or substitute a fresh player."
            )
            secondary = f"Current win probability: {prob_pct}%. Keep pressure on to maintain position."
        else:
            urgency = "low"
            advice  = (
                "Squad is operating at balanced efficiency. "
                "Continue staggered rotations to manage stamina across the remaining minutes."
            )
            secondary = f"Win probability: {prob_pct}%. No immediate tactical changes required."

        return {
            "win_prob":  prob_pct,
            "model":     model_used,
            "advice":    advice,
            "secondary": secondary,
            "urgency":   urgency,
        }


@app.post("/api/predict/substitution")
def predict_substitution(req: SubstitutionRequest, user: dict = Depends(get_optional_user)):
    """
    Player substitution recommender.
    Priority: Supabase players table → CSV fallback (pre-migration).
    """
    if req.team_id and user and user.get("role") != "coach":
        raise HTTPException(status_code=403, detail="Coach role required for team-specific substitutions")

    pos_map = {"raider": "Raider", "defender": "Defender", "all rounder": "All Rounder"}
    pos = pos_map.get(req.position.strip().lower(), req.position.strip())
    cache_key = f"sub:{pos}:{req.team_id or 'all'}:{req.top_n}"
    cached = get_cached_players(cache_key)

    if cached is None:
        # ── Try Supabase ──────────────────────────────────────────────────────
        supabase_rows = []
        if supabase:
            try:
                t0 = time.time()
                query = supabase.table("players").select("*, teams(name)").eq("position", pos).order("overall_score", desc=True)
                res = query.execute()
                record_query_time((time.time() - t0) * 1000, "/api/predict/substitution")
                supabase_rows = res.data or []
            except Exception as e:
                logger.warning("Supabase substitution query failed, falling back to CSV: %s", e)

        if supabase_rows:
            if req.team_id:
                team_lower = req.team_id.strip().lower()
                supabase_rows = [
                    r for r in supabase_rows
                    if team_lower in (r.get("teams", {}) or {}).get("name", "").lower()
                ]
            if req.current_player:
                supabase_rows = [r for r in supabase_rows if r.get("name", "").lower() != req.current_player.strip().lower()]

            cached = []
            for row in supabase_rows:
                team_name = (row.get("teams") or {}).get("name") or ""
                cached.append({
                    "name":                row.get("name", ""),
                    "team":                team_name,
                    "position":            row.get("position", ""),
                    "overall_score":       round(float(row.get("overall_score") or 0), 2),
                    "raider_score":        round(float(row.get("raider_score") or 0), 2),
                    "defender_score":      round(float(row.get("defender_score") or 0), 2),
                    "points_per_match":    round(float(row.get("points_per_match") or 0), 2),
                    "successful_raid_pct": round(float(row.get("successful_raid_pct") or 0), 2),
                    "tackle_success_rate": round(float(row.get("tackle_success_rate") or 0), 2),
                    "super_raids":         int(row.get("super_raids") or 0),
                    "high_5s":             int(row.get("high_5s") or 0),
                    "matches_played":      int(row.get("matches_played") or 0),
                })
            set_cached_players(cache_key, cached)

        else:
            # ── CSV fallback ──────────────────────────────────────────────────
            if _player_df is None:
                raise HTTPException(status_code=503, detail="Player data unavailable")
            df = _player_df.copy()
            df = df[df["position"] == pos]
            if req.team_id:
                df = df[df["team"].str.lower().str.contains(req.team_id.strip().lower(), na=False)]
            if req.current_player:
                df = df[df["name"].str.lower() != req.current_player.strip().lower()]
            df = df.sort_values("overall_score", ascending=False)
            cached = []
            for _, row in df.iterrows():
                cached.append({
                    "name":                row["name"],
                    "team":                row["team"],
                    "position":            row["position"],
                    "overall_score":       round(float(row["overall_score"]), 2),
                    "raider_score":        round(float(row["raider_score"]), 2),
                    "defender_score":      round(float(row["defender_score"]), 2),
                    "points_per_match":    round(float(row["points_per_match"]), 2),
                    "successful_raid_pct": round(float(row["successful_raid_percentage"]), 2),
                    "tackle_success_rate": round(float(row["tackle_success_rate"]), 2),
                    "super_raids":         int(row["super_raids"]),
                    "high_5s":             int(row["high_5s"]),
                    "matches_played":      int(row["match_played"]),
                })
            set_cached_players(cache_key, cached)

    top = cached[:req.top_n]
    return {
        "position":         pos,
        "recommendations":  top,
        "total_candidates": len(cached),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
