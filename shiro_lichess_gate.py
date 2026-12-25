# -*- coding: utf-8 -*-
"""
shiro_lichess_gate.py — Independent Official Lichess BOT API Gate for Kurogane Shiro.

Provides:
  1. Direct Lichess Bot API ND-JSON Streamer (NO screen auto-click):
     - Account inspection & confirmed upgrade (--upgrade-bot)
     - Global /api/stream/event handler (max_concurrent_games = 1, standard prioritized)
     - Game /api/bot/game/stream/{gameId} loop (gameFull, gameState, chatLine)
     - Memory lookup keyed by opponent_username + 24-Neuron Core + 4 Facets + <=3-ply plan
     - Rate-limited (<140 chars single-line, >=6s interval) Talk-Then-Move chat + <15s clock fuse
     - Ego Persistence draw-offer / resign hooks
  2. ShiroLichessHomemade adapter (compatible with lichess-bot-devs/lichess-bot MinimalEngine)
  3. Standard UCI protocol mode (--uci) for external chess GUIs and lichess-bot wrappers

Token is ALWAYS loaded from LICHESS_BOT_TOKEN env var or chess_overlay_config.json
("lichess_bot_token"). Never hardcoded. Gate defaults to OFF on boot.
"""

from __future__ import annotations

import argparse
from collections import deque
from dataclasses import dataclass, field
import json
import os
import random
import re
import sys
import threading
import time
from typing import Any, Callable, Optional
import urllib.error
import urllib.parse
import urllib.request

try:
    import requests as _requests  # type: ignore
except Exception:
    _requests = None

try:
    import httpx as _httpx  # type: ignore
except Exception:
    _httpx = None

try:
    import chess  # type: ignore
except Exception:
    chess = None

try:
    import shiro_nim_client as _shiro_nim
except Exception:
    _shiro_nim = None

try:
    import shiro_facets_plan as _shiro_fp
except Exception:
    _shiro_fp = None


def build_uci_history_position_cmd(initial_fen: str, moves_uci: list[str] | tuple[str, ...]) -> str:
    clean_fen = re.sub(r"[\r\n]+", " ", str(initial_fen or "startpos")).strip()
    moves = []
    for m in (moves_uci or []):
        tok = str(m).strip().lower()
        if _UCI_MOVE_RE.match(tok):
            moves.append(tok)
    is_start = clean_fen.lower() in (
        "",
        "startpos",
        "rnbqkbnr/pppppppp/8/8/8/8/pppppppp/rnbqkbnr w kqkq - 0 1",
    )
    base = "position startpos" if is_start else f"position fen {clean_fen}"
    return f"{base} moves {' '.join(moves)}" if moves else base


LICHESS_API_BASE = "https://lichess.org/api"
LICHESS_SITE_BASE = "https://lichess.org"
LICHESS_WEB_BASE = "https://lichess.org"
LICHESS_USER_AGENT = "ShiroBot/1.0"
DEFAULT_LICHESS_GATE_ENABLED = False
DEFAULT_AUTO_MATCHMAKING = False
DEFAULT_MATCH_MIN_ELO = 1300
DEFAULT_MATCH_MAX_ELO = 2200
DEFAULT_RATING_WINDOW = 350
PROVISIONAL_RATING_WINDOW = 600
MATCHMAKING_TIME_CONTROLS: dict[str, tuple[int, int]] = {
    "3+2": (180, 2),
    "5+3": (300, 3),
}
DEFAULT_TIME_CONTROL = "3+2"
CHALLENGE_PENDING_TIMEOUT_SEC = 12.0
MATCH_RETRY_COOLDOWN_MIN_SEC = 2.5
MATCH_RETRY_COOLDOWN_MAX_SEC = 4.0
FAST_RETRY_AFTER_DECLINE_SEC = 2.5
FAST_RETRY_AFTER_TIMEOUT_SEC = 2.5
BLACKLIST_HTTP_400_SEC = 45.0 * 60.0
BLACKLIST_DECLINED_SEC = 30.0 * 60.0
BLACKLIST_TIMEOUT_SEC = 20.0 * 60.0
RATE_LIMIT_BACKOFF_SEC = 60.0
RATED_AUTO_FLIP_STREAK = 4
POST_GAME_COOLDOWN_SEC = 20.0
MATCHMAKER_POLL_INTERVAL_SEC = 2.0
MAX_CONCURRENT_GAMES = 1
CHAT_RATE_LIMIT_SEC = 6.0
MAX_LICHESS_CHAT_CHARS = 140
LOW_CLOCK_FAST_MOVE_SEC = 15.0
FIRST_MOVE_MAX_SEC = 1.85
MOVE_RETRY_MAX_TIERS = 3
RECONNECT_BASE_DELAY_S = 1.0
RECONNECT_MAX_DELAY_S = 15.0
STREAM_TIMEOUT_SEC = 90.0
ONLINE_BOTS_CONNECT_TIMEOUT_SEC = 5.0
ONLINE_BOTS_READ_TIMEOUT_SEC = 10.0
ONLINE_BOTS_TIMEOUT: tuple[float, float] = (ONLINE_BOTS_CONNECT_TIMEOUT_SEC, ONLINE_BOTS_READ_TIMEOUT_SEC)
API_TIMEOUT_SEC = 20.0
MOVE_POST_TIMEOUT_SEC = 6.0
DAILY_BOT_LIMIT_MESSAGE_VI = "Đã chạm giới hạn 100 ván Bot-vs-Bot/ngày của Lichess"

PRIORITY_SPEEDS = ("blitz", "rapid", "classical")
ALLOWED_SPEEDS = frozenset({"blitz", "rapid", "classical", "bullet"})
ALLOWED_VARIANTS = frozenset({"standard"})

_CTRL_WS_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f]+")
_UCI_MOVE_RE = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")
_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,29}$")
_GAME_ID_RE = re.compile(r"^[A-Za-z0-9]{8,16}$")


