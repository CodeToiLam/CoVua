# Phantom Chess — Shiro von Muzio v4.2 (Bubble Coach + 24N LTC/LIF + 4 Facets + Official Lichess Bot Gate)

Dự án gồm **2 phần song song** tuân thủ **Single Source of Truth** (`src/engine/pythonSuiteGenerator.ts` nạp trực tiếp mã nguồn thật từ repo, `src/engine/shiroTauntBanks.ts` dùng chung toàn bộ bank thoại):

1. **Ứng dụng Web (React + Vite + Express `server.ts`)** — giao diện 2-trong-1: **Khung Overlay Kính + Auto-Click (SigmaDrift)** và **Đấu Trường Giả Lập (Arena)** tích hợp **Brain–Soul–Arm**, **Vi mạch 24 nơ-ron lai (MIT LTC ODE + LIF + Oja)**, **4 Mặt nạ tâm lý & Kế hoạch ngắn hạn ≤3 ply**, **Chess.com Bubble Style + Huy hiệu `!! / ! / ? / ??` + Post-Game Mini Review**, **Khóa An Toàn 4 Lớp**, và **Kurogane Shiro AI Chat (mặc định Tiếng Anh `EN`, giữ nguyên backup `VI`, `voice_enabled=False`, NVIDIA NIM `qwen/qwen4-35b-a3b` + fallback Offline)**.
2. **Trợ lý Desktop Windows (Python + PyQt6)** — `chess_assistant.py` đóng gói thành **`ChessAssistant.exe`**, dùng **Stockfish Universal**, **Maia3-79M** offline, tab **`💬 Shiro`**, **Cổng Lichess Bot chính thức (`shiro_lichess_gate.py`)** kèm **4 chốt chống AFK**, **Auto-Matchmaking (chỉ thách đấu `BOT`)**, **Đài Quan Sát Trực Tiếp (`Live Spectator Mirror`)** và **nhận diện đầu hàng/hết giờ đa tín hiệu (`HSV+RGB` + vương miện kép + hộp thoại mờ)**.

> ⚠️ **Lưu ý phiên bản:** Các khóa cấu hình/tên file nội bộ (`personal_elo`, `personal_style_mode`, `personal.pgn`, `ELO_PRESETS = ["PERSONAL", "BOT"]`) được giữ nguyên để tương thích hoàn toàn với `chess_overlay_config.json` và `memory.db` cũ.

---

## 1. Cấu Trúc Thư Mục Dự Án

