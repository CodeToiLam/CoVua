# Phantom Chess — Ứng Dụng Cờ Vua 2-in-1 (Overlay Auto-Click & Đấu Trường Sỉ Nhục)

**Phantom Chess** là ứng dụng cờ vua **2 trong 1** kết hợp giữa **Khung Overlay Kính + Auto-Click (SigmaDrift)** và **Đấu Trường Giả Lập Người Thật (Humiliate Arena)**, đi kèm bộ mã Python nâng cấp sẵn để đóng gói thành file `.exe` chạy cục bộ trên Windows với **Stockfish Universal** (`stockfish-windows-x86-64-universal.exe`) và **Maia3-23M** (`UofTCSSLab__Maia3-23M`).

---

## 1. Tác Dụng Chính Của Ứng Dụng

- **Giả lập người chơi thật không thể phát hiện (Undetectable Human Mimicry):** Mô phỏng nhịp suy nghĩ tự nhiên theo phân phối Log-Normal, quán tính tâm lý (AR momentum), độ mệt mỏi cuối ván, và cơ chế **Blunder Double-Take** ("Ơ kìa? Có bẫy không?" — dừng 1.2s–3.6s để kiểm tra bẫy khi đối thủ treo quân lớn thay vì ăn ngay sau 0.2s như bot).
- **Phong cách chơi Sỉ Nhục & Tàn Nhẫn (Humiliation & Predator Mode):** Tự động phát hiện sai lầm của đối thủ (`?`, `??`, treo Hậu, treo quân, bỏ lỡ chiếu hết) để chuyển sang chế độ **Săn Mồi**, ưu tiên đòn chiến thuật bắt đôi (Fork), ghim (Pin), chiếu mở, săn Vua, siết cổ (Zugzwang), kèm lời cà khịa tiếng Việt theo đúng bối cảnh ván cờ (chống lặp câu).
- **2 trong 1 — Chuyển đổi mượt không mất ván cờ:** Chuyển tức thì giữa **Overlay & Auto** và **Đấu Trường** ngay trên thanh trên cùng mà vẫn giữ nguyên thế cờ, nước đi, đồng hồ và lịch sử PGN hiện tại.
- **Tích hợp xuất mã Local Windows:** Xuất trực tiếp 3 file nâng cấp (`human_logic.py`, `local_upgrade_bridge.py`, `build.bat`) cấu hình sẵn cho `stockfish-windows-x86-64-universal.exe` và `UofTCSSLab__Maia3-23M`.

---

## 2. Chi Tiết Các Chế Độ & Chức Năng

### Chế độ 1: Khung Overlay & Auto-Click (`Overlay & Auto`)
Tái hiện và nâng cấp hoàn chỉnh giao diện `GlassFrameWindow` + `LogDrawerWindow` + `HumanAutoPlayer`:
- **Thanh công cụ Tầng 1:**
  - **Sync (`Alt+3`):** Đồng bộ / reset trạng thái bàn cờ nhanh.
  - **Preset:** Chọn phong cách engine (`Humiliate 2300`, `Human 2300`, `Engine SF19`).
  - **Time Control:** Chọn nhịp đồng hồ (`1p`, `3p`, `5p`, `10p`).
  - **Auto / Auto ON (`Alt+1`):** Bật/tắt **Auto-Click**. Khi bật, con trỏ ảo sẽ lướt cong tự nhiên theo quỹ đạo **SigmaDrift (Sigma-Lognormal + Ornstein-Uhlenbeck)**, nhấn chọn quân và đi nước cờ tự động đến lượt bạn.
  - **Auto-Snap (Crosshair):** Hiển thị lưới căn chỉnh 8×8 trực tiếp lên bàn cờ để kiểm tra tọa độ ô.
  - **Bảng:** Mở/đóng bảng điều khiển trượt ngang bên cạnh bàn cờ.
  - **Lock:** Khóa/mở khóa khung overlay.