def _read_token_from_env_file(path: str) -> str:
    """Read LICHESS_BOT_TOKEN from a local dotenv-style file (e.g. .env.lichess)."""
    try:
        if not os.path.isfile(path):
            return ""
        with open(path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip() == "LICHESS_BOT_TOKEN":
                        return v.strip().strip('"').strip("'")
                elif line.startswith("lip_"):
                    return line
    except Exception:
        return ""
    return ""


def resolve_lichess_token(config: Optional[dict[str, Any]] = None) -> str:
    """
    Read LICHESS_BOT_TOKEN in order:
      1) Environment variable LICHESS_BOT_TOKEN
      2) Local gitignored file `.env.lichess` (next to exe, module, or cwd)
      3) config["lichess_bot_token"]
    Never hardcoded.
    """
    env_tok = str(os.environ.get("LICHESS_BOT_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    search_dirs: list[str] = []
    exe_dir = os.path.dirname(os.path.abspath(sys.argv[0])) if sys.argv else ""
    for cand in (
        os.getcwd(),
        exe_dir,
        os.path.join(exe_dir, "build") if exe_dir else "",
        os.path.dirname(os.path.abspath(__file__)),
    ):
        if cand and cand not in search_dirs:
            search_dirs.append(cand)
    for d in search_dirs:
        tok = _read_token_from_env_file(os.path.join(d, ".env.lichess"))
        if tok:
            return tok
    if isinstance(config, dict):
        return str(config.get("lichess_bot_token") or "").strip()
    return ""


_KATANA_TAG_STRIP_RE = re.compile(r"\[(?:/)?(?:shake|wave|glitch|fast|slow|whisper|accent)\]|\[pause\]|\[HESITATE\]", re.IGNORECASE)


_UNKNOWN_BRACKET_TAG_RE = re.compile(r"\[(?:/)?[a-z_][a-z0-9_=#\-\s]{0,24}\]", re.IGNORECASE)
_TRAILING_PARTIAL_TAG_RE = re.compile(r"\[[^\]]*$")


def sanitize_lichess_chat(text: str, max_chars: int = MAX_LICHESS_CHAT_CHARS) -> str:
    """
    Sanitize outgoing Lichess chat message:
      - Strip Katana ZERO dialogue tags ([shake], [wave], [glitch], [pause])
      - Strip hallucinated or unclosed trailing bracket tags
      - Strip newlines, tabs, control chars
      - Collapse repeated whitespace
      - Strictly keep length < max_chars (at most 139 chars when max_chars == 140)
    """
    raw = str(text or "")
    if _shiro_fp is not None and hasattr(_shiro_fp, "strip_dialogue_tags"):
        raw = _shiro_fp.strip_dialogue_tags(raw)
    raw = _KATANA_TAG_STRIP_RE.sub("", raw)
    raw = _UNKNOWN_BRACKET_TAG_RE.sub("", raw)
    raw = _TRAILING_PARTIAL_TAG_RE.sub("", raw)
    cleaned = _CTRL_WS_RE.sub(" ", raw)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    limit = max(1, int(max_chars) - 1)
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit].rstrip()
    if " " in cut and len(cut) > 20:
        cut = cut.rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut[:limit].strip()


def parse_ndjson_line(raw_line: str | bytes) -> Optional[dict[str, Any]]:
    """Parse one ND-JSON line safely, returning None for keep-alive blanks or invalid JSON."""
    if isinstance(raw_line, (bytes, bytearray)):
        line = raw_line.decode("utf-8", errors="ignore").strip()
    else:
        line = str(raw_line or "").strip()
    if not line:
        return None
    try:
        obj = json.loads(line)
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def extract_clock_sec(state: dict[str, Any], is_white: bool) -> float:
    """Extract bot remaining time in seconds from Lichess wtime/btime (milliseconds)."""
    key = "wtime" if is_white else "btime"
    raw = state.get(key)
    try:
        if raw is None:
            return 180.0
        return max(0.0, float(raw) / 1000.0)
    except Exception:
        return 180.0


def format_clock_mmss(ms: Optional[Any]) -> str:
    """Format Lichess millisecond clock into MM:SS (or H:MM:SS)."""
    try:
        total_s = max(0, int(round(float(ms) / 1000.0)))
    except Exception:
        return "--:--"
    h, rem = divmod(total_s, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def build_game_url(game_id: str) -> str:
    """Return direct spectator URL for a Lichess game."""
    gid = str(game_id or "").strip()
    return f"{LICHESS_SITE_BASE}/{gid}" if gid else LICHESS_SITE_BASE


def validate_lichess_username(username: str) -> str:
    """Validate and return clean Lichess username, or empty string if invalid."""
    clean = str(username or "").strip()
    if not clean or not _USERNAME_RE.match(clean):
        return ""
    return clean


def build_lichess_game_url(game_id: str) -> str:
    """Build safe https://lichess.org/{gameId} URL for valid game IDs."""
    gid = str(game_id or "").strip()
    if not gid or not _GAME_ID_RE.match(gid):
        return ""
    return f"{LICHESS_WEB_BASE}/{gid}"


def resolve_time_control(label: str) -> tuple[str, int, int]:
    """Return (label, clock_limit_sec, clock_increment_sec) for allowed UI presets."""
    key = str(label or DEFAULT_TIME_CONTROL).strip()
    if key in MATCHMAKING_TIME_CONTROLS:
        lim, inc = MATCHMAKING_TIME_CONTROLS[key]
        return key, lim, inc
    lim, inc = MATCHMAKING_TIME_CONTROLS[DEFAULT_TIME_CONTROL]
    return DEFAULT_TIME_CONTROL, lim, inc


def extract_perf_rating(user_obj: dict[str, Any], speed: str = "blitz") -> Optional[int]:
    """Extract numeric Elo rating from Lichess user perfs dict."""
    if not isinstance(user_obj, dict):
        return None
    perfs = user_obj.get("perfs")
    if not isinstance(perfs, dict):
        return None
    for key in (speed, "blitz", "rapid"):
        perf = perfs.get(key)
        if not isinstance(perf, dict):
            continue
        raw = perf.get("rating")
        try:
            if raw is not None:
                val = int(raw)
                if 400 <= val <= 4000:
                    return val
        except Exception:
            continue
    return None


def extract_perf_rating_info(user_obj: dict[str, Any], speed: str = "blitz") -> tuple[Optional[int], bool]:
    """Return (rating, is_provisional) from Lichess user perfs dict."""
    if not isinstance(user_obj, dict):
        return None, True
    perfs = user_obj.get("perfs")
    if not isinstance(perfs, dict):
        return None, True
    for key in (speed, "blitz", "rapid"):
        perf = perfs.get(key)
        if not isinstance(perf, dict):
            continue
        raw = perf.get("rating")
        try:
            if raw is not None:
                val = int(raw)
                if 400 <= val <= 4000:
                    prov = bool(perf.get("prov", False))
                    try:
                        games = int(perf.get("games", 20))
                        if games < 15:
                            prov = True
                    except Exception:
                        pass
                    return val, prov
        except Exception:
            continue
    return None, True


def _extract_error_text(err: Any) -> str:
    """Flatten Lichess JSON/dict/string error payloads into searchable text."""
    if err is None:
        return ""
    if isinstance(err, str):
        return err.strip()
    if isinstance(err, dict):
        for key in ("error", "message", "raw"):
            if key in err and err[key]:
                return _extract_error_text(err[key])
        try:
            return json.dumps(err, ensure_ascii=False)
        except Exception:
            return str(err)
    return str(err)


def _is_daily_bot_limit_error(err: Any) -> bool:
    """Detect Lichess daily Bot-vs-Bot limit ('bot.vsBot.day') in HTTP 429 payloads."""
    txt = _extract_error_text(err).lower()
    return "bot.vsbot.day" in txt


def _extract_decline_reason(event: dict[str, Any]) -> str:
    """Extract normalized decline reason key from a Lichess challengeDeclined event."""
    ch = event.get("challenge") if isinstance(event.get("challenge"), dict) else {}
    for src, keys in (
        (ch, ("declineReasonKey", "declineReason", "reason")),
        (event, ("declineReasonKey", "declineReason", "reason")),
    ):
        for k in keys:
            val = src.get(k)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return "generic"


def filter_online_bots(
    bots: list[dict[str, Any]],
    *,
    bot_username: str = "",
    shiro_elo: Optional[int] = None,
    shiro_elo_provisional: bool = False,
    speed: str = "blitz",
    rating_window: int = DEFAULT_RATING_WINDOW,
    min_elo: int = DEFAULT_MATCH_MIN_ELO,
    max_elo: int = DEFAULT_MATCH_MAX_ELO,
    exclude_usernames: Optional[set[str] | list[str] | tuple[str, ...]] = None,
    shuffle: bool = True,
    shuffle_fn: Optional[Callable[[list[dict[str, Any]]], None]] = None,
) -> list[dict[str, Any]]:
    """
    Strictly filter /api/bot/online entries for polite Auto-Matchmaking:
      - MUST have title == "BOT" (NEVER auto-challenge human accounts!)
      - Skips disabled / tosViolation / currently playing / botGames.maxedOut == True
      - Skips self and blacklisted/recently declined opponents
      - Filters rating within shiro_elo ± 350 (±600 when provisional) or min..max when unset
      - Orders proximity groups closest-first, then random.shuffles INSIDE each group
    """
    self_low = str(bot_username or "").strip().lower()
    excluded = {str(u or "").strip().lower() for u in (exclude_usernames or ()) if str(u or "").strip()}
    if shiro_elo is not None and int(shiro_elo) > 0:
        eff_window = max(50, int(PROVISIONAL_RATING_WINDOW if shiro_elo_provisional else rating_window))
        lo = max(400, int(shiro_elo) - eff_window)
        hi = min(4000, int(shiro_elo) + eff_window)
        target = int(shiro_elo)
    else:
        lo = int(min_elo)
        hi = int(max_elo)
        target = (lo + hi) // 2

    candidates: list[dict[str, Any]] = []
    for entry in bots or []:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("title") or "").strip().upper() != "BOT":
            continue
        if entry.get("tosViolation") or entry.get("disabled") or entry.get("playing") is True:
            continue
        bot_games = entry.get("botGames")
        if isinstance(bot_games, dict) and bot_games.get("maxedOut") is True:
            continue
        uname = validate_lichess_username(str(entry.get("username") or entry.get("id") or ""))
        if not uname:
            continue
        ulow = uname.lower()
        if (self_low and ulow == self_low) or (ulow in excluded):
            continue
        rating = extract_perf_rating(entry, speed=speed)
        if rating is None or rating < lo or rating > hi:
            continue
        enriched = dict(entry)
        enriched["_match_username"] = uname
        enriched["_match_rating"] = rating
        enriched["_rating_gap"] = abs(rating - target)
        candidates.append(enriched)

    if not shuffle:
        candidates.sort(key=lambda b: (int(b["_rating_gap"]), str(b["_match_username"]).lower()))
        return candidates

    # Proximity buckets: close (<=150), near (<=300), mid (<=450), wide (>450)
    buckets: dict[int, list[dict[str, Any]]] = {}
    for cand in candidates:
        gap = int(cand["_rating_gap"])
        if gap <= 150:
            tier = 0
        elif gap <= 300:
            tier = 1
        elif gap <= 450:
            tier = 2
        else:
            tier = 3
        buckets.setdefault(tier, []).append(cand)

    shuffler = shuffle_fn if shuffle_fn is not None else random.shuffle
    ordered: list[dict[str, Any]] = []
    for tier in sorted(buckets.keys()):
        group = buckets[tier]
        shuffler(group)
        ordered.extend(group)
    return ordered


def _build_pgn_from_moves(
    initial_fen: str,
    moves_str: str,
    white_name: str = "White",
    black_name: str = "Black",
    game_id: str = "",
) -> str:
    """Build concise PGN text for the Live Spectator Mirror."""
    tokens = [t.strip().lower() for t in str(moves_str or "").split() if t.strip()]
    hdrs = [
        '[Event "Lichess Live Mirror"]',
        f'[Site "{build_lichess_game_url(game_id) or LICHESS_WEB_BASE}"]',
        f'[White "{white_name or "White"}"]',
        f'[Black "{black_name or "Black"}"]',
    ]
    if initial_fen and str(initial_fen).strip().lower() != "startpos":
        hdrs.append(f'[FEN "{initial_fen}"]')
    if chess is not None:
        try:
            fen = str(initial_fen or "startpos").strip()
            b = chess.Board() if fen.lower() == "startpos" else chess.Board(fen)
            parts: list[str] = []
            for tok in tokens:
                if not _UCI_MOVE_RE.match(tok):
                    break
                mv = chess.Move.from_uci(tok)
                if mv not in b.legal_moves:
                    break
                if b.turn == chess.WHITE:
                    parts.append(f"{b.fullmove_number}. {b.san(mv)}")
                else:
                    if not parts:
                        parts.append(f"{b.fullmove_number}... {b.san(mv)}")
                    else:
                        parts.append(b.san(mv))
                b.push(mv)
            return "\n".join(hdrs) + "\n\n" + (" ".join(parts) if parts else "*")
        except Exception:
            pass
    fallback_parts: list[str] = []
    for i, tok in enumerate(tokens):
        if i % 2 == 0:
            fallback_parts.append(f"{(i // 2) + 1}. {tok}")
        else:
            fallback_parts.append(tok)
    return "\n".join(hdrs) + "\n\n" + (" ".join(fallback_parts) if fallback_parts else "*")


def compute_talk_then_move_wait(
    planned_wait_s: float,
    elapsed_s: float,
    secs_left: float,
    *,
    low_clock_sec: float = LOW_CLOCK_FAST_MOVE_SEC,
    is_first_move: bool = False,
) -> float:
    """
    Clock-aware anti-timeout pacing fuse:
      - clock < 15s: 0.0s (instant move, no banter)
      - first move: strictly < 2.0s anti-abort
      - clock 15..35s: cap <= 1.8s
      - clock 35..60s: cap <= 4.0s
      - clock 60..90s: cap <= 8.5s
      - clock >= 90s: cap <= 14.0s (allows genuine middlegame & Critical Deep Tank waits)
    """
    s_left = float(secs_left)
    if s_left < float(low_clock_sec):
        return 0.0
    if is_first_move:
        remaining_first = max(0.0, FIRST_MOVE_MAX_SEC - max(0.0, float(elapsed_s)))
        return max(0.0, min(remaining_first, float(planned_wait_s)))
    if s_left < 35.0:
        cap_s = 1.80
    elif s_left < 60.0:
        cap_s = 4.00
    elif s_left < 90.0:
        cap_s = 8.50
    else:
        cap_s = 14.00
    target = max(0.0, min(cap_s, float(planned_wait_s)))
    return max(0.0, target - max(0.0, float(elapsed_s)))


def ensure_legal_move_uci(
    board: Any,
    proposed_uci: str,
    fallback_ucis: Optional[list[str]] = None,
) -> tuple[str, bool]:
    """
    Anti-AFK Lock (a): validate `move in board.legal_moves` (auto-adding 'q' promotion
    suffix if a 4-char pawn move corresponds to a legal queen promotion).
    Returns (valid_uci, was_repaired_or_fallback).
    """
    cand_raw = str(proposed_uci or "").strip().lower()
    if board is None or chess is None:
        return (cand_raw if _UCI_MOVE_RE.match(cand_raw) else ""), False

    legal_moves = list(board.legal_moves)
    if not legal_moves:
        return "", True
    legal_set = {mv.uci().lower() for mv in legal_moves}

    def _resolve_one(u: str) -> str:
        s = str(u or "").strip().lower()
        if not _UCI_MOVE_RE.match(s):
            return ""
        if s in legal_set:
            return s
        # Auto-append queen promotion suffix when missing
        if len(s) == 4:
            for promo in ("q", "r", "n", "b"):
                if (s + promo) in legal_set:
                    return s + promo
        return ""

    ok = _resolve_one(cand_raw)
    if ok:
        return ok, (ok != cand_raw)

    if fallback_ucis:
        for alt in fallback_ucis:
            alt_ok = _resolve_one(alt)
            if alt_ok:
                return alt_ok, True

    return legal_moves[0].uci().lower(), True


def evaluate_challenge(
    event: dict[str, Any],
    *,
    busy: bool = False,
    allowed_speeds: frozenset[str] = ALLOWED_SPEEDS,
    allowed_variants: frozenset[str] = ALLOWED_VARIANTS,
) -> tuple[bool, str]:
    """
    Decide whether to accept or politely decline a Lichess challenge event.
    Returns (accept: bool, decline_reason: str).
    """
    ch = event.get("challenge") if isinstance(event.get("challenge"), dict) else event
    if not isinstance(ch, dict):
        return False, "generic"
    if busy:
        return False, "later"
    variant_obj = ch.get("variant")
    variant_key = str(
        variant_obj.get("key") if isinstance(variant_obj, dict) else (variant_obj or "")
    ).strip().lower()
    if variant_key not in allowed_variants:
        return False, "standard"
    speed = str(ch.get("speed") or "").strip().lower()
    if speed and speed not in allowed_speeds:
        return False, "timeControl"
    return True, ""


class LichessChatRateLimiter:
    """Anti-spam limiter enforcing minimum interval (default 6s) between Lichess chat messages."""

    def __init__(self, min_interval_sec: float = CHAT_RATE_LIMIT_SEC):
        self.min_interval_sec = max(0.0, float(min_interval_sec))
        self._last_sent_ts: float = 0.0

    def reset(self) -> None:
        self._last_sent_ts = 0.0

    def can_send(self, now_ts: Optional[float] = None) -> bool:
        t = time.monotonic() if now_ts is None else float(now_ts)
        if self._last_sent_ts <= 0.0:
            return True
        return (t - self._last_sent_ts) >= self.min_interval_sec

    def record_sent(self, now_ts: Optional[float] = None) -> None:
        self._last_sent_ts = time.monotonic() if now_ts is None else float(now_ts)


def _extract_opponent_username(game_full: dict[str, Any], bot_username: str) -> tuple[str, bool]:
    """Return (opponent_username, bot_is_white) from a gameFull event."""
    bot_low = str(bot_username or "").strip().lower()
    white = game_full.get("white") if isinstance(game_full.get("white"), dict) else {}
    black = game_full.get("black") if isinstance(game_full.get("black"), dict) else {}
    w_name = str(white.get("name") or white.get("id") or "").strip()
    b_name = str(black.get("name") or black.get("id") or "").strip()
    if bot_low and w_name.lower() == bot_low:
        return b_name or "opponent", True
    if bot_low and b_name.lower() == bot_low:
        return w_name or "opponent", False
    return b_name or w_name or "opponent", True


def _build_board_from_moves(initial_fen: str, moves_str: str):
    """Build a python-chess Board from initialFen + space-delimited UCI moves if available."""
    if chess is None:
        return None
    fen = str(initial_fen or "startpos").strip()
    board = chess.Board() if fen.lower() == "startpos" else chess.Board(fen)
    for tok in str(moves_str or "").split():
        u = tok.strip().lower()
        if not _UCI_MOVE_RE.match(u):
            continue
        mv = chess.Move.from_uci(u)
        if mv in board.legal_moves:
            board.push(mv)
    return board


@dataclass
class ShiroGateDecision:
    """Standardized decision output from Shiro's pipeline for a Lichess position."""

    uci: str
    comment: str = ""
    planned_wait_s: float = 0.0
    offer_draw: bool = False
    resign: bool = False
    facet: str = "TRICKSTER"
    plan_status: str = "NONE"
    bubble_text: str = ""
    move_badge: str = ""
    neural_readout: Optional[dict[str, Any]] = None
    fallback_ucis: Optional[list[str]] = None


@dataclass
class HomemadeSearchResult:
    """Result compatible with lichess-bot-devs/lichess-bot MinimalEngine.search()."""

    move: Any
    ponder: Any = None
    info: dict[str, Any] = field(default_factory=dict)
    draw_offered: bool = False
    resigned: bool = False


class LichessHttpClient:
    """Thin HTTP/ND-JSON client using requests -> httpx -> stdlib urllib fallback."""

    def __init__(self, token: str, base_url: str = LICHESS_API_BASE):
        self.token = str(token or "").strip()
        self.base_url = str(base_url or LICHESS_API_BASE).rstrip("/")

    def _headers(self, stream: bool = False) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/x-ndjson" if stream else "application/json",
            "User-Agent": LICHESS_USER_AGENT,
        }
        return h

    def _request_json(
        self,
        method: str,
        path: str,
        *,
        data: Optional[dict[str, Any]] = None,
        timeout: float = API_TIMEOUT_SEC,
    ) -> dict[str, Any]:
        if not self.token:
            return {"ok": False, "error": "missing_token"}
        url = f"{self.base_url}{path}"
        headers = self._headers(stream=False)
        if _requests is not None:
            resp = _requests.request(method, url, headers=headers, data=data, timeout=timeout)
            try:
                body = resp.json() if resp.content else {}
            except Exception:
                body = {"raw": resp.text[:240]}
            if resp.status_code >= 400:
                return {"ok": False, "status": resp.status_code, "error": body}
            return {"ok": True, "status": resp.status_code, "data": body}
        if _httpx is not None:
            with _httpx.Client(timeout=timeout) as cli:
                resp = cli.request(method, url, headers=headers, data=data)
                try:
                    body = resp.json() if resp.content else {}
                except Exception:
                    body = {"raw": resp.text[:240]}
                if resp.status_code >= 400:
                    return {"ok": False, "status": resp.status_code, "error": body}
                return {"ok": True, "status": resp.status_code, "data": body}
        # Stdlib urllib fallback
        encoded = None
        if data is not None:
            from urllib.parse import urlencode
            encoded = urlencode(data).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=encoded, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                body = json.loads(raw) if raw.strip() else {}
                return {"ok": True, "status": getattr(resp, "status", 200), "data": body}
        except urllib.error.HTTPError as e:
            err_body: Any = str(e)
            try:
                raw_err = e.read().decode("utf-8", errors="ignore")
                if raw_err.strip():
                    try:
                        err_body = json.loads(raw_err)
                    except Exception:
                        err_body = {"raw": raw_err[:240]}
            except Exception:
                pass
            return {"ok": False, "status": e.code, "error": err_body}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_account(self) -> dict[str, Any]:
        return self._request_json("GET", "/account")

    def upgrade_to_bot(self) -> dict[str, Any]:
        return self._request_json("POST", "/bot/account/upgrade")

    def accept_challenge(self, challenge_id: str) -> dict[str, Any]:
        return self._request_json("POST", f"/challenge/{challenge_id}/accept")

    def decline_challenge(self, challenge_id: str, reason: str = "later") -> dict[str, Any]:
        return self._request_json("POST", f"/challenge/{challenge_id}/decline", data={"reason": reason})

    def send_move(self, game_id: str, uci: str, offering_draw: bool = False) -> dict[str, Any]:
        clean = str(uci or "").strip().lower()
        if not _UCI_MOVE_RE.match(clean):
            return {"ok": False, "error": f"invalid_uci:{clean}"}
        suffix = "?offeringDraw=true" if offering_draw else ""
        return self._request_json(
            "POST",
            f"/bot/game/{urllib.parse.quote(str(game_id), safe='')}/move/{clean}{suffix}",
            timeout=MOVE_POST_TIMEOUT_SEC,
        )

    def send_chat(self, game_id: str, text: str, room: str = "player") -> dict[str, Any]:
        clean = sanitize_lichess_chat(text)
        if not clean:
            return {"ok": False, "error": "empty_chat"}
        return self._request_json(
            "POST",
            f"/bot/game/{urllib.parse.quote(str(game_id), safe='')}/chat",
            data={"room": room, "text": clean},
            timeout=6.0,
        )

    def resign_game(self, game_id: str) -> dict[str, Any]:
        return self._request_json("POST", f"/bot/game/{urllib.parse.quote(str(game_id), safe='')}/resign")

    def list_online_bots(self, nb: int = 100, stop_event: Optional[threading.Event] = None) -> list[dict[str, Any]]:
        """Read official ND-JSON list of online BOT accounts from /api/bot/online with short non-blocking timeout."""
        limit = max(1, min(200, int(nb)))
        out: list[dict[str, Any]] = []
        stream = self.iter_ndjson(
            f"/bot/online?nb={limit}",
            stop_event=stop_event,
            timeout=ONLINE_BOTS_TIMEOUT,
        )
        try:
            for item in stream:
                if isinstance(item, dict):
                    out.append(item)
                if len(out) >= limit:
                    break
        finally:
            close_fn = getattr(stream, "close", None)
            if callable(close_fn):
                close_fn()
        return out

    def create_challenge(
        self,
        username: str,
        *,
        rated: bool = True,
        clock_limit: int = 180,
        clock_increment: int = 2,
        variant: str = "standard",
        color: str = "random",
    ) -> dict[str, Any]:
        """Send a standard challenge via POST /api/challenge/{username} (no keepAliveStream)."""
        clean_user = validate_lichess_username(username)
        if not clean_user:
            return {"ok": False, "error": "invalid_username"}
        quoted = urllib.parse.quote(clean_user, safe="")
        payload = {
            "rated": "true" if rated else "false",
            "clock.limit": str(max(15, int(clock_limit))),
            "clock.increment": str(max(0, int(clock_increment))),
            "variant": str(variant or "standard"),
            "color": str(color or "random"),
        }
        return self._request_json("POST", f"/challenge/{quoted}", data=payload)

    def cancel_challenge(self, challenge_id: str) -> dict[str, Any]:
        """Cancel a pending outgoing challenge via POST /api/challenge/{challengeId}/cancel."""
        cid = str(challenge_id or "").strip()
        if not cid:
            return {"ok": False, "error": "missing_challenge_id"}
        return self._request_json("POST", f"/challenge/{urllib.parse.quote(cid, safe='')}/cancel")

    def iter_ndjson(
        self,
        path: str,
        stop_event: Optional[threading.Event] = None,
        timeout: Optional[float | tuple[float, float]] = None,
    ):
        """Yield parsed ND-JSON dicts from a streaming Lichess endpoint."""
        if not self.token:
            return
        url = f"{self.base_url}{path}"
        headers = self._headers(stream=True)
        eff_timeout = STREAM_TIMEOUT_SEC if timeout is None else timeout
        if _requests is not None:
            with _requests.get(url, headers=headers, stream=True, timeout=eff_timeout) as resp:
                resp.raise_for_status()
                for raw in resp.iter_lines(decode_unicode=True):
                    if stop_event is not None and stop_event.is_set():
                        break
                    ev = parse_ndjson_line(raw)
                    if ev is not None:
                        yield ev
            return
        if _httpx is not None:
            if isinstance(eff_timeout, tuple):
                c_to, r_to = float(eff_timeout[0]), float(eff_timeout[1])
                httpx_to: Any = _httpx.Timeout(connect=c_to, read=r_to, write=r_to, pool=c_to)
            else:
                httpx_to = eff_timeout
            with _httpx.stream("GET", url, headers=headers, timeout=httpx_to) as resp:
                resp.raise_for_status()
                for raw in resp.iter_lines():
                    if stop_event is not None and stop_event.is_set():
                        break
                    ev = parse_ndjson_line(raw)
                    if ev is not None:
                        yield ev
            return
        urllib_to = float(eff_timeout[1] if isinstance(eff_timeout, tuple) else eff_timeout)
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=urllib_to) as resp:
            for raw in resp:
                if stop_event is not None and stop_event.is_set():
                    break
                ev = parse_ndjson_line(raw)
                if ev is not None:
                    yield ev


