# Phantom Chess — Shiro von Muzio v4.5 (Local-First Ollama + Bond Memory v4 + Katana ZERO Tags + Lichess Bot Gate)

Dự án gồm **2 phần song song** tuân thủ **Single Source of Truth** (`src/engine/pythonSuiteGenerator.ts` nạp trực tiếp mã nguồn thật từ repo, `src/engine/shiroTauntBanks.ts` dùng chung toàn bộ ngân hàng thoại):

1. **Ứng dụng Web (React + Vite + Express `server.ts`)** — giao diện **4 tab thống nhất** qua thanh điều hướng **`CommandHubDock`**: **Board**, **Overlay**, **Gate & API**, **Brain & Suite**. Tích hợp **Brain–Soul–Arm**, **Vi mạch 24 nơ-ron lai (MIT LTC ODE + LIF + Oja)**, **4 Mặt nạ tâm lý & Kế hoạch ngắn hạn ≤3 ply**, **Bond & Memory v4** (`player_relationships` + `episodic_memories` LRU 80), **Katana ZERO Dialogue Tags** (`[shake]`, `[wave]`, `[glitch]`, `[pause]`, `sfx_blip`), **Intent Sketch Arrows** (`sketch_arrows_enabled`), **Idle Chatter**, **Chess.com Bubble Style + Huy hiệu `!! / ! / ? / ??` + Post-Game Mini Review**, và **Khóa An Toàn 4 Lớp**.
2. **Trợ lý Desktop Windows (Python + PyQt6)** — `chess_assistant.py` đóng gói thành **`ChessAssistant.exe`**, dùng **Stockfish Universal**, **Maia3-79M** offline, **4 tab** (`Overlay`, `Board / Spectator`, `Gate & API`, `Shiro Brain`), **Local-First AI Ollama (`qwen3.5:4b`) tự bật ngầm khi mở app và tự tắt khi thoát**, hiển thị **trạng thái Local AI trực tiếp** (ONLINE/OFFLINE, model, URL, độ trễ, vòng đời), **Cổng Lichess Bot chính thức (`shiro_lichess_gate.py`)** kèm **4 chốt chống AFK**, **Auto-Matchmaking (BOT-only)**, **Live Spectator Mirror**, và **nhận diện đầu hàng/hết giờ đa tín hiệu**.

> ⚠️ **Lưu ý tương thích:** Các khóa cấu hình/tên file nội bộ (`personal_elo`, `personal_style_mode`, `personal.pgn`, `ELO_PRESETS = ["PERSONAL", "BOT"]`) được giữ nguyên để tương thích hoàn toàn với `chess_overlay_config.json` và `memory.db` cũ; giao diện hiển thị tên chế độ chuẩn là **`Shiro von Muzio`** và **`Engine SF19`**.

---

## 1. Cấu Trúc Thư Mục Dự Án

