# -*- coding: utf-8 -*-
"""Thread-safe atomic JSON configuration store and lightweight suppressed-error logger."""

from __future__ import annotations

import json
import logging
import os
import threading
from typing import Any, Optional

DEFAULT_OVERLAY_CONFIG: dict[str, Any] = {
    "chat_language": "en",
    "voice_enabled": False,
    "sfx_blip": False,
    "llm_provider": "local",
    "local_llm_url": "http://127.0.0.1:11434",
    "local_llm_model": "qwen3.5:4b",
    "sketch_arrows_enabled": True,
    "idle_chatter_enabled": True,
    "comment_when_auto_off": True,
    "lichess_gate_enabled": False,
    "lichess_bot_token": "",
    "lichess_auto_matchmaking": False,
    "lichess_time_control": "3+2",
}

_CONFIG_LOCK = threading.RLock()
_CACHE_PATH: str = ""
_CACHE_MTIME_NS: int = -1
_CACHE_DATA: Optional[dict[str, Any]] = None
_LOG = logging.getLogger("shiro.desktop")


def log_suppressed(logger_name: str, context: str, exc: BaseException) -> None:
    """Emit a concise debug log instead of swallowing runtime errors silently."""
    try:
        logging.getLogger(logger_name).debug("[SUPPRESSED] %s: %s: %s", context, type(exc).__name__, exc)
    except Exception:
        pass


def _apply_defaults(cfg: dict[str, Any]) -> dict[str, Any]:
    out = dict(cfg)
    for k, v in DEFAULT_OVERLAY_CONFIG.items():
        out.setdefault(k, v)
    return out


def clear_config_cache() -> None:
    global _CACHE_PATH, _CACHE_MTIME_NS, _CACHE_DATA
    with _CONFIG_LOCK:
        _CACHE_PATH = ""
        _CACHE_MTIME_NS = -1
        _CACHE_DATA = None


def load_config(config_file: str) -> dict[str, Any]:
    """Load JSON config with RLock protection and mtime-invalidated RAM cache."""
    global _CACHE_PATH, _CACHE_MTIME_NS, _CACHE_DATA
    path = os.path.abspath(str(config_file))
    with _CONFIG_LOCK:
        exists = os.path.exists(path)
        if not exists:
            if _CACHE_PATH == path and _CACHE_MTIME_NS == -2 and _CACHE_DATA is not None:
                return dict(_CACHE_DATA)
            data = _apply_defaults({})
            _CACHE_PATH = path
            _CACHE_MTIME_NS = -2
            _CACHE_DATA = dict(data)
            return dict(data)
        try:
            mtime_ns = os.stat(path).st_mtime_ns
        except OSError as exc:
            log_suppressed("shiro.config", "stat_config", exc)
            return _apply_defaults(_CACHE_DATA if (_CACHE_PATH == path and _CACHE_DATA is not None) else {})
        if _CACHE_PATH == path and _CACHE_MTIME_NS == mtime_ns and _CACHE_DATA is not None:
            return dict(_CACHE_DATA)
        loaded: dict[str, Any] = {}
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
                if isinstance(raw, dict):
                    loaded = raw
        except Exception as exc:
            _LOG.warning("Failed to parse config %s (%s); keeping defaults/cached values", path, exc)
            if _CACHE_PATH == path and _CACHE_DATA is not None:
                loaded = dict(_CACHE_DATA)
        merged = _apply_defaults(loaded)
        _CACHE_PATH = path
        _CACHE_MTIME_NS = mtime_ns
        _CACHE_DATA = dict(merged)
        return dict(merged)


def save_config(config_file: str, data: dict[str, Any]) -> bool:
    """Atomically merge and persist JSON config using temp file + os.replace under RLock."""
    global _CACHE_PATH, _CACHE_MTIME_NS, _CACHE_DATA
    if not isinstance(data, dict):
        return False
    path = os.path.abspath(str(config_file))
    parent = os.path.dirname(path) or "."
    tmp_path = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with _CONFIG_LOCK:
        try:
            os.makedirs(parent, exist_ok=True)
            base = load_config(path)
            base.update(data)
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(base, fh, indent=2, ensure_ascii=False)
                fh.flush()
                try:
                    os.fsync(fh.fileno())
                except OSError:
                    pass
            os.replace(tmp_path, path)
            try:
                _CACHE_MTIME_NS = os.stat(path).st_mtime_ns
            except OSError:
                _CACHE_MTIME_NS = -1
            _CACHE_PATH = path
            _CACHE_DATA = dict(base)
            return True
        except Exception as exc:
            _LOG.warning("Atomic save_config failed for %s: %s", path, exc)
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            return False