def upgrade_bot_account(
    client: LichessHttpClient,
    *,
    confirm: bool = False,
    input_fn: Callable[[str], str] = input,
) -> dict[str, Any]:
    """
    Safely inspect /api/account and optionally upgrade a fresh account to BOT.
    Lichess BOT upgrade is irreversible, so explicit confirmation is required.
    """
    acct = client.get_account()
    if not acct.get("ok"):
        return {"ok": False, "step": "account_check", "detail": acct}
    data = acct.get("data") or {}
    username = str(data.get("username") or data.get("id") or "unknown")
    title = str(data.get("title") or "").upper()
    if title == "BOT":
        return {"ok": True, "already_bot": True, "username": username}
    if not confirm:
        ans = str(input_fn(f"Upgrade '{username}' to permanent Lichess BOT? Type YES to confirm: ") or "").strip()
        if ans != "YES":
            return {"ok": False, "cancelled": True, "username": username}
    res = client.upgrade_to_bot()
    if not res.get("ok"):
        return {"ok": False, "step": "upgrade", "username": username, "detail": res}
    return {"ok": True, "upgraded": True, "username": username}


class ShiroLichessGate:
    """
    Direct Lichess Bot API controller connecting ND-JSON streams to Shiro's cognitive pipeline.
    Enforces max_concurrent_games=1, >=6s chat rate-limit, <140-char single-line chat,
    and Talk-Then-Move with <15s low-clock fast bypass.
    """

    def __init__(
        self,
        *,
        token: str = "",
        client: Optional[LichessHttpClient] = None,
        bot_username: str = "",
        move_callback: Optional[Callable[[dict[str, Any]], ShiroGateDecision]] = None,
        chat_callback: Optional[Callable[[dict[str, Any]], str]] = None,
        game_over_callback: Optional[Callable[[str, dict[str, Any]], None]] = None,
        status_callback: Optional[Callable[[dict[str, Any]], None]] = None,
        mirror_callback: Optional[Callable[[dict[str, Any]], None]] = None,
        spectator_callback: Optional[Callable[[dict[str, Any]], None]] = None,
        chat_log_callback: Optional[Callable[[dict[str, Any]], None]] = None,
        log_callback: Optional[Callable[[str], None]] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
        rng_fn: Callable[[float, float], float] = random.uniform,
        chat_language: str = "en",
        auto_matchmaking: bool = DEFAULT_AUTO_MATCHMAKING,
        time_control: str = DEFAULT_TIME_CONTROL,
        rated: bool = True,
        rated_locked: bool = False,
        rating_window: int = DEFAULT_RATING_WINDOW,
        shiro_elo: Optional[int] = None,
        shiro_elo_provisional: bool = False,
        max_concurrent_games: int = MAX_CONCURRENT_GAMES,
        reconnect_base_delay_s: float = RECONNECT_BASE_DELAY_S,
        reconnect_max_delay_s: float = RECONNECT_MAX_DELAY_S,
        max_reconnect_attempts: int = 0,
    ):
        self.token = str(token or "").strip()
        self.client = client if client is not None else LichessHttpClient(self.token)
        self.bot_username = str(bot_username or "").strip()
        self.move_callback = move_callback
        self.chat_callback = chat_callback
        self.game_over_callback = game_over_callback
        self.status_callback = status_callback
        self.mirror_callback = mirror_callback
        self.spectator_callback = spectator_callback
        self.chat_log_callback = chat_log_callback
        self.log_callback = log_callback
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._rng = rng_fn
        self.chat_language = "vi" if str(chat_language or "en").lower() == "vi" else "en"
        self.auto_matchmaking = bool(auto_matchmaking)
        tc_lbl, tc_lim, tc_inc = resolve_time_control(time_control)
        self.time_control: str = tc_lbl
        self.clock_limit: int = tc_lim
        self.clock_increment: int = tc_inc
        self.rated: bool = bool(rated)
        self.rated_locked: bool = bool(rated_locked)
        self.rating_window: int = max(50, int(rating_window))
        self.shiro_elo: Optional[int] = shiro_elo
        self.shiro_elo_provisional: bool = bool(shiro_elo_provisional)
        self.max_concurrent_games = max(1, int(max_concurrent_games))
        self.reconnect_base_delay_s = max(0.0, float(reconnect_base_delay_s))
        self.reconnect_max_delay_s = max(self.reconnect_base_delay_s, float(reconnect_max_delay_s))
        self.max_reconnect_attempts = max(0, int(max_reconnect_attempts))

        self.active_game_id: str = ""
        self.opponent_username: str = ""
        self.last_opponent_username: str = ""
        self.bot_is_white: bool = True
        self.initial_fen: str = "startpos"
        self.current_fen: str = ""
        self.current_moves: str = ""
        self.current_pgn: str = ""
        self.live_game_url: str = ""
        self.spectator_active: bool = False
        self.pending_challenge_id: str = ""
        self.pending_target: str = ""
        self.pending_since_ts: float = 0.0
        self.next_match_allowed_ts: float = 0.0
        self.declined_or_unavailable_bots: dict[str, float] = {}
        self._recent_declined: deque[str] = deque(maxlen=12)
        self._rated_mismatch_streak: int = 0
        self._rated_mismatch_reason: str = ""
        self.daily_limit_hit: bool = False
        self.last_fen: str = ""
        self.last_moves_list: list[str] = []
        self.last_wtime_ms: Optional[int] = None
        self.last_btime_ms: Optional[int] = None
        self.last_facet: str = "TRICKSTER"
        self.last_plan_status: str = "NONE"
        self.last_bubble_text: str = ""
        self.last_move_badge: str = ""
        self.last_neural_readout: Optional[dict[str, Any]] = None
        self.chat_history: deque[dict[str, str]] = deque(maxlen=6)
        self.chat_limiter = LichessChatRateLimiter(CHAT_RATE_LIMIT_SEC)
        self.last_processed_ply: int = -1
        self.bot_moves_played: int = 0
        self.status_text: str = "OFF"
        self.running: bool = False
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._event_thread: Optional[threading.Thread] = None
        self._match_thread: Optional[threading.Thread] = None

    def _emit_log(self, message: str) -> None:
        msg = str(message or "").strip()
        if not msg or self.log_callback is None:
            return
        try:
            self.log_callback(msg)
        except Exception:
            pass

    def _emit_status(self) -> None:
        if self.status_callback is not None:
            try:
                self.status_callback(self.get_status_snapshot())
            except Exception:
                pass

    def _emit_mirror(
        self,
        *,
        status: str = "",
        chat_entry: Optional[dict[str, str]] = None,
        last_move_uci: str = "",
        bubble_text: Optional[str] = None,
        move_badge: Optional[str] = None,
        facet: Optional[str] = None,
        plan_status: Optional[str] = None,
        neural_readout: Optional[dict[str, Any]] = None,
    ) -> None:
        if bubble_text is not None:
            self.last_bubble_text = str(bubble_text)
        if move_badge is not None:
            self.last_move_badge = str(move_badge)
        if facet is not None:
            self.last_facet = str(facet)
        if plan_status is not None:
            self.last_plan_status = str(plan_status)
        if neural_readout is not None:
            self.last_neural_readout = dict(neural_readout)
        if self.mirror_callback is None:
            return
        gid = self.active_game_id
        snap = {
            "game_id": gid,
            "game_url": build_game_url(gid) if gid else "",
            "opponent_username": self.opponent_username,
            "bot_username": self.bot_username,
            "bot_is_white": self.bot_is_white,
            "fen": self.last_fen,
            "moves_list": list(self.last_moves_list),
            "last_move_uci": last_move_uci or (self.last_moves_list[-1] if self.last_moves_list else ""),
            "wtime_ms": self.last_wtime_ms,
            "btime_ms": self.last_btime_ms,
            "wtime_text": format_clock_mmss(self.last_wtime_ms),
            "btime_text": format_clock_mmss(self.last_btime_ms),
            "status": status or self.status_text,
            "status_text": self.status_text,
            "chat_entry": chat_entry,
            "bubble_text": self.last_bubble_text,
            "move_badge": self.last_move_badge,
            "facet": self.last_facet,
            "plan_status": self.last_plan_status,
            "neural_readout": self.last_neural_readout,
        }
        try:
            self.mirror_callback(snap)
        except Exception:
            pass

    def _emit_spectator(self, extra: Optional[dict[str, Any]] = None) -> None:
        if self.spectator_callback is None:
            return
        snap = self.get_status_snapshot()
        snap.update(
            {
                "bot_is_white": self.bot_is_white,
                "initial_fen": self.initial_fen,
                "current_fen": self.current_fen or self.last_fen,
                "moves": self.current_moves,
                "pgn": self.current_pgn,
                "wtime_ms": self.last_wtime_ms,
                "btime_ms": self.last_btime_ms,
            }
        )
        if extra:
            snap.update(extra)
        try:
            self.spectator_callback(snap)
        except Exception:
            pass

    def _emit_chat_log(self, role: str, sender: str, text: str) -> None:
        if self.chat_log_callback is None or not text:
            return
        try:
            self.chat_log_callback(
                {
                    "role": role,
                    "sender": sender,
                    "text": text,
                    "game_id": self.active_game_id,
                    "opponent_username": self.opponent_username,
                }
            )
        except Exception:
            pass

    def get_cooldown_remaining(self, now_ts: Optional[float] = None) -> float:
        t = self._clock() if now_ts is None else float(now_ts)
        return max(0.0, self.next_match_allowed_ts - t)

    def get_status_snapshot(self) -> dict[str, Any]:
        return {
            "enabled": self.running,
            "bot_username": self.bot_username,
            "active_game_id": self.active_game_id,
            "game_url": self.live_game_url or (build_game_url(self.active_game_id) if self.active_game_id else ""),
            "live_game_url": self.live_game_url or (build_game_url(self.active_game_id) if self.active_game_id else ""),
            "spectator_active": self.spectator_active,
            "opponent_username": self.opponent_username,
            "status_text": self.status_text,
            "auto_matchmaking": self.auto_matchmaking,
            "time_control": self.time_control,
            "rated": self.rated,
            "rated_locked": self.rated_locked,
            "pending_challenge_id": self.pending_challenge_id,
            "pending_target": self.pending_target,
            "cooldown_remaining_s": round(self.get_cooldown_remaining(), 1),
            "shiro_elo": self.shiro_elo,
            "shiro_elo_provisional": self.shiro_elo_provisional,
            "blacklist_count": len(self.declined_or_unavailable_bots),
            "daily_limit_hit": self.daily_limit_hit,
        }

    def set_auto_matchmaking(self, enabled: bool) -> None:
        with self._lock:
            self.auto_matchmaking = bool(enabled)
            if self.auto_matchmaking:
                self.daily_limit_hit = False
        if self.auto_matchmaking and not self.is_busy() and not self.pending_challenge_id:
            mode_lbl = "rated" if self.rated else "casual"
            self.status_text = f"Auto-Matchmaking ON ({self.time_control}, {mode_lbl}, BOT only)"
        elif not self.auto_matchmaking and self.running and not self.is_busy():
            self.status_text = "Listening for challenges"
        self._emit_status()

    def set_rated(self, rated: bool, *, locked: Optional[bool] = None) -> None:
        with self._lock:
            self.rated = bool(rated)
            if locked is not None:
                self.rated_locked = bool(locked)
            self._rated_mismatch_streak = 0
            self._rated_mismatch_reason = ""
        self._emit_status()

    def set_time_control(self, label: str) -> str:
        lbl, lim, inc = resolve_time_control(label)
        with self._lock:
            self.time_control = lbl
            self.clock_limit = lim
            self.clock_increment = inc
        self._emit_status()
        return lbl

    def _blacklist_bot(self, username: str, duration_sec: float, now_ts: Optional[float] = None) -> None:
        ulow = str(username or "").strip().lower()
        if not ulow:
            return
        t = self._clock() if now_ts is None else float(now_ts)
        expire = t + max(0.0, float(duration_sec))
        with self._lock:
            prev = self.declined_or_unavailable_bots.get(ulow, 0.0)
            self.declined_or_unavailable_bots[ulow] = max(prev, expire)
            self._recent_declined.append(ulow)

    def _get_active_blacklist(self, now_ts: Optional[float] = None) -> set[str]:
        t = self._clock() if now_ts is None else float(now_ts)
        active: set[str] = set()
        expired: list[str] = []
        with self._lock:
            for uname, expire_ts in self.declined_or_unavailable_bots.items():
                if expire_ts > t:
                    active.add(uname)
                else:
                    expired.append(uname)
            for uname in expired:
                self.declined_or_unavailable_bots.pop(uname, None)
        return active

    def _schedule_retry_cooldown(self, now_ts: Optional[float] = None, fixed_sec: Optional[float] = None) -> float:
        t = self._clock() if now_ts is None else float(now_ts)
        if fixed_sec is not None:
            wait_s = max(0.0, float(fixed_sec))
        else:
            wait_s = max(
                MATCH_RETRY_COOLDOWN_MIN_SEC,
                min(MATCH_RETRY_COOLDOWN_MAX_SEC, float(self._rng(MATCH_RETRY_COOLDOWN_MIN_SEC, MATCH_RETRY_COOLDOWN_MAX_SEC))),
            )
        self.next_match_allowed_ts = max(self.next_match_allowed_ts, t + wait_s)
        return wait_s

    def _track_decline_for_rated_flip(self, reason: str) -> Optional[bool]:
        r_low = str(reason or "").strip().lower()
        expected = "casual" if self.rated else "rated"
        if r_low == expected:
            if self._rated_mismatch_reason == r_low:
                self._rated_mismatch_streak += 1
            else:
                self._rated_mismatch_reason = r_low
                self._rated_mismatch_streak = 1
            if self._rated_mismatch_streak >= RATED_AUTO_FLIP_STREAK and not self.rated_locked:
                old_lbl = "rated" if self.rated else "casual"
                self.rated = not self.rated
                new_lbl = "rated" if self.rated else "casual"
                self._rated_mismatch_streak = 0
                self._rated_mismatch_reason = ""
                msg = (
                    f"[Auto-Match] {RATED_AUTO_FLIP_STREAK} lần liên tiếp bị từ chối ({reason}) "
                    f"-> tự động đảo {old_lbl} -> {new_lbl}"
                )
                self.status_text = msg
                self._emit_log(msg)
                self._emit_status()
                return self.rated
        else:
            self._rated_mismatch_streak = 0
            self._rated_mismatch_reason = ""
        return None

    def cancel_pending_challenge(self, reason: str = "timeout", now_ts: Optional[float] = None) -> dict[str, Any]:
        with self._lock:
            cid = self.pending_challenge_id
            target = self.pending_target
            self.pending_challenge_id = ""
            self.pending_target = ""
            self.pending_since_ts = 0.0
        if not cid:
            return {"action": "no_pending"}
        if target:
            self._blacklist_bot(target, BLACKLIST_TIMEOUT_SEC, now_ts=now_ts)
        res = self.client.cancel_challenge(cid)
        cooldown_s = self._schedule_retry_cooldown(now_ts, fixed_sec=FAST_RETRY_AFTER_TIMEOUT_SEC)
        msg = (
            f"[Auto-Match] @{target} không phản hồi sau {int(CHALLENGE_PENDING_TIMEOUT_SEC)}s ({reason}) "
            f"-> hủy & blacklist 20 phút, thử lại sau {cooldown_s:.1f}s"
        )
        self.status_text = msg
        self._emit_log(msg)
        self._emit_status()
        return {
            "action": "cancelled",
            "challenge_id": cid,
            "target": target,
            "reason": reason,
            "cooldown_s": round(cooldown_s, 1),
            "blacklisted_s": int(BLACKLIST_TIMEOUT_SEC),
            "api_ok": bool(res.get("ok")),
        }

    def challenge_player(
        self,
        username: str,
        *,
        rated: Optional[bool] = None,
        clock_limit: Optional[int] = None,
        clock_increment: Optional[int] = None,
        is_auto: bool = False,
        now_ts: Optional[float] = None,
    ) -> dict[str, Any]:
        """Send a standard challenge to a specific Lichess username (BOT-only when auto)."""
        clean_user = validate_lichess_username(username)
        if not clean_user:
            return {"ok": False, "error": "invalid_username"}
        if self.bot_username and clean_user.lower() == self.bot_username.lower():
            return {"ok": False, "error": "cannot_challenge_self"}
        if self.is_busy():
            return {"ok": False, "error": "busy_in_game"}
        if self.pending_challenge_id:
            return {"ok": False, "error": "pending_challenge_exists", "target": self.pending_target}

        lim = self.clock_limit if clock_limit is None else int(clock_limit)
        inc = self.clock_increment if clock_increment is None else int(clock_increment)
        is_rated = self.rated if rated is None else bool(rated)
        t_now = self._clock() if now_ts is None else float(now_ts)
        res = self.client.create_challenge(
            clean_user,
            rated=is_rated,
            clock_limit=lim,
            clock_increment=inc,
            variant="standard",
        )
        if not res.get("ok"):
            status_code = int(res.get("status") or 0)
            err_raw = res.get("error", "challenge_failed")
            err_txt = _extract_error_text(err_raw)
            if status_code == 429 and _is_daily_bot_limit_error(err_raw):
                with self._lock:
                    self.auto_matchmaking = False
                    self.daily_limit_hit = True
                self.status_text = DAILY_BOT_LIMIT_MESSAGE_VI
                self._emit_log(f"[Auto-Match] {DAILY_BOT_LIMIT_MESSAGE_VI}")
                self._emit_status()
                return {
                    "ok": False,
                    "status": 429,
                    "daily_limit_hit": True,
                    "error": err_txt or "bot.vsBot.day",
                    "target": clean_user,
                }
            if status_code == 429:
                cd = self._schedule_retry_cooldown(t_now, fixed_sec=RATE_LIMIT_BACKOFF_SEC)
                msg = f"[Auto-Match] HTTP 429 rate-limit khi thách đấu @{clean_user} -> backoff {int(round(cd))}s"
                self.status_text = msg
                self._emit_log(msg)
                self._emit_status()
                return {
                    "ok": False,
                    "status": 429,
                    "daily_limit_hit": False,
                    "cooldown_s": round(cd, 1),
                    "error": err_txt or "rate_limited",
                    "target": clean_user,
                }
            if status_code == 400:
                if is_auto:
                    self._blacklist_bot(clean_user, BLACKLIST_HTTP_400_SEC, now_ts=t_now)
                    cd = self._schedule_retry_cooldown(t_now)
                    reason_disp = (err_txt[:80] if err_txt else "HTTP 400 / hết quota 100 ván")
                    msg = f"[Auto-Match] @{clean_user} HTTP 400 ({reason_disp}) -> blacklist 45 phút, thử bot khác sau {cd:.1f}s"
                else:
                    cd = 0.0
                    msg = f"Challenge @{clean_user} thất bại (HTTP 400): {err_txt[:80]}"
                self.status_text = msg
                self._emit_log(msg)
                self._emit_status()
                return {
                    "ok": False,
                    "status": 400,
                    "error": err_txt or "http_400",
                    "target": clean_user,
                    "blacklisted_s": int(BLACKLIST_HTTP_400_SEC) if is_auto else 0,
                    "cooldown_s": round(cd, 1),
                }
            if is_auto:
                self._blacklist_bot(clean_user, BLACKLIST_TIMEOUT_SEC, now_ts=t_now)
                cd = self._schedule_retry_cooldown(t_now)
                msg = f"[Auto-Match] @{clean_user} lỗi ({err_txt[:60]}) -> blacklist 20 phút, thử lại sau {cd:.1f}s"
            else:
                cd = 0.0
                msg = f"Challenge {clean_user} failed: {err_txt[:60]}"
            self.status_text = msg
            self._emit_log(msg)
            self._emit_status()
            return {"ok": False, "status": status_code, "error": err_raw, "target": clean_user, "cooldown_s": round(cd, 1)}

        data = res.get("data") or {}
        ch_obj = data.get("challenge") if isinstance(data.get("challenge"), dict) else data
        cid = str((ch_obj or {}).get("id") or "")
        with self._lock:
            self.pending_challenge_id = cid or f"pending:{clean_user}"
            self.pending_target = clean_user
            self.pending_since_ts = t_now
        tag = "Auto" if is_auto else "Manual"
        mode_lbl = "rated" if is_rated else "casual"
        if not is_auto:
            self.status_text = f"{tag} challenging @{clean_user} ({self.time_control}, {mode_lbl})..."
            self._emit_status()
        return {"ok": True, "challenge_id": self.pending_challenge_id, "target": clean_user, "is_auto": is_auto, "rated": is_rated}

    def matchmaker_tick(self, now_ts: Optional[float] = None) -> dict[str, Any]:
        """One non-blocking Auto-Matchmaker step (BOT-only, fast-retry + smart blacklist)."""
        t_now = self._clock() if now_ts is None else float(now_ts)
        if self.pending_challenge_id and self.pending_since_ts > 0.0:
            if (t_now - self.pending_since_ts) >= CHALLENGE_PENDING_TIMEOUT_SEC:
                return self.cancel_pending_challenge(reason="timeout", now_ts=t_now)
            return {"action": "waiting_accept", "target": self.pending_target, "elapsed_s": round(t_now - self.pending_since_ts, 1)}
        if not self.auto_matchmaking:
            return {"action": "disabled"}
        if self.is_busy():
            return {"action": "busy", "game_id": self.active_game_id}
        rem = self.get_cooldown_remaining(t_now)
        if rem > 0.0:
            return {"action": "cooldown", "remaining_s": round(rem, 1)}
        try:
            online_bots = self.client.list_online_bots(nb=100, stop_event=self._stop_event)
        except Exception as e:
            cd = self._schedule_retry_cooldown(t_now)
            msg = f"[Auto-Match] Lỗi tải /api/bot/online ({str(e)[:60]}) -> thử lại sau {cd:.1f}s"
            self.status_text = msg
            self._emit_log(msg)
            self._emit_status()
            return {"action": "error", "error": str(e)[:80], "cooldown_s": round(cd, 1)}
        total_online = len(online_bots)
        excluded = self._get_active_blacklist(t_now)
        if self.last_opponent_username:
            excluded.add(self.last_opponent_username.lower())
        speed = "blitz" if self.clock_limit < 480 else "rapid"
        candidates = filter_online_bots(
            online_bots,
            bot_username=self.bot_username,
            shiro_elo=self.shiro_elo,
            shiro_elo_provisional=self.shiro_elo_provisional,
            speed=speed,
            rating_window=self.rating_window,
            exclude_usernames=excluded,
            shuffle=True,
        )
        if not candidates:
            cd = self._schedule_retry_cooldown(t_now)
            msg = f"[Auto-Match] Đã tải {total_online} bot online (0 bot hợp lệ) -> thử lại sau {cd:.1f}s"
            self.status_text = msg
            self._emit_log(msg)
            self._emit_status()
            return {"action": "no_candidates", "total_online": total_online, "valid_count": 0, "cooldown_s": round(cd, 1)}
        target_bot = candidates[0]
        target_name = str(target_bot["_match_username"])
        mode_lbl = "rated" if self.rated else "casual"
        progress_msg = (
            f"[Auto-Match] Đã tải {total_online} bot online ({len(candidates)} bot hợp lệ) "
            f"-> Đang thách đấu @{target_name} ({self.time_control}, {mode_lbl})..."
        )
        self.status_text = progress_msg
        self._emit_log(progress_msg)
        self._emit_status()
        res = self.challenge_player(target_name, is_auto=True, now_ts=t_now)
        if not res.get("ok"):
            return {
                "action": "daily_limit_reached" if res.get("daily_limit_hit") else "challenge_failed",
                "target": target_name,
                "status": res.get("status"),
                "daily_limit_hit": bool(res.get("daily_limit_hit", False)),
                "error": res.get("error"),
                "total_online": total_online,
                "valid_count": len(candidates),
            }
        return {
            "action": "challenged",
            "target": target_name,
            "target_rating": target_bot.get("_match_rating"),
            "challenge_id": res.get("challenge_id"),
            "total_online": total_online,
            "valid_count": len(candidates),
            "rated": self.rated,
        }

    def is_busy(self) -> bool:
        return bool(self.active_game_id)

    def _default_chat_reply(self, user_text: str) -> str:
        if _shiro_nim is not None:
            return _shiro_nim.build_offline_shiro_reply(
                user_message=user_text,
                chat_language=self.chat_language,
                facet=_shiro_fp.FACET_TRICKSTER if _shiro_fp is not None else "TRICKSTER",
            )
        if self.chat_language == "vi":
            return "Ừm em nghe rồi nè~ xem em xử lý nước tiếp theo nhé!"
        return "Gotcha, heard you! Watch my next move~"

    def _default_move_decision(self, ctx: dict[str, Any]) -> ShiroGateDecision:
        board = ctx.get("board")
        if board is not None and chess is not None:
            legal = list(board.legal_moves)
            if legal:
                chosen = legal[0]
                return ShiroGateDecision(uci=chosen.uci(), planned_wait_s=0.0)
        return ShiroGateDecision(uci="", planned_wait_s=0.0)

    def handle_event(self, event: dict[str, Any], now_ts: Optional[float] = None) -> dict[str, Any]:
        """Handle one event from /api/stream/event."""
        ev_type = str(event.get("type") or "")
        if ev_type == "challenge":
            ch = event.get("challenge") if isinstance(event.get("challenge"), dict) else {}
            cid = str(ch.get("id") or "")
            accept, reason = evaluate_challenge(event, busy=self.is_busy())
            if not cid:
                return {"action": "ignored", "reason": "missing_challenge_id"}
            if accept:
                self.client.accept_challenge(cid)
                self.status_text = f"Accepted challenge {cid}"
                self._emit_status()
                return {"action": "accepted", "challenge_id": cid}
            self.client.decline_challenge(cid, reason=reason or "later")
            return {"action": "declined", "challenge_id": cid, "reason": reason}

        if ev_type in ("challengeDeclined", "challengeCanceled"):
            ch = event.get("challenge") if isinstance(event.get("challenge"), dict) else {}
            cid = str(ch.get("id") or "")
            if cid and cid == self.pending_challenge_id:
                target = self.pending_target
                reason = _extract_decline_reason(event)
                with self._lock:
                    self.pending_challenge_id = ""
                    self.pending_target = ""
                    self.pending_since_ts = 0.0
                if target:
                    self._blacklist_bot(target, BLACKLIST_DECLINED_SEC, now_ts=now_ts)
                cd = self._schedule_retry_cooldown(now_ts, fixed_sec=FAST_RETRY_AFTER_DECLINE_SEC)
                if ev_type == "challengeDeclined":
                    msg = (
                        f"[Auto-Match] @{target or 'Opponent'} từ chối ({reason}) "
                        f"-> blacklist 30 phút, thử bot khác sau {cd:.1f}s"
                    )
                    self.status_text = msg
                    self._emit_log(msg)
                    self._emit_status()
                    flipped_to = self._track_decline_for_rated_flip(reason)
                else:
                    msg = (
                        f"[Auto-Match] Lời thách đấu @{target or 'Opponent'} đã hủy ({reason}) "
                        f"-> thử bot khác sau {cd:.1f}s"
                    )
                    self.status_text = msg
                    self._emit_log(msg)
                    self._emit_status()
                    flipped_to = None
                out: dict[str, Any] = {
                    "action": "outgoing_closed",
                    "challenge_id": cid,
                    "reason": reason,
                    "cooldown_s": round(cd, 1),
                    "blacklisted_s": int(BLACKLIST_DECLINED_SEC),
                }
                if flipped_to is not None:
                    out["rated_flipped_to"] = flipped_to
                return out
            return {"action": "ignored", "type": ev_type}

        if ev_type == "gameStart":
            game = event.get("game") if isinstance(event.get("game"), dict) else {}
            gid = str(game.get("gameId") or game.get("id") or "")
            opp = game.get("opponent") if isinstance(game.get("opponent"), dict) else {}
            with self._lock:
                self.active_game_id = gid
                self.opponent_username = str(opp.get("username") or opp.get("id") or "")
                self.live_game_url = build_lichess_game_url(gid) or build_game_url(gid)
                self.spectator_active = bool(gid)
                self.pending_challenge_id = ""
                self.pending_target = ""
                self.pending_since_ts = 0.0
                self._rated_mismatch_streak = 0
                self._rated_mismatch_reason = ""
                self.last_processed_ply = -1
                self.bot_moves_played = 0
                self.last_moves_list = []
                self.current_moves = ""
                self.current_pgn = ""
                self.last_fen = ""
                self.current_fen = ""
                self.chat_history.clear()
                self.chat_limiter.reset()
            self.status_text = f"Playing vs {self.opponent_username or gid}"
            self._emit_status()
            self._emit_spectator({"event": "gameStart"})
            self._emit_mirror(status="started")
            return {"action": "game_start", "game_id": gid, "opponent": self.opponent_username, "live_game_url": self.live_game_url}

        if ev_type == "gameFinish":
            game = event.get("game") if isinstance(event.get("game"), dict) else {}
            gid = str(game.get("gameId") or game.get("id") or self.active_game_id)
            opp_name = self.opponent_username
            if self.game_over_callback is not None:
                try:
                    self.game_over_callback(gid, {"opponent_username": opp_name, "event": event})
                except Exception:
                    pass
            self._emit_mirror(status="finished")
            self._emit_spectator({"event": "gameFinish"})
            with self._lock:
                if opp_name:
                    self.last_opponent_username = opp_name
                if not gid or gid == self.active_game_id:
                    self.active_game_id = ""
                    self.opponent_username = ""
                    self.live_game_url = ""
                    self.spectator_active = False
                    self.last_processed_ply = -1
                    self.bot_moves_played = 0
                self.next_match_allowed_ts = max(self.next_match_allowed_ts, self._clock() + POST_GAME_COOLDOWN_SEC)
            self.status_text = f"Game finished · rest {int(POST_GAME_COOLDOWN_SEC)}s"
            self._emit_status()
            return {"action": "game_finish", "game_id": gid, "cooldown_s": POST_GAME_COOLDOWN_SEC}

        return {"action": "ignored", "type": ev_type}

    def handle_game_event(self, game_id: str, event: dict[str, Any]) -> dict[str, Any]:
        """Handle one event from /api/bot/game/stream/{gameId}."""
        ev_type = str(event.get("type") or "")
        if ev_type == "gameFull":
            opp_name, bot_white = _extract_opponent_username(event, self.bot_username)
            with self._lock:
                self.active_game_id = game_id
                self.opponent_username = opp_name
                self.bot_is_white = bot_white
                self.initial_fen = str(event.get("initialFen") or "startpos")
                self.last_processed_ply = -1
                self.bot_moves_played = 0
            self.status_text = f"Playing vs {opp_name}"
            self._emit_status()
            state = event.get("state") if isinstance(event.get("state"), dict) else {}
            return self._process_game_state(game_id, state)

        if ev_type == "gameState":
            return self._process_game_state(game_id, event)

        if ev_type == "chatLine":
            return self._process_chat_line(game_id, event)

        return {"action": "ignored", "type": ev_type}

    def _process_chat_line(self, game_id: str, event: dict[str, Any]) -> dict[str, Any]:
        room = str(event.get("room") or "").strip().lower()
        sender = str(event.get("username") or "").strip()
        text = str(event.get("text") or "").strip()
        if room != "player":
            return {"action": "ignored", "reason": "non_player_room"}
        if self.bot_username and sender.lower() == self.bot_username.lower():
            return {"action": "ignored", "reason": "self_message"}
        if not text:
            return {"action": "ignored", "reason": "empty"}

        clean_in = sanitize_lichess_chat(text)
        self.chat_history.append({"role": "user", "content": clean_in})
        opp_disp = self.opponent_username or sender or "opponent"
        self._emit_chat_log("user", opp_disp, clean_in)
        self._emit_mirror(chat_entry={"role": "opponent", "sender": opp_disp, "text": clean_in})
        now_t = self._clock()
        if not self.chat_limiter.can_send(now_t):
            return {"action": "rate_limited", "reason": "chat_cooldown"}

        ctx = {
            "game_id": game_id,
            "opponent_username": opp_disp,
            "user_message": text,
            "recent_history": list(self.chat_history),
            "chat_language": self.chat_language,
        }
        raw_reply = self.chat_callback(ctx) if self.chat_callback is not None else self._default_chat_reply(text)
        reply = sanitize_lichess_chat(raw_reply)
        if not reply:
            return {"action": "ignored", "reason": "empty_reply"}
        self.client.send_chat(game_id, reply, room="player")
        self.chat_limiter.record_sent(now_t)
        self.chat_history.append({"role": "assistant", "content": reply})
        self._emit_chat_log("assistant", "Shiro", reply)
        self._emit_mirror(
            chat_entry={"role": "shiro", "sender": "Shiro", "text": reply},
            bubble_text=reply,
        )
        return {"action": "chatted", "text": reply}

    def send_move_with_rescue(
        self,
        game_id: str,
        board: Any,
        primary_uci: str,
        *,
        offering_draw: bool = False,
        fallback_ucis: Optional[list[str]] = None,
        secs_left: float = 180.0,
    ) -> dict[str, Any]:
        """
        Anti-AFK Lock (c): 3-tier rescue retry on HTTP 400 / 429 / network timeout.
          Tier 1: primary legal UCI (repaired with promotion suffix if needed)
          Tier 2: retry same UCI (transient 429/timeout) or alternate candidate (HTTP 400)
          Tier 3: emergency fallback to best remaining legal move from board.legal_moves
        """
        safe_primary, repaired = ensure_legal_move_uci(board, primary_uci, fallback_ucis=fallback_ucis)
        if not safe_primary:
            return {"ok": False, "error": "no_legal_moves", "attempts": 0}

        legal_pool: list[str] = []
        if board is not None and chess is not None:
            legal_pool = [mv.uci().lower() for mv in board.legal_moves]
        ordered_alts = [u for u in (fallback_ucis or []) if u in legal_pool and u != safe_primary]
        for u in legal_pool:
            if u != safe_primary and u not in ordered_alts:
                ordered_alts.append(u)

        current_uci = safe_primary
        last_res: dict[str, Any] = {"ok": False, "error": "unattempted"}
        used_fallback = repaired

        for tier in range(1, MOVE_RETRY_MAX_TIERS + 1):
            draw_flag = offering_draw if tier == 1 else False
            try:
                res = self.client.send_move(game_id, current_uci, offering_draw=draw_flag)
                if not isinstance(res, dict):
                    res = {"ok": False, "error": "invalid_response"}
            except Exception as exc:
                res = {"ok": False, "error": f"net_exc:{type(exc).__name__}"}

            last_res = res
            if res.get("ok"):
                return {
                    "ok": True,
                    "uci": current_uci,
                    "tier": tier,
                    "used_fallback": used_fallback,
                    "attempts": tier,
                }

            status = res.get("status")
            if tier < MOVE_RETRY_MAX_TIERS:
                if status == 400 and ordered_alts:
                    # Rejected move -> switch immediately to next verified legal move
                    current_uci = ordered_alts.pop(0)
                    used_fallback = True
                elif tier == 2 and ordered_alts and status in (400, 429):
                    current_uci = ordered_alts.pop(0)
                    used_fallback = True
                if secs_left >= LOW_CLOCK_FAST_MOVE_SEC:
                    backoff = 0.25 if tier == 1 else (0.6 if status == 429 else 0.35)
                    self._sleep(backoff)

        return {
            "ok": False,
            "uci": current_uci,
            "tier": MOVE_RETRY_MAX_TIERS,
            "used_fallback": used_fallback,
            "attempts": MOVE_RETRY_MAX_TIERS,
            "error": last_res.get("error"),
            "status": last_res.get("status"),
        }

    def _process_game_state(self, game_id: str, state: dict[str, Any]) -> dict[str, Any]:
        status = str(state.get("status") or "started").strip().lower()
        moves_str = str(state.get("moves") or "").strip()
        move_tokens = [m for m in moves_str.split() if m]
        ply_count = len(move_tokens)
        board = _build_board_from_moves(self.initial_fen, moves_str)
        self.last_moves_list = list(move_tokens)
        self.current_moves = moves_str
        w_nm = self.bot_username if self.bot_is_white else self.opponent_username
        b_nm = self.opponent_username if self.bot_is_white else self.bot_username
        self.current_pgn = _build_pgn_from_moves(self.initial_fen, moves_str, white_name=w_nm or "White", black_name=b_nm or "Black", game_id=game_id)
        if board is not None:
            try:
                self.last_fen = board.fen()
                self.current_fen = self.last_fen
            except Exception:
                pass
        if state.get("wtime") is not None:
            self.last_wtime_ms = int(state["wtime"])
        if state.get("btime") is not None:
            self.last_btime_ms = int(state["btime"])

        if status not in ("started", "created", ""):
            self._emit_mirror(status=status)
            self._emit_spectator({"event": "gameState", "status": status})
            return {"action": "game_ended", "status": status}

        is_white_turn = (ply_count % 2) == 0
        if is_white_turn != self.bot_is_white:
            self._emit_mirror(status=status or "started")
            self._emit_spectator({"event": "gameState", "status": status or "started"})
            return {"action": "waiting_opponent", "ply": ply_count}
        if ply_count == self.last_processed_ply:
            return {"action": "duplicate_ply", "ply": ply_count}

        secs_left = extract_clock_sec(state, self.bot_is_white)
        is_first_move = (self.bot_moves_played == 0)
        ctx = {
            "game_id": game_id,
            "opponent_username": self.opponent_username,
            "bot_is_white": self.bot_is_white,
            "initial_fen": self.initial_fen,
            "moves": moves_str,
            "moves_list": move_tokens,
            "position_cmd": build_uci_history_position_cmd(self.initial_fen, move_tokens),
            "board": board,
            "secs_left": secs_left,
            "is_first_move": is_first_move,
            "wtime_ms": state.get("wtime"),
            "btime_ms": state.get("btime"),
            "recent_history": list(self.chat_history),
            "chat_language": self.chat_language,
        }

        t0 = self._clock()
        try:
            decision = self.move_callback(ctx) if self.move_callback is not None else self._default_move_decision(ctx)
        except Exception:
            decision = self._default_move_decision(ctx)
        if decision is None:
            decision = self._default_move_decision(ctx)
        if decision.resign:
            self.client.resign_game(game_id)
            self.last_processed_ply = ply_count
            self._emit_mirror(status="resign")
            return {"action": "resigned", "ply": ply_count}

        # Anti-AFK Lock (a): validate legality & promotion suffix against board.legal_moves
        safe_uci, was_repaired = ensure_legal_move_uci(
            board,
            decision.uci,
            fallback_ucis=decision.fallback_ucis,
        )
        if not safe_uci:
            return {"action": "no_move", "ply": ply_count}

        # Talk-Then-Move: send optional banter before waiting & playing move (rate-limited & sanitized)
        chatted_text = ""
        if decision.comment and secs_left >= LOW_CLOCK_FAST_MOVE_SEC:
            now_c = self._clock()
            if self.chat_limiter.can_send(now_c):
                clean_c = sanitize_lichess_chat(decision.comment)
                if clean_c:
                    self.client.send_chat(game_id, clean_c, room="player")
                    self.chat_limiter.record_sent(now_c)
                    self.chat_history.append({"role": "assistant", "content": clean_c})
                    chatted_text = clean_c
                    self._emit_mirror(
                        chat_entry={"role": "shiro", "sender": "Shiro", "text": clean_c},
                        bubble_text=decision.bubble_text or clean_c,
                    )

        # Anti-AFK Lock (b): bot's very first move always played < 2.0s (anti-abort)
        wait_s = compute_talk_then_move_wait(
            decision.planned_wait_s,
            self._clock() - t0,
            secs_left,
            is_first_move=is_first_move,
        )
        if wait_s > 0.0:
            self._sleep(wait_s)

        # Ghost-move guard: abort if stopped or switched to a different game during think delay
        if self._stop_event.is_set() or (self.active_game_id and self.active_game_id != game_id):
            return {"action": "aborted_mid_think", "ply": ply_count}

        # Anti-AFK Lock (c): 3-tier rescue retry on HTTP 400/429/network timeout
        send_res = self.send_move_with_rescue(
            game_id,
            board,
            safe_uci,
            offering_draw=bool(decision.offer_draw),
            fallback_ucis=decision.fallback_ucis,
            secs_left=secs_left,
        )
        final_uci = str(send_res.get("uci") or safe_uci)
        self.last_processed_ply = ply_count
        self.bot_moves_played += 1

        if board is not None and chess is not None and final_uci:
            try:
                mv_obj = chess.Move.from_uci(final_uci)
                if mv_obj in board.legal_moves:
                    board.push(mv_obj)
                    self.last_fen = board.fen()
                    self.current_fen = self.last_fen
                    self.last_moves_list = list(move_tokens) + [final_uci]
                    self.current_moves = " ".join(self.last_moves_list)
                    w_nm = self.bot_username if self.bot_is_white else self.opponent_username
                    b_nm = self.opponent_username if self.bot_is_white else self.bot_username
                    self.current_pgn = _build_pgn_from_moves(self.initial_fen, self.current_moves, white_name=w_nm or "White", black_name=b_nm or "Black", game_id=game_id)
            except Exception:
                pass
        self._emit_mirror(
            status=status or "started",
            last_move_uci=final_uci,
            bubble_text=decision.bubble_text or chatted_text or self.last_bubble_text,
            move_badge=decision.move_badge,
            facet=decision.facet,
            plan_status=decision.plan_status,
            neural_readout=decision.neural_readout,
        )
        self._emit_spectator({"event": "botMove", "last_move_uci": final_uci})
        return {
            "action": "moved",
            "uci": final_uci,
            "chatted": chatted_text,
            "offer_draw": bool(decision.offer_draw),
            "waited_s": round(wait_s, 3),
            "repaired_legal": bool(was_repaired or send_res.get("used_fallback")),
            "retry_tier": int(send_res.get("tier") or 1),
            "send_ok": bool(send_res.get("ok")),
        }

    def run_event_stream_with_watchdog(self) -> int:
        """
        Anti-AFK Lock (d): Watchdog auto-reconnect for /api/stream/event.
        Returns number of reconnect attempts made.
        """
        reconnects = 0
        delay = self.reconnect_base_delay_s
        while not self._stop_event.is_set():
            try:
                if not self.bot_username or self.shiro_elo is None:
                    acct = self.client.get_account()
                    if acct.get("ok"):
                        acct_data = acct.get("data") or {}
                        if not self.bot_username:
                            self.bot_username = str(acct_data.get("username") or "")
                        if self.shiro_elo is None:
                            speed = "blitz" if self.clock_limit < 480 else "rapid"
                            elo_val, is_prov = extract_perf_rating_info(acct_data, speed=speed)
                            if elo_val is not None:
                                self.shiro_elo = elo_val
                                self.shiro_elo_provisional = is_prov
                self.status_text = "Listening for challenges"
                self._emit_status()
                delay = self.reconnect_base_delay_s
                for ev in self.client.iter_ndjson("/stream/event", stop_event=self._stop_event):
                    if self._stop_event.is_set():
                        break
                    res = self.handle_event(ev)
                    if res.get("action") == "game_start" and res.get("game_id"):
                        gid = str(res["game_id"])
                        threading.Thread(
                            target=self._run_game_stream,
                            args=(gid,),
                            daemon=True,
                            name=f"ShiroLichessGame-{gid}",
                        ).start()
                if self._stop_event.is_set():
                    break
            except Exception as e:
                self.status_text = f"Reconnecting ({str(e)[:30]})"
                self._emit_status()
            if self._stop_event.is_set():
                break
            reconnects += 1
            if self.max_reconnect_attempts > 0 and reconnects > self.max_reconnect_attempts:
                break
            if delay > 0.0:
                self._sleep(delay)
            delay = min(self.reconnect_max_delay_s, max(self.reconnect_base_delay_s, delay * 1.8))
        return reconnects

    def start(self) -> bool:
        """Start background ND-JSON event listener thread with watchdog reconnect (safe for PyQt6 UI)."""
        if self.running:
            return True
        if not self.token:
            self.status_text = "Missing LICHESS_BOT_TOKEN"
            self._emit_status()
            return False
        self._stop_event.clear()
        self.running = True
        self.status_text = "Connecting..."
        self._emit_status()

        def _worker():
            try:
                self.run_event_stream_with_watchdog()
            finally:
                self.running = False
                self._emit_status()

        self._event_thread = threading.Thread(target=_worker, daemon=True, name="ShiroLichessGate")
        self._event_thread.start()

        def _matchmaker_worker():
            while not self._stop_event.is_set():
                try:
                    self.matchmaker_tick()
                except Exception:
                    pass
                self._stop_event.wait(MATCHMAKER_POLL_INTERVAL_SEC)

        self._match_thread = threading.Thread(target=_matchmaker_worker, daemon=True, name="ShiroLichessMatchmaker")
        self._match_thread.start()
        return True

    def _run_game_stream(self, game_id: str) -> int:
        """Anti-AFK Lock (d): Watchdog auto-reconnect for /api/bot/game/stream/{gameId}."""
        reconnects = 0
        delay = self.reconnect_base_delay_s
        while not self._stop_event.is_set():
            ended = False
            try:
                for ev in self.client.iter_ndjson(f"/bot/game/stream/{game_id}", stop_event=self._stop_event):
                    if self._stop_event.is_set():
                        ended = True
                        break
                    res = self.handle_game_event(game_id, ev)
                    if res.get("action") == "game_ended":
                        ended = True
                        break
                delay = self.reconnect_base_delay_s
            except Exception:
                self.status_text = f"Stream lost, reconnecting {game_id}"
                self._emit_status()
            if ended or self._stop_event.is_set():
                break
            if self.active_game_id and self.active_game_id != game_id:
                break
            reconnects += 1
            if self.max_reconnect_attempts > 0 and reconnects > self.max_reconnect_attempts:
                break
            if delay > 0.0:
                self._sleep(delay)
            delay = min(self.reconnect_max_delay_s, max(self.reconnect_base_delay_s, delay * 1.8))
        return reconnects

    def stop(self) -> None:
        self._stop_event.set()
        self.running = False
        self.status_text = "OFF"
        self._emit_status()


