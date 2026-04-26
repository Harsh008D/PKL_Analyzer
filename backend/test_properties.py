"""
Property-based tests for the backend API logic.
Uses Hypothesis to run each property 100 times with random inputs.

Run with:
    pytest backend/test_properties.py -v
"""
import os
import time
import pytest
from unittest.mock import patch, MagicMock
from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

# ── Helpers to import app logic without starting the server ──────────────────

def _make_player(name="Test Player", position="Raider", team="Patna Pirates",
                 overall_score=50.0, successful_raid_pct=60.0,
                 tackle_success_rate=40.0, matches_played=10):
    return {
        "name": name, "position": position, "team_name": team,
        "overall_score": overall_score, "raider_score": overall_score * 0.6,
        "defender_score": overall_score * 0.4, "points_per_match": 5.0,
        "successful_raid_pct": successful_raid_pct,
        "tackle_success_rate": tackle_success_rate,
        "super_raids": 2, "super_10s": 1, "high_5s": 0,
        "matches_played": matches_played, "raids_per_match": 3.0,
        "points": 50, "career_best_points": 15, "not_out_pct": 30.0,
        "raids": 30, "successful_raids": 18, "unsuccessful_raids": 8,
        "empty_raids": 4, "raid_touch_points": 15, "raid_bonus_points": 3,
        "total_raid_points": 18, "tackles": 10, "successful_tackles": 4,
        "unsuccessful_tackles": 6, "tackle_bonus_points": 1, "super_tackles": 0,
        "team_id": "team-uuid-1",
    }


def _build_player_list(n=20):
    positions = ["Raider", "Defender", "All Rounder"]
    teams = ["Patna Pirates", "Jaipur Pink Panthers", "U Mumba", "Bengaluru Bulls"]
    return [
        _make_player(
            name=f"Player {i}",
            position=positions[i % 3],
            team=teams[i % 4],
            overall_score=float(100 - i),
        )
        for i in range(n)
    ]


# ── Simulate the filtering/sorting logic from main.py ────────────────────────

def simulate_player_analysis(rows, position=None, team=None, top_n=20):
    """Mirrors the logic in /api/players/analysis after Supabase returns rows."""
    if position:
        rows = [r for r in rows if r["position"] == position]
    if team:
        team_lower = team.strip().lower()
        rows = [r for r in rows if team_lower in r.get("team_name", "").lower()]
    rows = sorted(rows, key=lambda r: r["overall_score"], reverse=True)
    return rows[:top_n]


# Filter correctness — every returned player must match the applied filter

@given(
    position=st.one_of(
        st.none(),
        st.sampled_from(["Raider", "Defender", "All Rounder"]),
    ),
    team=st.one_of(st.none(), st.sampled_from(["Patna", "Jaipur", "Mumba", "Bengaluru"])),
)
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
def test_filter_correctness(position, team):
    """Every returned player must satisfy the applied filter criteria."""
    all_players = _build_player_list(30)
    results = simulate_player_analysis(all_players, position=position, team=team, top_n=100)

    if position:
        assert all(p["position"] == position for p in results), \
            f"Position filter violated: expected all '{position}'"

    if team:
        assert all(team.lower() in p["team_name"].lower() for p in results), \
            f"Team filter violated: expected all containing '{team}'"


# Sort order — results must always come back sorted by overall_score descending

@given(top_n=st.integers(min_value=1, max_value=50))
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
def test_sort_order_invariant(top_n):
    """Results must be sorted by overall_score descending."""
    all_players = _build_player_list(30)
    results = simulate_player_analysis(all_players, top_n=top_n)
    scores = [r["overall_score"] for r in results]
    assert scores == sorted(scores, reverse=True), \
        f"Sort order violated: {scores}"


# Result count — never return more rows than top_n requested

@given(top_n=st.integers(min_value=1, max_value=500))
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
def test_result_count_bound(top_n):
    """Number of returned records must be <= top_n."""
    all_players = _build_player_list(30)
    results = simulate_player_analysis(all_players, top_n=top_n)
    assert len(results) <= top_n, \
        f"Count bound violated: got {len(results)}, expected <= {top_n}"


# JWT round-trip — encode then decode must give back the same user_id and role

import jwt as pyjwt

TEST_SECRET = "test-secret-for-property-tests"


def create_test_jwt(user_id: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "aud": "authenticated",
        "exp": int(time.time()) + 3600,
        "user_metadata": {"role": role},
    }
    return pyjwt.encode(payload, TEST_SECRET, algorithm="HS256")


def decode_test_jwt(token: str) -> dict:
    payload = pyjwt.decode(token, TEST_SECRET, algorithms=["HS256"], audience="authenticated")
    meta = payload.get("user_metadata") or {}
    return {"user_id": payload["sub"], "role": meta.get("role")}


@given(
    user_id=st.uuids().map(str),
    role=st.sampled_from(["player", "coach"]),
)
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
def test_jwt_claim_roundtrip(user_id, role):
    """JWT encode → decode must preserve user_id and role exactly."""
    token = create_test_jwt(user_id=user_id, role=role)
    claims = decode_test_jwt(token)
    assert claims["user_id"] == user_id, f"user_id mismatch: {claims['user_id']} != {user_id}"
    assert claims["role"] == role, f"role mismatch: {claims['role']} != {role}"


# Cache consistency — two reads within TTL must return identical data

import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from cache import get_cached_players, set_cached_players, invalidate_players


@given(cache_key=st.text(min_size=1, max_size=50, alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"))))
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
def test_cache_hit_consistency(cache_key):
    """Two fetches within TTL window must return identical data."""
    invalidate_players()
    data = _build_player_list(5)
    set_cached_players(cache_key, data)

    first  = get_cached_players(cache_key)
    second = get_cached_players(cache_key)

    assert first is not None, "First cache fetch returned None"
    assert second is not None, "Second cache fetch returned None"
    assert first == second, "Cache returned different data on second fetch"
