# Phantom Chess — Cờ Vua 2-trong-1: Overlay Web (Auto-Click & Đấu Trường) + Trợ Lý Desktop Python (Personal Mode)

Dự án gồm **2 phần song song**:

1. **Ứng dụng Web (React + Vite)** — giao diện 2-trong-1: **Khung Overlay Kính + Auto-Click (SigmaDrift)** và **Đấu Trường Giả Lập Người Thật (Humiliate Arena)**, kèm trình xuất mã Python.
2. **Trợ lý Desktop Windows (Python + PyQt6)** — `chess_assistant.py` + bộ mã v4.0, đóng gói thành **`ChessAssistant.exe`** (đã build sẵn ở thư mục gốc) dùng **Stockfish Universal** (`stockfish-windows-x86-64-universal.exe`) và **Maia3-79M** offline (`maia3_models/UofTCSSLab__Maia3-79M/maia3-79m.pt`).

> ⚠️ **Lưu ý phiên bản:** bộ Python Desktop đã nâng cấp lên **human_logic v4.0 (Personal Mode)** — **đã gỡ bỏ hoàn toàn chế độ Sỉ Nhục / Auto-Taunt** trên phía Python, thay bằng Personal Style Fingerprint + Maia3-79M. Phần Web vẫn giữ nguyên giao diện Đấu Trường Sỉ Nhục của bản web.

---

## 1. Cấu Trúc Thư Mục Dự Án (hiện tại)

```text
CoVua/
├── chess_assistant.py                  # Ứng dụng Desktop PyQt6 (đã áp patch PHANTOM_V3, camera OpenCV,
│                                       #   overlay kính, 3 tab, Auto-Click Win32, Auto-Chat, memory.db)
├── human_logic.py                      # Bộ lõi v4.0 — Personal Mode + Maia3-79M + PGN Profiler + Bullet predictor
├── local_upgrade_bridge.py             # Bridge v3.2 — Ballistic Inertia + Auto-Chat 4 tầng + gõ phím người thật
├── build.bat                           # Script đóng gói PyInstaller v3.1 (icon + kiểm tra Stockfish/Maia3-79M)
├── upgrade_and_build.bat               # Script all-in-one v3.4 — tự động nâng cấp & build 1 click
├── patch_chess_assistant.py            # Trình vá idempotent (marker PHANTOM_V3_UPGRADE_APPLIED)
├── generate_phantom_icon.py            # Tự sinh phantom_chess.ico chuẩn Windows (16..256px)
├── phantom_chess.ico                   # Icon ứng dụng
├── ChessAssistant.exe                  # Bản .exe đã build sẵn (PyInstaller onefile)
├── stockfish-windows-x86-64-universal.exe  # Engine Stockfish Universal
├── maia3_models/
│   └── UofTCSSLab__Maia3-79M/
│       └── maia3-79m.pt                # Checkpoint Maia3-79M offline (~300MB)
├── chess_piece_templates_v2.npz        # Template quân cờ OpenCV (bản vá lỗi nhận diện v2)
├── chess_overlay_config.json           # Config runtime (vị trí cửa sổ, đường dẫn Stockfish, hiệu chuẩn
│                                       #   camera, FEN/nước đã đi, auto_chat) — tự sinh khi chạy
├── memory.db                           # Bộ nhớ tự học SQLite (<200KB, LRU tự dọn) — tự sinh khi chạy
├── __pycache__/                        # Bytecode Python (bỏ qua khi build)
│
├── index.html                          # Entry HTML bản Web
├── vite.config.ts / tsconfig.json      # Cấu hình Vite & TypeScript
├── package.json / bun.lock             # Khai báo dependency (React 19, chess.js, Tailwind 4, Vite 8…)
├── .env.example                        # Mẫu biến môi trường (GEMINI_API_KEY, APP_URL)
├── .gitignore
│
├── src/                                # Mã nguồn Web (React + TypeScript)
│   ├── main.tsx / App.tsx              # Bootstrap & điều phối 2-in-1, vòng lặp ván cờ, phím tắt
│   ├── index.css
│   ├── components/
│   │   ├── TitleScreen.tsx             # Màn hình thiết lập ván đấu & chọn chế độ 2-in-1
│   │   ├── GlassOverlayWorkspace.tsx   # Khung Overlay kính, thanh HUD kép & Bảng trượt 3 tab
│   │   ├── ChessBoardView.tsx          # Bàn cờ tương tác, mũi tên gợi ý, lưới 8×8, con trỏ SigmaDrift
│   │   ├── ChessPieces.tsx             # Bộ quân cờ SVG
│   │   ├── HumiliationPanel.tsx        # Bảng phản ứng Sỉ Nhục & phân tích đòn đánh (chế độ Đấu Trường)
│   │   ├── GameModals.tsx              # Hộp thoại phong cấp & kết thúc ván cờ
│   │   └── LocalExportModal.tsx        # Cửa sổ xem/tải bộ mã Python + build.bat
│   ├── engine/
│   │   ├── chessCore.ts                # Lõi tìm kiếm cờ vua & đánh giá thế cờ
│   │   ├── humanMimicry.ts             # Mô phỏng tâm lý, nhịp thời gian & Blunder Double-Take
│   │   ├── humiliationEngine.ts        # Động cơ Predator Mode & cà khịa theo ngữ cảnh (bản Web)
│   │   ├── sigmaDriftCursor.ts         # Quỹ đạo chuột SigmaDrift, ASCII Camera vs FEN, AdaptiveMemory
│   │   ├── bulletPredictor.ts          # Dự đoán 1-nước đơn an toàn cho Bullet 1p (chống lệch bàn cờ nội bộ)
│   │   ├── openingRepertoire.ts        # Khai cuộc chủ đạo (Vienna/Evans Gambit, Dragon, Benko, Marshall…)
│   │   ├── pythonSuiteGenerator.ts     # Bộ sinh human_logic.py / local_upgrade_bridge.py / build.bat
│   │   └── chessEngine.test.ts         # Unit test (node:test)
│   └── utils/
│       └── soundFx.ts                  # Hiệu ứng âm thanh
│
├── public/                             # Tài nguyên tĩnh (favicon, icon, bản sao mã aistudio)
├── dist/                               # Bản build Web production (vite build)
└── node_modules/                       # Dependency (không đưa vào git)
```

