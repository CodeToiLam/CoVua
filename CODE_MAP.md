# CODE_MAP — Shiro

> Hướng dẫn thao tác nhanh, lệnh build/test và quy tắc cập nhật `.zip` cho AI agent nằm tại [AGENTS.md](AGENTS.md).

Bản đồ điều hướng nhanh cho toàn bộ mã nguồn **Shiro** (Web React/TypeScript ↔ Python Desktop PyQt6 đã tách module ↔ SQLite `memory.db` v5 ↔ Lichess Gate & Local Ollama). Mọi khoảng dòng của khối Desktop chính được trích từ AST thực tế sau đợt tách module & hardening **Shiro Desktop v4.9**.

## 1. Sơ đồ kiến trúc & luồng dữ liệu

```text
+------------------------------------------------------------------------------+
|                              SHIRO WEB (React/TS)                            |
|  index.html -> src/App.tsx (3-Zone Icon Rail: Board / Overlay / Gate / Brain)|
|   ├─ src/components/board/ShiroCoachBubble.tsx + ShiroLayeredAvatar.tsx      |
|   │   └─ 14 WebP Clips (from stickers, loop=0) / 12 SVG (public/assets/*)    |
|   ├─ src/components/board/{ChessBoardView,GameSidebar,HumiliationPanel}.tsx  |
|   ├─ src/components/modals/{GameModals,LocalExportModal,SettingsDrawer}.tsx  |
|   ├─ src/components/tabs/{CommandHubDock,GlassOverlayWorkspace,              |
|   │                        DesktopOverlayLivePreview,BrainSuitePanel,          |
|   │                        GateApiPanel}.tsx                                 |
|   └─ src/engine/* + shared_overlay_ui_spec.json (Single Source of Truth)     |
+--------------------------------------+---------------------------------------+
                                       |  node scripts/verify_parity.mjs
                                       |  (maxErr=0.00e+0 + ast.parse)
+--------------------------------------v---------------------------------------+
|                    SHIRO DESKTOP (Python / PyQt6 — Modular)                  |
|  chess_assistant.py (9,954 dòng — Orchestrator, Memory v5, Vision & UI Shell)|
|   ├─ config_store.py (130)      RLock + mtime RAM cache + atomic .tmp->replace|
|   ├─ overlay_widgets.py (743)   BoardCanvasOverlay (Review arrow+badge ONLY), |
|   │                             KatanaZeroDialogueWidget 60FPS, RespondBar    |
|   ├─ auto_player.py (529)       HumanAutoPlayer + Win32 mouse structures      |
|   ├─ engine_core.py (2,715)     StockfishCore, MaiaPolicy, HybridReranker,    |
|   │                             HumanMoveSelector, ChessBrain (move_meta)     |
|   ├─ Vision: BrowserChessDetector -> BoardVision (template + Hungarian)      |
|   ├─ Memory: AdaptiveMemory (SQLite WAL, memory.db user_version = 5)         |
|   │          ├─ v0..v3: mistake_memory (LRU 500), game_history, neural_state |
|   │          ├─ v4: player_relationships, episodic_memories (LRU 80)         |
|   │          └─ v5: weakness_puzzles (LRU 120) + weakness_profile_json       |
|   ├─ UI: GlassFrameWindow ("Shiro", cmb_tc 128px live countdown)             |
|   │      + LogDrawerWindow ("Shiro", RespondBar ẩn tạm) + ShiroAvatarWidget  |
|   └─ Worker: AssistantController (_auto_moving_guard + _bump_analysis_version)|
+---------------------+--------------------------------+-----------------------+
                      |                                |
        +-------------v-------------+    +-------------v-------------+
        |  Local AI (Ollama GPU)    |    |    Lichess Bot Gate       |
        |  shiro_nim_client.py      |    |    shiro_lichess_gate.py  |
        |  qwen3.5:4b KV-cache warm |    |    ND-JSON / --uci        |
        |  ceiling 960 + retry x1   |    |    4 chốt AFK + strip tag |
        |  -> Offline ShuffleBag    |    |    nước đầu < 2.0s        |
        +---------------------------+    +---------------------------+
```

## 2. Chỉ mục chi tiết theo khoảng dòng (Line-Range Index)

### `chess_assistant.py` (9,954 dòng)

