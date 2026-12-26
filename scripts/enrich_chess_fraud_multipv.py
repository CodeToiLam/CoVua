#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Resume-safe parallel Stockfish MultiPV=3 enrichment for artemlepin/chess-fraud parquet.

Caches per-FEN MultiPV evaluations (`pv1_uci`, `pv2_uci`, `pv3_uci`, `pv1_cp`, `pv2_cp`,
`pv3_cp`, `pv1_gap_cp`, `pv1_mate`, `depth`, `nodes`) into a parquet cache so calibration
can iterate instantaneously without re-running Stockfish.

Usage:
  python scripts/enrich_chess_fraud_multipv.py ^
    --input data/fair_play/chess_fraud_full.parquet ^
    --cache data/fair_play/chess_fraud_multipv_cache.parquet ^
    --stockfish stockfish-windows-x86-64-universal.exe ^
    --depth 13 --multipv 3 --workers 16
"""

from __future__ import annotations

import argparse
import os
import queue
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Any

import chess
import chess.engine
import pyarrow as pa
import pyarrow.parquet as pq

CACHE_SCHEMA = pa.schema([
    ("position_before", pa.string()),
    ("pv1_uci", pa.string()),
    ("pv2_uci", pa.string()),
    ("pv3_uci", pa.string()),
    ("pv1_cp", pa.int64()),
    ("pv2_cp", pa.int64()),
    ("pv3_cp", pa.int64()),
    ("pv1_gap_cp", pa.int64()),
    ("pv1_mate", pa.int64()),
    ("legal_move_count", pa.int64()),
    ("tension", pa.float64()),
    ("depth", pa.int64()),
    ("nodes", pa.int64()),
])

_MATE_CP = 10000


def _score_to_cp_and_mate(score: chess.engine.PovScore, turn: bool) -> tuple[int, int | None]:
    pov = score.pov(turn)
    if pov.is_mate():
        m = pov.mate()
        if m is None:
            return 0, None
        cp = (_MATE_CP - min(999, abs(m)) * 10) if m > 0 else (-_MATE_CP + min(999, abs(m)) * 10)
        return int(cp), int(m)
    cp = pov.score(mate_score=_MATE_CP)
    return int(0 if cp is None else max(-_MATE_CP, min(_MATE_CP, cp))), None


def _estimate_tension(board: chess.Board) -> float:
    """Fast proxy [0..1] for tactical tension (captures, checks, hanging targets)."""
    legal = list(board.legal_moves)
    if not legal:
        return 0.0
    caps = 0
    checks = 0
    for mv in legal:
        if board.is_capture(mv):
            caps += 1
        if board.gives_check(mv):
            checks += 1
    score = 0.08 + min(0.52, caps * 0.085) + min(0.28, checks * 0.14)
    if board.is_check():
        score += 0.15
    return round(max(0.0, min(1.0, score)), 4)


def _worker_eval_chunk(args: tuple[list[str], str, int, int, int]) -> list[dict[str, Any]]:
    fens, sf_path, depth, multipv, hash_mb = args
    out: list[dict[str, Any]] = []
    eng = chess.engine.SimpleEngine.popen_uci(sf_path)
    try:
        eng.configure({"Threads": 1, "Hash": max(16, int(hash_mb))})
        limit = chess.engine.Limit(depth=int(depth))
        for fen in fens:
            try:
                board = chess.Board(fen)
            except Exception:
                continue
            legal_cnt = board.legal_moves.count()
            ten = _estimate_tension(board)
            if legal_cnt == 0 or board.is_game_over():
                out.append({
                    "position_before": fen,
                    "pv1_uci": "",
                    "pv2_uci": "",
                    "pv3_uci": "",
                    "pv1_cp": 0,
                    "pv2_cp": 0,
                    "pv3_cp": 0,
                    "pv1_gap_cp": 0,
                    "pv1_mate": None,
                    "legal_move_count": legal_cnt,
                    "tension": ten,
                    "depth": int(depth),
                    "nodes": 0,
                })
                continue
            try:
                k_pv = min(int(multipv), legal_cnt)
                infos = eng.analyse(board, limit, multipv=k_pv)
                if isinstance(infos, dict):
                    infos = [infos]
            except Exception:
                continue
            pvs: list[tuple[str, int, int | None, int]] = []
            for info in infos:
                pv_list = info.get("pv") or []
                uci = pv_list[0].uci() if pv_list else ""
                sc = info.get("score")
                cp, mate = _score_to_cp_and_mate(sc, board.turn) if sc is not None else (0, None)
                nodes = int(info.get("nodes") or 0)
                pvs.append((uci, cp, mate, nodes))
            pvs.sort(key=lambda x: x[1], reverse=True)
            while len(pvs) < 3:
                pvs.append(("", pvs[-1][1] if pvs else 0, None, 0))
            gap = max(0, int(pvs[0][1] - pvs[1][1])) if (pvs[0][0] and pvs[1][0]) else 0
            out.append({
                "position_before": fen,
                "pv1_uci": pvs[0][0],
                "pv2_uci": pvs[1][0],
                "pv3_uci": pvs[2][0],
                "pv1_cp": int(pvs[0][1]),
                "pv2_cp": int(pvs[1][1]),
                "pv3_cp": int(pvs[2][1]),
                "pv1_gap_cp": gap,
                "pv1_mate": pvs[0][2],
                "legal_move_count": legal_cnt,
                "tension": ten,
                "depth": int(depth),
                "nodes": int(sum(x[3] for x in pvs)),
            })
    finally:
        try:
            eng.quit()
        except Exception:
            pass
    return out


def _write_cache_atomic(path: str, rows_by_fen: dict[str, dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    cols = {name: [] for name in CACHE_SCHEMA.names}
    for fen in sorted(rows_by_fen.keys()):
        r = rows_by_fen[fen]
        for name in CACHE_SCHEMA.names:
            cols[name].append(r.get(name))
    tbl = pa.table(cols, schema=CACHE_SCHEMA)
    pq.write_table(tbl, tmp, compression="snappy")
    os.replace(tmp, path)


def main() -> int:
    ap = argparse.ArgumentParser(description="Enrich chess_fraud_full.parquet with cached Stockfish MultiPV=3")
    ap.add_argument("--input", default="data/fair_play/chess_fraud_full.parquet")
    ap.add_argument("--cache", default="data/fair_play/chess_fraud_multipv_cache.parquet")
    ap.add_argument("--stockfish", default="stockfish-windows-x86-64-universal.exe")
    ap.add_argument("--depth", type=int, default=13)
    ap.add_argument("--multipv", type=int, default=3)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--hash-mb", type=int, default=64)
    ap.add_argument("--chunk-size", type=int, default=200)
    ap.add_argument("--limit", type=int, default=0, help="Optional cap on unique FENs for quick testing")
    args = ap.parse_args()

    sf_path = os.path.abspath(args.stockfish)
    if not os.path.isfile(sf_path):
        print(f"ERROR: Stockfish not found at {sf_path}", file=sys.stderr)
        return 2

    src_tbl = pq.read_table(args.input, columns=["position_before", "is_used"])
    fens_all = sorted({
        fen
        for fen, used in zip(src_tbl["position_before"].to_pylist(), src_tbl["is_used"].to_pylist())
        if used and fen
    })
    if args.limit and args.limit > 0:
        fens_all = fens_all[: int(args.limit)]

    rows_by_fen: dict[str, dict[str, Any]] = {}
    if os.path.isfile(args.cache):
        ct = pq.read_table(args.cache)
        for r in ct.to_pylist():
            if int(r.get("depth") or 0) >= int(args.depth):
                rows_by_fen[str(r["position_before"])] = r
        print(f"Loaded {len(rows_by_fen)} cached FENs (depth >= {args.depth}) from {args.cache}", flush=True)

    todo = [f for f in fens_all if f not in rows_by_fen]
    print(f"Total target FENs: {len(fens_all)} | Cached: {len(rows_by_fen)} | Remaining: {len(todo)}", flush=True)
    if not todo:
        print("Cache already complete!", flush=True)
        return 0

    chunks = [todo[i : i + args.chunk_size] for i in range(0, len(todo), args.chunk_size)]
    t0 = time.monotonic()
    done_fens = 0
    last_ckpt = t0
    workers = max(1, min(int(args.workers), len(chunks)))
    print(f"Launching {workers} Stockfish workers (depth={args.depth}, MultiPV={args.multipv}, {len(chunks)} chunks)...", flush=True)

    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [
            ex.submit(_worker_eval_chunk, (ch, sf_path, args.depth, args.multipv, args.hash_mb))
            for ch in chunks
        ]
        for idx, fut in enumerate(as_completed(futs), 1):
            res = fut.result()
            for r in res:
                rows_by_fen[r["position_before"]] = r
            done_fens += len(res)
            now = time.monotonic()
            if (now - last_ckpt) >= 30.0 or idx == len(chunks):
                _write_cache_atomic(args.cache, rows_by_fen)
                last_ckpt = now
            elapsed = max(0.01, now - t0)
            rate = done_fens / elapsed
            eta_s = (len(todo) - done_fens) / max(0.1, rate)
            if idx % 4 == 0 or idx == len(chunks):
                print(
                    f"  [{idx}/{len(chunks)}] {done_fens}/{len(todo)} FENs | "
                    f"{rate:.1f} fen/s | elapsed={elapsed:.1f}s | ETA={eta_s:.1f}s",
                    flush=True,
                )

    print(f"Done! Saved {len(rows_by_fen)} FENs to {args.cache} in {time.monotonic() - t0:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