```text
CoVua/
├── chess_assistant.py                  # App Desktop PyQt6 (camera OpenCV, BoardVision nâng cấp
│                                       #   HSV+RGB/dual-badge/modal-overlay resign detection,
│                                       #   tab 💬 Shiro, Live Spectator Mirror, nút 🌐 Mở xem Lichess,
│                                       #   công tắc Lichess Bot Gate, Auto-Match BOT-only, memory.db WAL v3)
├── shiro_lichess_gate.py               # Cổng BOT Lichess chính thức (ND-JSON, User-Agent: ShiroBot/1.0,
│                                       #   4 chốt chống AFK, Auto-Matchmaking BOT-only, Homemade adapter, --uci)
├── shiro_facets_plan.py                # 4 Mặt nạ (TRICKSTER/COLD_PRODIGY/YANDERE_BERSERK/SLEEPY_DEREDERE)
│                                       #   + Short-Horizon Plan <=3 ply + Opportunity Override + If-Line EN
├── shiro_neural_core.py                # Vi mạch thần kinh lai 24 nơ-ron (8 Sensory → 12 LTC ODE → 4 LIF + Oja)
├── shiro_nim_client.py                 # Cloud Talk-Then-Move client (NVIDIA NIM qwen/qwen4-35b-a3b,
│                                       #   EN default / VI backup, ShuffleBag chống lặp, Caïssa-Lite grounding)
├── human_logic.py                      # Bộ lõi Brain-Soul-Arm + Maia3-79M + 4 thế tủ Gambit + PGN Profiler
├── local_upgrade_bridge.py             # Bridge Khóa An Toàn 4 Lớp + Arm behaviors + Ballistic Inertia
├── server.ts                           # Backend Express proxy cho bản Web (/api/shiro-chat SSE stream)
├── scripts/verify_parity.mjs           # Kiểm định parity hằng số TS <-> Python + ODE 24N (maxErr=0.00e+0) + AST
├── test_shiro_lichess_gate.py          # Unit test Lichess Gate, 4 chốt chống AFK, Auto-Match & BoardVision resign
├── test_shiro_facets_plan.py           # Unit test 4 Mặt nạ & Short-Horizon Plan
├── test_shiro_nim.py                   # Unit test Shiro NIM client, EN leak guard & Caïssa-Lite
├── test_v41_brain_soul_arm.py          # Unit test Brain–Soul–Arm, Safety Locks & WAL migration
├── build.bat                           # Script đóng gói PyInstaller (kèm đủ shiro_* hidden-import, bỏ torch/maia3)
├── generate_phantom_icon.py            # Tự sinh phantom_chess.ico (16..256px)
├── phantom_chess.ico                   # Icon ứng dụng
├── stockfish-windows-x86-64-universal.exe  # Engine Stockfish Universal
├── maia3_models/UofTCSSLab__Maia3-79M/ # Checkpoint Maia3-79M offline
├── chess_piece_templates_v2.npz        # Template quân cờ OpenCV (v2)
├── chess_overlay_config.json           # Config runtime (KHÔNG lưu API token vào repo)
├── memory.db                           # Bộ nhớ tự học SQLite (WAL, schema v3)
│
├── src/                                # Mã nguồn Web (React + TypeScript)
│   ├── main.tsx / App.tsx              # Bootstrap & điều phối 2-in-1, ESC/F12 kill-switch, Bubble & Mini Review
│   ├── components/
│   │   ├── ShiroCoachBubble.tsx        # Avatar biểu cảm + Speech Bubble có đuôi + Badge !! / ! / ? / ??
│   │   ├── GameModals.tsx              # Hộp thoại phong cấp & GameOver kèm Post-Game Mini Review
│   │   ├── GlassOverlayWorkspace.tsx   # Overlay kính, Live Spectator Mirror UI, 24N grid & Facet badge
│   │   ├── ChessBoardView.tsx          # Bàn cờ tương tác, mũi tên gợi ý, con trỏ SigmaDrift
│   │   ├── ChessPieces.tsx             # Bộ quân cờ SVG
│   │   ├── HumiliationPanel.tsx        # Bảng tâm trạng, phân tích & phản ứng (Đấu Trường)
│   │   ├── TitleScreen.tsx             # Màn hình thiết lập ván đấu & chọn chế độ 2-in-1
│   │   └── LocalExportModal.tsx        # Xuất 7 file Python/.bat trực tiếp từ repo gốc (Single Source of Truth)
│   └── engine/
│       ├── brainSoulArm.ts / .test.ts
│       ├── shiroAgency.ts / .test.ts
│       ├── shiroNeuralCore.ts / .test.ts
│       ├── shiroFacetsPlan.ts / .test.ts
│       ├── shiroCoachReactor.ts / .test.ts
│       ├── shiroTalkEngine.ts / .test.ts
│       ├── shiroTauntBanks.ts          # Ngân hàng thoại dùng chung (Single Source of Truth)
│       ├── pythonSuiteGenerator.ts     # Metadata & loader 7 file gốc
│       ├── chessCore.ts / humanMimicry.ts / humiliationEngine.ts / sigmaDriftCursor.ts
│       ├── bulletPredictor.ts / openingRepertoire.ts
│       └── chessEngine.test.ts
└── dist/                               # Bản build Web production (vite build)
```

---

## 2. Kiến Trúc Cốt Lõi v4.1 — Shiro von Muzio

### Bộ 4 thế tủ Gambit cố định (`GAMBIT_BOOK`)
- **Cầm Trắng (luôn mở `1.e4`):**
  1. **King's Gambit** (`1.e4 e5 2.f4` — ưu tiên biến **Muzio** thí Mã khi Yandere / tilt ≥ 7).
  2. **Smith-Morra Gambit** (chống `1...c5`: `2.d4 cxd4 3.c3`), kèm nhánh phụ khi bị ép Caro-Kann Fantasy/Hillbilly hoặc French Sharp.
- **Cầm Đen:**
  3. **Stafford Gambit** (chống `1.e4`: `1...e5 2.Nf3 Nf6 3.Nxe5 Nc6`; nếu Trắng né thì chuyển mượt sang **Rousseau `...f5`**).
  4. **Budapest Gambit** (chống `1.d4`: `1...Nf6 2.c4 e5`, kèm bẫy **Fajarowicz `...Ne4`**).
- **Salty Pivot (`GAMBIT_PIVOT_BOOK`):** chỉ đổi vị nhẹ ở nước 3–4 khi đang thua liên tiếp **và** bị `mistake_memory` phạt nặng ở đúng thế Gambit đó.

