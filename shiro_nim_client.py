# -*- coding: utf-8 -*-
"""
shiro_nim_client.py — Cloud Talk-Then-Move client cho Kurogane Shiro
Su dung NVIDIA NIM (`https://integrate.api.nvidia.com/v1/chat/completions`)
voi model `qwen/qwen4-35b-a3b` (0% tai GPU/RAM may cuc bo, 0 thu vien ngoai).

Quy tac song con:
  1. LUON tat Reasoning/Thinking:
       chat_template_kwargs = {"enable_thinking": False}
       reasoning_effort = "none"
     -> chong treo 30 giay!
  2. max_tokens=90, temperature=0.75, stream=True -> phan hoi 1-2 cau (25-40 tu).
  3. 3 chot chan bao ve:
       - Smart Bypass: bo qua khi dong ho < 15s, an lai/premove < 0.4s,
         hoac nuoc chuyen tiep yen tinh (~40% tan suat tu noi; 100% uu tien khi anh chat).
       - Hard Timeout 3.5s: qua han la cat ngay, ha quan & fallback Offline v4.1.
       - Sliding rate-limit guard (~36 req/phut) giu duoi tran ~40 req/phut cua NVIDIA NIM.
  4. API key: doc tu bien moi truong `NVIDIA_API_KEY` truoc, fallback `chess_overlay_config.json["nvidia_api_key"]`.
     TUYET DOI khong hardcode key.
"""

from collections import deque
import json
import os
import random
import time
from typing import Callable, Optional
import urllib.error
import urllib.request

NVIDIA_NIM_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
SHIRO_MODEL = "qwen/qwen4-35b-a3b"
HARD_TIMEOUT_SEC = 5.5
USER_CHAT_TIMEOUT_SEC = 9.0
MAX_ALLOWED_TIMEOUT_SEC = 12.0
FAILURE_COOLDOWN_SEC = 25.0
MIN_NATURAL_TIME_SEC = 0.8
LOW_CLOCK_BYPASS_SEC = 15.0
FAST_RECAPTURE_BYPASS_SEC = 0.4
MAX_TOKENS = 90
TEMPERATURE = 0.75
AUTO_SPEAK_PROB = 0.40
MAX_REQS_PER_MINUTE = 36

_PIECE_VI = {
    "P": "Tốt",
    "N": "Mã",
    "B": "Tượng",
    "R": "Xe",
    "Q": "Hậu",
    "K": "Vua",
}

_FILE_VI = {
    "a": "a", "b": "b", "c": "c", "d": "d",
    "e": "e", "f": "f", "g": "g", "h": "h",
}

SHIRO_SYSTEM_PROMPT = (
    "Bạn là Kurogane Shiro, một cô em gái streamer cờ vua Anime dễ thương ngọt ngào nhưng đánh Gambit "
    "rất tàn bạo kiểu Yandere nhẹ. Luôn xưng 'em' và gọi người xem/đối thủ là 'anh'. "
    "Bạn vừa CHỐT CỨNG nước đi trong đầu (tuyệt đối không đổi nước cờ, không gợi ý nước khác, "
    "không đọc mã tọa độ khô khan như máy). "
    "Phong cách nói chuyện kiểu STREAMER đang livestream đánh cờ: tự lẩm bẩm suy nghĩ, bắt nhịp theo "
    "câu trước và diễn biến bàn cờ, nói đúng 1-2 câu ngắn (tối đa 25-40 từ tiếng Việt tự nhiên), "
    "có thể chêm nhẹ ký tự cảm xúc (~, ♡, ☆, hihi, ư~, ㅠㅠ). "
    "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI (ưu tiên câu kể, nhận xét, cảm thán tự nhiên; KHÔNG hỏi liên tục). "
    "Không markdown, không giải thích dài dòng."
)


def resolve_nvidia_api_key(config: Optional[dict] = None) -> str:
    """Doc NVIDIA_API_KEY tu bien moi truong truoc, sau do moi den chess_overlay_config.json."""
    env_k = str(os.environ.get("NVIDIA_API_KEY", "") or "").strip()
    if env_k:
        return env_k
    if isinstance(config, dict):
        cfg_k = str(config.get("nvidia_api_key", "") or "").strip()
        if cfg_k:
            return cfg_k
    return ""


