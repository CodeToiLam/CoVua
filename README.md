# Shiro

## 1. Giới thiệu ngắn
Shiro là ứng dụng cờ vua kết hợp giao diện Web (React, Vite, Express) và công cụ Desktop (Python, PyQt6). Hệ thống sử dụng chung các hằng số, bộ sinh số giả ngẫu nhiên, thuật toán phân tích thế cờ và máy trạng thái Avatar giữa Python và TypeScript, được kiểm định tự động qua `scripts/verify_parity.mjs`.

## 2. Tính năng chính
- **HumanThinkClock v4.6 + Closed-Loop Kaladin Self-Calibration**: Tính thời gian nghĩ theo phân phối Log-Normal bằng PRNG tất định (`hash_seed_uint32` FNV-1a + `mulberry32` + `Box-Muller`), mặc định đồng hồ `180s + 2s` khi không bấm giờ, `Snap-Move` chặt (`450ms–950ms` chỉ khi 1 nước hợp lệ hoặc ăn lại quân rõ ràng), khai cuộc tự nhiên (`0.9s–1.7s` nước 1, `1.2s–3.2s` book), trung cuộc trung vị `2.5s–6.5s`, Critical Deep Tank `7.0s–14.0s`, Time-Scramble (`< 15000ms`), và thực thi chờ đủ thời gian thực tế (`wait_ms = max(0, target - elapsed_engine_ms)`). Khi chỉ số Kaladin của chính Shiro phát hiện nhịp phẳng (`flatTimingScore > 0.45`) hoặc cụm nhịp cơ học (`cadenceClusterRatio > 0.50`), bộ đếm tự tăng `sigma` và cộng vi nhiễu tất định qua draw `uKaladin = rng()` (luôn tắt dưới ngưỡng Time-Scramble `< 15000ms` và trên `SNAP_MOVE`/nước đầu).
- **Kiến trúc Desktop tách module & ổn định đa luồng**: `chess_assistant.py` đã tách 4 module chuyên biệt (`config_store.py` ghi JSON nguyên tử + `RLock` + cache `mtime`, `overlay_widgets.py` thuần UI-thread, `auto_player.py` điều khiển chuột Win32, `engine_core.py` Stockfish/Maia3/HybridReranker/ChessBrain) kèm re-export tương thích ngược 100%, khóa refcount `_auto_moving_guard()`, khóa `_bump_analysis_version()` và gắn `move_meta` trực tiếp trên `AnalysisResult`.
- **Fair-Play & Human-Likeness Monitor (Irwin + Kaladin + Synergy)**: Bộ chấm điểm nghi vấn/giống người tăng dần `O(1)` kèm chỉ số tương tác chéo `irwinKaladinSynergyScore` và vòng tự điều chỉnh `computeUnifiedSelfModulation()`, đối chiếu 1:1 giữa `src/engine/fairPlayMonitor.ts` (`BrainSuitePanel.tsx`) và `fair_play_monitor.py` (`LogDrawerWindow` Fluent Dark Zinc). Phía Desktop chỉ ghi nhận nước của bot **sau khi xác nhận nước đi trên bàn cờ (`moved_ok`)** theo thời gian thực tế, và đánh dấu mốc bắt đầu lượt đối thủ ngay khi bot hoàn tất kéo quân.
- **Overlay Chess.com Review tối giản & mũi tên chuột phải `!!`/`!`**: `BoardCanvasOverlay` chỉ vẽ mũi tên nước đi tốt nhất (`best_move`) và huy hiệu tròn kiểu Chess.com Review (`opp_sym` / `best_sym`), không vẽ mũi tên phụ/chuỗi PV rác; thao tác vẽ mũi tên chuột phải thật trên Chess.com chỉ kích hoạt cho nước `!!` hoặc `!` khi đồng hồ `>= 45s`, và dưới `15s` Shiro đánh ngay lập tức (`rw = 0.0`, `time_scramble_instant`).
- **Ưu tiên Local AI (`qwen3.5:4b`) & thoại tự nhiên**: Warm-up KV-cache trong VRAM (~`0.2–0.6s`/lượt trên RTX 4080), `LOCAL_LLM_STREAM_TOKEN_CEILING = 960`, cắt dần từng dòng cũ trong `[RECENT_LINES_DO_NOT_REPEAT]` thay vì xóa cả khối, kiểm trùng vòng 20 câu lưu đĩa, retry Local 1 lần thay vì vứt bỏ về câu mẫu offline. Thoại thường (`quiet`) hiển thị chữ trắng sạch (tối đa 1 `[accent]` SAN), hiệu ứng Katana ZERO mạnh chỉ dành cho tình huống cao trào (`blunder`, `check`, `mate`, `OVERDRIVE_HYPE`, `YANDERE_BERSERK`). Thanh `RESPOND` đang được ẩn tạm; nút `Auto` (`cmb_tc`) rộng `128×28` đếm ngược trực tiếp theo `virtual_secs_left`; PGN & kết quả cuối ván đã bỏ toàn bộ emote/emoji.
- **Weakness & Grudge Puzzles v5**: Phân loại 6 nhãn điểm yếu chiến thuật không dùng LLM (`HUNG_PIECE`, `MISSED_FORK_OR_PIN`, `BACK_RANK_WEAKNESS`, `GREEDY_PAWN_GRAB`, `KING_SAFETY_COLLAPSE`, `TIME_SCRAMBLE_BLUNDER`) khi người chơi sụt `>= 180cp` từ thế cờ `[-250, +400] cp`; lưu SQLite `memory.db` (WAL, tự migrate lên `user_version = 5`, LRU 120), ôn tập theo chu kỳ Ebbinghaus (`1 -> 3 -> 7 -> 14 ngày`), ưu tiên khai thác điểm yếu và truyền `weakness_motif_tag` / `best_fix_move` vào prompt LLM.
- **Avatar Shiro Dual-Mode (Web & PyQt6)**: Máy trạng thái `ShiroAvatarDirector` kèm `resolveDynamicAvatarState()` đổi biểu cảm theo ngữ cảnh thực tế (thắng/thua/hòa, chiếu, cạn giờ, blunder, đang nghĩ, ưu thế/thất thế), ưu tiên 14 clip `.webp` động nền trong suốt đã tạo sẵn tại `public/assets/shiro_clips/` (~11.9–22.0 KB/clip, tổng 213.4 KB) và fallback mượt sang 12 sticker PNG / 12 chân dung SVG DiceBear Lorelei dùng chung tại `public/assets/shiro_portraits/` (kèm tùy chọn tải ảnh/clip riêng). Trên PyQt6 dùng `QMovie(CacheMode.CacheAll)` và `QSvgRenderer`/`QPixmap` cache để đạt 0% CPU idle.
- **Giao diện Dark Zinc 3 vùng & Overlay 1:1**: Thanh Icon Rail `52px` bên trái, bàn cờ rộng kèm Eval Bar mảnh `12px`, panel phải `360px` gọn gàng theo `shared_overlay_ui_spec.json` (`#09090b`, `#121215`, `#18181b`, `#27272a`, nhấn `#6366f1`, `#ef4444` khi `YANDERE_BERSERK`), đồng bộ giữa `DesktopOverlayLivePreview` trên Web và Fluent Dark Zinc PyQt6 trên Windows.
- **Hội thoại Katana ZERO mượt & Shiro Natural Commentary v4.7**: Mặc định tiếng Anh (`chatLang = 'en'`), kho thoại sạch một nguồn duy nhất `shared_shiro_dialogue_bank_v47.json` (`DIALOGUE_SCHEMA_VERSION = 4.7.0`), `ShiroCommentaryDirector` có Silence Budget `3–5 ply`, 3 tầng cảm xúc (`CASUAL_PRO`, `SPICY_REACT`, `OVERDRIVE_HYPE` tối đa `2`/ván), 6 ví dụ few-shot cho AI cục bộ (`qwen3.5:4b`), hiệu ứng tinh tế theo từng từ/ký tự và bộ lọc `sanitizeLocalAiDialogue` an toàn khi stream.
- **Lichess Bot Gate & Hybrid LLM**: Tích hợp Lichess Bot API (`shiro_lichess_gate.py`, hỗ trợ `--uci`, giữ 4 chốt chống AFK và lọc sạch tag Katana trên chat công khai); kết nối ưu tiên Ollama cục bộ, failover sang NVIDIA NIM hoặc chế độ Offline.
- **Tương thích cấu hình cũ**: Giữ nguyên các khóa `personal_elo`, `personal_style_mode`, `ELO_PRESETS = ["PERSONAL", "BOT"]`, `chess_overlay_config.json`, `memory.db`.