| Thành phần | Dòng | Vai trò |
|---|---:|---|
| `_resolve_runtime_base_dir`, `cleanup_orphaned_mei_temp` | 106–163 | Xác định thư mục chạy & dọn `_MEIxxxxxx` |
| `load_config` / `save_config` | 166–171 | Ủy quyền sang `config_store.py` (truyền động `CONFIG_FILE`) |
| `find_stockfish`, `is_left_mouse_down`, `format_move_vi`, `build_side_by_side_ascii` | 174–240 | Tiện ích hệ thống & hiển thị bàn cờ ASCII |
| `BrowserChessDetector` | 243–394 | Phát hiện vùng bàn cờ trình duyệt |
| `AdaptiveMemory` | 397–1542 | SQLite WAL `memory.db`, tự migrate `v0..v4 -> user_version = 5`, `weakness_puzzles` LRU 120 |
| `WorkerSignals` | 1548–1549 | Kênh tín hiệu GUI an toàn đa luồng |
| `VisionObservation`, `_hungarian_min_cost`, `solve_piece_types` | 1581–1718 | Khớp quân bằng thuật toán Hungarian |
| `BoardVision` | 1722–3293 | Nhận diện 64 ô bằng template, resign/flag & kiểm tra logic |
| `_format_mode_label`, `_load_shared_overlay_ui_spec` | 3296–3358 | Đồng bộ Dark Zinc từ `shared_overlay_ui_spec.json` |
| `LichessMiniBoardWidget` | 3361–3429 | Bàn cờ thu nhỏ Live Spectator |
| `ShiroAvatarWidget` | 3432–3742 | Dual-mode `QMovie(CacheMode.CacheAll)` `.webp` alpha + DiceBear Lorelei SVG |
| `LogDrawerWindow` | 3753–5536 | Cửa sổ `"Shiro"` Fluent Dark Zinc (single-slot paged card, Fair-Play + Synergy bar, `play_hero_katana_line`, `RespondBar` ẩn tạm) |
| `GlassFrameWindow` | 5542–6231 | Khung kính `"Shiro"` (nút `cmb_tc` `128×28` đếm ngược trực tiếp theo `virtual_secs_left`) |
| `AssistantController` | 6236–9760 | Điều phối Vision / Brain / AutoPlayer / Lichess / Local AI (`_auto_moving_guard`, `_bump_analysis_version`, đo Fair-Play sau `moved_ok`, `< 15s` đánh ngay, PGN sạch không emoji) |
| `_LocalOllamaLifecycle` | 9763–9905 | Quản lý vòng đời tiến trình Ollama cục bộ |

### Các module Desktop mới tách ra

| File (Số dòng) | Thành phần chính (Khoảng dòng) | Vai trò |
|---|---|---|
| `config_store.py` (130) | `log_suppressed` (34–39), `_apply_defaults` (42–46), `clear_config_cache` (49–54), `load_config` (57–92), `save_config` (95–130) | `RLock` + cache RAM theo `mtime_ns` + ghi JSON nguyên tử `.tmp` → `fsync` → `os.replace()` |
| `overlay_widgets.py` (743) | `exclude_window_from_capture` (20–36), `set_window_click_through` (38–46), `get_physical_window_rect` (48–61), `_set_style_if_changed` (63–69), `_set_text_if_changed` (71–76), `RespondBarWidget` (78–129), `KatanaZeroDialogueWidget` (131–581), `BoardCanvasOverlay` (583–743) | Widget PyQt6 thuần UI-thread: typography Katana ZERO 60 FPS + overlay Chess.com Review tối giản (chỉ mũi tên `best_move` & huy hiệu tròn `opp_sym`/`best_sym`) |
| `auto_player.py` (529) | `_clamp` (17–18), `_MOUSEINPUT` (21–29), `_INPUT` (32–36), `HumanAutoPlayer` (39–529) | Điều khiển chuột Win32 SendInput + hook nâng cấp Ballistic Inertia từ `local_upgrade_bridge.py` |
| `engine_core.py` (2,715) | `configure_engine_core` (52–62), `AnalysisResult` kèm `move_meta` (69–110), `ChessUtils` (120–379), `StockfishCore` (385–600), `_install_builtin_hf_hub_shim` (606–690), `MaiaPolicy` (905–1273), `HybridReranker` (1280–1418), `HumanMoveSelector` (1427–2274), `ChessBrain` (2280–2714) | Lõi tính nước cờ độc lập, nhận runtime deps (`BASE_DIR`, `ADAPTIVE_MEM`, `load_config`, `save_config`) qua `configure_engine_core()` |

### `human_logic.py` (5,352 dòng)

