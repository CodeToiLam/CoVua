#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stream real Lichess rated games with [%eval] + [%clk] to build Elo x TimeControl Fair-Play baseline.

Uses Python 3.14+ stdlib `compression.zstd` (zero third-party compression deps) to stream
directly from `https://database.lichess.org/standard/` and stops as soon as the target count
of valid annotated games is reached.

Uses robust statistics (5%-trimmed mean, median, MAD-scaled std) so tail cheater noise in the
unlabeled Lichess Open Database never skews the baseline.

Writes under the `"cohorts"` key in `fair_play_baseline.json` while preserving existing live
`"player"` and `"bot"` match history untouched.

Usage:
  python scripts/build_lichess_baseline.py --target-games 25000 --out fair_play_baseline.json
"""

from __future__ import annotations

import argparse
import collections
import compression.zstd as zstd
import json
import math
import os
import re
import sys
import threading
import time
from typing import Any

import requests

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import fair_play_monitor as fpm

DEFAULT_LICHESS_LIST_URL = "https://database.lichess.org/standard/list.txt"
DEFAULT_MAX_PER_COHORT = 4500
DEFAULT_TARGET_GAMES = 25000
_MIN_USED_MOVES = 8
_OPENING_SKIP_PLIES = 10

_HEADER_RE = re.compile(r'^\[(\w+)\s+"(.*)"\]$')
_EVAL_RE = re.compile(r"\[%eval\s+(#?-?\d+(?:\.\d+)?)\]")
_CLK_RE = re.compile(r"\[%clk\s+(\d+):(\d+):(\d+(?:\.\d+)?)\]")
_MOVE_BLOCK_RE = re.compile(r"(\d+\.\.\.?|\d+\.)?\s*([NBKRQO][a-zA-Z0-9x=+#-]*|[a-h][a-h1-8x=+#-]+)\s*[!?]*\s*\{([^}]*)\}")


def _resolve_latest_url(list_url: str = DEFAULT_LICHESS_LIST_URL) -> str:
    r = requests.get(list_url, timeout=15)
    r.raise_for_status()
    for line in r.text.splitlines():
        u = line.strip()
        if u.endswith(".pgn.zst") and u.startswith("https://"):
            return u
    raise RuntimeError("No .pgn.zst URL found in Lichess list.txt")


def _tc_bucket(tc_str: str) -> tuple[str, float, float] | None:
    m = re.match(r"^(\d+)\+(\d+)$", str(tc_str or "").strip())
    if not m:
        return None
    base = float(m.group(1))
    inc = float(m.group(2))
    if base < 30.0:
        return None  # skip ultrabullet noise
    if base < 180.0:
        return ("bullet", base, inc)
    if base < 480.0:
        return ("blitz", base, inc)
    return ("rapid", base, inc)


def _elo_band(elo: int) -> str | None:
    if elo < 600 or elo > 3200:
        return None
    if elo < 1200:
        return "<1200"
    if elo < 1500:
        return "1200-1499"
    if elo < 1800:
        return "1500-1799"
    if elo < 2100:
        return "1800-2099"
    return "2100+"


def _eval_token_to_white_cp(tok: str) -> float:
    if tok.startswith("#"):
        val = int(tok[1:])
        if val > 0:
            return 1000.0
        return -1000.0
    cp = float(tok) * 100.0
    return max(-1000.0, min(1000.0, cp))


def _trimmed_stats(values: list[float], trim_frac: float = 0.05) -> dict[str, float]:
    n = len(values)
    if n == 0:
        return {"n": 0, "trimmedMean": 0.0, "trimmedStd": 0.0, "median": 0.0, "madStd": 0.0, "p10": 0.0, "p90": 0.0}
    s = sorted(values)
    k = int(n * trim_frac)
    core = s[k : n - k] if (n - 2 * k) >= 3 else s
    mu = sum(core) / float(len(core))
    var = sum((x - mu) ** 2 for x in core) / float(len(core))
    med = s[n // 2] if (n % 2 == 1) else 0.5 * (s[n // 2 - 1] + s[n // 2])
    abs_devs = sorted(abs(x - med) for x in s)
    mad = abs_devs[n // 2] if (n % 2 == 1) else 0.5 * (abs_devs[n // 2 - 1] + abs_devs[n // 2])
    mad_std = mad * 1.4826
    p10 = s[max(0, min(n - 1, int(0.10 * (n - 1))))]
    p90 = s[max(0, min(n - 1, int(0.90 * (n - 1))))]
    return {
        "n": n,
        "trimmedMean": round(mu, 4),
        "trimmedStd": round(math.sqrt(var), 4),
        "median": round(med, 4),
        "madStd": round(mad_std, 4),
        "p10": round(p10, 4),
        "p90": round(p90, 4),
    }


def _parse_game_side_metrics(headers: dict[str, str], movetext: str) -> list[tuple[str, dict[str, float]]]:
    ev_hdr = headers.get("Event", "")
    if "Rated" not in ev_hdr or "Chess960" in ev_hdr:
        return []
    if "[%eval" not in movetext or "[%clk" not in movetext:
        return []
    tc_info = _tc_bucket(headers.get("TimeControl", ""))
    if tc_info is None:
        return []
    tc_name, base_s, inc_s = tc_info
    try:
        w_elo = int(headers.get("WhiteElo", "0"))
        b_elo = int(headers.get("BlackElo", "0"))
    except ValueError:
        return []
    if _elo_band(w_elo) is None or _elo_band(b_elo) is None:
        return []

    matches = _MOVE_BLOCK_RE.findall(movetext)
    if len(matches) < (_OPENING_SKIP_PLIES + _MIN_USED_MOVES * 2):
        return []

    prev_clk = [base_s, base_s]  # [white, black]
    prev_white_cp: float | None = 20.0
    side_cpls: list[list[float]] = [[], []]
    side_times: list[list[float]] = [[], []]
    side_clks: list[list[float]] = [[], []]
    side_tensions: list[list[float]] = [[], []]

    for ply_idx, (_num, san, comment) in enumerate(matches):
        side_i = ply_idx & 1  # 0=white, 1=black
        m_ev = _EVAL_RE.search(comment)
        m_ck = _CLK_RE.search(comment)
        if m_ev is None or m_ck is None:
            if m_ev is not None:
                prev_white_cp = _eval_token_to_white_cp(m_ev.group(1))
            continue
        cur_white_cp = _eval_token_to_white_cp(m_ev.group(1))
        clk_s = int(m_ck.group(1)) * 3600.0 + int(m_ck.group(2)) * 60.0 + float(m_ck.group(3))
        if ply_idx < 2:
            think_s = 0.0
        else:
            think_s = max(0.05, min(180.0, (prev_clk[side_i] - clk_s) + inc_s))
        prev_clk[side_i] = clk_s

        if prev_white_cp is not None and ply_idx >= _OPENING_SKIP_PLIES:
            sign = 1.0 if side_i == 0 else -1.0
            delta = (prev_white_cp - cur_white_cp) * sign
            cpl = max(0.0, min(600.0, delta))
            is_cap = ("x" in san)
            is_chk = ("+" in san or "#" in san)
            ten = 0.52 if is_chk else (0.42 if is_cap else 0.25)
            side_cpls[side_i].append(cpl)
            side_times[side_i].append(think_s)
            side_clks[side_i].append(clk_s)
            side_tensions[side_i].append(ten)
        prev_white_cp = cur_white_cp

    results: list[tuple[str, dict[str, float]]] = []
    for side_i, elo in ((0, w_elo), (1, b_elo)):
        cpls = side_cpls[side_i]
        times = side_times[side_i]
        if len(cpls) < _MIN_USED_MOVES or len(times) < _MIN_USED_MOVES:
            continue
        band = _elo_band(elo)
        if band is None:
            continue
        n = len(cpls)
        acpl = sum(cpls) / float(n)
        s_cpls = sorted(cpls)
        med_cpl = s_cpls[n // 2] if (n % 2 == 1) else 0.5 * (s_cpls[n // 2 - 1] + s_cpls[n // 2])
        zero_loss = sum(1 for x in cpls if x <= 8.0) / float(n)
        top3_proxy = sum(1 for x in cpls if x <= 35.0) / float(n)

        mean_t = sum(times) / float(n)
        std_t = fpm._std_dev(times, mean_t)
        time_cv = (std_t / mean_t) if mean_t > 0.05 else 0.0
        cadence = fpm._compute_cadence_cluster_ratio(times)
        ent = fpm._compute_time_entropy(times)
        comps = [0.43 + 0.35 * side_tensions[side_i][i] for i in range(n)]
        corr = fpm._pearson_correlation(comps, times)
        cv_flat = fpm._clamp((0.45 - time_cv) / 0.35, 0.0, 1.0)
        corr_flat = fpm._clamp((0.18 - corr) / 0.38, 0.0, 1.0)
        ent_flat = fpm._clamp((0.55 - ent) / 0.40, 0.0, 1.0)
        flat = fpm._clamp(cv_flat * 0.48 + corr_flat * 0.30 + ent_flat * 0.22, 0.0, 1.0)

        key = f"{tc_name}:{band}"
        results.append((key, {
            "acplCp": acpl,
            "medianCplCp": med_cpl,
            "zeroLossRate": zero_loss,
            "top3ProxyRate": top3_proxy,
            "meanThinkSec": mean_t,
            "timeCv": time_cv,
            "flatTimingScore": flat,
            "cadenceClusterRatio": cadence,
            "timeEntropy": ent,
            "complexityCorrelation": corr,
        }))
    return results


def _merge_cohorts_into_baseline(out_path: str, cohort_payload: dict[str, Any]) -> None:
    existing: dict[str, Any] = {"player": [], "bot": []}
    if os.path.isfile(out_path):
        try:
            with open(out_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                existing = dict(raw)
                existing.setdefault("player", [])
                existing.setdefault("bot", [])
        except Exception:
            pass
    existing["cohorts"] = cohort_payload
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    tmp = f"{out_path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(existing, fh, indent=2, ensure_ascii=False)
        fh.flush()
    os.replace(tmp, out_path)


def main() -> int:
    ap = argparse.ArgumentParser(description="Stream Lichess games with [%eval]+[%clk] for Elo x TC baseline")
    ap.add_argument("--url", default="", help="Specific .pgn.zst URL (default: latest from database.lichess.org)")
    ap.add_argument("--target-games", type=int, default=DEFAULT_TARGET_GAMES)
    ap.add_argument("--max-per-cohort", type=int, default=DEFAULT_MAX_PER_COHORT)
    ap.add_argument("--max-mb", type=int, default=650, help="Hard download cap in MB so streaming never runs away")
    ap.add_argument("--out", default="fair_play_baseline.json")
    args = ap.parse_args()

    url = args.url or _resolve_latest_url()
    print(f"Streaming from: {url}", flush=True)
    print(f"Target annotated games: {args.target_games} (max {args.max_per_cohort} player-sides/cohort, cap {args.max_mb} MB)", flush=True)

    buckets: dict[str, dict[str, list[float]]] = collections.defaultdict(lambda: collections.defaultdict(list))
    cohort_counts: dict[str, int] = collections.Counter()
    metric_keys = (
        "acplCp", "medianCplCp", "zeroLossRate", "top3ProxyRate",
        "meanThinkSec", "timeCv", "flatTimingScore", "cadenceClusterRatio",
        "timeEntropy", "complexityCorrelation",
    )

    t0 = time.monotonic()
    scanned_games = 0
    matched_games = 0
    bytes_read = 0
    max_bytes = int(args.max_mb) * 1024 * 1024
    last_log = t0

    headers: dict[str, str] = {}
    move_lines: list[str] = []
    in_moves = False

    with requests.get(url, stream=True, timeout=(15, 30)) as resp:
        resp.raise_for_status()
        raw_iter = resp.iter_content(chunk_size=128 * 1024)

        class _CountingReader:
            def __init__(self, it):
                self._it = it
                self._buf = bytearray()

            def read(self, n: int = 65536) -> bytes:
                nonlocal bytes_read
                if n is None or n < 0:
                    n = 65536
                while len(self._buf) < n and bytes_read < max_bytes:
                    try:
                        ch = next(self._it)
                    except StopIteration:
                        break
                    if ch:
                        bytes_read += len(ch)
                        self._buf.extend(ch)
                if not self._buf:
                    return b""
                out = bytes(self._buf[:n])
                del self._buf[:n]
                return out

            def readable(self) -> bool:
                return True

        with zstd.ZstdFile(_CountingReader(raw_iter), "rb") as zreader:
            leftover = ""
            stop = False
            while not stop and matched_games < args.target_games and bytes_read < max_bytes:
                chunk = zreader.read(256 * 1024)
                if not chunk:
                    break
                text = leftover + chunk.decode("utf-8", errors="ignore")
                lines = text.split("\n")
                leftover = lines.pop()
                for line in lines:
                    s = line.strip()
                    if not s:
                        if in_moves and move_lines:
                            scanned_games += 1
                            side_recs = _parse_game_side_metrics(headers, " ".join(move_lines))
                            if side_recs:
                                kept_any = False
                                for key, metrics in side_recs:
                                    if cohort_counts[key] < args.max_per_cohort:
                                        cohort_counts[key] += 1
                                        for mk in metric_keys:
                                            buckets[key][mk].append(metrics[mk])
                                        kept_any = True
                                if kept_any:
                                    matched_games += 1
                            headers = {}
                            move_lines = []
                            in_moves = False
                            if matched_games >= args.target_games:
                                stop = True
                                break
                            now = time.monotonic()
                            if (now - last_log) >= 10.0:
                                last_log = now
                                mb = bytes_read / (1024 * 1024)
                                print(
                                    f"  scanned={scanned_games} matched={matched_games}/{args.target_games} "
                                    f"| cohorts={len(cohort_counts)} | {mb:.1f} MB | {now - t0:.1f}s",
                                    flush=True,
                                )
                        continue
                    if s.startswith("[") and not in_moves:
                        m = _HEADER_RE.match(s)
                        if m:
                            headers[m.group(1)] = m.group(2)
                    else:
                        in_moves = True
                        move_lines.append(s)

    summary_cohorts: dict[str, dict[str, Any]] = {}
    for key in sorted(buckets.keys()):
        b = buckets[key]
        n = cohort_counts[key]
        if n < 20:
            continue
        summary_cohorts[key] = {
            "samples": n,
            "metrics": {mk: _trimmed_stats(b[mk], trim_frac=0.05) for mk in metric_keys},
        }

    cohort_payload = {
        "source": url,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "trimFraction": 0.05,
        "scannedGames": scanned_games,
        "matchedGames": matched_games,
        "downloadedMb": round(bytes_read / (1024 * 1024), 2),
        "buckets": summary_cohorts,
    }
    _merge_cohorts_into_baseline(args.out, cohort_payload)
    print(
        f"Done! Scanned={scanned_games}, matched={matched_games} games, "
        f"downloaded={bytes_read/(1024*1024):.1f} MB, saved {len(summary_cohorts)} cohorts -> {args.out}",
        flush=True,
    )
    for k, v in summary_cohorts.items():
        ac = v["metrics"]["acplCp"]
        cv = v["metrics"]["timeCv"]
        fl = v["metrics"]["flatTimingScore"]
        print(f"  {k:16s} n={v['samples']:5d} | ACPL={ac['median']:5.1f} (trim {ac['trimmedMean']:5.1f}±{ac['trimmedStd']:4.1f}) | CV={cv['median']:.2f} | flat={fl['median']:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