def describe_move_natural_vi(
    san: str = "",
    uci: str = "",
    is_capture: bool = False,
    is_check: bool = False,
    is_castling: bool = False,
    is_gambit_sac: bool = False,
    opening_label: str = "",
) -> str:
    """Dien giai nuoc co sang tieng Viet tu nhien (tranh kieu doc may moc toa do)."""
    s = str(san or "").strip()
    if s in ("O-O", "0-0") or (is_castling and uci in ("e1g1", "e8g8")):
        base = "nhập thành ngắn cho Vua an toàn"
    elif s in ("O-O-O", "0-0-0") or (is_castling and uci in ("e1c1", "e8c8")):
        base = "nhập thành dài để dồn quân công Vua"
    elif s:
        head = s[0]
        if head in _PIECE_VI:
            p_vi = _PIECE_VI[head]
            if is_capture or "x" in s:
                base = f"xách {p_vi} chém gọn quân cản đường"
            else:
                base = f"đưa {p_vi} lên chiếm điểm nóng"
        else:
            if is_capture or "x" in s:
                base = "cho Tốt cắn ngược mở cột công kích"
            else:
                base = "đẩy Tốt mở trận xông lên"
    elif uci and len(uci) >= 4:
        to_sq = uci[2:4]
        base = f"dồn quân áp sát khu vực {_FILE_VI.get(to_sq[0], to_sq[0])}{to_sq[1]}"
    else:
        base = "tung đòn chủ động theo kế hoạch"

    tags = []
    if is_gambit_sac:
        tags.append("thí quân kiểu Gambit")
    if is_check or s.endswith("+") or s.endswith("#"):
        tags.append("chiếu thẳng mặt Vua")
    if opening_label:
        tags.append(f"bài tủ {opening_label}")
    if tags:
        return f"{base} ({', '.join(tags)})"
    return base


class ShiroQuotaGuard:
    """Cua so truot 60s chong vuot tran ~40 req/phut cua NVIDIA NIM + cooldown khi mang chap chon."""

    def __init__(self, max_per_minute: int = MAX_REQS_PER_MINUTE, failure_cooldown_sec: float = FAILURE_COOLDOWN_SEC):
        self.max_per_minute = max(1, int(max_per_minute))
        self.failure_cooldown_sec = max(5.0, float(failure_cooldown_sec))
        self._hits: deque[float] = deque()
        self._consecutive_failures: int = 0
        self._cooldown_until: float = 0.0

    def can_consume(self, now: Optional[float] = None) -> bool:
        t = time.monotonic() if now is None else float(now)
        cutoff = t - 60.0
        while self._hits and self._hits[0] < cutoff:
            self._hits.popleft()
        return len(self._hits) < self.max_per_minute

    def record(self, now: Optional[float] = None) -> None:
        t = time.monotonic() if now is None else float(now)
        self._hits.append(t)

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._cooldown_until = 0.0

    def record_failure(self, now: Optional[float] = None) -> bool:
        """Tra ve True neu vua kich hoat cooldown tam nghi auto-commentary."""
        t = time.monotonic() if now is None else float(now)
        self._consecutive_failures += 1
        if self._consecutive_failures >= 2:
            self._cooldown_until = t + self.failure_cooldown_sec
            self._consecutive_failures = 0
            return True
        return False

    def cooldown_remaining(self, now: Optional[float] = None) -> float:
        t = time.monotonic() if now is None else float(now)
        return max(0.0, self._cooldown_until - t)

    def remaining(self, now: Optional[float] = None) -> int:
        t = time.monotonic() if now is None else float(now)
        cutoff = t - 60.0
        while self._hits and self._hits[0] < cutoff:
            self._hits.popleft()
        return max(0, self.max_per_minute - len(self._hits))


def should_invoke_shiro_llm(
    *,
    ai_chat_enabled: bool,
    has_api_key: bool,
    secs_left: float,
    planned_delay_s: float = 1.0,
    is_recapture_or_premove: bool = False,
    is_user_chat: bool = False,
    is_peak_event: bool = False,
    quota_guard: Optional[ShiroQuotaGuard] = None,
    rng: Optional[random.Random] = None,
    auto_speak_prob: float = AUTO_SPEAK_PROB,
) -> tuple[bool, str]:
    """
    Quyet dinh co goi Qwen4-35B-A3B hay Smart Bypass ve Offline v4.1:
      - Tat toggle / khong key / dong ho < 15s / recapture < 0.4s -> BYPASS
      - Nguoi choi chu dong nhan tin hoac bam nut -> UU TIEN 100%
      - Su kien cao trao (Gambit, san Vua, bay cu, blunder) -> goi thuong xuyen
      - Nuoc chuyen tiep yen tinh -> ~40% de giu nhip tu nhien & tiet kiem quota
    """
    if not ai_chat_enabled:
        return False, "ai_chat_off"
    if not has_api_key:
        return False, "missing_api_key"
    if float(secs_left) < LOW_CLOCK_BYPASS_SEC:
        return False, "low_clock_bypass"
    if quota_guard is not None and not quota_guard.can_consume():
        return False, "rate_limit_guard"
    if is_user_chat:
        return True, "user_chat_priority"
    if quota_guard is not None and quota_guard.cooldown_remaining() > 0.0:
        return False, "network_cooldown"
    if is_recapture_or_premove and float(planned_delay_s) < FAST_RECAPTURE_BYPASS_SEC:
        return False, "fast_recapture_bypass"
    if is_peak_event:
        return True, "peak_event"
    r = (rng.random() if rng is not None else random.random())
    if r <= max(0.0, min(1.0, float(auto_speak_prob))):
        return True, "autonomous_talk"
    return False, "calm_move_throttled"