---

## 2. Ứng Dụng Web — Chức Năng Chính

- **Giả lập người chơi thật (Human Mimicry):** nhịp suy nghĩ Log-Normal, quán tính tâm lý (AR momentum), mệt mỏi cuối ván, **Blunder Double-Take**; thêm **Bullet 1p Single-Move Predictor** (chỉ dự đoán 1 nước, gắn tag an toàn `BOOK_THEORY`/`SAFE_…` để chống lệch bàn cờ nội bộ ở nhịp bullet).
- **Đấu Trường Sỉ Nhục (bản Web):** phát hiện sai lầm đối thủ (`?`, `??`, treo Hậu, bỏ lỡ chiếu hết) → chế độ Săn Mồi (Fork, Pin, Zugzwang…) kèm lời cà khịa tiếng Việt chống lặp. *Lưu ý: phía Python Desktop đã bỏ cơ chế này ở v4.0.*
- **Chuyển đổi 2-in-1 không mất ván cờ:** giữa **Overlay & Auto** và **Đấu Trường** trên cùng thanh công cụ, giữ nguyên thế cờ, đồng hồ, PGN.
- **Khai cuộc chủ đạo:** Vienna/Evans Gambit, Sicilian Dragon, Benko Gambit, Marshall Attack, Fixed Counter (có trọng số + tên line tiếng Việt).
- **Xuất mã Python Local:** nút **Mã Python** mở `LocalExportModal` để xem/tải `human_logic.py`, `local_upgrade_bridge.py`, `build.bat` (bộ sinh trong web là bản tích hợp sẵn; các file ở thư mục gốc là bản mới nhất v4.0/v3.2/v3.1 — dùng bản ở gốc).

### Chạy bản Web

```bash
npm install          # hoặc: bun install
npm run dev          # mở http://localhost:3000
npm run lint         # kiểm tra TypeScript
npx tsx --test src/engine/chessEngine.test.ts   # unit test
npm run build        # build production -> dist/
npm run preview
```

### Phím tắt Web

| Phím / Thao tác | Tác dụng |
| :--- | :--- |
| `Alt + 1` | Bật/tắt **Auto-Click** (SigmaDrift) |
| `Alt + 3` | **Sync** — đồng bộ / tạo lại thế cờ nhanh |
| Thanh chuyển `Overlay & Auto` / `Đấu Trường` | Đổi giao diện, không mất ván đang đánh |
| Nút `Bảng` (Overlay) | Mở/thu bảng 3 tab: **Live** (ASCII Camera vs FEN, nhật ký, PGN/FEN copy), **PGN**, **Tự học** (AdaptiveMemory trên localStorage) |
| Nút `Mã Python` | Xem/sao chép/tải bộ mã Python + build.bat |
| URL `?mode=overlay` / `?mode=arena` | Mở thẳng chế độ mong muốn |

---

## 3. Trợ Lý Desktop Windows — Python Suite (hiện tại)

### Các thành phần