### Ba tầng Brain – Soul – Arm
- **Brain (Não bộ & Anti-Stockfish):**
  - `mistake_memory` (SQLite, LRU 500 bản ghi) lưu tối đa 1–2 lỗi đắt nhất mỗi ván (`ep_loss ≥ 0.08`) với đường cong quên **Ebbinghaus** (`exp(-Δgames / stability)`), tăng `stability` khi tái phạm.
  - Bộ lọc **Maia Top-K** (`select_human_fix_move`) tránh chọn nước máy siêu hiếm.
  - **Accuracy Ceiling** nới nhẹ temperature khi độ chính xác trung bình gần đây vượt ngưỡng (~89.5%).
  - **Attention Trade-off** tính chi phí mệt mỏi khi gồng né bẫy ở đầu/giữa ván.
  - **Gambit & King-Hunt Bias** (`score_gambit_king_hunt_bias` / `scoreGambitKingHuntBias`): thưởng thí tốt mở cột, chiếu Vua, áp sát Vua; phạt đổi Hậu cầu an khi bàn còn nhiều quân.
- **Soul (Tâm lý liên ván — `SoulEngine` / `mood_state`):**
  - 3 chỉ số bền vững xuyên ván: **Cay cú (`tilt`)**, **Tự tin (`confidence`)**, **Mệt mỏi (`fatigue`)**.
  - Trạng thái nổi bật: **Yandere Berserk** (`tilt ≥ 7`, máu chiến hơn) và **Autopilot** (`confidence ≥ 8`).
  - 3 nút tương tác nhanh: **Xoa đầu (`pat`)**, **Chọc quê (`tease`)**, **Xin hòa (`draw`)**.
- **Arm (Cánh tay — `ArmCommand`):**
  - Điều phối cử chỉ chuột theo trạng thái: `normal`, `post_blunder_shock`, `memory_double_take` (lướt qua nước xấu cũ rồi khựng lại), `tilted_flick`, `recapture_snap`, `calm_solid`.

### Khóa An Toàn 4 Lớp (`local_upgrade_bridge.py` + `chess_assistant.py`)
1. **Mặc định an toàn:** Auto-Click luôn **OFF** khi khởi động.
2. **Panic Kill-Switch (<10ms):** Nhấn **`ESC`**, **`F12`**, hoặc đưa chuột vào góc **`(0, 0)`** để ngắt Auto-Click lập tức.
3. **Human-Touch Drift & ROI Guard:** Tự ngắt khi người dùng giật chuột lệch `> 25px` hoặc click vượt ra ngoài vùng bàn cờ (`is_point_in_board_bbox`).
4. **Vision Sanity Guard:** Xác minh độ lệch nhận diện bàn cờ trước mỗi lần click (`verify_vision_sanity`).

### Cloud AI Chat — Kurogane Shiro (NVIDIA NIM) & Chess.com Bubble Style
- Dùng model **`qwen/qwen4-35b-a3b`** (`enable_thinking=False`, `reasoning_effort="none"`, `stream=True`) với cơ chế **Talk-Then-Move**.
- Mặc định **`chat_language = "en"`**, **`voice_enabled = False`**, vẫn giữ nguyên nhánh **`VI` backup**; trần payload EN siêu gọn **`< 220` tokens** kèm grounding **`[FACT]`** (Caïssa-Lite) & **`[IF-PLAN]`** (Short-Horizon Plan ≤3 ply).
- **4 Mặt nạ tâm lý (`shiro_facets_plan.py` / `shiroFacetsPlan.ts`):** `TRICKSTER`, `COLD_PRODIGY` (tự cắt sạch emoji/ký tự cute), `YANDERE_BERSERK`, `SLEEPY_DEREDERE`, khóa quán tính 4 nước (bypass ngay khi Yandere Spike).
- **Bong bóng thoại & Huy hiệu (`ShiroCoachBubble.tsx` / `shiroCoachReactor.ts`):** bắt 7 sự kiện (`en_passant`, `castling`, `promotion`, `gives_check`, `forced_move`, `enter_endgame`, `marathon_50_moves`) cùng badge `!! / ! / ? / ??` phản ứng `< 0.1s` (0 token) + cooldown chống nói liên mồm + **Post-Game Mini Review** cuối ván (Best Moment, Turning Point, lời hẹn tái đấu).
- **Bảo mật API Key:** đặt `NVIDIA_API_KEY` trong file **`.env`** (đã có trong `.gitignore`) cho bản Web và biến môi trường Windows User `NVIDIA_API_KEY` cho Desktop.