class ShiroLichessHomemade:
    """
    Adapter compatible with lichess-bot-devs/lichess-bot homemade.py MinimalEngine interface:
      search(board, time_limit, ponder, draw_offered, root_moves)
    """

    def __init__(self, move_callback: Optional[Callable[[dict[str, Any]], ShiroGateDecision]] = None):
        self.move_callback = move_callback

    def search(
        self,
        board: Any,
        time_limit: Any = None,
        ponder: bool = False,
        draw_offered: bool = False,
        root_moves: Optional[list[Any]] = None,
    ) -> HomemadeSearchResult:
        del ponder
        secs_left = 180.0
        if time_limit is not None:
            w = getattr(time_limit, "white_clock", None)
            b = getattr(time_limit, "black_clock", None)
            mt = getattr(time_limit, "time", None)
            if getattr(board, "turn", True) and w is not None:
                secs_left = float(w)
            elif (not getattr(board, "turn", True)) and b is not None:
                secs_left = float(b)
            elif mt is not None:
                secs_left = float(mt)

        if self.move_callback is not None:
            dec = self.move_callback(
                {
                    "board": board,
                    "secs_left": secs_left,
                    "draw_offered": bool(draw_offered),
                    "root_moves": root_moves,
                }
            )
            chosen_obj: Any = dec.uci
            if chess is not None and dec.uci and _UCI_MOVE_RE.match(dec.uci.lower()):
                chosen_obj = chess.Move.from_uci(dec.uci.lower())
            return HomemadeSearchResult(
                move=chosen_obj,
                draw_offered=bool(dec.offer_draw),
                resigned=bool(dec.resign),
                info={"string": dec.comment} if dec.comment else {},
            )

        candidates = list(root_moves) if root_moves else list(getattr(board, "legal_moves", []))
        if not candidates:
            return HomemadeSearchResult(move=None)
        return HomemadeSearchResult(move=candidates[0])


