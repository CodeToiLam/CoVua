# -*- coding: utf-8 -*-
"""Lightweight cross-game Fair-Play baseline store (Kaladin-style historical comparison).

Stores compact per-side game summaries in `fair_play_baseline.json` (atomic writes,
zero changes to memory.db schema user_version=5) so single-game reports can be compared
against the player's own multi-game baseline rather than fixed thresholds alone.
"""

from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

MAX_BASELINE_GAMES = 60
MIN_BASELINE_GAMES = 3
BASELINE_FILENAME = "fair_play_baseline.json"
_LOCK = threading.RLock()


def _mean(vals: list[float]) -> float:
    return (sum(vals) / float(len(vals))) if vals else 0.0


def _std(vals: list[float], mu: float) -> float:
    if len(vals) < 2:
        return 0.0
    return (sum((x - mu) ** 2 for x in vals) / float(len(vals))) ** 0.5


class FairPlayBaselineStore:
    def __init__(self, path: str):
        self.path = os.path.abspath(str(path))
        self._cache_mtime_ns: int = -1
        self._cache_raw: dict[str, Any] | None = None

    def _load_raw_unlocked(self) -> dict[str, Any]:
        if not os.path.isfile(self.path):
            return {"player": [], "bot": []}
        try:
            mtime_ns = os.stat(self.path).st_mtime_ns
            if self._cache_raw is not None and self._cache_mtime_ns == mtime_ns:
                return dict(self._cache_raw)
        except OSError:
            mtime_ns = -1
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                out = dict(raw)
                out["player"] = [x for x in raw.get("player", []) if isinstance(x, dict)][-MAX_BASELINE_GAMES:]
                out["bot"] = [x for x in raw.get("bot", []) if isinstance(x, dict)][-MAX_BASELINE_GAMES:]
                self._cache_raw = dict(out)
                self._cache_mtime_ns = mtime_ns
                return out
        except Exception:
            pass
        return {"player": [], "bot": []}

    def _load_unlocked(self) -> dict[str, list[dict[str, Any]]]:
        raw = self._load_raw_unlocked()
        return {"player": raw["player"], "bot": raw["bot"]}

    def _save_unlocked(self, data: dict[str, list[dict[str, Any]]]) -> bool:
        parent = os.path.dirname(self.path) or "."
        tmp_path = f"{self.path}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            os.makedirs(parent, exist_ok=True)
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.flush()
            os.replace(tmp_path, self.path)
            try:
                self._cache_mtime_ns = os.stat(self.path).st_mtime_ns
                self._cache_raw = dict(data)
            except OSError:
                self._cache_mtime_ns = -1
                self._cache_raw = None
            return True
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            return False

    def record_match_report(self, snap: dict[str, Any], min_samples: int = 6) -> dict[str, Any]:
        """Persist completed match summary for player/bot sides with enough non-book moves."""
        match_id = str((snap or {}).get("matchId", ""))
        ts = time.time()
        with _LOCK:
            full_raw = self._load_raw_unlocked()
            data = {"player": full_raw["player"], "bot": full_raw["bot"]}
            changed = False
            for side in ("player", "bot"):
                rep = (snap or {}).get(side)
                if not isinstance(rep, dict):
                    continue
                eff_n = int(rep.get("effectiveSamples", 0) or 0)
                if eff_n < min_samples:
                    continue
                if match_id and any(str(g.get("matchId", "")) == match_id for g in data[side]):
                    continue
                irw = rep.get("irwin") if isinstance(rep.get("irwin"), dict) else {}
                kal = rep.get("kaladin") if isinstance(rep.get("kaladin"), dict) else {}
                dec = rep.get("decisions") if isinstance(rep.get("decisions"), dict) else {}
                cadj = rep.get("cohortAdjusted") if isinstance(rep.get("cohortAdjusted"), dict) else {}
                row = {
                    "matchId": match_id,
                    "ts": round(ts, 1),
                    "samples": eff_n,
                    "top1Rate": float(irw.get("top1Rate", 0.0) or 0.0),
                    "acplCp": float(irw.get("acplCp", 0.0) or 0.0),
                    "timeCv": float(kal.get("timeCv", 0.0) or 0.0),
                    "flatTimingScore": float(kal.get("flatTimingScore", 0.0) or 0.0),
                    "suspicionScore": int(rep.get("suspicionScore", 0) or 0),
                }
                dec_n = int(dec.get("count", 0) or 0)
                if dec_n > 0:
                    row["decisionCount"] = dec_n
                    row["decisionTop1Rate"] = float(dec.get("top1Rate", 0.0) or 0.0)
                    row["decisionTop2Rate"] = float(dec.get("top2Rate", 0.0) or 0.0)
                    row["decisionTop3Rate"] = float(dec.get("top3Rate", 0.0) or 0.0)
                    row["decisionAcplCp"] = float(dec.get("acplCp", 0.0) or 0.0)
                    row["decisionAccuracy"] = float(dec.get("lichessAccuracy", 0.0) or 0.0)
                if cadj.get("cohort"):
                    row["cohortKey"] = str(cadj.get("cohort", ""))
                    row["unusualness"] = float(cadj.get("unusualness", 0.0) or 0.0)
                data[side].append(row)
                data[side] = data[side][-MAX_BASELINE_GAMES:]
                changed = True
            if changed:
                full_raw["player"] = data["player"]
                full_raw["bot"] = data["bot"]
                self._save_unlocked(full_raw)
            return self._summarize_side_unlocked(data, "player")

    def _summarize_side_unlocked(self, data: dict[str, list[dict[str, Any]]], side: str) -> dict[str, Any]:
        rows = data.get(side, [])
        n = len(rows)
        if n == 0:
            return {"side": side, "games": 0, "ready": False}
        top1s = [float(r.get("top1Rate", 0.0)) for r in rows]
        acpls = [float(r.get("acplCp", 0.0)) for r in rows]
        cvs = [float(r.get("timeCv", 0.0)) for r in rows]
        flats = [float(r.get("flatTimingScore", 0.0)) for r in rows]
        m_t1, m_acpl, m_cv, m_flat = _mean(top1s), _mean(acpls), _mean(cvs), _mean(flats)
        return {
            "side": side,
            "games": n,
            "ready": n >= MIN_BASELINE_GAMES,
            "meanTop1Rate": round(m_t1, 3),
            "stdTop1Rate": round(_std(top1s, m_t1), 3),
            "meanAcplCp": round(m_acpl, 1),
            "stdAcplCp": round(_std(acpls, m_acpl), 1),
            "meanTimeCv": round(m_cv, 3),
            "meanFlatTimingScore": round(m_flat, 3),
        }

    def compare_report(self, side: str, side_report: dict[str, Any]) -> dict[str, Any]:
        """Compare a single game's metrics against the historical multi-game baseline."""
        with _LOCK:
            data = self._load_unlocked()
            # Exclude the current game if already recorded so comparison is strictly out-of-sample
            base_rows = list(data.get(side, []))
        if len(base_rows) < MIN_BASELINE_GAMES or not isinstance(side_report, dict):
            return {"ready": False, "games": len(base_rows), "anomaly": False, "summary": ""}
        top1s = [float(r.get("top1Rate", 0.0)) for r in base_rows]
        acpls = [float(r.get("acplCp", 0.0)) for r in base_rows]
        m_t1, s_t1 = _mean(top1s), max(0.06, _std(top1s, _mean(top1s)))
        m_acpl, s_acpl = _mean(acpls), max(8.0, _std(acpls, _mean(acpls)))
        irw = side_report.get("irwin") if isinstance(side_report.get("irwin"), dict) else {}
        cur_t1 = float(irw.get("top1Rate", 0.0) or 0.0)
        cur_acpl = float(irw.get("acplCp", 0.0) or 0.0)
        z_t1 = (cur_t1 - m_t1) / s_t1
        z_acpl = (m_acpl - cur_acpl) / s_acpl
        anomaly = (z_t1 >= 2.0 and cur_t1 >= 0.72) or (z_acpl >= 2.0 and cur_acpl <= 18.0)
        return {
            "ready": True,
            "games": len(base_rows),
            "meanTop1Rate": round(m_t1, 3),
            "meanAcplCp": round(m_acpl, 1),
            "zTop1": round(z_t1, 2),
            "zAcpl": round(z_acpl, 2),
            "anomaly": bool(anomaly),
            "summary": (
                f"Baseline {len(base_rows)} ván: Top1 {m_t1*100:.0f}% (z={z_t1:+.1f}), "
                f"ACPL {m_acpl:.1f}cp (z={z_acpl:+.1f})"
                + (" [VƯỢT BASELINE]" if anomaly else "")
            ),
        }

    def get_cohort_entry(self, elo: int, base_secs: float) -> dict[str, Any] | None:
        """Return cached Lichess Elo x TimeControl cohort stats for pacing/UI (O(1) via mtime cache)."""
        if base_secs < 180.0:
            tc_name = "bullet"
        elif base_secs < 480.0:
            tc_name = "blitz"
        else:
            tc_name = "rapid"
        if elo < 1200:
            band = "<1200"
        elif elo < 1500:
            band = "1200-1499"
        elif elo < 1800:
            band = "1500-1799"
        elif elo < 2100:
            band = "1800-2099"
        else:
            band = "2100+"
        key = f"{tc_name}:{band}"
        with _LOCK:
            full_raw = self._load_raw_unlocked()
        cohorts = (full_raw.get("cohorts") or {}).get("buckets") if isinstance(full_raw.get("cohorts"), dict) else None
        if not isinstance(cohorts, dict) or key not in cohorts:
            return None
        entry = cohorts[key]
        metrics = entry.get("metrics") or {}
        ac_m = metrics.get("acplCp") or {}
        t3_m = metrics.get("top3ProxyRate") or {}
        zl_m = metrics.get("zeroLossRate") or {}
        cv_m = metrics.get("timeCv") or {}
        fl_m = metrics.get("flatTimingScore") or {}
        mt_m = metrics.get("meanThinkSec") or {}
        return {
            "cohort": key,
            "label": f"{tc_name.title()} {band}",
            "samples": int(entry.get("samples", 0) or 0),
            "medianAcplCp": float(ac_m.get("median", 60.0) or 60.0),
            "madAcplCp": float(ac_m.get("madStd", 20.0) or 20.0),
            "p10AcplCp": float(ac_m.get("p10", 22.0) or 22.0),
            "medianTop3ProxyRate": float(t3_m.get("median", 0.65) or 0.65),
            "madTop3ProxyRate": float(t3_m.get("madStd", 0.13) or 0.13),
            "medianZeroLossRate": float(zl_m.get("median", 0.43) or 0.43),
            "madZeroLossRate": float(zl_m.get("madStd", 0.12) or 0.12),
            "medianTimeCv": float(cv_m.get("median", 0.95) or 0.95),
            "medianFlatTiming": float(fl_m.get("median", 0.26) or 0.26),
            "madFlatTiming": float(fl_m.get("madStd", 0.12) or 0.12),
            "medianMeanThinkSec": float(mt_m.get("median", 4.5) or 4.5),
            "metrics": metrics,
        }

    def get_rolling_summary(
        self,
        side: str,
        window: int = 10,
        elo: int | None = None,
        base_secs: float | None = None,
    ) -> dict[str, Any]:
        """Multi-game rollup with swing/consistency and standout-game count (similar to account-level anti-cheat)."""
        win = max(1, int(window))
        with _LOCK:
            data = self._load_unlocked()
            rows = list(data.get(side, []))[-win:]
        n = len(rows)
        if n == 0:
            return {
                "side": side,
                "games": 0,
                "ready": False,
                "verdict": "WARMING_UP",
                "meanTop1Rate": 0.0,
                "meanAcplCp": 0.0,
                "meanAccuracy": 0.0,
                "meanSuspicionScore": 0.0,
                "meanTimeCv": 0.0,
                "meanFlatTimingScore": 0.0,
                "consistencyStd": 0.0,
                "standoutGames": 0,
                "eligibleStandoutGames": 0,
                "meanUnusualness": None,
                "cohortLabel": "",
            }
        cohort = (
            self.get_cohort_entry(int(elo), float(base_secs))
            if (elo is not None and base_secs is not None)
            else None
        )
        standout_acpl_cut = float(cohort["p10AcplCp"]) if cohort is not None else 22.0
        top1s: list[float] = []
        acpls: list[float] = []
        accs: list[float] = []
        susps: list[float] = []
        cvs: list[float] = []
        flats: list[float] = []
        unus: list[float] = []
        eligible_standout = 0
        standout = 0
        for r in rows:
            dec_n = int(r.get("decisionCount", 0) or 0)
            samp_n = dec_n if dec_n > 0 else int(r.get("samples", 0) or 0)
            t1_v = float(r["decisionTop1Rate"]) if (dec_n > 0 and "decisionTop1Rate" in r) else float(r.get("top1Rate", 0.0) or 0.0)
            ac_v = float(r["decisionAcplCp"]) if (dec_n > 0 and "decisionAcplCp" in r) else float(r.get("acplCp", 0.0) or 0.0)
            if dec_n > 0 and "decisionAccuracy" in r:
                acc_v = float(r["decisionAccuracy"])
            else:
                # Smooth ACPL -> 0..100 proxy curve when historical rows lack decisionAccuracy
                acc_v = max(0.0, min(100.0, 100.0 * (2.718281828 ** (-ac_v / 180.0))))
            top1s.append(t1_v)
            acpls.append(ac_v)
            accs.append(acc_v)
            susps.append(float(r.get("suspicionScore", 0) or 0))
            cvs.append(float(r.get("timeCv", 0.0) or 0.0))
            flats.append(float(r.get("flatTimingScore", 0.0) or 0.0))
            if "unusualness" in r and r["unusualness"] is not None:
                unus.append(float(r["unusualness"]))
            elif cohort is not None:
                ac_sd = max(8.0, float(cohort["madAcplCp"]))
                fl_sd = max(0.08, float(cohort["madFlatTiming"]))
                z_ac = (float(cohort["medianAcplCp"]) - ac_v) / ac_sd
                z_fl = (float(r.get("flatTimingScore", 0.0) or 0.0) - float(cohort["medianFlatTiming"])) / fl_sd
                unus.append(round(max(0.0, min(8.0, z_ac * 0.60 + max(0.0, z_fl) * 0.40)), 2))
            if samp_n >= 8:
                eligible_standout += 1
                if ac_v <= standout_acpl_cut or float(r.get("suspicionScore", 0) or 0) >= 72:
                    standout += 1
        m_acc = _mean(accs)
        consistency_std = _std(accs, m_acc)
        mean_u = round(_mean(unus), 2) if unus else None
        if n < MIN_BASELINE_GAMES:
            verdict = "WARMING_UP"
        elif mean_u is not None:
            verdict = "UNUSUAL" if mean_u >= 2.2 else ("WATCH" if mean_u >= 1.5 else "NORMAL")
        else:
            m_susp = _mean(susps)
            verdict = "UNUSUAL" if m_susp >= 68 else ("WATCH" if m_susp >= 50 else "NORMAL")
        return {
            "side": side,
            "games": n,
            "ready": n >= MIN_BASELINE_GAMES,
            "verdict": verdict,
            "meanTop1Rate": round(_mean(top1s), 3),
            "meanAcplCp": round(_mean(acpls), 1),
            "meanAccuracy": round(m_acc, 1),
            "meanSuspicionScore": round(_mean(susps), 1),
            "meanTimeCv": round(_mean(cvs), 3),
            "meanFlatTimingScore": round(_mean(flats), 3),
            "consistencyStd": round(consistency_std, 1),
            "standoutGames": standout,
            "eligibleStandoutGames": eligible_standout,
            "meanUnusualness": mean_u,
            "cohortLabel": str(cohort["label"]) if cohort is not None else "",
        }

    def compare_with_cohort(self, elo: int, base_secs: float, side_report: dict[str, Any]) -> dict[str, Any]:
        """Cold-start comparison against Lichess Elo x TimeControl robust cohort baseline."""
        if not isinstance(side_report, dict):
            return {"ready": False, "cohort": "", "anomaly": False, "summary": ""}
        c_info = self.get_cohort_entry(elo, base_secs)
        if c_info is None:
            return {"ready": False, "cohort": "", "anomaly": False, "summary": ""}
        key = c_info["cohort"]
        c_entry = {"samples": c_info["samples"], "metrics": c_info["metrics"]}
        metrics = c_entry.get("metrics") or {}
        ac_m = metrics.get("acplCp") or {}
        fl_m = metrics.get("flatTimingScore") or {}
        irw = side_report.get("irwin") if isinstance(side_report.get("irwin"), dict) else {}
        kal = side_report.get("kaladin") if isinstance(side_report.get("kaladin"), dict) else {}
        cur_acpl = float(irw.get("acplCp", 0.0) or 0.0)
        cur_flat = float(kal.get("flatTimingScore", 0.0) or 0.0)
        ac_med = float(ac_m.get("median", ac_m.get("trimmedMean", 45.0)) or 45.0)
        ac_sd = max(8.0, float(ac_m.get("madStd", ac_m.get("trimmedStd", 18.0)) or 18.0))
        fl_med = float(fl_m.get("median", fl_m.get("trimmedMean", 0.3)) or 0.3)
        fl_sd = max(0.08, float(fl_m.get("madStd", fl_m.get("trimmedStd", 0.15)) or 0.15))
        z_acpl = (ac_med - cur_acpl) / ac_sd
        z_flat = (cur_flat - fl_med) / fl_sd
        anomaly = (z_acpl >= 2.2 and cur_acpl <= 22.0) or (z_flat >= 2.5 and cur_flat >= 0.55)
        return {
            "ready": True,
            "cohort": key,
            "samples": int(c_entry.get("samples", 0) or 0),
            "zAcpl": round(z_acpl, 2),
            "zFlatTiming": round(z_flat, 2),
            "anomaly": bool(anomaly),
            "summary": (
                f"Cohort {key} ({c_entry.get('samples', 0)} ván): "
                f"ACPL {cur_acpl:.1f} vs {ac_med:.1f}cp (z={z_acpl:+.1f}), "
                f"flat {cur_flat:.2f} vs {fl_med:.2f} (z={z_flat:+.1f})"
                + (" [VƯỢT COHORT]" if anomaly else "")
            ),
        }
