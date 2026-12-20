# Phantom Chess — Shiro von Muzio v4.1 (Overlay Web + Trợ Lý Desktop Python)

Dự án gồm **2 phần song song**:

1. **Ứng dụng Web (React + Vite + Express `server.ts`)** — giao diện 2-trong-1: **Khung Overlay Kính + Auto-Click (SigmaDrift)** và **Đấu Trường Giả Lập (Arena)** tích hợp **Brain–Soul–Arm v4.1**, **Khóa An Toàn 4 Lớp**, **3 nút phản ứng nhanh** (`Xoa đầu` / `Chọc quê` / `Xin hòa`), **Kurogane Shiro AI Chat (Talk-Then-Move qua NVIDIA NIM `qwen/qwen4-35b-a3b` + fallback Offline)**, bảng nhớ bẫy Ebbinghaus và trình xuất mã Python.
2. **Trợ lý Desktop Windows (Python + PyQt6)** — `chess_assistant.py` + bộ mã **v4.1 — Shiro von Muzio**, đóng gói thành **`ChessAssistant.exe`** (ở thư mục gốc), dùng **Stockfish Universal** (`stockfish-windows-x86-64-universal.exe`), **Maia3-79M** offline (`maia3_models/UofTCSSLab__Maia3-79M/maia3-79m.pt`), và tab chat riêng **`💬 Shiro`** kết nối NVIDIA NIM.

> ⚠️ **Lưu ý phiên bản:** Bộ Python Desktop chạy ở **v4.1 — Shiro von Muzio** (đã đổi tên hiển thị từ *Personal Mode* sang **Shiro von Muzio**), dùng kiến trúc **Brain–Soul–Arm + Khóa An Toàn 4 Lớp + Maia3-79M** và **bộ 4 thế tủ Gambit cố định**. Các khóa cấu hình/tên file nội bộ (`personal_elo`, `personal_style_mode`, `personal.pgn`, `ELO_PRESETS = ["PERSONAL", "BOT"]`) được giữ nguyên để tương thích hoàn toàn với `chess_overlay_config.json` và `memory.db` cũ.

---

## 1. Cấu Trúc Thư Mục Dự Án

