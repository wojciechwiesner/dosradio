"""YouTube Live settings read from the environment. Secret values never leave this module's callers
except as booleans ("set" / "missing"); nothing here logs or returns a key.

Per-channel values use the station id upper-cased with dashes as underscores, then fall back to
the global variable: ``YOUTUBE_STREAM_KEY_DOS_GROOVE`` -> ``YOUTUBE_STREAM_KEY``.
"""
from __future__ import annotations

import os
import re
from collections.abc import Mapping

RTMPS_BASE = "rtmps://a.rtmps.youtube.com/live2"
DEFAULT_DAILY_QUOTA = 10_000
TRUE_VALUES = ("1", "true", "yes", "on")
STATION_ID_RE = re.compile(r"^[a-z0-9-]{2,48}$")


def env_suffix(station_id: str) -> str:
    return re.sub(r"[^A-Z0-9]", "_", station_id.upper())


def channel_env(name: str, station_id: str, env: Mapping[str, str] | None = None) -> str:
    """Per-channel value first, then the global one. Empty string when neither is set."""
    source = os.environ if env is None else env
    specific = (source.get(f"{name}_{env_suffix(station_id)}") or "").strip()
    return specific or (source.get(name) or "").strip()


def stream_key(station_id: str, env: Mapping[str, str] | None = None) -> str:
    return channel_env("YOUTUBE_STREAM_KEY", station_id, env)


def key_source(station_id: str, env: Mapping[str, str] | None = None) -> str:
    """Which variable provides the key: 'channel', 'global' or 'missing'. Never the value."""
    source = os.environ if env is None else env
    if (source.get(f"YOUTUBE_STREAM_KEY_{env_suffix(station_id)}") or "").strip():
        return "channel"
    return "global" if (source.get("YOUTUBE_STREAM_KEY") or "").strip() else "missing"


def rtmps_url(key: str) -> str:
    return f"{RTMPS_BASE}/{key}"


def flag(name: str, env: Mapping[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    return (source.get(name) or "").strip().lower() in TRUE_VALUES


def int_setting(name: str, default: int, env: Mapping[str, str] | None = None) -> int:
    source = os.environ if env is None else env
    try:
        return int((source.get(name) or "").strip() or default)
    except ValueError:
        return default


def configured_channels(env: Mapping[str, str] | None = None) -> list[str]:
    """Channels listed in YOUTUBE_CHANNELS plus every station that has its own stream key."""
    source = os.environ if env is None else env
    listed = [part.strip() for part in (source.get("YOUTUBE_CHANNELS") or "").split(",")]
    found = [sid for sid in listed if STATION_ID_RE.match(sid)]
    prefix = "YOUTUBE_STREAM_KEY_"
    for name, value in source.items():
        if name.startswith(prefix) and value.strip():
            sid = name[len(prefix):].lower().replace("_", "-")
            if STATION_ID_RE.match(sid) and sid not in found:
                found.append(sid)
    return found


def credentials_status(env: Mapping[str, str] | None = None) -> dict[str, bool]:
    """Booleans only: which YouTube credentials exist. Safe to return to the admin UI."""
    source = os.environ if env is None else env
    has = lambda name: bool((source.get(name) or "").strip())  # noqa: E731
    oauth = all(has(n) for n in ("YOUTUBE_OAUTH_CLIENT_ID", "YOUTUBE_OAUTH_CLIENT_SECRET", "YOUTUBE_OAUTH_REFRESH_TOKEN"))
    return {
        "stream_key_global": has("YOUTUBE_STREAM_KEY"),
        "api_key": has("YOUTUBE_API_KEY"),
        "oauth": oauth,
        "replies_enabled": flag("YOUTUBE_POST_REPLIES", source),
    }
