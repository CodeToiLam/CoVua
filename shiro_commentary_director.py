"""Shiro Natural Commentary v4.7 — Pure stdlib parity mirror of src/engine/shiroCommentaryDirector.ts."""

from __future__ import annotations

import json
import os
import random
from dataclasses import dataclass
from typing import Any, Callable, Optional

DIALOGUE_SCHEMA_VERSION = "4.7.0"
SILENCE_QUIET_EVAL_DELTA_CP = 70
SILENCE_COOLDOWN_MIN_PLY = 3
SILENCE_COOLDOWN_MAX_PLY = 5
BREAK_COOLDOWN_BLUNDER_CP = 150
OVERDRIVE_HANG_DROP_CP = 350
OVERDRIVE_MAX_PER_GAME = 2
OVERDRIVE_TIME_SCRAMBLE_MS = 10000
TIME_SCRAMBLE_BREAK_MS = 15000


def _load_bank() -> dict[str, Any]:
    candidates = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "shared_shiro_dialogue_bank_v47.json"),
        os.path.join(os.getcwd(), "shared_shiro_dialogue_bank_v47.json"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
    raise FileNotFoundError("Missing shared_shiro_dialogue_bank_v47.json")


SHIRO_DIALOGUE_BANK_V47: dict[str, Any] = _load_bank()


def normalize_commentary_facet(raw: Optional[str]) -> str:
    up = str(raw or "").strip().upper()
    if up in ("COLD_PRODIGY", "SLEEPY_DEREDERE", "YANDERE_BERSERK"):
        return up
    return "TRICKSTER"


def compute_silence_cooldown_ply(ply: int) -> int:
    """Deterministic cooldown length in [3, 5] ply matching TypeScript 1-1."""
    span = SILENCE_COOLDOWN_MAX_PLY - SILENCE_COOLDOWN_MIN_PLY + 1
    return SILENCE_COOLDOWN_MIN_PLY + (abs(int(ply)) % span)


def find_banned_dialogue_terms(text: str) -> list[str]:
    low = str(text or "").lower()
    return [pat for pat in SHIRO_DIALOGUE_BANK_V47["bannedPatterns"] if pat.lower() in low]


def list_all_bank_lines_v47() -> list[str]:
    out: list[str] = []
    for tier_map in SHIRO_DIALOGUE_BANK_V47["tiers"].values():
        for lang_map in tier_map.values():
            for facet_map in lang_map.values():
                for lines in facet_map.values():
                    out.extend(lines)
    for lang_map in SHIRO_DIALOGUE_BANK_V47["grudgeRoasts"].values():
        for lines in lang_map.values():
            out.extend(lines)
    for lang_map in SHIRO_DIALOGUE_BANK_V47["chat"].values():
        for lines in lang_map.values():
            out.extend(lines)
    for ex_list in SHIRO_DIALOGUE_BANK_V47["fewShot"].values():
        for ex in ex_list:
            out.append(ex["reply"])
    return out


class _DeterministicShuffleBag:
    def __init__(self, items: list[str]):
        self._items = list(items)
        self._bag: list[str] = []
        self._last = ""

    def draw(self, rng_fn: Callable[[], float]) -> str:
        if not self._items:
            return ""
        if not self._bag:
            self._bag = list(self._items)
            for i in range(len(self._bag) - 1, 0, -1):
                j = int(rng_fn() * (i + 1)) % (i + 1)
                self._bag[i], self._bag[j] = self._bag[j], self._bag[i]
            if len(self._bag) > 1 and self._bag[-1] == self._last:
                self._bag[0], self._bag[-1] = self._bag[-1], self._bag[0]
        picked = self._bag.pop()
        self._last = picked
        return picked


@dataclass
class CommentaryDecision:
    should_speak: bool
    tier: str
    situation: str
    facet: str
    text: str
    reason: str
    avatar_reaction: bool
    cooldown_remaining: int
    overdrive_count: int


class ShiroCommentaryDirector:
    def __init__(self) -> None:
        self.cooldown_remaining: int = 0
        self.overdrive_count: int = 0
        self._bags: dict[str, _DeterministicShuffleBag] = {}

    def reset(self) -> None:
        self.cooldown_remaining = 0
        self.overdrive_count = 0

    def _draw_line(
        self,
        tier: str,
        lang: str,
        facet: str,
        situation: str,
        rng_fn: Callable[[], float],
    ) -> str:
        lang_map = SHIRO_DIALOGUE_BANK_V47["tiers"][tier][lang]
        facet_map = lang_map.get(facet) or lang_map["TRICKSTER"]
        resolved_sit = situation if situation in facet_map else (next(iter(facet_map.keys()), "quiet"))
        pool = facet_map.get(resolved_sit, [])
        key = f"{tier}:{lang}:{facet}:{resolved_sit}"
        bag = self._bags.get(key)
        if bag is None:
            bag = _DeterministicShuffleBag(pool)
            self._bags[key] = bag
        return bag.draw(rng_fn)

    def pick_chat_line(
        self,
        bucket: str,
        lang: str = "en",
        rng_fn: Optional[Callable[[], float]] = None,
    ) -> str:
        r = rng_fn if rng_fn is not None else random.random
        l_key = "vi" if lang == "vi" else "en"
        lang_chat = SHIRO_DIALOGUE_BANK_V47["chat"][l_key]
        pool = lang_chat.get(bucket) or lang_chat["generic"]
        key = f"CHAT:{l_key}:{bucket}"
        bag = self._bags.get(key)
        if bag is None:
            bag = _DeterministicShuffleBag(pool)
            self._bags[key] = bag
        return bag.draw(r)

    def pick_grudge_roast(
        self,
        motif_tag: str,
        lang: str = "vi",
        rng_fn: Optional[Callable[[], float]] = None,
    ) -> str:
        r = rng_fn if rng_fn is not None else random.random
        l_key = "vi" if lang == "vi" else "en"
        lang_bank = SHIRO_DIALOGUE_BANK_V47["grudgeRoasts"][l_key]
        m_key = str(motif_tag or "HUNG_PIECE").strip().upper()
        resolved = m_key if m_key in lang_bank else "HUNG_PIECE"
        key = f"GRUDGE:{l_key}:{resolved}"
        bag = self._bags.get(key)
        if bag is None:
            bag = _DeterministicShuffleBag(lang_bank[resolved])
            self._bags[key] = bag
        return bag.draw(r)

    def decide(
        self,
        *,
        ply: int,
        eval_delta_cp: float = 0.0,
        eval_drop_cp: float = 0.0,
        remaining_ms: Optional[float] = None,
        is_capture_major: bool = False,
        is_check: bool = False,
        is_book_exit: bool = False,
        is_sacrifice: bool = False,
        is_brilliant_opp: bool = False,
        is_eval_flip: bool = False,
        is_hung_queen: bool = False,
        is_forced_mate: bool = False,
        is_checkmate: bool = False,
        is_weakness_repeat: bool = False,
        is_fork_or_pin: bool = False,
        is_sweet_trap: bool = False,
        is_bot_slip: bool = False,
        is_opening: bool = False,
        is_endgame: bool = False,
        is_idle: bool = False,
        is_arrow: bool = False,
        facet: str = "TRICKSTER",
        lang: str = "en",
        rng_fn: Optional[Callable[[], float]] = None,
    ) -> CommentaryDecision:
        p = max(0, int(ply))
        f_key = normalize_commentary_facet(facet)
        l_key = "vi" if lang == "vi" else "en"
        r = rng_fn if rng_fn is not None else random.random
        delta_abs = abs(float(eval_delta_cp or 0.0))
        drop_val = float(eval_drop_cp or 0.0)

        is_overdrive = bool(
            is_sacrifice
            or is_hung_queen
            or is_forced_mate
            or is_checkmate
            or drop_val >= OVERDRIVE_HANG_DROP_CP
            or (is_eval_flip and remaining_ms is not None and remaining_ms < OVERDRIVE_TIME_SCRAMBLE_MS)
        )
        if is_overdrive:
            if is_checkmate:
                sit = "checkmate_win"
            elif is_forced_mate:
                sit = "forced_mate_found"
            elif is_sacrifice:
                sit = "rook_queen_sac"
            elif is_hung_queen or drop_val >= OVERDRIVE_HANG_DROP_CP:
                sit = "hang_queen_blunder"
            else:
                sit = "time_scramble_flip"

            if self.overdrive_count < OVERDRIVE_MAX_PER_GAME:
                self.overdrive_count += 1
                self.cooldown_remaining = compute_silence_cooldown_ply(p)
                return CommentaryDecision(
                    should_speak=True,
                    tier="OVERDRIVE_HYPE",
                    situation=sit,
                    facet=f_key,
                    text=self._draw_line("OVERDRIVE_HYPE", l_key, f_key, sit, r),
                    reason="overdrive_climax",
                    avatar_reaction=True,
                    cooldown_remaining=self.cooldown_remaining,
                    overdrive_count=self.overdrive_count,
                )
            self.cooldown_remaining = compute_silence_cooldown_ply(p)
            return CommentaryDecision(
                should_speak=True,
                tier="SPICY_REACT",
                situation="brilliant_opp" if (is_sacrifice or is_forced_mate) else "mistake_opp",
                facet=f_key,
                text=self._draw_line("SPICY_REACT", l_key, f_key, "mistake_opp", r),
                reason="overdrive_capped_downgrade",
                avatar_reaction=False,
                cooldown_remaining=self.cooldown_remaining,
                overdrive_count=self.overdrive_count,
            )

        is_time_scramble = remaining_ms is not None and remaining_ms < TIME_SCRAMBLE_BREAK_MS
        is_break = bool(
            is_brilliant_opp
            or drop_val >= BREAK_COOLDOWN_BLUNDER_CP
            or is_eval_flip
            or is_capture_major
            or is_check
            or is_weakness_repeat
            or is_fork_or_pin
            or is_sweet_trap
            or is_bot_slip
            or is_book_exit
            or is_time_scramble
        )
        if is_break:
            if is_brilliant_opp:
                sit = "brilliant_opp"
            elif is_weakness_repeat:
                sit = "weakness_repeat"
            elif is_fork_or_pin:
                sit = "fork_pin"
            elif is_sweet_trap:
                sit = "sweet_trap"
            elif is_bot_slip:
                sit = "bot_slip"
            elif is_time_scramble:
                sit = "time_scramble"
            elif is_book_exit:
                sit = "book_exit"
            else:
                sit = "mistake_opp"

            self.cooldown_remaining = compute_silence_cooldown_ply(p)
            return CommentaryDecision(
                should_speak=True,
                tier="SPICY_REACT",
                situation=sit,
                facet=f_key,
                text=self._draw_line("SPICY_REACT", l_key, f_key, sit, r),
                reason="salience_break",
                avatar_reaction=False,
                cooldown_remaining=self.cooldown_remaining,
                overdrive_count=self.overdrive_count,
            )

        is_quiet = delta_abs < SILENCE_QUIET_EVAL_DELTA_CP
        if is_quiet and not is_idle and not is_arrow and self.cooldown_remaining > 0:
            self.cooldown_remaining = max(0, self.cooldown_remaining - 1)
            return CommentaryDecision(
                should_speak=False,
                tier="SILENT",
                situation="quiet",
                facet=f_key,
                text="",
                reason="silence_budget",
                avatar_reaction=False,
                cooldown_remaining=self.cooldown_remaining,
                overdrive_count=self.overdrive_count,
            )

        if is_arrow:
            sit = "arrow"
        elif is_idle:
            sit = "idle"
        elif is_opening:
            sit = "opening"
        elif is_endgame:
            sit = "endgame"
        elif delta_abs >= 25:
            sit = "middlegame"
        else:
            sit = "quiet"

        if not is_idle and not is_arrow:
            self.cooldown_remaining = compute_silence_cooldown_ply(p)

        return CommentaryDecision(
            should_speak=True,
            tier="CASUAL_PRO",
            situation=sit,
            facet=f_key,
            text=self._draw_line("CASUAL_PRO", l_key, f_key, sit, r),
            reason="arrow_note" if is_arrow else ("idle_check_in" if is_idle else "casual_rhythm"),
            avatar_reaction=False,
            cooldown_remaining=self.cooldown_remaining,
            overdrive_count=self.overdrive_count,
        )


def select_rotated_few_shot(
    *,
    lang: str = "en",
    tier: str = "CASUAL_PRO",
    facet: str = "TRICKSTER",
    rotation_seed: int = 1,
    max_examples: int = 4,
) -> list[dict[str, Any]]:
    l_key = "vi" if lang == "vi" else "en"
    f_key = normalize_commentary_facet(facet)
    pool = list(SHIRO_DIALOGUE_BANK_V47["fewShot"][l_key])
    k = max(1, min(len(pool), int(max_examples)))
    s = (int(rotation_seed) & 0xFFFFFFFF) or 1
    for i in range(len(pool) - 1, 0, -1):
        s = (s * 1664525 + 1013904223) & 0xFFFFFFFF
        j = int((s / 4294967296.0) * (i + 1)) % (i + 1)
        pool[i], pool[j] = pool[j], pool[i]
    scored = [
        ((2 if ex.get("tier") == tier else 0) + (1 if ex.get("facet") == f_key else 0), idx, ex)
        for idx, ex in enumerate(pool)
    ]
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in scored[:k]]