| File | Phiên bản | Nội dung chính |
| :--- | :--- | :--- |
| `chess_assistant.py` | v3.x đã vá | App PyQt6: cửa sổ overlay kính, đọc bàn cờ qua camera (OpenCV + `chess_piece_templates_v2.npz`), Auto-Click Win32, 3 tab điều khiển, **Auto-Chat**, bộ nhớ tự học **`memory.db`** (SQLite, LRU), lưu config vào `chess_overlay_config.json` |
| `human_logic.py` | **v4.0 — Personal Mode** | **Đã gỡ hoàn toàn Humiliate/Taunt.** Maia3-79M + Personal Style Fingerprint + **Personal PGN Profiler** (đọc `personal.pgn` / `pgn/*.pgn`: khai cuộc cá nhân, độ hộ pa, xu hướng đổi quân). Khai cuộc chủ đạo: Trắng — **Evans Gambit & Jobava London** (78% theo tư + 22% Maia3 biến thiên); Đen — **Sicilian Najdorf & Benko/Benoni**. Hỗ trợ **Polyglot Opening Book (.bin)** đặt cạnh tool. **ΔEP Guardrail + KL-bounded Style Bias + Attack/Defense Tempo Coupling**. **Bullet 1p Single-Move Safe Predictor + Anti-Detection tự cân bằng** |
| `local_upgrade_bridge.py` | v3.2 | Tự dò Stockfish Universal & Maia3 offline; **chuột Ballistic Inertia v3.2** (quán tính bậc 2 + Fitts's Law + timer 1ms); Motor-Budget Subtraction & Fast-Path khai cuộc/nước hiển nhiên; **Auto-Chat 4 tầng** (Browser HWND → UIA Edit/Document → tự mở tab chat → OpenCV 3 vùng); gõ phím Digraph rhythm + 12% lỗi chính tả tự xoá Backspace; candidate hover + micro-fidget + blunder double-take hover; tự gán icon Phantom |
| `build.bat` | v3.1 | Kiểm tra Stockfish & Maia3 (**ưu tiên 79M**, fallback 23M, tìm cả trong `maia3_models\`), tự sinh icon bằng `generate_phantom_icon.py`, PyInstaller `--onefile --windowed`, **loại trừ `torch`/`maia3`** để exe gọn, xuất `ChessAssistant.exe` ngay thư mục gốc, hỏi chạy thử ngay |
| `upgrade_and_build.bat` | v3.4 | All-in-one 1 click: tự động vá `chess_assistant.py` (qua `patch_chess_assistant.py`) rồi build luôn |
| `patch_chess_assistant.py` | v3.0 | Trình vá idempotent (marker `# [PHANTOM_V3_UPGRADE_APPLIED]`): giữ nguyên overlay/camera/3 tab gốc, bổ sung nhận diện engine/model, truyền sai lầm đối thủ vào engine, chuột Overshoot + Fitts + Blunder Double-Take |

### Build `.exe` trên Windows

Yêu cầu: Python 3.10+, cùng thư mục chứa:

```text
CoVua/
├── chess_assistant.py
├── human_logic.py            (v4.0)
├── local_upgrade_bridge.py   (v3.2)
├── build.bat                 (v3.1)
├── generate_phantom_icon.py
├── stockfish-windows-x86-64-universal.exe
└── maia3_models/UofTCSSLab__Maia3-79M/maia3-79m.pt
```

```bat
pip install PyQt6 python-chess mss opencv-python numpy pyinstaller
build.bat
```

- Model Maia3-79M cần cài **torch** khi chạy dưới dạng source (`pip install torch`); file `.exe` được build **tách sẵn torch/maia3 ra ngoài** nên exe gọn — khi đó tool dùng lại site-packages Python trên máy.
- Khi chạy, tool tự tạo: `chess_overlay_config.json` (cấu hình + hiệu chuẩn camera + trạng thái ván), `memory.db` (bộ nhớ tự học) và có thể nạp `personal.pgn` / `pgn/*.pgn` / `*.bin` (Polyglot) nếu bạn đặt cạnh tool.

### Tuỳ chọn Personal Mode (human_logic v4.0)

- Đặt `personal.pgn` (hoặc các file `.pgn` trong thư mục `pgn/`) cạnh tool → profiler trích khai cuộc cá nhân, thói quen đổi quân, nhịp tấn công/phòng thủ.
- Đặt file khai cuộc **Polyglot `.bin`** cạnh tool nếu muốn dùng book riêng.
- Model offline: giữ `maia3_models/UofTCSSLab__Maia3-79M/maia3-79m.pt` (hoặc copy `UofTCSSLab__Maia3-79M` ra gốc).