### Cổng Lichess Bot Chính Thức & Live Spectator Mirror (`shiro_lichess_gate.py`)
- Kết nối trực tiếp **Lichess Bot API (`ND-JSON`)** với header **`User-Agent: ShiroBot/1.0`**; đọc token từ biến môi trường **`LICHESS_BOT_TOKEN`** hoặc khóa `"lichess_bot_token"` trong `chess_overlay_config.json` (mặc định Gate **`OFF`**; khi **`ON`** khóa cứng `Auto-Click` chuột ở **`OFF`**).
- **4 chốt chống sai luật & chống AFK:**
  1. Dựng `chess.Board()` từ chuỗi `moves`, ép `move in board.legal_moves` (tự nối hậu tố phong cấp `q`/`r`/`n`/`b` nếu thiếu).
  2. Nước đầu tiên luôn đánh **`< 2.0s`** (`FIRST_MOVE_MAX_SEC = 1.85`) chống auto-abort.
  3. **`send_move_with_rescue` (3 tầng retry)** cho `HTTP 400 / 429` / timeout mạng để cứu đồng hồ.
  4. **Watchdog auto-reconnect** cho cả `/api/stream/event` và `/api/bot/game/stream/{gameId}`.
- **Auto-Matchmaking (mặc định `OFF`) & Thách đấu tay:** chỉ thách đấu tài khoản `title == "BOT"` từ `/api/bot/online` (có cooldown lịch sự 25–35s & nghỉ 20s sau mỗi ván); hỗ trợ preset `3+2` / `5+3` và thách đấu tay theo `username`.
- **Chống timeout khi đánh thường:** sửa `_lichess_make_move_decision` gọi đúng `analyzer.analyze(...)`, siết `MOVE_POST_TIMEOUT_SEC = 6.0s`, `STREAM_TIMEOUT_SEC = 90.0s`, tối ưu ngân sách Stockfish/Maia3 (`0.08–0.32s` / `0.25–0.90s`) và ép trần thời gian chờ theo đồng hồ còn lại (`< 15s` → `0.0s`, `15–35s` → `≤ 0.60s`, `35–90s` → `≤ 1.40s`, `≥ 90s` → `≤ 2.20s`).
- **Đài Quan Sát Trực Tiếp (`Live Spectator Mirror`):** đồng bộ bàn cờ thu nhỏ (`LichessMiniBoardWidget`), đồng hồ Trắng/Đen, chat `[Opponent @name]` ↔ `[Shiro]` (rate-limit ≥6s, `< 140` ký tự không xuống dòng), bong bóng thoại, huy hiệu, mặt nạ, lưới 24 nơ-ron và nút **`[🌐 Mở xem trên Lichess]`**.
- Hỗ trợ thêm adapter **`ShiroLichessHomemade`** và cờ dòng lệnh **`--uci`** / **`--run`** / **`--upgrade-bot`**.

```powershell
# Thiết lập token và chạy trực tiếp hoặc qua UI chess_assistant.py
$env:LICHESS_BOT_TOKEN = "lip_TOKEN_CUA_BAN"
python shiro_lichess_gate.py --run
# Hoặc chạy chế độ UCI engine:
python shiro_lichess_gate.py --uci
```

### Nhận Diện Đầu Hàng / Hết Giờ Đa Tín Hiệu (`BoardVision`)
- `detect_king_resign_or_flag_ex` kết hợp **HSV + RGB** (ổn định qua Dark Mode / Light Mode / DPI / màu đỏ sẫm), chịu cắt mép hàng 8 / cột `h`, lọc nhiễu tô đỏ chuột phải, nhận diện **huy hiệu kép** (icon đỏ Vua thua + vương miện xanh lá/vàng Vua thắng → xác nhận 1 khung hình) và `detect_game_over_overlay` (bàn cờ làm mờ + popup kết quả trên Chess.com/Lichess → xác nhận 3 khung hình).

---

## 3. Ứng Dụng Web & Kiểm Định Tổng Hợp (`npm run verify:all`)

```bash
npm install          # hoặc: bun install
npm run dev          # chạy server.ts (Express + Vite + /api/shiro-chat) ở http://localhost:3000
npm run verify:all   # chạy đủ: tsc --noEmit, 62 TS tests, py_compile (11 file),
                     #   59 Python tests, verify_parity.mjs (maxErr=0.00e+0), vite build
npm run build        # build production -> dist/
npm run preview
```

