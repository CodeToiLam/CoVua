# CODE_MAP — Shiro

Bản đồ điều hướng nhanh cho toàn bộ mã nguồn **Shiro** (Web React/TypeScript ↔ Python Desktop PyQt6 ↔ SQLite `memory.db` v5 ↔ Lichess Gate & Ollama/NIM). Mọi khoảng dòng được trích từ AST thực tế sau đợt nâng cấp **Shiro v4.7**.

## 1. Sơ đồ kiến trúc & luồng dữ liệu

```text
+------------------------------------------------------------------------------+
|                              SHIRO WEB (React/TS)                            |
|  index.html -> src/App.tsx (3-Zone Icon Rail: Board / Overlay / Gate / Brain)|
|   ├─ src/components/board/ShiroCoachBubble.tsx + ShiroLayeredAvatar.tsx      |
|   │   └─ 14 WebP Clips / 12 DiceBear Lorelei SVGs (public/assets/shiro_*)   |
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
|                       SHIRO DESKTOP (Python / PyQt6)                         |
|  chess_assistant.py (11,811 dòng, đọc shared_overlay_ui_spec.json)           |
|   ├─ Vision: BrowserChessDetector -> BoardVision (template + Hungarian)      |
|   ├─ Engine: StockfishCore + MaiaPolicy + HybridReranker + HumanMoveSelector |
|   ├─ Memory: AdaptiveMemory (SQLite WAL, memory.db user_version = 5)         |
|   │          ├─ v0..v3: mistake_memory (LRU 500), game_history, neural_state |
|   │          ├─ v4: player_relationships, episodic_memories (LRU 80/100)     |
|   │          └─ v5: weakness_puzzles (LRU 120) + weakness_profile_json       |
|   ├─ UI: GlassFrameWindow ("Shiro") + LogDrawerWindow ("Shiro")              |
|   │      + ShiroAvatarWidget (QMovie CacheAll WebP + DiceBear QSvgRenderer)  |
|   └─ Worker: AssistantController -> HumanAutoPlayer / local_upgrade_bridge   |
+---------------------+--------------------------------+-----------------------+
                      |                                |
        +-------------v-------------+    +-------------v-------------+
        |  Local AI / Cloud NIM     |    |    Lichess Bot Gate       |
        |  shiro_nim_client.py      |    |    shiro_lichess_gate.py  |
        |  Ollama (250ms probe)     |    |    ND-JSON / --uci        |
        |  -> NIM failover (3m CB)  |    |    4 chốt AFK + strip tag |
        |  -> Offline ShuffleBag    |    |    nước đầu < 2.0s        |
        +---------------------------+    +---------------------------+
```

## 2. Chỉ mục chi tiết theo khoảng dòng (Line-Range Index)

### `chess_assistant.py` (11,811 dòng)

| Thành phần | Dòng | Vai trò |
|---|---:|---|
| `cleanup_orphaned_mei_temp` | 110–126 | Dọn thư mục tạm PyInstaller `_MEIxxxxxx` |
| `load_config` / `save_config` | 129–161 | Đọc/ghi `chess_overlay_config.json` (giữ khóa `personal_elo`, `personal_style_mode`) |
| `find_stockfish` | 164–192 | Tự dò Stockfish cục bộ |
| `exclude_window_from_capture`, `set_window_click_through`, `get_physical_window_rect` | 195–242 | Tiện ích Win32 cho Overlay xuyên chuột & chống tự bắt hình |
| `BrowserChessDetector` | 270–421 | Phát hiện vùng bàn cờ trình duyệt |
| `AdaptiveMemory` | 424–1557 | SQLite WAL `memory.db`, tự migrate `v0..v4 -> user_version = 5`, `weakness_puzzles` LRU 120 |
| `AnalysisResult` / `ChessUtils` | 1589–1897 | Kết quả phân tích & tiện ích cờ vua |
| `StockfishCore` | 1903–2101 | Wrapper UCI Stockfish MultiPV |
| `_install_builtin_hf_hub_shim` | 2107–2191 | Shim nạp model Maia3 offline |
| `MaiaPolicy` | 2368–2685 | Suy luận phân phối người thật Maia3-79M / 23M |
| `HybridReranker` | 2692–2830 | Pha trộn điểm Stockfish & xác suất Maia |
| `HumanMoveSelector` | 2839–3686 | Chọn nước giống người, kết hợp `HumanLogicEngine` |
| `ChessBrain` | 3692–4120 | Điều phối Stockfish + Maia + Memory |
| `VisionObservation` / `_hungarian_min_cost` | 4125–4174 | Khớp quân bằng thuật toán Hungarian |
| `HumanAutoPlayer` | 4195–4685 | Thực thi chuột tự động + cầu nối `local_upgrade_bridge` |
| `solve_piece_types` / `BoardVision` | 4689–6344 | Nhận diện 64 ô bằng template & kiểm tra logic |
| `_format_mode_label`, `_set_style_if_changed`, `_set_text_if_changed`, `_load_shared_overlay_ui_spec` | 6347–6420 | Chống re-render thừa Qt + đồng bộ Dark Zinc từ `shared_overlay_ui_spec.json` |
| `LichessMiniBoardWidget` | 6423–6491 | Bàn cờ thu nhỏ Live Spectator |
| `ShiroAvatarWidget` | 6494–6698 | Dual-mode `QMovie(CacheAll)` `.webp` alpha + DiceBear Lorelei SVG (`QSvgRenderer`/`QPixmap`) |
| `LogDrawerWindow` | 6699–7865 | Cửa sổ `"Shiro"` Fluent Dark Zinc (`shared_overlay_ui_spec.json`) |
| `BoardCanvasOverlay` | 7868–8205 | Lớp vẽ mũi tên ý định trong suốt lên bàn cờ (nét `7px`) |
| `GlassFrameWindow` | 8207–8780 | Khung kính chính `"Shiro"` Fluent Dark Zinc đính kèm bàn cờ |
| `AssistantController` | 8723–11409 | Bộ điều phối luồng Vision / Brain / AutoPlayer / Lichess / Shiro |
| `_LocalOllamaLifecycle` | 11412–11554 | Quản lý vòng đời tiến trình Ollama cục bộ |