def handle_uci_command(
    line: str,
    state: dict[str, Any],
    *,
    move_callback: Optional[Callable[[dict[str, Any]], ShiroGateDecision]] = None,
) -> list[str]:
    """Pure UCI command processor returning stdout lines (easy to unit test)."""
    cmd = str(line or "").strip()
    if not cmd:
        return []
    parts = cmd.split()
    head = parts[0].lower()

    if head == "uci":
        return [
            "id name Kurogane Shiro",
            "id author Phantom Chess",
            "option name ChatLanguage type combo default en var en var vi",
            "uciok",
        ]
    if head == "isready":
        return ["readyok"]
    if head == "ucinewgame":
        state["fen"] = "startpos"
        state["moves"] = []
        return []
    if head == "position":
        if "moves" in parts:
            mi = parts.index("moves")
            pos_parts = parts[1:mi]
            state["moves"] = parts[mi + 1 :]
        else:
            pos_parts = parts[1:]
            state["moves"] = []
        if pos_parts and pos_parts[0] == "startpos":
            state["fen"] = "startpos"
        elif "fen" in pos_parts:
            fi = pos_parts.index("fen")
            state["fen"] = " ".join(pos_parts[fi + 1 :])
        return []
    if head == "go":
        secs_left = 180.0
        for flag, idx_off in (("wtime", 1), ("movetime", 1)):
            if flag in parts:
                try:
                    secs_left = max(0.0, float(parts[parts.index(flag) + idx_off]) / 1000.0)
                except Exception:
                    pass
        board = _build_board_from_moves(state.get("fen", "startpos"), " ".join(state.get("moves", [])))
        if move_callback is not None:
            init_fen = state.get("fen", "startpos")
            moves_list = list(state.get("moves", []))
            dec = move_callback(
                {
                    "board": board,
                    "initial_fen": init_fen,
                    "moves_list": moves_list,
                    "position_cmd": build_uci_history_position_cmd(init_fen, moves_list),
                    "secs_left": secs_left,
                }
            )
            return [f"bestmove {dec.uci or '0000'}"]
        if board is not None:
            legal = list(board.legal_moves)
            if legal:
                return [f"bestmove {legal[0].uci()}"]
        return ["bestmove e2e4" if not state.get("moves") else "bestmove 0000"]
    if head in ("stop", "quit"):
        return []
    return []