```text
CoVua/
├── chess_assistant.py                  # App Desktop PyQt6 (camera OpenCV, 4 tab điều khiển,
│                                       #   tự bật/tắt Ollama ngầm, trạng thái Local AI trực tiếp,
│                                       #   tối ưu render PyQt6 QSS/MiniBoard/Stream coalescing,
│                                       #   Live Spectator Mirror, Lichess Bot Gate, memory.db WAL v4)
├── shiro_lichess_gate.py               # Cổng BOT Lichess chính thức (ND-JSON, User-Agent: ShiroBot/1.0,
│                                       #   đọc token từ env / .env.lichess / config, 4 chốt chống AFK,
│                                       #   Auto-Matchmaking BOT-only, blacklist, rate-limit backoff,
│                                       #   strip Katana tags cho chat công khai, --uci / --run)
├── shiro_facets_plan.py                # 4 Mặt nạ + Short-Horizon Plan <=3 ply + Bond & Memory v4
│                                       #   + Dialogue Tag parser/stripper + Intent Arrow/Idle helpers
├── shiro_neural_core.py                # Vi mạch thần kinh lai 24 nơ-ron (8 Sensory → 12 LTC ODE → 4 LIF + Oja)
├── shiro_nim_client.py                 # Local-First LLM client (Ollama qwen3.5:4b / Cloud Nemotron 3.5
│                                       #   multi-model circuit breaker / Offline ShuffleBag, EN default / VI backup)
├── human_logic.py                      # Bộ lõi Brain-Soul-Arm + Maia3-79M + 4 thế tủ Gambit + PGN Profiler
├── local_upgrade_bridge.py             # Bridge Khóa An Toàn 4 Lớp + Arm behaviors + Ballistic Inertia
├── server.ts                           # Backend Express proxy cho bản Web (pure local-first)
├── scripts/verify_parity.mjs           # Kiểm định parity hằng số TS <-> Python + ODE 24N (maxErr=0.00e+0) + AST
├── tests/
│   ├── test_shiro_facets_plan.py       # Unit test 4 Mặt nạ & Short-Horizon Plan
│   ├── test_shiro_katana_and_local.py  # Unit test Katana tags, Local-First, Intent Arrows & SQLite v4
│   ├── test_shiro_lichess_gate.py      # Unit test Lichess Gate, 4 chốt chống AFK, Auto-Match & Resign
│   ├── test_shiro_nim.py               # Unit test NIM/Local client, circuit breaker & Caïssa-Lite
│   ├── test_shiro_relational_memory.py # Unit test Bond & Memory v4, LRU & Persona drift
│   └── test_v41_brain_soul_arm.py      # Unit test Brain–Soul–Arm, Safety Locks & WAL migration
├── build.bat                           # Script đóng gói PyInstaller (kèm đủ shiro_* hidden-import, bỏ torch/maia3)
├── generate_phantom_icon.py            # Tự sinh phantom_chess.ico (16..256px)
├── phantom_chess.ico                   # Icon ứng dụng
├── stockfish-windows-x86-64-universal.exe
├── chess_piece_templates_v2.npz        # Template quân cờ OpenCV (v2)
├── chess_overlay_config.json           # Config runtime (KHÔNG lưu API token vào repo)
├── memory.db                           # Bộ nhớ tự học SQLite (WAL, schema v4)
│
├── src/                                # Mã nguồn Web (React + TypeScript)
│   ├── main.tsx / App.tsx / index.css  # Bootstrap, điều phối 4 tab, ESC/F12 kill-switch, Bubble & Mini Review
│   ├── utils/soundFx.ts                # SFX & WebAudio blip theo mặt nạ Katana ZERO
│   ├── components/
│   │   ├── board/
│   │   │   ├── ChessBoardView.tsx      # Bàn cờ tương tác, mũi tên gợi ý + Intent Sketch Arrows, SigmaDrift
│   │   │   ├── ChessPieces.tsx         # Bộ quân cờ SVG
│   │   │   ├── HumiliationPanel.tsx    # Bảng tâm trạng, phân tích & phản ứng
│   │   │   └── ShiroCoachBubble.tsx    # Avatar + Speech Bubble + Katana tags + Badge !! / ! / ? / ??
│   │   ├── modals/
│   │   │   ├── GameModals.tsx          # Hộp thoại phong cấp & GameOver kèm Post-Game Mini Review
│   │   │   └── LocalExportModal.tsx    # Xuất bộ file Python/.bat trực tiếp từ repo gốc
│   │   └── tabs/
│   │       ├── CommandHubDock.tsx      # Thanh điều hướng 4 tab: Board / Overlay / Gate & API / Brain & Suite
│   │       ├── GlassOverlayWorkspace.tsx # Overlay kính & Live Spectator Mirror UI
│   │       ├── GateApiPanel.tsx        # Lichess Bot Gate, Local/Cloud AI config & status
│   │       └── BrainSuitePanel.tsx     # Soul mood, 24N grid, Facet badge, Bond & Episodic Memory
│   └── engine/
│       ├── brainSoulArm.ts / .test.ts
│       ├── shiroAgency.ts / .test.ts
│       ├── shiroNeuralCore.ts / .test.ts
│       ├── shiroFacetsPlan.ts / .test.ts
│       ├── shiroCoachReactor.ts / .test.ts
│       ├── shiroTalkEngine.ts / .test.ts
│       ├── shiroRelationalMemory.ts / .test.ts
│       ├── shiroDialogueTags.ts / .test.ts
│       ├── shiroIntentArrows.ts / .test.ts
│       ├── shiroTauntBanks.ts          # Ngân hàng thoại & idle chatter dùng chung
│       ├── pythonSuiteGenerator.ts     # Metadata & loader 8 file gốc
│       ├── chessCore.ts / humanMimicry.ts / humiliationEngine.ts / sigmaDriftCursor.ts
│       ├── bulletPredictor.ts / openingRepertoire.ts
│       └── chessEngine.test.ts
└── dist/                               # Bản build Web production (vite build)
```

---

## 2. Kiến Trúc Cốt Lõi — Shiro von Muzio

