# AGENTS.md — Shiro (CoVua)

Concise repository guide for AI coding agents. For module line-range maps and architecture diagrams, read [CODE_MAP.md](CODE_MAP.md).

## Workspace Layout

This folder (`CoVua\build\`) intentionally keeps the **flat AI Studio zip layout** so future `.zip` exports can be diffed and applied directly. The parent folder (`CoVua\`) holds only the user-facing launcher and compiled executable:

- `..\ChessAssistant.exe` — PyInstaller onefile desktop app (auto-resolves `BASE_DIR` to `.\build\` when run beside it)
- `..\build.bat` — 1-click launcher that delegates to `build\build.bat`
- `build\` — all source, shared contracts, tests, scripts, runtime data, models, and `.env*` files

## Essential Commands (run from `CoVua\build\`)

```powershell
# TypeScript lint & web build
npm run lint
npm run build

# TypeScript engine tests (127 tests)
node node_modules/tsx/dist/cli.mjs --test src/engine/*.test.ts

# Python syntax check & unit tests (120 tests)
python -m py_compile config_store.py overlay_widgets.py auto_player.py engine_core.py chess_assistant.py human_logic.py fair_play_monitor.py shiro_neural_core.py shiro_facets_plan.py shiro_avatar_director.py shiro_commentary_director.py shiro_lichess_gate.py shiro_nim_client.py local_upgrade_bridge.py generate_phantom_icon.py
python -m unittest discover -s tests -p "test_*.py" -v

# Cross-language TS <-> Python parity & AST check (required after engine/contract edits)
node scripts/verify_parity.mjs

# Rebuild desktop EXE -> ..\ChessAssistant.exe
.\build.bat
```

## Architecture & Source of Truth

- **Desktop (Python / PyQt6 — Modular):**
  - Core orchestrator, Vision, Memory v5 & UI shells: `chess_assistant.py` (`~9,954` lines)
  - Extracted modules (re-exported by `chess_assistant.py`): `config_store.py` (RLock + mtime RAM cache + atomic `.tmp`→`os.replace()` + `log_suppressed`), `overlay_widgets.py` (pure UI-thread `BoardCanvasOverlay`, `KatanaZeroDialogueWidget`, `RespondBarWidget`, Win32 overlay helpers), `auto_player.py` (`HumanAutoPlayer`), `engine_core.py` (`StockfishCore`, `MaiaPolicy`, `HybridReranker`, `HumanMoveSelector`, `ChessBrain` + `configure_engine_core()`)
  - Shared/logic modules: `human_logic.py`, `fair_play_monitor.py`, `local_upgrade_bridge.py`, `shiro_nim_client.py`, `shiro_neural_core.py`, `shiro_facets_plan.py`, `shiro_avatar_director.py`, `shiro_commentary_director.py`, `shiro_lichess_gate.py`, `generate_phantom_icon.py`
- **Web Preview (React 19 / Vite / Express):** `src/App.tsx`, `src/components/`, `src/engine/`, `server.ts`, `index.html` (treated as preview; Desktop is primary)
- **Shared Contracts (TS ↔ Python):** `shared_overlay_ui_spec.json`, `shared_shiro_dialogue_bank_v47.json`
- **Assets:** `public/assets/shiro_clips/` (14 looping WebP clips, `loop=0`, `< 80 KB`), `public/assets/shiro_portraits/` (DiceBear SVGs), `public/assets/shiro_stickers/` (12 PNG expressions), `public/assets/aistudio/goat_b93bd0ac.png` (default portrait)
- **Verification & Tooling:** `scripts/verify_parity.mjs`, `scripts/generate_shiro_webp_clips.py`, `scripts/slice_shiro_stickers.py`, `tests/`

## Rules — Always / Ask First / Never

### Always
- Run `npm run lint`, engine tests, Python `unittest`, and `node scripts/verify_parity.mjs` after changing shared logic or contracts.
- Keep `BASE_DIR` auto-resolution pointing into `.\build\` when `ChessAssistant.exe` sits beside `build\`.
- Keep `build.bat` bundling `config_store`, `overlay_widgets`, `auto_player`, `engine_core`, `fair_play_monitor`, `shiro_avatar_director`, `shiro_commentary_director`, `public\assets\shiro_clips`, `public\assets\shiro_stickers`, `public\assets\shiro_portraits`, `public\assets\aistudio\goat_b93bd0ac.png`, `qwebp.dll` / `qsvg.dll`, and outputting to `..` when invoked inside `build\`.
- Keep constants mirrored across TS (`src/engine/*`) and Python (`human_logic.py`, `fair_play_monitor.py`, `shiro_*.py`) — verify `maxErr=0.00e+0`.
- Keep the 29 literal markers checked by `scripts/verify_parity.mjs` inside `chess_assistant.py` (including `AdaptiveMemory` v5 SQL markers, `BoardVision` resign hooks, and `ShiroAvatarWidget`) intact when refactoring.
- Use `self._auto_moving_guard()` (refcount lock), `self._bump_analysis_version()`, `AnalysisResult.move_meta`, and `config_store` atomic writes in Desktop code.
- Preserve current Desktop UX rules unless explicitly changed: minimal Chess.com Review overlay (`best_move` arrow + `opp_sym`/`best_sym` badges only), native OS right-click arrows only on `!!`/`!` (`>= 45s`), instant move below `15s` (`rw = 0.0`), Local AI (`qwen3.5:4b`) priority (`LOCAL_LLM_STREAM_TOKEN_CEILING = 960`, retry x1 before offline bank), clean quiet dialogue text (peaks-only FX), hidden `RespondBar`, emoji-free PGN/results, and Fair-Play bot timing recorded only after `moved_ok`.

### Ask First
- Moving/renaming top-level source files (breaks flat AI Studio `.zip` update diffing and `verify_parity.mjs`).
- Rebuilding `ChessAssistant.exe` or deleting backup/archive files.
- Editing `.env*` secrets or committing/pushing to Git.

### Never
- **Never overwrite local runtime/user state** when applying a `.zip` update:
  - `.env`, `.env.lichess` (and prefer keeping the commented local `.env.example` unless new keys are added)
  - `chess_overlay_config.json` (local window bounds & board calibration)
  - `chess_piece_templates_v2.npz` (local calibrated piece templates)
  - `shiro_recent_lines.json` (persisted anti-repeat commentary ring buffer)
  - `memory.db`, `memory.db-shm`, `memory.db-wal` (live SQLite adaptive memory)
  - `maia3_models\`, `stockfish-windows-x86-64-universal.exe`
- Never extract `.aistudio/` artifacts from update zips into the repository.
- Never overwrite `build.bat` with legacy patchers (`upgrade_and_build.bat`, `patch_chess_assistant.py`).

## Standard AI Studio `.zip` Update Workflow

1. Extract the update `.zip` to a temporary scratch folder (never directly over `build\`).
2. Diff SHA-256 hashes against `build\`, skipping `.aistudio/` and the protected runtime files above.
3. Skip files that differ only in CRLF/LF line endings (e.g. `public/assets/aistudio/*`).
4. Copy genuinely new/modified code and referenced assets into `build\`.
5. Run the full verification commands above, and rebuild `..\ChessAssistant.exe` via `build.bat` if desktop Python files or assets changed.
