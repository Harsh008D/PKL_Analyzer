"""
Simple in-memory cache to avoid hammering Supabase on every request.
Players expire after 5 minutes, teams after 10.
"""
import threading
import time
import logging
from cachetools import TTLCache

logger = logging.getLogger(__name__)

_lock = threading.Lock()

# Players cache: 5 min TTL, max 500 entries
_player_cache: TTLCache = TTLCache(maxsize=500, ttl=300)

# Teams cache: 10 min TTL, max 50 entries
_team_cache: TTLCache = TTLCache(maxsize=50, ttl=600)

# Metrics
_metrics = {
    "player_hits": 0,
    "player_misses": 0,
    "team_hits": 0,
    "team_misses": 0,
    "total_queries": 0,
    "query_times": [],
}


# ── Player cache ──────────────────────────────────────────────────────────────

def get_cached_players(key: str):
    with _lock:
        val = _player_cache.get(key)
        if val is not None:
            _metrics["player_hits"] += 1
            logger.debug("Player cache HIT: %s", key)
        else:
            _metrics["player_misses"] += 1
            logger.debug("Player cache MISS: %s", key)
        return val


def set_cached_players(key: str, data) -> None:
    with _lock:
        _player_cache[key] = data


def invalidate_players() -> None:
    with _lock:
        _player_cache.clear()
        logger.info("Player cache invalidated")


# ── Team cache ────────────────────────────────────────────────────────────────

def get_cached_teams() -> list | None:
    with _lock:
        val = _team_cache.get("all_teams")
        if val is not None:
            _metrics["team_hits"] += 1
        else:
            _metrics["team_misses"] += 1
        return val


def set_cached_teams(data: list) -> None:
    with _lock:
        _team_cache["all_teams"] = data


def invalidate_teams() -> None:
    with _lock:
        _team_cache.clear()
        logger.info("Team cache invalidated")


# ── Query timing ──────────────────────────────────────────────────────────────

def record_query_time(elapsed_ms: float, endpoint: str = "") -> None:
    with _lock:
        _metrics["total_queries"] += 1
        _metrics["query_times"].append(elapsed_ms)
        # Keep only last 1000 timings
        if len(_metrics["query_times"]) > 1000:
            _metrics["query_times"] = _metrics["query_times"][-1000:]
        if elapsed_ms > 1000:
            logger.warning("Slow query on %s: %.1fms", endpoint, elapsed_ms)


# ── Metrics snapshot ──────────────────────────────────────────────────────────

def get_metrics() -> dict:
    with _lock:
        times = _metrics["query_times"]
        avg_ms = round(sum(times) / len(times), 2) if times else 0
        p_total = _metrics["player_hits"] + _metrics["player_misses"]
        t_total = _metrics["team_hits"] + _metrics["team_misses"]
        return {
            "player_cache_hit_rate": round(_metrics["player_hits"] / p_total, 3) if p_total else 0,
            "team_cache_hit_rate": round(_metrics["team_hits"] / t_total, 3) if t_total else 0,
            "avg_query_time_ms": avg_ms,
            "total_queries": _metrics["total_queries"],
            "player_cache_size": len(_player_cache),
            "team_cache_size": len(_team_cache),
        }