### Local-First AI (Ollama `qwen3.5:4b`) + Tự Bật/Tắt Cùng App
- Mặc định `llm_provider = "local"`, `local_llm_url = "http://127.0.0.1:11434"`, `local_llm_model = "qwen3.5:4b"`.
- Khi mở **`ChessAssistant.exe`**, `_LocalOllamaLifecycle` tự tìm `ollama.exe` (`config["ollama_exe_path"]`, `..\Ollama\ollama.exe`, `.\Ollama\ollama.exe`, hoặc `PATH`), tự đặt `OLLAMA_MODELS=<thư mục Ollama>\models` và chạy ngầm `ollama serve` (không hiện console).
- Khi thoát app, tiến trình Ollama **do app bật** được dọn sạch (`taskkill /T /F /PID`). Nếu bạn đã mở Ollama sẵn từ bên ngoài, app không tắt tiến trình đó.
- Hiển thị trạng thái **Local AI trực tiếp** ở cả **Tab `🪟 Overlay`** (`lbl_metrics`) lẫn **Tab `🌐 Gate & API`** (`lbl_local_ai_status`: ONLINE/OFFLINE/Đang khởi động, model, URL, độ trễ probe, vòng đời).
- Khi `probe_local_llm` chưa sẵn sàng hoặc đang offline, Shiro tự fallback mượt sang **Offline ShuffleBag** (không gọi cloud khi `llm_provider = "local"`).
- Cấu hình mẫu bản portable trên máy:
  - `D:\Desktop\Random thing\Ollama\ollama.exe`
  - `D:\Desktop\Random thing\Ollama\models` (`qwen3.5:4b`)
  - Launcher thủ công (nếu cần): `D:\Desktop\Random thing\Ollama\start_ollama.bat`

### Bond & Memory v4 (SQLite `memory.db`, WAL, `user_version = 4`)
- **Bảng mới:** `player_relationships` (affinity, respect, habits, opening counts, queen-trade rate, blunder phase, tier `Stranger → ...`, `rival_dere`, `grudge`) và `episodic_memories` (LRU 80–100 sự kiện nổi bật, tự recall đúng 1 lần/ván).
- Tự migrate từ schema `v0/v2/v3 → v4` mà giữ nguyên toàn bộ lịch sử cũ.

### Katana ZERO Dialogue Tags, Intent Arrows & Idle Chatter
- Các tag động `[shake]`, `[wave]`, `[glitch]`, `[pause]` kết hợp WebAudio blip (`sfx_blip`, mặc định `false`) trên bong bóng thoại nội bộ.
- **`sanitize_lichess_chat`** tự cắt bỏ 100% Katana tags trước khi gửi ra chat Lichess công khai.
- **`shiroIntentArrows`** vẽ mũi tên ý đồ (`sketch_arrows_enabled: true`) kèm khóa an toàn.
- **`idle_chatter_enabled: true`** kèm ngân hàng thoại mở rộng trong `shiroTauntBanks.ts`.

### Bộ 4 thế tủ Gambit cố định (`GAMBIT_BOOK`) & Brain–Soul–Arm
- **Cầm Trắng (`1.e4`):** **King's Gambit** (ưu tiên biến Muzio khi Yandere / tilt ≥ 7) và **Smith-Morra Gambit** (chống `1...c5`).
- **Cầm Đen:** **Stafford Gambit** (chống `1.e4`, fallback Rousseau `...f5`) và **Budapest Gambit** (chống `1.d4`, kèm nhánh Fajarowicz `...Ne4`).
- **Brain:** `mistake_memory` (LRU 500, Ebbinghaus), Maia Top-K filter, Accuracy Ceiling, Attention Trade-off, Gambit & King-Hunt Bias.
- **Soul:** `tilt`, `confidence`, `fatigue`, 4 mặt nạ tâm lý (`TRICKSTER`, `COLD_PRODIGY`, `YANDERE_BERSERK`, `SLEEPY_DEREDERE`) + hysteresis 4 nước.
- **Arm & Safety 4 Lớp:** mặc định Auto-Click **OFF**, panic kill-switch `ESC / F12 / góc (0,0)`, ngắt khi chuột lệch `> 25px` hoặc ra ngoài ROI, Vision Sanity Guard.