- **Thanh HUD Kép Tầng 2:**
  - Trái: Hiển thị nước gợi ý tốt nhất (PV), câu cà khịa khi đối thủ sai lầm, hoặc trạng thái con trỏ SigmaDrift.
  - Cảnh báo đỏ (Threat): Hiện ngay khi phát hiện mối đe dọa trực tiếp trên bàn cờ.
  - Phải: Điểm đánh giá thế cờ (`Eval`) đổi màu theo ngữ cảnh và đồng hồ đếm ngược.
- **Bảng Mở Trượt 3 Tab (`BẢNG ĐIỀU KHIỂN & PHÂN TÍCH`):**
  - **Tab `Live`:** Hiển thị chỉ số hoạt động, bảng so sánh **ASCII Camera nhìn thấy vs Bàn cờ nội bộ (FEN)** và nhật ký sự kiện thời gian thực (có nút `Dừng/Tiếp`, sao chép `PGN`, sao chép `FEN`, `Xóa`).
  - **Tab `PGN`:** Xem toàn bộ biên bản ván cờ (PGN) cùng lịch sử các pha sỉ nhục / sai lầm.
  - **Tab `Tự học`:** Bảng bộ nhớ thích nghi (`AdaptiveMemory` lưu bền trên `localStorage`) thống kê số ván, tỉ lệ thắng/thua và các mẫu khai cuộc/sai lầm, kèm nút `Làm mới` và `Dọn bộ nhớ`.

### Chế độ 2: Đấu Trường Sỉ Nhục (`Đấu Trường`)
- Giao diện thi đấu trực diện với bot giả lập người thật ở các mức Elo và độ gắt (**Nhẹ nhàng**, **Tàn nhẫn**, **Sỉ nhục**).
- Tự động phân tích chất lượng từng nước đi của bạn (Thiên tài, Tốt, Thiếu chính xác `?`, Sai lầm nghiêm trọng `??`), vẽ mũi tên nước đi gợi ý, thanh đánh giá lợi thế và bảng phản ứng/cà khịa theo diễn biến bàn cờ.

---

## 3. Cách Build & Chạy Bản Web

### Yêu cầu môi trường
- **Node.js** phiên bản 20 trở lên và **npm**.

### Các bước cài đặt và chạy
```bash
# 1. Cài đặt toàn bộ thư viện
npm install

# 2. Chạy server phát triển (mở tại http://localhost:3000)
npm run dev
```

### Kiểm tra mã nguồn, chạy test & đóng gói Production
```bash
# Kiểm tra lỗi kiểu TypeScript
npm run lint

# Chạy toàn bộ unit test cho lõi cờ vua, giả lập người thật & SigmaDrift
npx tsx --test src/engine/chessEngine.test.ts

# Build bản production (xuất ra thư mục dist/)
npm run build

# Xem thử bản production sau khi build
npm run preview
```

---

## 4. Cách Build Bản Desktop Windows (.EXE) Với Stockfish Universal & Maia3-23M

Ứng dụng web đã tích hợp sẵn trình tạo mã nâng cấp tương thích 100% với bộ tool Python gốc của bạn.

### Bước 1: Xuất 3 file nâng cấp từ ứng dụng Web
1. Mở ứng dụng web và bấm nút **Mã Python** trên thanh công cụ trên cùng.
2. Tải xuống (hoặc sao chép) cả 3 file:
   - `human_logic.py` *(v3.0 — HumiliationStyleEngine, Blunder Double-Take, TauntGenerator, Anti-Detection Streak Breaker)*
   - `local_upgrade_bridge.py` *(tự dò `stockfish-windows-x86-64-universal.exe` và checkpoint offline `UofTCSSLab__Maia3-23M`, mô phỏng chuột do dự kiểm tra bẫy)*
   - `build.bat` *(script đóng gói PyInstaller tự kiểm tra Stockfish & Maia3-23M trước khi build)*

