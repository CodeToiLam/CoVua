# -*- coding: utf-8 -*-
"""
shiro_avatar_director.py — Dual-Mode Shiro Anime VTuber State Machine (Pure Stdlib)

Single Source of Truth paired 1:1 with src/engine/shiroAvatarDirector.ts.
Priority tiers: ONE_SHOT_REACTION (3) > TALK_LOOP (2) > IDLE_LOOP (1)
Supports 14 transparent WebP alpha loops at /assets/shiro_clips/ and high-detail
layered PNGTuber fallback with 220ms talk hold-frame and 3.2s-5.5s natural blinking.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

AVATAR_CLIP_BASE_PATH = "/assets/shiro_clips/"
AVATAR_STICKER_BASE_PATH = "/assets/shiro_stickers/"
DEFAULT_GOAT_PORTRAIT_URL = "/assets/aistudio/goat_b93bd0ac.png"
AVATAR_TALK_HOLD_MS = 220
AVATAR_BLINK_MIN_MS = 3200
AVATAR_BLINK_MAX_MS = 5500
AVATAR_BLINK_DURATION_MS = 120
AVATAR_SQUASH_IMPULSE_MS = 260
AVATAR_CLIP_COUNT = 14
AVATAR_STICKER_COUNT = 12

SHIRO_STICKER_FILENAMES: dict[str, str] = {
    "sleepy_rest": "01_sleepy_rest.png",
    "thinking": "02_thinking.png",
    "warm_smile": "03_warm_smile.png",
    "giggle": "04_giggle.png",
    "shocked": "05_shocked.png",
    "confused": "06_confused.png",
    "dozing": "07_dozing.png",
    "shy_blush": "08_shy_blush.png",
    "pout": "09_pout.png",
    "teary_sad": "10_teary_sad.png",
    "focused": "11_focused.png",
    "smug_thumbs_up": "12_smug_thumbs_up.png",
}

TIER_IDLE = 1
TIER_TALK = 2
TIER_REACTION = 3

VALID_FACETS: tuple[str, ...] = (
    "TRICKSTER",
    "COLD_PRODIGY",
    "YANDERE_BERSERK",
    "SLEEPY_DEREDERE",
)

IDLE_LOOP_CLIPS: dict[str, str] = {
    "TRICKSTER": "idle_trickster.webp",
    "COLD_PRODIGY": "idle_cold_prodigy.webp",
    "YANDERE_BERSERK": "idle_yandere_berserk.webp",
    "SLEEPY_DEREDERE": "idle_sleepy_deredere.webp",
}

TALK_LOOP_CLIPS: dict[str, str] = {
    "TRICKSTER": "talk_trickster.webp",
    "COLD_PRODIGY": "talk_cold_prodigy.webp",
    "YANDERE_BERSERK": "talk_yandere_berserk.webp",
    "SLEEPY_DEREDERE": "talk_sleepy_deredere.webp",
}

ONE_SHOT_REACTIONS: dict[str, dict[str, object]] = {
    "react_gambit_brilliant": {"filename": "react_gambit_brilliant.webp", "duration_ms": 1600},
    "react_player_blunder_taunt": {"filename": "react_player_blunder_taunt.webp", "duration_ms": 1800},
    "react_yandere_jumpscare": {"filename": "react_yandere_jumpscare.webp", "duration_ms": 1400},
    "react_time_scramble_panic": {"filename": "react_time_scramble_panic.webp", "duration_ms": 1500},
    "react_victory_smug": {"filename": "react_victory_smug.webp", "duration_ms": 2400},
    "react_defeat_glitch": {"filename": "react_defeat_glitch.webp", "duration_ms": 2200},
}

ALL_AVATAR_CLIP_FILENAMES: tuple[str, ...] = (
    tuple(IDLE_LOOP_CLIPS.values())
    + tuple(TALK_LOOP_CLIPS.values())
    + tuple(str(v["filename"]) for v in ONE_SHOT_REACTIONS.values())
)

_RE_SHAKE = re.compile(r"\[shake\]", re.IGNORECASE)
_RE_WAVE = re.compile(r"\[wave\]", re.IGNORECASE)
_RE_GLITCH = re.compile(r"\[glitch\]", re.IGNORECASE)


def normalize_avatar_facet(facet: str) -> str:
    u = str(facet or "TRICKSTER").strip().upper()
    return u if u in IDLE_LOOP_CLIPS else "TRICKSTER"


def compute_blink_interval_ms(seed: int) -> int:
    """Deterministic 3200..5500ms blink interval from integer seed (exact PY <-> TS parity)."""
    u = (int(seed or 0) * 1103515245 + 12345) & 0xFFFFFFFF
    span = AVATAR_BLINK_MAX_MS - AVATAR_BLINK_MIN_MS
    return AVATAR_BLINK_MIN_MS + (u % (span + 1))


def detect_fx_from_text(text: str) -> dict[str, bool]:
    s = str(text or "")
    return {
        "shake": bool(_RE_SHAKE.search(s)),
        "wave": bool(_RE_WAVE.search(s)),
        "glitch": bool(_RE_GLITCH.search(s)),
    }


def resolve_reaction_clip_id(
    event_kind: str = "",
    tilt: float = 0.0,
    is_muzio_gambit: bool = False,
) -> str:
    ev = str(event_kind or "").strip().lower()
    if ev in ("muzio_gambit", "yandere_jumpscare") or is_muzio_gambit or float(tilt or 0.0) >= 8.0:
        if ev in ("", "muzio_gambit", "yandere_jumpscare", "yandere_spike", "bot_move", "gambit"):
            return "react_yandere_jumpscare"
    if ev in ("victory", "bot_win", "checkmate_win"):
        return "react_victory_smug"
    if ev in ("defeat", "bot_loss", "checkmate_loss"):
        return "react_defeat_glitch"
    if ev in ("time_scramble", "low_clock", "panic"):
        return "react_time_scramble_panic"
    if ev in ("player_blunder", "blunder", "mistake", "grudge_fail"):
        return "react_player_blunder_taunt"
    if ev in ("brilliant", "gambit_brilliant", "great_move", "player_brilliant", "grudge_solve"):
        return "react_gambit_brilliant"
    return ""


def resolve_expression_sticker(
    facet: str = "TRICKSTER",
    mood: str = "",
    is_talking: bool = False,
    is_thinking: bool = False,
    is_blinking: bool = False,
    active_reaction: str = "",
    text: str = "",
) -> str:
    """Map Shiro's live mood, thinking, talking, blinking, and reaction state to one of 12 PNG stickers."""
    nf = normalize_avatar_facet(facet)
    m = str(mood or "").strip().lower()
    rx = str(active_reaction or "").strip().lower()
    t = str(text or "").strip().lower()

    if rx in ("react_victory_smug", "react_gambit_brilliant"):
        return SHIRO_STICKER_FILENAMES["smug_thumbs_up"]
    if rx == "react_player_blunder_taunt":
        return SHIRO_STICKER_FILENAMES["giggle"]
    if rx == "react_yandere_jumpscare":
        return SHIRO_STICKER_FILENAMES["pout"]
    if rx == "react_time_scramble_panic":
        return SHIRO_STICKER_FILENAMES["shocked"]
    if rx == "react_defeat_glitch":
        return SHIRO_STICKER_FILENAMES["teary_sad"]

    if m == "shocked":
        return SHIRO_STICKER_FILENAMES["shocked"]
    if m in ("teary", "sad"):
        return SHIRO_STICKER_FILENAMES["teary_sad"]
    if m in ("shy", "blush"):
        return SHIRO_STICKER_FILENAMES["shy_blush"]
    if m == "confused":
        return SHIRO_STICKER_FILENAMES["confused"]
    if m == "pout":
        return SHIRO_STICKER_FILENAMES["pout"]

    if is_thinking:
        return SHIRO_STICKER_FILENAMES["thinking"]

    if is_talking:
        if "[hesitate]" in t or t.endswith("?"):
            return SHIRO_STICKER_FILENAMES["confused"]
        if m in ("impressed", "smug"):
            return SHIRO_STICKER_FILENAMES["smug_thumbs_up"]
        if m == "yandere" or nf == "YANDERE_BERSERK":
            return SHIRO_STICKER_FILENAMES["pout"]
        if m == "focused" or nf == "COLD_PRODIGY":
            return SHIRO_STICKER_FILENAMES["focused"]
        if m == "sleepy" or nf == "SLEEPY_DEREDERE":
            return SHIRO_STICKER_FILENAMES["shy_blush"]
        return SHIRO_STICKER_FILENAMES["giggle"]

    if m in ("impressed", "smug"):
        return SHIRO_STICKER_FILENAMES["smug_thumbs_up"]
    if m == "excited":
        return SHIRO_STICKER_FILENAMES["giggle"]
    if m == "yandere":
        return SHIRO_STICKER_FILENAMES["pout"]
    if m == "focused":
        return SHIRO_STICKER_FILENAMES["focused"]
    if m == "sleepy":
        return SHIRO_STICKER_FILENAMES["dozing"] if is_blinking else SHIRO_STICKER_FILENAMES["sleepy_rest"]

    if nf == "SLEEPY_DEREDERE":
        return SHIRO_STICKER_FILENAMES["dozing"] if is_blinking else SHIRO_STICKER_FILENAMES["sleepy_rest"]
    if nf == "COLD_PRODIGY":
        return SHIRO_STICKER_FILENAMES["focused"]
    if nf == "YANDERE_BERSERK":
        return SHIRO_STICKER_FILENAMES["pout"]
    return SHIRO_STICKER_FILENAMES["warm_smile"]