```text
CoVua/
├── chess_assistant.py                  # App Desktop PyQt6 v4.1 (Shiro von Muzio, camera OpenCV,
│                                       #   overlay kính 108px gọn, tab chat riêng 💬 Shiro (bubble streaming),
│                                       #   3 thanh tâm lý, bảng nhớ bẫy Ebbinghaus, Khóa An Toàn 4 Lớp,
│                                       #   Auto-Click Win32, Auto-Chat, memory.db)
├── human_logic.py                      # Bộ lõi v4.1 — Shiro von Muzio + Brain-Soul-Arm + Maia3-79M
│                                       #   + GAMBIT_BOOK (4 thế tủ) + GAMBIT_PIVOT_BOOK + PGN Profiler
├── local_upgrade_bridge.py             # Bridge v4.1 — Khóa An Toàn 4 Lớp (ESC/F12/(0,0)/drift>25px/
│                                       #   vision sanity/board bbox) + Arm behaviors + Ballistic Inertia + Auto-Chat 4 tầng
├── shiro_nim_client.py                 # Cloud Talk-Then-Move client (NVIDIA NIM qwen/qwen4-35b-a3b,
│                                       #   SSE streaming, timeout 5.5s/9s, retry, cooldown 25s, fallback Offline)
├── server.ts                           # Backend Express proxy cho bản Web (/api/shiro-talk + SSE stream)
├── test_v41_brain_soul_arm.py          # Bộ unit test Python v4.1 (18 test)
├── test_shiro_nim.py                   # Bộ unit test Shiro NIM client & cooldown (5 test)
├── build.bat                           # Script đóng gói PyInstaller v4.1 (kèm shiro_nim_client, loại trừ torch/maia3)
├── upgrade_and_build.bat               # Script all-in-one — vá & build 1 click (di sản v3.4)
├── patch_chess_assistant.py            # Trình vá idempotent (marker PHANTOM_V3_UPGRADE_APPLIED)
├── generate_phantom_icon.py            # Tự sinh phantom_chess.ico chuẩn Windows (16..256px)
├── phantom_chess.ico                   # Icon ứng dụng
├── ChessAssistant.exe                  # Bản .exe đã build sẵn (PyInstaller onefile)
├── stockfish-windows-x86-64-universal.exe  # Engine Stockfish Universal
├── maia3_models/
│   └── UofTCSSLab__Maia3-79M/
│       └── maia3-79m.pt                # Checkpoint Maia3-79M offline
├── chess_piece_templates_v2.npz        # Template quân cờ OpenCV (v2)
├── chess_overlay_config.json           # Config runtime (tự sinh/cập nhật khi chạy)
├── memory.db                           # Bộ nhớ tự học SQLite (LRU, thêm 3 bảng v4.1)
│
├── index.html                          # Entry HTML bản Web
├── vite.config.ts / tsconfig.json      # Cấu hình Vite & TypeScript
├── package.json / bun.lock             # Dependency (React 19, chess.js, Tailwind 4, Vite 8…)
├── .env.example                        # Mẫu biến môi trường (GEMINI_API_KEY, APP_URL, NVIDIA_API_KEY)
│
├── src/                                # Mã nguồn Web (React + TypeScript)
│   ├── main.tsx / App.tsx              # Bootstrap & điều phối 2-in-1, ESC/F12 kill-switch, Brain-Soul-Arm
│   ├── index.css
│   ├── components/
│   │   ├── TitleScreen.tsx             # Màn hình thiết lập ván đấu & chọn chế độ 2-in-1
│   │   ├── GlassOverlayWorkspace.tsx   # Overlay kính, thanh phản ứng nhanh, chỉ báo an toàn, 3 tab + 3 thanh tâm lý
│   │   ├── ChessBoardView.tsx          # Bàn cờ tương tác, mũi tên gợi ý, lưới 8×8, con trỏ SigmaDrift
│   │   ├── ChessPieces.tsx             # Bộ quân cờ SVG
│   │   ├── HumiliationPanel.tsx        # Bảng tâm trạng Anime, phân tích & phản ứng (chế độ Đấu Trường)
│   │   ├── GameModals.tsx              # Hộp thoại phong cấp & kết thúc ván cờ
│   │   └── LocalExportModal.tsx        # Xem/tải bộ mã Python v4.1 + build.bat (đồng bộ 100% với bản gốc)
│   ├── engine/
│   │   ├── chessCore.ts                # Lõi tìm kiếm + isQueenTradeOffer + scoreGambitKingHuntBias
│   │   ├── brainSoulArm.ts             # Brain–Soul–Arm v4.1 (Ebbinghaus, Maia Top-K, Accuracy Ceiling, Soul, Arm)
│   │   ├── brainSoulArm.test.ts        # Unit test Brain–Soul–Arm & Safety Locks (10 test)
│   │   ├── shiroTalkEngine.ts          # Bộ điều phối Talk-Then-Move & SSE stream Kurogane Shiro (Web)
│   │   ├── shiroTalkEngine.test.ts     # Unit test Shiro Talk Engine (6 test)
│   │   ├── humanMimicry.ts             # Mô phỏng tâm lý, nhịp thời gian, salty pivot & Blunder Double-Take
│   │   ├── humiliationEngine.ts        # Động cơ Predator & ngân hàng lời thoại
│   │   ├── sigmaDriftCursor.ts         # Quỹ đạo chuột SigmaDrift, ASCII Camera vs FEN, AdaptiveMemory
│   │   ├── bulletPredictor.ts          # Dự đoán 1-nước đơn an toàn cho Bullet 1p
│   │   ├── openingRepertoire.ts        # 4 thế tủ Gambit cố định (King's / Smith-Morra / Stafford+Rousseau / Budapest)
│   │   ├── pythonSuiteGenerator.ts     # Bộ sinh đồng bộ byte-for-byte với 4 file Python/bat ở gốc
│   │   └── chessEngine.test.ts         # Unit test engine tổng hợp (17 test)
│   └── utils/
│       └── soundFx.ts                  # Hiệu ứng âm thanh
│
├── public/                             # Tài nguyên tĩnh (favicon, icon, bản sao mã cũ aistudio)
├── dist/                               # Bản build Web production (vite build)
└── node_modules/                       # Dependency (không đưa vào git)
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

### Cloud AI Chat — Kurogane Shiro (NVIDIA NIM)
- Dùng model **`qwen/qwen4-35b-a3b`** (`enable_thinking=False`, `reasoning_effort="none"`, `max_tokens=90`, `temperature=0.75`, `stream=True`) với cơ chế **Talk-Then-Move** (chốt cứng nước đi trước → stream lời thoại streamer tiếng Việt → hạ quân).
- **Bảo mật API Key:** đặt `NVIDIA_API_KEY` trong file **`.env`** (đã có trong `.gitignore`) cho bản Web (`server.ts`) và trong **biến môi trường Windows User `NVIDIA_API_KEY`** cho `ChessAssistant.exe` (không ghi key vào `chess_overlay_config.json` nếu file đang được git theo dõi).
- **Chống treo & Fallback thông minh (`shiro_nim_client.py`):**
  - Bình luận tự động khi đi cờ: deadline **`5.5s`**, tự **cooldown `25s`** sau 2 lần timeout liên tiếp để không làm chậm ván đấu (lọc bỏ log rỗng).
  - Chat tay trong tab **`💬 Shiro`**: ưu tiên gọi ngay, deadline **`9.0s` + 1 retry** (chạy luồng nền riêng, không chặn auto-play).
  - Đồng hồ `< 15s`, ăn lại/premove nhanh `< 0.4s`, mất mạng hoặc thiếu key → tự động fallback về câu thoại Offline v4.1.
- **Tab chat riêng `💬 Shiro` (Desktop PyQt6):** đặt trong *Bảng điều khiển & phân tích* (`0: Live`, `1: PGN`, `2: Tự học`, `3: Shiro`), hiển thị bong bóng HTML stream theo thời gian thực, status pill, nhãn tâm trạng sống, nút **`☁️ AI: ON/OFF`**, nút xóa chat; thanh header overlay được thu gọn còn **`108px`** kèm nút mở nhanh **`💬 Chat ●`**.

---

## 3. Ứng Dụng Web — Chạy & Kiểm Thử

```bash
npm install          # hoặc: bun install
npm run dev          # chạy server.ts (Express + Vite + /api/shiro-talk) ở http://localhost:3000
npm run start        # chạy production server (node server.ts)
npm run lint         # tsc --noEmit
npx tsx --test src/engine/chessEngine.test.ts src/engine/brainSoulArm.test.ts src/engine/shiroTalkEngine.test.ts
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
python -m py_compile chess_assistant.py shiro_nim_client.py human_logic.py local_upgrade_bridge.py test_v41_brain_soul_arm.py test_shiro_nim.py generate_phantom_icon.py
python -m unittest -v test_v41_brain_soul_arm.py test_shiro_nim.py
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