| Thành phần | Dòng | Vai trò |
|---|---:|---|
| `_clamp`, `_soft_bound`, `BotPersona`, `PersonalStyleProfile` | 55–132 | Hằng số, kẹp biên & hồ sơ tính cách |
| `_build_gambit_book`, `_build_gambit_pivot_book`, `should_salty_pivot_opening`, `is_queen_trade_move`, `score_gambit_king_hunt_bias` | 135–406 | 4 tủ gambit cố định & đổi vị khi rén |
| `PersonalPGNProfiler`, `lookup_polyglot_book_moves` | 410–818 | Đọc PGN cá nhân & Polyglot book |
| `_is_square_threatened`, `_see_capture_gain`, `_leaves_piece_hanging`, `_is_true_sacrifice`, `_expected_points` | 821–933 | Phân tích chiến thuật zero-LLM |
| `ArmCommand`, `HumanDecision`, `HumanLogicEngine` | 937–2828 | Lõi giả lập hành vi, tempo, chọn nước đi (`choose_move` tích hợp v4.8 WDL/form) |
| `BulletPremoveStep`, `BulletPredictionPlanner` | 2832–3128 | Dự đoán premove cho cờ Bullet |
| `normalize_fen_key`, `detect_cognitive_phase`, `classify_mistake_motif`, `ebbinghaus_retention`, `compute_opponent_exploit_bias`, `update_adaptive_gambit_weight`, `build_milestone_tag`, `classify_muscle_memory` | 3136–3429 | Bộ nhớ lỗi Ebbinghaus & khai thác điểm yếu |
| `select_shiro_flavor_move`, `compute_shiro_tempo_override`, `select_human_fix_move`, `compute_accuracy_ceiling_temp_bump`, `compute_attention_fatigue_cost`, `select_worst_mistakes` | 3455–3782 | Bộ chọn nước theo cảm xúc & giới hạn độ chính xác |
| `SoulState`, `SoulEngine` | 3786–4218 | Tâm trạng `tilt / confidence / fatigue` & thoại theo cooldown |
| `_u32`, `_imul32`, `normalize_fen_for_seed`, `compute_clock_bucket`, `hash_seed_uint32`, `mulberry32`, `box_muller_normal`, `compute_normalized_entropy`, `compute_human_think_clock_v46` | 4269–4550 | **HumanThinkClock v4.6** (PRNG tất định + Log-Normal 4 tầng + Time-Scramble + **Closed-Loop Kaladin Self-Calibration**) |
| `should_capture_weakness_puzzle`, `TacticalMotifClassifier`, `compute_weakness_exploit_bias_v46` | 4497–4742 | **Weakness & Grudge Puzzles v5** (6 nhãn điểm yếu + exploit bias) |
| `cp_to_win_prob`, `compute_wp_loss`, `compute_effective_maia_elo`, `build_uci_history_position_cmd`, `create_game_session_profile`, `compute_calibrated_maia_temp`, `evaluate_stockfish_veto_v48`, `should_apply_horizon_blindness`, `select_calibrated_move_v48`, `run_human_likeness_benchmark_v48` | 4745–5077 | **Human Calibration v4.8** (Maia-3 history/temp, WDL veto, horizon blindness, game form variance) |

### Các module Python khác