### Bước 2: Chuẩn bị thư mục trên máy Windows
Đặt các file vào chung một thư mục theo cấu trúc sau:
```text
ThuMucToolCoVua/
├── chess_assistant.py
├── human_logic.py                           (file v3.0 mới tải)
├── local_upgrade_bridge.py                  (file mới tải)
├── build.bat                                (file mới tải)
├── stockfish-windows-x86-64-universal.exe   (Stockfish bạn đã cài)
└── UofTCSSLab__Maia3-23M/                   (thư mục model Maia3-23M offline)
```

### Bước 3: Cài thư viện Python & Đóng gói `.exe`
Mở Command Prompt / PowerShell trong thư mục trên và chạy:
```bat
pip install PyQt6 python-chess mss opencv-python numpy pyinstaller
build.bat
```
- `build.bat` sẽ tự kiểm tra sự tồn tại của `stockfish-windows-x86-64-universal.exe` và `UofTCSSLab__Maia3-23M`, đóng gói `ChessAssistant.exe` gọn nhẹ (tách sẵn `torch`/`maia3` ra ngoài để file `.exe` không bị phình dung lượng) và hỏi bạn có muốn chạy thử ngay hay không.

---

## 5. Hướng Dẫn Sử Dụng Nhanh & Phím Tắt

| Thao tác / Phím tắt | Tác dụng |
| :--- | :--- |
| **`Alt + 1`** | Bật / tắt nhanh chế độ **Auto-Click** (SigmaDrift) |
| **`Alt + 3`** | **Sync** — đồng bộ / tạo lại thế cờ nhanh |
| **Thanh chuyển `Overlay & Auto` / `Đấu Trường`** | Đổi qua lại 2 giao diện bất kỳ lúc nào mà không mất ván đang đánh |
| **Nút `Bảng`** *(trong chế độ Overlay)* | Mở / thu gọn bảng 3 tab (`Live`, `PGN`, `Tự học`) |
| **Nút `Mã Python`** | Mở cửa sổ xem, sao chép và tải bộ mã Python Local + `build.bat` |
| **`?mode=overlay` hoặc `?mode=arena`** | Thêm vào URL để mở thẳng chế độ mong muốn |

---

## 6. Cấu Trúc Thư Mục Dự Án

```text
src/
├── App.tsx                          # Điều phối 2-in-1, vòng lặp ván cờ, Auto-Click SigmaDrift & phím tắt
├── components/
│   ├── TitleScreen.tsx              # Màn hình thiết lập ván đấu & chọn chế độ 2-in-1
│   ├── GlassOverlayWorkspace.tsx    # Khung Overlay kính, thanh HUD kép & Bảng trượt 3 tab
│   ├── ChessBoardView.tsx           # Bàn cờ tương tác, mũi tên gợi ý, lưới 8x8 & con trỏ SigmaDrift
│   ├── HumiliationPanel.tsx         # Bảng phản ứng Sỉ Nhục & phân tích đòn đánh (chế độ Đấu Trường)
│   ├── LocalExportModal.tsx         # Cửa sổ xem & tải bộ mã Python Local + build.bat
│   ├── GameModals.tsx               # Hộp thoại phong cấp & kết thúc ván cờ
│   └── ChessPieces.tsx              # Bộ quân cờ SVG sắc nét
└── engine/
    ├── chessCore.ts                 # Lõi tìm kiếm cờ vua & đánh giá thế cờ
    ├── humanMimicry.ts              # Mô phỏng tâm lý, nhịp thời gian & Blunder Double-Take
    ├── humiliationEngine.ts         # Động cơ Predator Mode & hệ thống cà khịa theo ngữ cảnh
    ├── sigmaDriftCursor.ts          # Quỹ đạo chuột SigmaDrift, ASCII Camera vs FEN & AdaptiveMemory
    ├── pythonSuiteGenerator.ts      # Bộ sinh mã human_logic.py, local_upgrade_bridge.py & build.bat
    └── chessEngine.test.ts          # Bộ unit test tự động (node:test)
```