## 3. Yêu cầu môi trường
- **Web / Kiểm định parity**: Node.js, npm. Các gói chính trong `package.json`: `react` `^19.0.1`, `vite` `^8.3.0`, `express` `^4.21.2`, `chess.js` `^1.4.0`, `tailwindcss` `^4.3.3`, `tsx` `^4.21.0`, `typescript` `^7.0.2`.
- **Desktop (Python)**: Python 3.x kèm các phụ thuộc được ghim tương thích trong `requirements.txt` (`PyQt6`, `PyQt6-Qt6`, `chess`, `numpy`, `opencv-python`, `mss`, `Pillow`, `requests`, `httpx`, `pyinstaller`; các gói `torch` / `huggingface-hub` cho Maia3 được tách chú thích tùy chọn để giữ nhẹ `ChessAssistant.exe`).
- **Engine cờ vua cục bộ**: `stockfish-windows-x86-64-universal.exe` và thư mục model `UofTCSSLab__Maia3-79M` (hoặc `UofTCSSLab__Maia3-23M`) đặt cùng thư mục hoặc trong `maia3_models\`.
- **Biến môi trường (`.env.example`)**: `NVIDIA_API_KEY`, `NVIDIA_NIM_MODEL`, `GEMINI_API_KEY`, `SHIRO_LLM_PROVIDER`, `SHIRO_LOCAL_LLM_URL`, `SHIRO_LOCAL_LLM_MODEL` (tất cả đều để trống mặc định; token Lichess dùng biến `LICHESS_BOT_TOKEN`).
- **Tệp animation `.webp`**: Đã tạo sẵn 14 clip `.webp` động nền trong suốt (`160x160`, ~11.9–22.0 KB/clip, tổng 213.4 KB) tại `public/assets/shiro_clips/` bằng `scripts/generate_shiro_webp_clips.py` (tái tạo bất cứ lúc nào từ `public/assets/shiro_portraits/*.svg`).

## 4. Cài đặt
- **Web**:
  ```bash
  npm install
  ```
- **Desktop Python**:
  ```bash
  pip install -r requirements.txt
  ```
- **Tái tạo bộ 14 clip `.webp` động (tùy chọn)**:
  ```bash
  python scripts/generate_shiro_webp_clips.py
  ```
- **Đóng gói file chạy Windows (`ChessAssistant.exe`)**: Chạy `build.bat` (tự động kiểm tra Stockfish, Maia3, `fair_play_monitor.py`, tạo `phantom_chess.ico`, đóng gói `shiro_avatar_director`, `fair_play_monitor`, thư mục `public\assets\shiro_clips`, `public\assets\shiro_stickers`, `public\assets\shiro_portraits` và dò plugin `qwebp.dll` / `qsvg.dll` của PyQt6).

## 5. Cách chạy
- **Chạy Web (dev server kèm Express + Vite)**:
  ```bash
  npm run dev
  ```
- **Build & chạy bản production Web**:
  ```bash
  npm run build
  npm start
  ```
- **Kiểm tra kiểu TypeScript & kiểm định Parity**:
  ```bash
  npm run lint
  node scripts/verify_parity.mjs
  ```
- **Chạy unit tests TypeScript & Python**:
  ```bash
  npx tsx --test src/engine/*.test.ts
  python -m py_compile config_store.py overlay_widgets.py auto_player.py engine_core.py chess_assistant.py human_logic.py fair_play_monitor.py shiro_facets_plan.py shiro_lichess_gate.py shiro_nim_client.py shiro_neural_core.py shiro_avatar_director.py shiro_commentary_director.py local_upgrade_bridge.py generate_phantom_icon.py
  python -m unittest discover -s tests -p "test_*.py" -v
  ```
- **Chạy ứng dụng Desktop**:
  ```bash
  python chess_assistant.py
  ```

## 6. Cấu trúc thư mục
```text
.
├── .env.example                 # Mẫu biến môi trường (không chứa khóa bí mật)
├── CODE_MAP.md                  # Bản đồ dòng và đối chiếu Parity Python <-> TS
├── auto_player.py               # Thực thi chuột Win32 SendInput (HumanAutoPlayer)
├── build.bat                    # Script PyInstaller đóng gói Windows (kèm qwebp/qsvg)
├── chess_assistant.py           # Bộ điều phối Desktop PyQt6 ("Shiro", Vision, Memory v5, UI Shell)
├── chess_overlay_config.json    # Tệp cấu hình lưu trữ cục bộ
├── config_store.py              # Đọc/ghi JSON nguyên tử (RLock + mtime cache + log_suppressed)
├── engine_core.py               # StockfishCore, MaiaPolicy, HybridReranker, HumanMoveSelector, ChessBrain
├── fair_play_monitor.py         # Engine chấm điểm Fair-Play (Irwin + Kaladin + Synergy) 1:1 với TS
├── generate_phantom_icon.py     # Trình tạo icon Windows đa độ phân giải
├── human_logic.py               # Lõi giả lập người thật, HumanThinkClock (+ Kaladin feedback), Motif Classifier
├── index.html                   # HTML entry point ("Shiro")
├── local_upgrade_bridge.py      # Điều khiển chuột WindMouse/Emote, mũi tên !! / ! & khóa an toàn 4 lớp
├── metadata.json                # Siêu dữ liệu ứng dụng ("Shiro")
├── overlay_widgets.py           # Widget thuần UI-thread (BoardCanvasOverlay, KatanaZeroDialogueWidget, RespondBar)
├── package.json                 # Phụ thuộc và script npm
├── requirements.txt             # Phụ thuộc Python & PyInstaller ghim tương thích
├── server.ts                    # Máy chủ Express tích hợp Vite middleware
├── shared_overlay_ui_spec.json  # Thông số giao diện Dark Zinc & Overlay dùng chung Web <-> PyQt6
├── shared_shiro_dialogue_bank_v47.json # Kho thoại sạch v4.7 dùng chung Web <-> Python
├── shiro_avatar_director.py     # Máy trạng thái Avatar 14 clip WebP (pure stdlib)
├── shiro_commentary_director.py # Điều phối thoại tự nhiên v4.7 (Silence Budget & 3 tiers)
├── shiro_facets_plan.py         # Facets, Short-Horizon Plan, SQLite v4/v5 & Grudge Puzzles
├── shiro_lichess_gate.py        # Cổng Lichess Bot API (ND-JSON, UCI, 4 chốt AFK)
├── shiro_neural_core.py         # Vi mạch thần kinh lai 24 nơ-ron (LTC + LIF + Oja)
├── shiro_nim_client.py          # Cổng Ollama / NVIDIA NIM failover & offline
├── public/
│   ├── assets/shiro_clips/      # 14 clip .webp động trong suốt (~11.9–22.0 KB/clip)
│   ├── assets/shiro_portraits/  # 12 chân dung SVG DiceBear Lorelei dùng chung Web & PyQt6
│   └── assets/shiro_stickers/   # 12 sticker biểu cảm PNG 512px nền trong suốt
├── scripts/
│   ├── generate_shiro_portraits.mjs # Sinh 12 SVG DiceBear Lorelei nhất quán
│   ├── generate_shiro_webp_clips.py # Sinh 14 clip .webp động nhẹ từ SVG portraits
│   └── verify_parity.mjs        # Kiểm định hằng số, số học & AST Python <-> TS
├── src/
│   ├── App.tsx                  # Thành phần gốc Web (bố cục Dark Zinc 3 vùng + Icon Rail)
│   ├── index.css                # Tailwind v4 Dark Zinc & hiệu ứng Katana ZERO tinh tế
│   ├── components/
│   │   ├── board/               # ChessBoardView, GameSidebar, ShiroCoachBubble, ShiroLayeredAvatar, HumiliationPanel
│   │   ├── modals/              # GameModals (Grudge Puzzle), LocalExportModal, SettingsDrawer
│   │   └── tabs/                # CommandHubDock, DesktopOverlayLivePreview, GlassOverlayWorkspace, GateApiPanel, BrainSuitePanel
│   ├── engine/                  # Các module TypeScript đồng bộ 1-1 với Python + overlayUiSpec.ts + *.test.ts
│   └── utils/soundFx.ts         # Hiệu ứng âm thanh Web Audio & voice blip
└── tests/                       # Bộ unit test Python (unittest)
```