| File (Số dòng) | Hàm / Class trọng yếu (Khoảng dòng) |
|---|---|
| `fair_play_monitor.py` (845) | `MoveFeatureSnapshot`, `compute_instant_synergy`, `_evaluate_side`, `FairPlayMonitor` (`reset`, `pop_moves`, `irwinKaladinSynergyScore`), `build_fair_play_sample_from_analysis` |
| `shiro_facets_plan.py` (2,242) | `FacetController`, `build_greedy_short_plan`, `build_chained_pv_arrows`, `evaluate_plan_continuity`, `translate_if_line_en`, `build_post_game_mini_review`, `ensure_relational_schema_v4/v5`, `db_record_episodic_memory`, `db_*_weakness_puzzle*` |
| `shiro_lichess_gate.py` (2,229) | `build_uci_history_position_cmd`, `sanitize_lichess_chat`, `filter_online_bots`, `compute_talk_then_move_wait`, `ensure_legal_move_uci`, `LichessChatRateLimiter`, `LichessHttpClient`, `ShiroLichessGate`, `ShiroLichessHomemade`, `run_uci_loop` |
| `shiro_nim_client.py` (2,765) | `ShuffleBag`, `strip_thinking_blocks`, `detect_sweet_trap`, `classify_fading_memory`, `extract_caissa_lite_fact`, `warmup_local_llm`, `LOCAL_LLM_STREAM_TOKEN_CEILING = 960`, `trim_payload_to_ceiling` (cắt dần từng dòng cũ nhất trong `RECENT_LINES`), `is_near_duplicate_reply` (đối chiếu cả vòng 20 câu `recent_lines`), `build_offline_shiro_reply`, `ShiroQuotaGuard`, `build_shiro_payload`, `probe_local_llm`, `stream_local_llm_thought`, `stream_hybrid_shiro_thought` |
| `shiro_neural_core.py` (430) | `build_sensory_vector`, `ShiroNeuralCore` |
| `shiro_avatar_director.py` (332) | `normalize_avatar_facet`, `compute_blink_interval_ms`, `detect_fx_from_text`, `resolve_reaction_clip_id`, `resolve_mouth_shape`, `ShiroAvatarDirector` |
| `shiro_commentary_director.py` (508) | `DIALOGUE_SCHEMA_VERSION` (`4.7.0`), `ShiroCommentaryDirector`, `select_rotated_few_shot`, `auto_inject_katana_tags` (thoại thường sạch, hiệu ứng mạnh chỉ cho peak), `compute_silence_cooldown_ply`, `find_banned_dialogue_terms`, `build_v47_system_prompt` |
| `local_upgrade_bridge.py` (2,359) | `verify_vision_sanity`, `PanicKillSwitchMonitor`, `should_sketch_chesscom_arrows` (`!!`/`!` ONLY + `>= 45s`), `sketch_intent_arrows`, `clear_chesscom_arrows_left_click`, `select_streamer_mouse_emote`, `execute_streamer_mouse_emote` (`time_scramble_instant` dưới `15s`), `point_at_commentary_square`, `generate_windmouse_turbulent_path`, `install_ballistic_mouse_upgrade`, `find_stockfish_universal`, `resolve_local_maia3_dir` |
| `generate_phantom_icon.py` (220) | `_sample_phantom_crest`, `generate_phantom_ico` |

### Frontend Web (`src/App.tsx`, Components & `src/engine/*`)