import re as _re

_CHESS_SAN_RE = _re.compile(
    r"\b(?:O-O-O|O-O|[KQRBN][a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?[+#]?|[a-h]x[a-h][1-8](?:=[QRBN])?[+#]?|[a-h][1-8](?:=[QRBN])?[+#])\b"
)
_HYPE_WORD_RE = _re.compile(
    r"\b(checkmate|mate in \d+|blunder|free queen|hanging|brilliant|gotcha|no escape|check!|chiếu hết|chiếu|bắt đôi|treo quân|dâng hậu|lật kèo|!!)([!?]*)",
    _re.IGNORECASE,
)
_EXISTING_TAG_RE = _re.compile(r"\[(?:shake|wave|glitch|slam|whisper|accent|fast|slow|pause)\]", _re.IGNORECASE)


def auto_inject_katana_tags(
    text: str,
    facet: str = "TRICKSTER",
    *,
    tier: str = "",
    event_kind: str = "quiet",
) -> str:
    """
    Mirror of TS autoInjectKatanaTags() for LOCAL Desktop Coach Bubble only
    (NEVER used for Lichess public chat, which must call strip_dialogue_tags()).
    """
    raw = str(text or "").strip()
    if not raw or _EXISTING_TAG_RE.search(raw):
        return raw

    f_norm = normalize_commentary_facet(facet)
    is_overdrive = str(tier or "").upper() == "OVERDRIVE_HYPE" or f_norm == "YANDERE_BERSERK"
    ev_low = str(event_kind or "quiet").strip().lower()
    is_peak = bool(is_overdrive or ev_low in ("blunder", "check", "mate", "sweet_trap", "interrupt"))

    # Routine / quiet lines: clean white typewriter text, at most 1 subtle [accent] on a SAN move.
    # NEVER inject [slow], [pause], [wave], [shake], or [glitch] onto ordinary conversation!
    if not is_peak:
        m_san = _CHESS_SAN_RE.search(raw)
        if m_san:
            val = m_san.group(0)
            if val.endswith("#"):
                return raw[: m_san.start()] + f"[slam]{val}[/slam]" + raw[m_san.end() :]
            return raw[: m_san.start()] + f"[accent]{val}[/accent]" + raw[m_san.end() :]
        if "!!" in raw or "checkmate" in raw.lower() or "chiếu hết" in raw.lower():
            m_h = _HYPE_WORD_RE.search(raw)
            if m_h:
                val = m_h.group(0)
                return raw[: m_h.start()] + f"[slam]{val}[/slam]" + raw[m_h.end() :]
        return raw

    hits = [0]

    def _repl_hype(m: _re.Match[str]) -> str:
        hits[0] += 1
        val = m.group(0)
        if hits[0] > 2:
            return val
        if any(k in val.lower() for k in ("checkmate", "chiếu hết", "free queen", "dâng hậu", "!!")):
            return f"[slam]{val}[/slam]"
        if is_overdrive or ev_low in ("blunder", "check") or "blunder" in val.lower():
            return f"[shake]{val}[/shake]"
        return f"[accent]{val}[/accent]"

    styled = _HYPE_WORD_RE.sub(_repl_hype, raw)

    san_done = [False]

    def _repl_san(m: _re.Match[str]) -> str:
        val = m.group(0)
        if san_done[0] or f"[shake]{val}[/shake]" in styled or f"[slam]{val}[/slam]" in styled or f"[accent]{val}[/accent]" in styled:
            return val
        san_done[0] = True
        if val.endswith("#"):
            return f"[slam]{val}[/slam]"
        if val.endswith("+"):
            return f"[shake]{val}[/shake]"
        return f"[accent]{val}[/accent]"

    styled = _CHESS_SAN_RE.sub(_repl_san, styled)
    if _EXISTING_TAG_RE.search(styled):
        if is_overdrive and "[pause]" not in styled and "! " in styled:
            styled = styled.replace("! ", "! [pause] ", 1)
        if (is_overdrive or ev_low in ("blunder", "check")) and "[slow]" not in styled:
            m_lead = _re.match(r"^([^\[,!?.]{6,26}?)\s+(\[(?:shake|slam)\])", styled)
            if m_lead:
                styled = f"[slow]{m_lead.group(1)}[/slow] [pause] {styled[m_lead.start(2):]}"
        return styled

    # Multi-effect emotional combo reserved strictly for genuine peak moments
    words = raw.split()
    if len(words) >= 6:
        return f"[slow]{' '.join(words[:2])}[/slow] [pause] [shake]{' '.join(words[2:4])}[/shake] [fast]{' '.join(words[4:])}[/fast]"
    if len(words) >= 4:
        return f"[shake]{' '.join(words[:2])}[/shake] [pause] [fast]{' '.join(words[2:])}[/fast]"
    return f"[shake]{raw}[/shake]"