### Cổng Lichess Bot Chính Thức & Live Spectator Mirror (`shiro_lichess_gate.py`)
- Kết nối **Lichess Bot API (`ND-JSON`)** với `User-Agent: ShiroBot/1.0`.
- Đọc **`LICHESS_BOT_TOKEN`** theo thứ tự: biến môi trường → file `.env.lichess` (đã gitignore) → `config["lichess_bot_token"]`.
- **4 chốt chống sai luật & chống AFK:** xác thực nước đi/phong cấp, nước đầu `< 2.0s`, retry cứu đồng hồ 3 tầng (`HTTP 400/429`/timeout), watchdog auto-reconnect.
- **Auto-Matchmaking (BOT-only):** hỗ trợ preset `3+2` / `5+3`, provisional rating window, blacklist đối thủ lỗi/từ chối/timeout, rate-limit backoff và cảnh báo giới hạn 100 ván Bot-vs-Bot/ngày của Lichess.
- **Live Spectator Mirror:** bàn cờ mini có cache (`LichessMiniBoardWidget`), đồng hồ, bubble, badge, mặt nạ, 24N readout (throttle 0.8s) và nút mở ván trực tiếp trên Lichess.

---

## 3. Ứng Dụng Web & Kiểm Định

```bash
npm install          # hoặc: bun install
npm run dev          # chạy server.ts ở http://localhost:3000
npm run lint         # tsc --noEmit
npm run build        # vite build -> dist/
npm run preview
```

### Kiểm định toàn bộ (TS + Python + Parity + Build)
```powershell
npm run lint
npx --no-install tsx --test src/engine/shiroTalkEngine.test.ts src/engine/shiroFacetsPlan.test.ts src/engine/shiroCoachReactor.test.ts src/engine/brainSoulArm.test.ts src/engine/shiroAgency.test.ts src/engine/shiroNeuralCore.test.ts src/engine/chessEngine.test.ts src/engine/shiroRelationalMemory.test.ts src/engine/shiroDialogueTags.test.ts src/engine/shiroIntentArrows.test.ts
python -m py_compile shiro_nim_client.py shiro_neural_core.py shiro_facets_plan.py shiro_lichess_gate.py human_logic.py local_upgrade_bridge.py chess_assistant.py tests/test_shiro_facets_plan.py tests/test_shiro_katana_and_local.py tests/test_shiro_lichess_gate.py tests/test_shiro_nim.py tests/test_shiro_relational_memory.py tests/test_v41_brain_soul_arm.py
python -m unittest discover -s tests -p "test_*.py" -v
node scripts/verify_parity.mjs
npm run build
```

Kết quả kiểm định hiện tại:
- `tsc --noEmit`: **0 lỗi**
- TypeScript tests (10 file): **86/86 passed**
- Python tests (6 suite trong `tests/`): **80/80 passed**
- `verify_parity.mjs`: **ALL PARITY CHECKS PASSED** (24N ODE/LIF `maxErr=0.00e+0`, toàn bộ constant/marker/AST của 7 file Python sinh tự động)

---

## 4. Build `ChessAssistant.exe` & Tối Ưu Hiệu Năng PyQt6

### Yêu cầu & Cài đặt
```powershell
pip install PyQt6 python-chess mss opencv-python numpy httpx huggingface-hub pyinstaller
```
Đặt cùng thư mục: `chess_assistant.py`, `human_logic.py`, `local_upgrade_bridge.py`, `shiro_*.py`, `generate_phantom_icon.py`, `build.bat`, `stockfish-windows-x86-64-universal.exe`, và `maia3_models/UofTCSSLab__Maia3-79M/`.

Chạy **`build.bat`** để đóng gói `ChessAssistant.exe` (loại trừ `torch`/`maia3`/`scipy`/`pandas`/`matplotlib`/`tkinter` để file gọn ~133 MB).

### Tối ưu hiệu năng đã áp dụng trên [chess_assistant.py](chess_assistant.py)
- **`_set_style_if_changed` / `_set_text_if_changed`:** chặn gọi `setStyleSheet()`/`setText()` trùng lặp ở `update_ui_data`, `set_lichess_gate_state`, `set_shiro_status`, `set_shiro_facet`, `set_ai_chat_enabled`, `set_chat_language`, `set_local_ai_status`.
- **`LichessMiniBoardWidget`:** cache `chess.Board` và ô highlight trong `set_position`, bỏ qua `update()` khi bàn cờ không đổi.
- **Throttle UI & Stream:** giới hạn `_refresh_personal_profile_ui()` tối đa 1 lần mỗi `0.8s`; gộp delta stream chat (`meta == "đang gõ..."`) qua single-shot `QTimer(50)` (~20 FPS).