| File (Số dòng) | Điểm neo chính (Dòng) |
|---|---|
| `src/App.tsx` (4,300) | `App`, bố cục 3 vùng Dark Zinc (`52px` Icon Rail + Board + `360px` Right Panel), English default `chatLang = 'en'`, upload avatar raster-only `<= 3 MB`, hủy timer khi vào Grudge Puzzle |
| `src/components/board/ShiroLayeredAvatar.tsx` | Dual-mode 14 WebP Alpha Clips + 12 DiceBear Lorelei SVGs (`public/assets/shiro_portraits/`) + upload ảnh tùy chỉnh |
| `src/components/board/ShiroCoachBubble.tsx` (510) | Bóng thoại Katana ZERO mượt (per-word `[shake]`, `[wave]`, `[glitch]`, `[whisper]`, `[accent]`), `sfx_blip`, hỗ trợ streaming AI cục bộ |
| `src/components/board/ChessBoardView.tsx` (505) | Bàn cờ tương tác + thanh Eval Bar mảnh `12px` chuẩn Dark Zinc (guard `mate === 0`) |
| `src/components/board/GameSidebar.tsx` (247) | Cột phải cố định `360px` gồm 3 khối gọn gàng (`#121215`/`#18181b`/`#27272a`) |
| `src/components/modals/GameModals.tsx` | `Post-Game Mini Review` & nút **Sửa sai cùng Shiro (Grudge Puzzle)** |
| `src/components/modals/SettingsDrawer.tsx` (285) | Ngăn kéo Settings Dark Zinc chứa các thanh trượt chuyên sâu |
| `src/components/tabs/CommandHubDock.tsx` (223) | Thanh Icon Rail dọc `52px` (desktop) & top bar 4 tab (mobile) |
| `src/components/tabs/DesktopOverlayLivePreview.tsx` (424) | Bản xem trước Desktop Windows 11 1:1 dùng `SHARED_OVERLAY_UI_SPEC`, slider độ mờ, facet/scenario tester & xuất patch JSON |
| `src/components/tabs/GlassOverlayWorkspace.tsx` (954) | Không gian Overlay (`1:1 Preview` mặc định / `Live ROI & Logs`) |
| `src/components/tabs/BrainSuitePanel.tsx` (863) | Bảng Brain, Soul, Neural Core, **Human-Likeness Telemetry (v4.8)**, **Fair-Play Monitor (Irwin + Kaladin)** & xuất bộ mã Python |
| `src/engine/fairPlayMonitor.ts` (744) | `FairPlayMonitor`, `buildFairPlaySampleFromAnalysis`, 21 hằng số/trọng số Irwin + Kaladin dùng chung 1:1 với `fair_play_monitor.py` |
| `src/engine/fairPlayMonitor.test.ts` | Unit tests Fair-Play (human play, engine flat timing, book/forced exclusion, mid-game shift, `popMoves`, `reset`) |
| `src/components/tabs/GateApiPanel.tsx` | Cấu hình Lichess Gate & API |
| `src/engine/overlayUiSpec.ts` (63) | Kiểu mạnh `SHARED_OVERLAY_UI_SPEC` & `buildOverlayConfigPatch` đọc từ `shared_overlay_ui_spec.json` |
| `src/engine/shiroDialogueTags.ts` (280) | Bộ phân tích tag Katana ZERO + `sanitizeLocalAiDialogue` (lọc bracket dở mọi độ dài & chặn unclosed `[shake]`/`[glitch]`) |
| `src/engine/shiroDialogueTags.test.ts` (134) | Unit tests tag Katana ZERO, streaming safety & nhịp dấu câu |
| `src/engine/humanMimicry.ts` (2,175) | `HumanMimicrySession`, `HumanThinkClock v4.6` (NaN/negative safe), **`Human Calibration v4.8.1`** (endgame temp taper, winning draw/mate-throw guard, Top-3/ACPL tuning) |
| `src/engine/humanLikenessCalibration.test.ts` (150) | Kiểm thử phân phối 20 ván & hồi quy Hardening v4.8.1 |
| `src/engine/chessCore.ts` | `evaluateBoardCp`, `extractTacticalMotifs`, `analyzePosition`, `shouldCaptureWeaknessPuzzle`, `TacticalMotifClassifier` |
| `src/engine/shiroRelationalMemory.ts` | `resolveRelationshipTier`, `recordGameBondAndEpisode`, `pickGrudgeRoastLine`, `computeEbbinghausNextDue`, `recordWeaknessPuzzle`, `listDueWeaknessPuzzles`, `gradeWeaknessPuzzle` |
| `src/engine/shiroFacetsPlan.ts` | `FacetController`, `buildGreedyShortPlan`, `evaluatePlanContinuity`, `translateIfLineEn` |
| `src/engine/shiroAvatarDirector.ts` | `computeBlinkIntervalMs`, `detectFxFromText`, `resolveReactionClipId`, `resolveMouthShape`, `ShiroAvatarDirector` |
| `src/engine/shiroCommentaryDirector.ts` (401) | `DIALOGUE_SCHEMA_VERSION` (`4.7.0`), `ShiroCommentaryDirector`, `buildV47SystemPrompt`, `findBannedDialogueTerms`, đọc `shared_shiro_dialogue_bank_v47.json` |
| `src/engine/shiroNeuralCore.ts` | `buildSensoryVector`, `ShiroNeuralCore`, `loadNeuralCore`, `saveNeuralCore` |
| `src/engine/shiroTalkEngine.ts` | `NimModelCircuitBreaker`, `buildShiroNimPayload` (`commentaryTier`/`useFewShotV47`), `buildOfflineShiroReply`, `streamShiroThought` |
| `src/engine/shiroIntentArrows.ts` | `shouldAutoSketchArrows`, `buildArrowLineWaypoints`, `buildIntentArrowsFromPosition` |
| `src/engine/pythonSuiteGenerator.ts` | `PYTHON_SUITE_META`, `buildPythonSuiteFromSources`, `loadUpgradedPythonSuite` |
| `scripts/generate_shiro_portraits.mjs` (93) | Sinh 12 SVG DiceBear Lorelei dùng chung cho Web & PyQt6 |
| `scripts/generate_shiro_webp_clips.py` | Sinh 14 clip `.webp` động nền trong suốt (< 80 KB/clip) vào `public/assets/shiro_clips/` |
| `tests/test_fair_play_monitor.py` | Unit tests Python đối xứng cho `fair_play_monitor.py` & `irwinKaladinSynergyScore` |
| `tests/test_desktop_hardening.py` | Test khóa ghi config nguyên tử, cache `mtime`, refcount `_auto_moving_guard`, `_bump_analysis_version`, cắt dần `RECENT_LINES` & chống lặp 20 câu |
| `tests/test_shiro_upgrades_v49.py` | Test rule mũi tên `!!`/`!`, WindMouse, emote chuột, cross-thread Auto-Play, `cmb_tc` đếm ngược & PGN sạch không emoji |
| `requirements.txt` | Phụ thuộc Python & PyInstaller tương thích cho ứng dụng Desktop |