def build_v47_system_prompt(
    *,
    lang: str = "en",
    tier: str = "CASUAL_PRO",
    facet: str = "TRICKSTER",
    rotation_seed: Optional[int] = None,
    max_examples: int = 4,
) -> str:
    l_key = "vi" if lang == "vi" else "en"
    f_key = normalize_commentary_facet(facet)
    if rotation_seed is not None:
        examples = select_rotated_few_shot(
            lang=l_key,
            tier=tier,
            facet=f_key,
            rotation_seed=rotation_seed,
            max_examples=max_examples,
        )
    else:
        examples = SHIRO_DIALOGUE_BANK_V47["fewShot"][l_key]
    ex_lines = "\n".join(f"[{e['tier']} | {e['facet']}] {e['fact']} -> {e['reply']}" for e in examples)

    if l_key == "vi":
        return (
            f"Bạn là Shiro, một người chơi cờ vua nói chuyện đời thường như tuyển thủ / streamer Việt Nam (schema v{DIALOGUE_SCHEMA_VERSION}). "
            f"CƯỜNG ĐỘ HIỆN TẠI: {tier}. MẶT NẠ: {f_key}. "
            "QUY TẮC CỨNG:\n"
            "- Chỉ trả về ĐÚNG 1 CÂU NGẮN (6–18 từ), tự nhiên, khẩu ngữ cờ vua Việt Nam đời thường (kẹt Tượng, khó thở, đổi Hậu cho nhẹ đầu, cấu trúc Tốt nát, cù nhầy).\n"
            "- CẤM văn phong dịch thuật/tiểu thuyết/anime trung nhị (\"kẻ phàm trần\", \"định mệnh\", \"hủy diệt\", \"sức mạnh tối thượng\", \"senpai\", \"hihi~\").\n"
            "- CẤM bịa tọa độ ô cờ không có trong Grounded Facts.\n"
            "- CASUAL_PRO tuyệt đối KHÔNG dùng [shake]/[glitch]. CHỈ OVERDRIVE_HYPE mới được dùng [shake] hoặc [glitch].\n"
            "- Chỉ xuất câu thoại thuần túy, không markdown, không JSON, không <think>.\n"
            f"VÍ DỤ MẪU:\n{ex_lines}"
        )

    return (
        f"You are Shiro, a grounded, natural chess player and streamer (schema v{DIALOGUE_SCHEMA_VERSION}). "
        f"CURRENT TIER: {tier}. ACTIVE FACET: {f_key}. "
        "STRICT RULES:\n"
        "- Output EXACTLY 1 short sentence (6-18 words), casual chess talk (cramped bishop, weak squares, pawn structure, trading queens, tempo).\n"
        "- NO cringe anime/chuunibyou phrasing (no \"mortal\", \"destiny\", \"annihilate\", \"ultimate power\", \"senpai\", \"hihi~\").\n"
        "- NEVER invent chess coordinates not listed in Grounded Facts.\n"
        "- NEVER use [shake] or [glitch] in CASUAL_PRO. Reserve [shake]/[glitch] ONLY for OVERDRIVE_HYPE.\n"
        "- Plain text only. No markdown, no JSON, no <think>.\n"
        f"FEW-SHOT EXAMPLES:\n{ex_lines}"
    )