### `human_logic.py` (4,657 dòng)

| Thành phần | Dòng | Vai trò |
|---|---:|---|
| `_clamp`, `_soft_bound`, `BotPersona`, `PersonalStyleProfile` | 55–132 | Hằng số, kẹp biên & hồ sơ tính cách |
| `_build_gambit_book`, `_build_gambit_pivot_book`, `should_salty_pivot_opening`, `is_queen_trade_move`, `score_gambit_king_hunt_bias` | 135–406 | 4 tủ gambit cố định & đổi vị khi rén |
| `PersonalPGNProfiler`, `lookup_polyglot_book_moves` | 410–818 | Đọc PGN cá nhân & Polyglot book |
| `_is_square_threatened`, `_see_capture_gain`, `_leaves_piece_hanging`, `_is_true_sacrifice`, `_expected_points` | 821–933 | Phân tích chiến thuật zero-LLM |
| `ArmCommand`, `HumanDecision`, `HumanLogicEngine` | 937–2828 | Lõi giả lập hành vi, tempo, chọn nước đi |
| `BulletPremoveStep`, `BulletPredictionPlanner` | 2832–3128 | Dự đoán premove cho cờ Bullet |
| `normalize_fen_key`, `detect_cognitive_phase`, `classify_mistake_motif`, `ebbinghaus_retention`, `compute_opponent_exploit_bias`, `update_adaptive_gambit_weight`, `build_milestone_tag`, `classify_muscle_memory` | 3136–3429 | Bộ nhớ lỗi Ebbinghaus & khai thác điểm yếu |
| `select_shiro_flavor_move`, `compute_shiro_tempo_override`, `select_human_fix_move`, `compute_accuracy_ceiling_temp_bump`, `compute_attention_fatigue_cost`, `select_worst_mistakes` | 3455–3782 | Bộ chọn nước theo cảm xúc & giới hạn độ chính xác |
| `SoulState`, `SoulEngine` | 3786–4218 | Tâm trạng `tilt / confidence / fatigue` & thoại theo cooldown |
| `_u32`, `_imul32`, `normalize_fen_for_seed`, `compute_clock_bucket`, `hash_seed_uint32`, `mulberry32`, `box_muller_normal`, `compute_normalized_entropy`, `compute_human_think_clock_v46` | 4269–4494 | **HumanThinkClock v4.6** (PRNG tất định + Log-Normal 4 tầng + Time-Scramble) |
| `should_capture_weakness_puzzle`, `TacticalMotifClassifier`, `compute_weakness_exploit_bias_v46` | 4497–4655 | **Weakness & Grudge Puzzles v5** (6 nhãn điểm yếu + exploit bias) |

### Các module Python khác