## 3. Bảng đối chiếu Parity 1-1 (Python ↔ TypeScript)

| Tính năng | Python | TypeScript | Kiểm định `verify_parity.mjs` |
|---|---|---|---|
| **HumanThinkClock v4.6 (+ Kaladin Feedback)** | `human_logic.py`: `hash_seed_uint32`, `mulberry32`, `box_muller_normal`, `compute_human_think_clock_v46` | `src/engine/humanMimicry.ts`: `hashSeedUint32`, `mulberry32`, `boxMullerNormal`, `computeHumanThinkClockV46` | Hằng số (`THINK_CLOCK_KALADIN_*`) + thực thi chéo `maxErr=0.00e+0` |
| **Fair-Play Monitor (Irwin + Kaladin)** | `fair_play_monitor.py`: `FairPlayMonitor`, `build_fair_play_sample_from_analysis` | `src/engine/fairPlayMonitor.ts`: `FairPlayMonitor`, `buildFairPlaySampleFromAnalysis` | 21 hằng số/trọng số + full & `pop_moves` `maxErr=0.00e+0` |
| **Weakness Motif Classifier (6 nhãn)** | `human_logic.py`: `TacticalMotifClassifier` | `src/engine/chessCore.ts`: `TacticalMotifClassifier` | Hằng số `WEAKNESS_*` + unit test đối xứng |
| **Grudge Puzzles v5 & Ebbinghaus** | `shiro_facets_plan.py`: `ensure_relational_schema_v5`, `db_*_weakness_puzzle*` | `src/engine/shiroRelationalMemory.ts`: `recordWeaknessPuzzle`, `listDueWeaknessPuzzles`, `gradeWeaknessPuzzle` | Marker schema `user_version = 5`, LRU 120 |
| **Vi mạch 24 nơ-ron LTC + LIF** | `shiro_neural_core.py`: `ShiroNeuralCore` | `src/engine/shiroNeuralCore.ts`: `ShiroNeuralCore` | Thực thi chéo `maxErr=0.00e+0` |
| **Avatar VTuber 14 WebP + Fallback** | `shiro_avatar_director.py`: `ShiroAvatarDirector`, `compute_blink_interval_ms` | `src/engine/shiroAvatarDirector.ts`: `ShiroAvatarDirector`, `computeBlinkIntervalMs` | 14 clips + chuyển trạng thái + blink `maxErr=0.00e+0` |
| **Natural Commentary v4.7** | `shiro_commentary_director.py`: `ShiroCommentaryDirector`, `build_v47_system_prompt` | `src/engine/shiroCommentaryDirector.ts`: `ShiroCommentaryDirector`, `buildV47SystemPrompt` | Bank `shared_shiro_dialogue_bank_v47.json` + thực thi chéo `maxErr=0.00e+0` |
| **LLM Payload & Prompt Grounding** | `shiro_nim_client.py`: `build_shiro_payload` (`weakness_motif_tag`, `best_fix_move`, `commentary_tier`, `use_few_shot_v47`) | `src/engine/shiroTalkEngine.ts`: `buildShiroNimPayload` | Hằng số + marker grounding |
| **4 Facets & Short-Horizon Plan** | `shiro_facets_plan.py`: `FacetController`, `build_greedy_short_plan` | `src/engine/shiroFacetsPlan.ts`: `FacetController`, `buildGreedyShortPlan` | Hằng số + marker |
| **Human Calibration v4.8** | `human_logic.py`: `cp_to_win_prob`, `compute_effective_maia_elo`, `create_game_session_profile`, `evaluate_stockfish_veto_v48`, `run_human_likeness_benchmark_v48` | `src/engine/humanMimicry.ts`: mirror 1-1 | 18 hằng số + 20-game bench `maxErr=0.00e+0` |
| **Bộ xuất Python Suite** | Các file `.py` & `build.bat` gốc | `src/engine/pythonSuiteGenerator.ts` | `ast.parse` cho toàn bộ file `.py` sinh ra |