## 5. Bản Vá Ổn Định (v4.1 Local Integration)
Trong quá trình tích hợp các bản cập nhật v4.1, đã phát hiện và vá các lỗi sau trong [chess_assistant.py](chess_assistant.py) & [shiro_nim_client.py](shiro_nim_client.py):
1. `select_worst_mistakes(mistakes, min_ep_loss=0.08, max_items=2)` → `max_per_game=2` (khớp chữ ký ở `human_logic.py`).
2. `update_stability_on_rehit(float(row[1] or 6.0), new_hits)` → bỏ đối số thừa `new_hits` (hàm chỉ nhận `stability`).
3. Vá lỗi gửi trùng 2 lần cho 1 tin nhắn (`on_user_chat_send` không gài lại `_pending_user_chat`), lọc spam log fallback rỗng, và gỡ kẹp cứng `3.5s` trong `stream_shiro_thought`.
4. Vá lỗi nhân đôi ký hiệu ở bảng tổng kết ván (`📖 📖 Sách 100%` → `📖 Sách 100%`).

*Ghi chú nhỏ:* `human_logic.py:_lookup_phase_caution()` đọc key `caution_adj` nhưng `AdaptiveMemory.get_phase_feedback()` trả về `mistake_rate`/`avg_ep_loss`, nên mặc định điều chỉnh này giữ mức `0.0` (an toàn, không gây lỗi).
