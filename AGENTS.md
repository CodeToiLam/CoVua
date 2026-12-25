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

# TypeScript engine tests (114 tests)
node node_modules/tsx/dist/cli.mjs --test src/engine/*.test.ts

# Python syntax check & unit tests (102 tests)
python -m py_compile chess_assistant.py human_logic.py shiro_avatar_director.py shiro_lichess_gate.py shiro_nim_client.py local_upgrade_bridge.py
python -m unittest discover -s tests -p "test_*.py" -v

# Cross-language TS <-> Python parity & AST check (required after engine/contract edits)
node scripts/verify_parity.mjs

# Rebuild desktop EXE -> ..\ChessAssistant.exe
.\build.bat
```

## Architecture & Source of Truth

- **Desktop (Python / PyQt6):** `chess_assistant.py`, `human_logic.py`, `local_upgrade_bridge.py`, `shiro_nim_client.py`, `shiro_neural_core.py`, `shiro_facets_plan.py`, `shiro_avatar_director.py`, `shiro_commentary_director.py`, `shiro_lichess_gate.py`
- **Web (React 19 / Vite / Express):** `src/App.tsx`, `src/components/`, `src/engine/`, `server.ts`, `index.html`
- **Shared Contracts (TS ↔ Python):** `shared_overlay_ui_spec.json`, `shared_shiro_dialogue_bank_v47.json`
- **Assets:** `public/assets/shiro_clips/` (14 WebP loops), `public/assets/shiro_portraits/` (DiceBear SVGs), `public/assets/shiro_stickers/` (12 PNG expressions), `public/assets/aistudio/goat_b93bd0ac.png` (default portrait)
- **Verification & Tooling:** `scripts/verify_parity.mjs`, `scripts/slice_shiro_stickers.py`, `tests/`

## Rules — Always / Ask First / Never

### Always
- Run `npm run lint`, engine tests, Python `unittest`, and `node scripts/verify_parity.mjs` after changing shared logic or contracts.
- Keep `BASE_DIR` auto-resolution pointing into `.\build\` when `ChessAssistant.exe` sits beside `build\`.
- Keep `build.bat` bundling `public\assets\shiro_stickers` and `public\assets\aistudio\goat_b93bd0ac.png` and outputting to `..` when invoked inside `build\`.
- Keep constants mirrored across TS (`src/engine/*`) and Python (`human_logic.py`, `shiro_*.py`) — verify `maxErr=0.00e+0`.

### Ask First
- Moving/renaming top-level source files (breaks flat AI Studio `.zip` update diffing and `verify_parity.mjs`).
- Rebuilding `ChessAssistant.exe` or deleting backup/archive files.
- Editing `.env*` secrets or committing/pushing to Git.

### Never
- **Never overwrite local runtime/user state** when applying a `.zip` update:
  - `.env`, `.env.lichess` (and prefer keeping the commented local `.env.example` unless new keys are added)
  - `chess_overlay_config.json` (local window bounds & board calibration)
  - `chess_piece_templates_v2.npz` (local calibrated piece templates)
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