def run_uci_loop(
    stdin=None,
    stdout=None,
    *,
    move_callback: Optional[Callable[[dict[str, Any]], ShiroGateDecision]] = None,
) -> None:
    """Blocking standard UCI stdin/stdout loop."""
    inp = sys.stdin if stdin is None else stdin
    out = sys.stdout if stdout is None else stdout
    state: dict[str, Any] = {"fen": "startpos", "moves": []}
    for raw in inp:
        cmd = str(raw or "").strip()
        if cmd.lower() == "quit":
            break
        for resp in handle_uci_command(cmd, state, move_callback=move_callback):
            out.write(resp + "\n")
        out.flush()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Kurogane Shiro Official Lichess Bot Gate")
    parser.add_argument("--upgrade-bot", action="store_true", help="Inspect account and upgrade to Lichess BOT (irreversible)")
    parser.add_argument("--yes", action="store_true", help="Confirm --upgrade-bot without interactive prompt")
    parser.add_argument("--uci", action="store_true", help="Run in standard UCI engine protocol mode")
    parser.add_argument("--run", action="store_true", help="Run direct ND-JSON Lichess Bot API streamer")
    args = parser.parse_args(argv)

    if args.uci:
        run_uci_loop()
        return 0

    token = resolve_lichess_token()
    if args.upgrade_bot:
        if not token:
            print("ERROR: Set LICHESS_BOT_TOKEN env var first.", file=sys.stderr)
            return 1
        res = upgrade_bot_account(LichessHttpClient(token), confirm=bool(args.yes))
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    if args.run:
        if not token:
            print("ERROR: Set LICHESS_BOT_TOKEN env var first.", file=sys.stderr)
            return 1
        gate = ShiroLichessGate(token=token, log_callback=lambda m: print(m, flush=True))
        if not gate.start():
            return 1
        try:
            while gate.running:
                time.sleep(0.5)
        except KeyboardInterrupt:
            gate.stop()
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