| File (Số dòng) | Hàm / Class trọng yếu (Khoảng dòng) |
|---|---|
| `shiro_facets_plan.py` (2,139) | `FacetController` (300–450), `build_greedy_short_plan` (527–594), `evaluate_plan_continuity` (597–657), `translate_if_line_en` (672–694), `build_post_game_mini_review` (905–982), `ensure_relational_schema_v4` (1295–1328), `db_record_episodic_memory` (1539–1594), `pick_grudge_roast_line` (1892–1899), `compute_ebbinghaus_next_due` (1902–1913), `ensure_relational_schema_v5` (1916–1935), `db_get_weakness_profile` (1949–1962), `db_record_weakness_puzzle` (1965–2043), `db_list_due_weakness_puzzles` (2046–2080), `db_grade_weakness_puzzle` (2083–2135) |
| `shiro_lichess_gate.py` (2,194) | `sanitize_lichess_chat` (168–189), `filter_online_bots` (352–436), `compute_talk_then_move_wait` (487–516), `ensure_legal_move_uci` (519–561), `LichessChatRateLimiter` (592–609), `LichessHttpClient` (670–877), `upgrade_bot_account` (880–905), `ShiroLichessGate` (908–2008), `ShiroLichessHomemade` (2011–2063), `handle_uci_command` (2066–2132), `run_uci_loop` (2135–2151) |
| `shiro_nim_client.py` (2,487) | `ShuffleBag` (218–237), `strip_thinking_blocks` (341–350), `detect_sweet_trap` (375–395), `classify_fading_memory` (398–436), `extract_caissa_lite_fact` (478–601), `NimModelCircuitBreaker` (644–725), `build_offline_shiro_reply` (1084–1239), `ShiroQuotaGuard` (1242–1286), `build_shiro_payload` (1374–1579), `_NimKeepAliveClient` (1663–1815), `stream_shiro_thought` (1828–2084), `probe_local_llm` (2146–2217), `stream_local_llm_thought` (2238–2398), `stream_hybrid_shiro_thought` (2401–2478) |
| `shiro_neural_core.py` (430) | `build_sensory_vector` (123–146), `ShiroNeuralCore` (149–430) |
| `shiro_avatar_director.py` (241) | `normalize_avatar_facet` (68–70), `compute_blink_interval_ms` (73–77), `detect_fx_from_text` (80–86), `resolve_reaction_clip_id` (89–108), `resolve_mouth_shape` (111–124), `ShiroAvatarDirector` (140–241) |
| `shiro_commentary_director.py` (373) | `DIALOGUE_SCHEMA_VERSION` (`4.7.0`), `ShiroCommentaryDirector` (108–340), `compute_silence_cooldown_ply` (44–47), `find_banned_dialogue_terms` (50–52), `build_v47_system_prompt` (343–372) |
| `local_upgrade_bridge.py` (1,521) | `verify_vision_sanity` (88–155), `PanicKillSwitchMonitor` (158–261), `find_chat_input_box` (684–714), `execute_arm_command` (943–1052), `sketch_intent_arrows` (1061–1154), `install_ballistic_mouse_upgrade` (1158–1367), `find_stockfish_universal` (1411–1443), `resolve_local_maia3_dir` (1446–1474) |
| `generate_phantom_icon.py` (220) | `_sample_phantom_crest` (58–142), `generate_phantom_ico` (194–214) |

### Frontend Web (`src/App.tsx`, Components & `src/engine/*`)

| File (Số dòng) | Điểm neo chính (Dòng) |
|---|---|
| `src/App.tsx` (4,002) | `App`, bố cục 3 vùng Dark Zinc (`52px` Icon Rail + Board + `360px` Right Panel), English default `chatLang = 'en'` |
| `src/components/board/ShiroLayeredAvatar.tsx` | Dual-mode 14 WebP Alpha Clips + 12 DiceBear Lorelei SVGs (`public/assets/shiro_portraits/`) + upload ảnh tùy chỉnh |
| `src/components/board/ShiroCoachBubble.tsx` (510) | Bóng thoại Katana ZERO mượt (per-word `[shake]`, `[wave]`, `[glitch]`, `[whisper]`, `[accent]`), `sfx_blip`, hỗ trợ streaming AI cục bộ |
| `src/components/board/ChessBoardView.tsx` (411) | Bàn cờ tương tác + thanh Eval Bar mảnh `12px` chuẩn Dark Zinc |
| `src/components/board/GameSidebar.tsx` (247) | Cột phải cố định `360px` gồm 3 khối gọn gàng (`#121215`/`#18181b`/`#27272a`) |
| `src/components/modals/GameModals.tsx` | `Post-Game Mini Review` & nút **Sửa sai cùng Shiro (Grudge Puzzle)** |
| `src/components/modals/SettingsDrawer.tsx` (285) | Ngăn kéo Settings Dark Zinc chứa các thanh trượt chuyên sâu |
| `src/components/tabs/CommandHubDock.tsx` (223) | Thanh Icon Rail dọc `52px` (desktop) & top bar 4 tab (mobile) |
| `src/components/tabs/DesktopOverlayLivePreview.tsx` (424) | Bản xem trước Desktop Windows 11 1:1 dùng `SHARED_OVERLAY_UI_SPEC`, slider độ mờ, facet/scenario tester & xuất patch JSON |
| `src/components/tabs/GlassOverlayWorkspace.tsx` (954) | Không gian Overlay (`1:1 Preview` mặc định / `Live ROI & Logs`) |
| `src/components/tabs/BrainSuitePanel.tsx` | Bảng Brain, Soul, Neural Core & xuất bộ mã Python |
| `src/components/tabs/GateApiPanel.tsx` | Cấu hình Lichess Gate & API |
| `src/engine/overlayUiSpec.ts` (63) | Kiểu mạnh `SHARED_OVERLAY_UI_SPEC` & `buildOverlayConfigPatch` đọc từ `shared_overlay_ui_spec.json` |
| `src/engine/shiroDialogueTags.ts` (272) | Bộ phân tích tag Katana ZERO + `sanitizeLocalAiDialogue` (lọc bracket dở khi streaming Ollama) |
| `src/engine/shiroDialogueTags.test.ts` (127) | Unit tests tag Katana ZERO, streaming safety & nhịp dấu câu |
| `src/engine/humanMimicry.ts` | `HumanMimicrySession`, `hashSeedUint32`, `mulberry32`, `boxMullerNormal`, `computeNormalizedEntropy`, `computeHumanThinkClockV46`, `computeWeaknessExploitBiasV46` |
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