def compute_post_stream_wait_sec(
    planned_math_delay_s: float,
    stream_elapsed_s: float,
    min_natural_s: float = MIN_NATURAL_TIME_SEC,
) -> float:
    """
    Ket hop thoi gian nghi tinh bang ham toan hoc (Ex-Gauss/DoubleTake/WakeUp)
    voi thoi gian stream AI: neu AI noi nhanh hon muc toan hoc thi cho not cho tu nhien,
    con neu AI noi lau hon (toi da 3.5s) thi danh luon khi noi dut cau.
    """
    target_s = max(float(min_natural_s), min(4.5, float(planned_math_delay_s)))
    return max(0.0, target_s - max(0.0, float(stream_elapsed_s)))


def build_shiro_payload(
    *,
    tilt: float = 0.0,
    confidence: float = 5.0,
    fatigue: float = 0.0,
    mood_label: str = "Ngọt ngào rình mồi",
    event_desc: str = "",
    decided_move_desc: str = "",
    user_message: str = "",
    eval_text: str = "",
    recent_history: Optional[list[dict]] = None,
    stream: bool = True,
    max_tokens: int = MAX_TOKENS,
    temperature: float = TEMPERATURE,
) -> dict:
    """Tao payload chuan NVIDIA NIM qwen/qwen4-35b-a3b (BAT BUOC tat reasoning/thinking)."""
    parts = [
        f"Tâm trạng hiện tại: {mood_label} (cay cú {float(tilt):.1f}/10, tự tin {float(confidence):.1f}/10, mệt {float(fatigue):.1f}/10)."
    ]
    if eval_text:
        parts.append(f"Thế cờ: {eval_text}.")
    if event_desc:
        parts.append(f"Sự kiện: {event_desc}.")
    if decided_move_desc:
        parts.append(f"Nước em đã chốt cứng sắp đi: {decided_move_desc} (không đổi nước, không đọc mã tọa độ robot).")
    u_msg = str(user_message or "").strip()[:240]
    if u_msg:
        parts.append(f"Anh vừa nhắn: \"{u_msg}\"")
    parts.append("Nói 1-2 câu kiểu streamer tự lẩm bẩm suy nghĩ, hạn chế hỏi lại, tối đa 25-40 từ tiếng Việt tự nhiên.")

    messages: list[dict] = [{"role": "system", "content": SHIRO_SYSTEM_PROMPT}]
    if isinstance(recent_history, list):
        for item in recent_history[-6:]:
            if not isinstance(item, dict):
                continue
            r = str(item.get("role", "")).strip()
            c = str(item.get("content", "")).strip()[:180]
            if r in ("user", "assistant") and c:
                messages.append({"role": r, "content": c})
    messages.append({"role": "user", "content": " ".join(parts)})

    return {
        "model": SHIRO_MODEL,
        "messages": messages,
        "max_tokens": int(max(30, min(120, max_tokens))),
        "temperature": float(temperature),
        "stream": bool(stream),
        "reasoning_effort": "none",
        "chat_template_kwargs": {"enable_thinking": False},
    }


def parse_sse_delta_line(raw_line: str) -> tuple[Optional[str], bool]:
    """
    Phan tich 1 dong SSE tu NVIDIA NIM.
    Tra ve (delta_text_or_None, is_done).
    """
    line = str(raw_line or "").strip()
    if not line or not line.startswith("data:"):
        return None, False
    data_str = line[5:].strip()
    if data_str == "[DONE]":
        return None, True
    try:
        obj = json.loads(data_str)
    except Exception:
        return None, False
    if not isinstance(obj, dict):
        return None, False
    choices = obj.get("choices")
    if isinstance(choices, list) and choices:
        c0 = choices[0] or {}
        delta = c0.get("delta")
        if isinstance(delta, dict):
            content = delta.get("content")
            if isinstance(content, str) and content:
                return content, False
        msg = c0.get("message")
        if isinstance(msg, dict):
            content = msg.get("content")
            if isinstance(content, str) and content:
                return content, False
    return None, False