### Phím tắt Web
| Phím / Thao tác | Tác dụng |
| :--- | :--- |
| `Alt + 1` | Bật/tắt **Auto-Click** (SigmaDrift) |
| `Alt + 3` | **Sync** — đồng bộ / tạo lại thế cờ nhanh |
| `ESC` / `F12` | **Panic Kill-Switch** — ngắt Auto-Click khẩn cấp |
| Thanh chuyển `Overlay & Auto` / `Đấu Trường` | Đổi giao diện, giữ nguyên ván cờ |
| Nút `Bảng` (Overlay) | Mở/thu 3 tab: **Live**, **PGN**, **Tự học** (3 thanh tâm lý + bẫy Ebbinghaus) |
| Nút `Mã Python` | Xem/tải bộ mã Python v4.1 + `build.bat` |
| URL `?mode=overlay` / `?mode=arena` | Mở thẳng chế độ mong muốn |

---

## 4. Trợ Lý Desktop Windows — Python Suite v4.1

### Kiểm thử Python
```bat
python -m py_compile shiro_nim_client.py shiro_neural_core.py shiro_facets_plan.py shiro_lichess_gate.py human_logic.py local_upgrade_bridge.py chess_assistant.py test_shiro_nim.py test_shiro_facets_plan.py test_shiro_lichess_gate.py test_v41_brain_soul_arm.py
python -m unittest -v test_shiro_nim.py test_shiro_facets_plan.py test_shiro_lichess_gate.py test_v41_brain_soul_arm.py
```

### Build `ChessAssistant.exe`
Yêu cầu Python 3.10+ và cùng thư mục chứa:
- `chess_assistant.py`, `human_logic.py`, `local_upgrade_bridge.py`, `generate_phantom_icon.py`, `build.bat`
- `stockfish-windows-x86-64-universal.exe`
- `maia3_models/UofTCSSLab__Maia3-79M/maia3-79m.pt`

```bat
pip install PyQt6 python-chess mss opencv-python numpy pyinstaller
build.bat
```

- `build.bat` v4.1 loại trừ `torch`/`maia3`/`scipy`/`pandas`/`matplotlib`/`tkinter` để `.exe` gọn (~95 MB) và nhúng sẵn `phantom_chess.ico` + `AppUserModelID`.
- Model Maia3-79M cần `torch` khi chạy mã nguồn; khi chạy `.exe` tool dùng lại site-packages Python trên máy.
- Khi nâng cấp từ v4.0 lên v4.1, `memory.db` tự động tạo thêm 3 bảng (`mistake_memory`, `phase_feedback`, `mood_state`) mà giữ nguyên toàn bộ lịch sử cũ.

### Tuỳ chọn hồ sơ PGN & Polyglot
- Đặt `personal.pgn` (hoặc các file `.pgn` trong thư mục `pgn/`) cạnh tool để **Shiro von Muzio** học thêm thói quen khai cuộc, đổi quân và nhịp độ công/thủ.
- Đặt file khai cuộc **Polyglot `.bin`** cạnh tool nếu muốn nạp book riêng.
- Đã đổi tên hiển thị chế độ từ *Personal* → **Shiro von Muzio** (gồm dropdown `🧠 Shiro von Muzio`, Dashboard `SHIRO VON MUZIO (v4.1 + Maia3-79M)` và các archetype `ShiroAttacker` / `ShiroTactician` / `ShiroSolid` / `ShiroIntuition` / `ShiroFlow`).

---

## 5. Bản Vá Ổn Định (Local Integration)
1. **Caïssa-Lite (`shiro_nim_client.py`):** ép `int(...)` khi truyền `SquareSet` vào `chess.scan_forward(...)` để hết lỗi `TypeError` âm thầm khi có `python-chess` thật.
2. **Lichess Gate (`chess_assistant.py`):** sửa `_lichess_make_move_decision` gọi đúng `analyzer.analyze(...)` thay vì `analyze_sync(...)` không tồn tại, và tối ưu ngân sách timeout Stockfish/Maia3/Talk-Then-Move.
3. **Nhận diện đầu hàng (`chess_assistant.py`):** nâng cấp `detect_king_resign_or_flag_ex` (HSV+RGB, edge-clipped king, dual king badge, right-click filter, dimmed modal overlay).
4. **Tương thích v4.1 trước đó:** khớp chữ ký `select_worst_mistakes(max_per_game=2)`, `update_stability_on_rehit(stability)`, chống gửi trùng `_pending_user_chat`, và chống lặp ký hiệu ở báo cáo cuối ván.