## 3. Bảng đối chiếu Parity 1-1 (Python ↔ TypeScript)

| Tính năng | Python | TypeScript | Kiểm định `verify_parity.mjs` |
|---|---|---|---|
| **HumanThinkClock v4.6** | `human_logic.py`: `hash_seed_uint32`, `mulberry32`, `box_muller_normal`, `compute_human_think_clock_v46` | `src/engine/humanMimicry.ts`: `hashSeedUint32`, `mulberry32`, `boxMullerNormal`, `computeHumanThinkClockV46` | Hằng số + thực thi chéo `maxErr=0.00e+0` |
| **Weakness Motif Classifier (6 nhãn)** | `human_logic.py`: `TacticalMotifClassifier` | `src/engine/chessCore.ts`: `TacticalMotifClassifier` | Hằng số `WEAKNESS_*` + unit test đối xứng |
| **Grudge Puzzles v5 & Ebbinghaus** | `shiro_facets_plan.py`: `ensure_relational_schema_v5`, `db_*_weakness_puzzle*` | `src/engine/shiroRelationalMemory.ts`: `recordWeaknessPuzzle`, `listDueWeaknessPuzzles`, `gradeWeaknessPuzzle` | Marker schema `user_version = 5`, LRU 120 |
| **Vi mạch 24 nơ-ron LTC + LIF** | `shiro_neural_core.py`: `ShiroNeuralCore` | `src/engine/shiroNeuralCore.ts`: `ShiroNeuralCore` | Thực thi chéo `maxErr=0.00e+0` |
| **Avatar VTuber 14 WebP + Fallback** | `shiro_avatar_director.py`: `ShiroAvatarDirector`, `compute_blink_interval_ms` | `src/engine/shiroAvatarDirector.ts`: `ShiroAvatarDirector`, `computeBlinkIntervalMs` | 14 clips + chuyển trạng thái + blink `maxErr=0.00e+0` |
| **Natural Commentary v4.7** | `shiro_commentary_director.py`: `ShiroCommentaryDirector`, `build_v47_system_prompt` | `src/engine/shiroCommentaryDirector.ts`: `ShiroCommentaryDirector`, `buildV47SystemPrompt` | Bank `shared_shiro_dialogue_bank_v47.json` + thực thi chéo `maxErr=0.00e+0` |
| **LLM Payload & Prompt Grounding** | `shiro_nim_client.py`: `build_shiro_payload` (`weakness_motif_tag`, `best_fix_move`, `commentary_tier`, `use_few_shot_v47`) | `src/engine/shiroTalkEngine.ts`: `buildShiroNimPayload` | Hằng số + marker grounding |
| **4 Facets & Short-Horizon Plan** | `shiro_facets_plan.py`: `FacetController`, `build_greedy_short_plan` | `src/engine/shiroFacetsPlan.ts`: `FacetController`, `buildGreedyShortPlan` | Hằng số + marker |
| **Bộ xuất Python Suite** | Các file `.py` & `build.bat` gốc | `src/engine/pythonSuiteGenerator.ts` | `ast.parse` cho toàn bộ file `.py` sinh ra |