def resolve_mouth_shape(is_talking: bool, blip_pulse: float = 0.0, elapsed_ms: int = 0) -> str:
    if not is_talking:
        return "closed"
    pulse = max(0.0, min(1.0, float(blip_pulse or 0.0)))
    if pulse >= 0.65:
        return "open"
    if pulse >= 0.25:
        return "half"
    phase = (max(0, int(elapsed_ms or 0)) // 95) % 4
    if phase == 1:
        return "open"
    if phase in (0, 2):
        return "half"
    return "closed"


@dataclass
class ShiroAvatarSnapshot:
    clip_id: str
    filename: str
    tier: int
    facet: str
    mouth_shape: str
    active_reaction: str
    remaining_reaction_ms: int
    in_talk_hold: bool
    squash_impulse: float


class ShiroAvatarDirector:
    """Deterministic 3-tier priority state machine for Shiro's 14 WebP clips + PNGTuber fallback."""

    def __init__(self, initial_facet: str = "TRICKSTER"):
        self.facet: str = normalize_avatar_facet(initial_facet)
        self._is_talking: bool = False
        self._talk_hold_until_ms: int = -1
        self._active_reaction: str = ""
        self._reaction_until_ms: int = -1
        self._squash_until_ms: int = -1

    def set_facet(self, facet: str, now_ms: int = 0) -> bool:
        nf = normalize_avatar_facet(facet)
        if nf != self.facet:
            self.facet = nf
            self._squash_until_ms = int(now_ms) + AVATAR_SQUASH_IMPULSE_MS
            return True
        return False

    def set_talking(self, active: bool, now_ms: int = 0) -> None:
        ts = int(now_ms)
        if active:
            self._is_talking = True
            self._talk_hold_until_ms = ts + AVATAR_TALK_HOLD_MS
        else:
            if self._is_talking:
                self._talk_hold_until_ms = max(self._talk_hold_until_ms, ts + AVATAR_TALK_HOLD_MS)
            self._is_talking = False

    def trigger_reaction(self, reaction_id: str, now_ms: int = 0) -> bool:
        spec = ONE_SHOT_REACTIONS.get(str(reaction_id or "").strip())
        if spec is None:
            return False
        ts = int(now_ms)
        self._active_reaction = str(reaction_id).strip()
        self._reaction_until_ms = ts + int(spec["duration_ms"])
        self._squash_until_ms = ts + AVATAR_SQUASH_IMPULSE_MS
        return True

    def clear_reaction(self) -> None:
        self._active_reaction = ""
        self._reaction_until_ms = -1

    def step(self, now_ms: int = 0, blip_pulse: float = 0.0) -> ShiroAvatarSnapshot:
        ts = int(now_ms)
        if self._active_reaction and ts >= self._reaction_until_ms:
            self._active_reaction = ""
            self._reaction_until_ms = -1

        in_talk_hold = (not self._is_talking) and (ts < self._talk_hold_until_ms)
        effective_talk = self._is_talking or in_talk_hold

        squash = 0.0
        if ts < self._squash_until_ms:
            squash = max(0.0, min(1.0, (self._squash_until_ms - ts) / float(AVATAR_SQUASH_IMPULSE_MS)))

        if self._active_reaction:
            spec = ONE_SHOT_REACTIONS[self._active_reaction]
            rem = max(0, self._reaction_until_ms - ts)
            mouth = resolve_mouth_shape(effective_talk, blip_pulse, ts)
            if self._active_reaction in ("react_yandere_jumpscare", "react_time_scramble_panic"):
                mouth = "open"
            elif self._active_reaction == "react_player_blunder_taunt" and not effective_talk:
                mouth = "half"
            return ShiroAvatarSnapshot(
                clip_id=self._active_reaction,
                filename=str(spec["filename"]),
                tier=TIER_REACTION,
                facet=self.facet,
                mouth_shape=mouth,
                active_reaction=self._active_reaction,
                remaining_reaction_ms=rem,
                in_talk_hold=in_talk_hold,
                squash_impulse=round(squash, 4),
            )

        if effective_talk:
            clip_id = f"talk_{self.facet.lower()}"
            return ShiroAvatarSnapshot(
                clip_id=clip_id,
                filename=TALK_LOOP_CLIPS[self.facet],
                tier=TIER_TALK,
                facet=self.facet,
                mouth_shape=resolve_mouth_shape(True, blip_pulse, ts),
                active_reaction="",
                remaining_reaction_ms=0,
                in_talk_hold=in_talk_hold,
                squash_impulse=round(squash, 4),
            )

        clip_id = f"idle_{self.facet.lower()}"
        return ShiroAvatarSnapshot(
            clip_id=clip_id,
            filename=IDLE_LOOP_CLIPS[self.facet],
            tier=TIER_IDLE,
            facet=self.facet,
            mouth_shape="closed",
            active_reaction="",
            remaining_reaction_ms=0,
            in_talk_hold=False,
            squash_impulse=round(squash, 4),
        )