def stream_shiro_thought(
    *,
    api_key: str,
    payload: dict,
    on_delta: Optional[Callable[[str, str], None]] = None,
    timeout_sec: float = HARD_TIMEOUT_SEC,
    abort_check: Optional[Callable[[], bool]] = None,
    offline_fallback_text: str = "",
    retries: int = 0,
) -> dict:
    """
    Stream SSE truc tiep tu NVIDIA NIM voi Hard Deadline `timeout_sec` (mac dinh 5.5s, toi da 12s).
    Co tuy chon `retries` cho chat truc tiep cua nguoi dung; neu thieu key / loi mang / qua han
    -> huy cho ngay & tra ve offline_fallback_text.
    """
    t0 = time.monotonic()
    hard_limit = max(0.6, min(MAX_ALLOWED_TIMEOUT_SEC, float(timeout_sec)))
    key = str(api_key or "").strip()
    if not key:
        return {
            "text": offline_fallback_text,
            "used_llm": False,
            "fallback_reason": "missing_api_key",
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }

    # Dam bao bat buoc tat thinking ngay ca khi caller truyen payload thu cong
    safe_payload = dict(payload)
    safe_payload["model"] = SHIRO_MODEL
    safe_payload["stream"] = True
    safe_payload["reasoning_effort"] = "none"
    safe_payload["chat_template_kwargs"] = {"enable_thinking": False}
    safe_payload["max_tokens"] = min(120, int(safe_payload.get("max_tokens", MAX_TOKENS) or MAX_TOKENS))

    body_bytes = json.dumps(safe_payload, ensure_ascii=False).encode("utf-8")
    max_attempts = 1 + max(0, min(2, int(retries)))
    acc_parts: list[str] = []
    reason = ""

    for attempt in range(max_attempts):
        if abort_check is not None and abort_check():
            reason = "aborted"
            break
        remaining_budget = hard_limit - (time.monotonic() - t0)
        if remaining_budget <= 0.4:
            if not reason:
                reason = "timeout_deadline"
            break
        acc_parts = []
        reason = ""
        req = urllib.request.Request(
            NVIDIA_NIM_ENDPOINT,
            data=body_bytes,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )
        try:
            sock_timeout = max(0.6, min(remaining_budget, 6.0 if max_attempts > 1 else remaining_budget))
            with urllib.request.urlopen(req, timeout=sock_timeout) as resp:
                for raw_b in resp:
                    if abort_check is not None and abort_check():
                        reason = "aborted"
                        break
                    if (time.monotonic() - t0) >= hard_limit:
                        reason = "timeout_deadline"
                        break
                    try:
                        line = raw_b.decode("utf-8", errors="ignore")
                    except Exception:
                        continue
                    delta, is_done = parse_sse_delta_line(line)
                    if delta:
                        acc_parts.append(delta)
                        full_so_far = "".join(acc_parts).strip()
                        if on_delta is not None:
                            try:
                                on_delta(delta, full_so_far)
                            except Exception:
                                pass
                    if is_done:
                        break
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = f"net_err:{type(exc).__name__}"
        except Exception as exc:
            reason = f"err:{type(exc).__name__}"

        if "".join(acc_parts).strip() or reason == "aborted":
            break
        # Chi thu lai khi chua co chunk nao & con ngan sach thoi gian
        if attempt + 1 < max_attempts and (hard_limit - (time.monotonic() - t0)) > 1.8:
            time.sleep(0.15)
            continue
        break

    full_text = "".join(acc_parts).strip()
    if full_text and not reason:
        return {
            "text": full_text,
            "used_llm": True,
            "fallback_reason": "",
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }
    if full_text and reason in ("timeout_deadline", "timeout_3_5s"):
        return {
            "text": full_text,
            "used_llm": True,
            "fallback_reason": "truncated_timeout",
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }
    return {
        "text": offline_fallback_text,
        "used_llm": False,
        "fallback_reason": reason or "empty_stream",
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }


def wait_for_min_natural_time(t_start_monotonic: float, min_sec: float = MIN_NATURAL_TIME_SEC, abort_check: Optional[Callable[[], bool]] = None) -> None:
    """Dam bao thoi gian nghi toi thieu ~0.8s truoc khi canh tay ha quan."""
    target = float(t_start_monotonic) + max(0.0, float(min_sec))
    while time.monotonic() < target:
        if abort_check is not None and abort_check():
            return
        time.sleep(0.02)
