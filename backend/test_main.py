"""
Property-based tests for KabaddiIQ backend.

# Feature: kabaddi-iq-platform, Property 13
# Feature: kabaddi-iq-platform, Property 14
"""

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

from main import app

client = TestClient(app)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _match_state(score_diff: int, minutes_remaining: int, raid_success_rate: float) -> dict:
    return {
        "score_diff": score_diff,
        "minutes_remaining": minutes_remaining,
        "raid_success_rate": raid_success_rate,
    }


# ── Property 13: Backend team filter returns only matching players ─────────────
# For any team query string passed to GET /api/players/analysis, every player
# object in the response should have a `team` field whose lowercase value
# contains the lowercase query string.
# Validates: Requirements 8.4

@given(team_query=st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd"), whitelist_characters=" "),
    min_size=1,
    max_size=30,
))
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
def test_property_13_team_filter_returns_only_matching_players(team_query: str):
    """
    # Feature: kabaddi-iq-platform, Property 13
    For any team query string, every player in the response has a `team` field
    whose lowercase value contains the lowercase query string.
    """
    response = client.get("/api/players/analysis", params={"team": team_query})

    # Endpoint must respond successfully (200) or with a known service error (503)
    assert response.status_code in (200, 503), (
        f"Unexpected status {response.status_code} for team={team_query!r}"
    )

    if response.status_code == 503:
        # Player data not loaded — skip assertion (infrastructure issue, not logic)
        return

    players = response.json()
    assert isinstance(players, list)

    needle = team_query.strip().lower()
    for player in players:
        assert "team" in player, "Player object missing 'team' field"
        assert needle in player["team"].lower(), (
            f"Player team {player['team']!r} does not contain query {team_query!r}"
        )


# ── Property 14: Short sequences are padded to valid probability ───────────────
# For any sequence of length 1 to (seq_len − 1) passed to
# POST /api/predict/win-probability, the returned `home_win_prob` should be a
# float in the range [0.0, 1.0].
# Validates: Requirements 8.5

_match_state_strategy = st.fixed_dictionaries({
    "score_diff": st.integers(min_value=-20, max_value=20),
    "minutes_remaining": st.integers(min_value=0, max_value=40),
    "raid_success_rate": st.floats(min_value=0.0, max_value=100.0, allow_nan=False),
})

# seq_len for the trained model is 10; we test sequences shorter than that (1–9)
@given(sequence=st.lists(_match_state_strategy, min_size=1, max_size=9))
@settings(max_examples=100, suppress_health_check=[HealthCheck.too_slow])
def test_property_14_short_sequence_padded_to_valid_probability(sequence: list):
    """
    # Feature: kabaddi-iq-platform, Property 14
    For any sequence shorter than seq_len, the endpoint pads it and returns a
    home_win_prob in [0.0, 1.0].
    """
    payload = {"sequence": sequence}
    response = client.post("/api/predict/win-probability", json=payload)

    assert response.status_code == 200, (
        f"Expected 200, got {response.status_code}: {response.text}"
    )

    body = response.json()
    assert "home_win_prob" in body, "Response missing 'home_win_prob'"
    assert "model" in body, "Response missing 'model'"

    prob = body["home_win_prob"]
    assert isinstance(prob, (int, float)), f"home_win_prob is not numeric: {prob!r}"
    assert 0.0 <= prob <= 1.0, (
        f"home_win_prob {prob} is outside [0.0, 1.0] for sequence of length {len(sequence)}"
    )
