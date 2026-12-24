export interface LocalPythonFile {
  filename: string;
  titleVi: string;
  badge: string;
  descriptionVi: string;
  highlightsVi: string[];
  code: string;
}

export interface PythonSuiteConfig {
  stockfishName?: string;
  maiaModelDir?: string;
  defaultHumiliation?: 'subtle' | 'ruthless' | 'humiliate';
  defaultElo?: number;
}

export type PythonSuiteFilename =
  | 'human_logic.py'
  | 'local_upgrade_bridge.py'
  | 'shiro_neural_core.py'
  | 'shiro_facets_plan.py'
  | 'shiro_avatar_director.py'
  | 'shiro_nim_client.py'
  | 'shiro_lichess_gate.py'
  | 'generate_phantom_icon.py'
  | 'build.bat';

export interface PythonSuiteMetaEntry {
  filename: PythonSuiteFilename;
  titleVi: string;
  badge: string;
  descriptionVi: string;
  highlightsVi: string[];
}

export const PYTHON_SUITE_META: readonly PythonSuiteMetaEntry[] = [
  {
    filename: 'human_logic.py',
    titleVi: 'Lõi Bộ Não + Linh Hồn v4.1 (4 Tủ Gambit Cố Định · Maia3-79M · Ebbinghaus)',
    badge: 'v4.1 Gambit Soul',
    descriptionVi:
      "Bộ 4 thế tủ cố định chuẩn 1 người chơi thật: Trắng luôn mở 1.e4 (King's Gambit + Muzio khi Yandere, Smith-Morra vs 1...c5, nhánh phụ Fantasy/Hillbilly/French); Đen đánh Stafford (né thì Rousseau ...f5) & Budapest (+ Fajarowicz). Chỉ đổi vị nhẹ ở nước 3–4 khi thua liên tiếp + bị mistake_memory phạt nặng.",
    highlightsVi: [
      '4 thế tủ cố định (tắt Jobava, Najdorf, Danish, Scotch, Englund khỏi mặc định) + trộn personal.pgn/.bin',
      'Đổi vị khi rén (gambit_pivot) ở nước 3–4 kèm thoại dỗi khi thua liên tiếp & mistake_memory phạt',
      '4 chốt chặn chống hóa Stockfish + Cute Anime Sadist SoulEngine (0% LLM, <2ms)',
    ],
  },
  {
    filename: 'local_upgrade_bridge.py',
    titleVi: 'Cánh Tay Arm v4.1 + Khóa An Toàn 4 Lớp (ESC/F12/(0,0) · Drift >25px · ROI/Vision)',
    badge: 'Arm + 4 Locks',
    descriptionVi:
      'Thực thi gói lệnh Arm chuẩn hóa (Post-Blunder Shock 2.5–3.5s, Memory Double-Take 0.7–1.1s, Tilted/Recapture Flick 0.2–0.5s) đi kèm Khóa An Toàn 4 Lớp độc lập: Auto OFF mặc định, PanicKillSwitchMonitor (<10ms), Human Touch Interrupt (>25px), Bounding Box & Vision Sanity Guard (>4 ô lệch).',
    highlightsVi: [
      'PanicKillSwitchMonitor luồng riêng quét ESC / F12 / góc trên-trái (0,0) mỗi 5ms, ngắt <10ms',
      'Human Touch Interrupt siết còn 25px + Bounding Box bàn cờ + Vision Sanity Guard (>4 ô lệch tắt Auto)',
      'Ballistic Inertia bậc 2 (Fitts Law + 1ms Timer) + nhả chuột sạch sẽ không giằng lại tay người',
    ],
  },
  {
    filename: 'shiro_neural_core.py',
    titleVi: 'Vi Mạch Thần Kinh Lai 24 Nơ-ron (MIT LTC ODE + LIF + Oja)',
    badge: '24N LTC+LIF',
    descriptionVi:
      'Lõi sinh học 24 nơ-ron (8 Sensory → 12 LTC Liquid Fused Semi-Implicit ODE → 4 LIF Spiking kèm kỳ trơ 2 nước) và luật dẻo Oja chuẩn hóa, thuần numpy/math (0 dependency ngoài).',
    highlightsVi: [
      'Fused Semi-Implicit ODE Solver (unfolds=4, không bao giờ NaN/Inf dù dt 300s)',
      'LIF màng suy giảm exp(-dt/tau_mem) + kỳ trơ cứng 2 nước sau Yandere Spike',
      'Oja Normalized Hebbian Rule + Offline Sleep Consolidation sau ≥ 6h nghỉ',
    ],
  },
  {
    filename: 'shiro_facets_plan.py',
    titleVi: 'Short-Horizon Plan (≤3 ply) + 4 Dynamic Facets + Streamer If-Line',
    badge: 'Pure Stdlib',
    descriptionVi:
      'Kế hoạch ngắn hạn greedy 1 nhánh (≤3 ply), 4 mặt nạ tâm lý có khóa quán tính 4 nước (bypass ngay khi Yandere Spike), lọc sạch emoji cho COLD_PRODIGY và dịch If-Line kiểu Hikaru/Levy (0 LLM token).',
    highlightsVi: [
      'Greedy 1-Line Rollout kẹp cứng ≤3 ply + Opportunity Override bỏ kế hoạch chộp quân treo',
      'Hysteresis Lock giữ mặt nạ tối thiểu 4 nước (trừ Yandere Spike khẩn cấp)',
      'Streamer If-Line dùng tên quân + giả định If... & cắt sạch emoji khi COLD_PRODIGY',
    ],
  },
  {
    filename: 'shiro_avatar_director.py',
    titleVi: 'Đạo diễn Avatar Anime VTuber 14 WebP Alpha + Fallback (Pure Stdlib)',
    badge: '60 FPS Avatar',
    descriptionVi:
      'Máy trạng thái 3 tầng ưu tiên (ONE_SHOT_REACTION > TALK_LOOP > IDLE_LOOP) điều phối 14 clip .webp trong suốt tại /assets/shiro_clips/ kèm Hold-frame 220ms và Fallback Anime tách lớp.',
    highlightsVi: [
      '4 IDLE_LOOP + 4 TALK_LOOP + 6 ONE_SHOT_REACTION khớp 1-1 với TypeScript',
      'Hold-frame 220ms chống nháy khẩu hình giữa các token stream của LLM',
      'Chớp mắt tất định 3.2s–5.5s (120ms) + phản ứng [shake] / [wave] / [glitch]',
    ],
  },
  {
    filename: 'shiro_nim_client.py',
    titleVi: 'Cổng Local-First Hybrid LLM (Ollama · Cloud NIM Failover · Offline)',
    badge: 'Hybrid LLM',
    descriptionVi:
      'Kết nối ưu tiên Ollama cục bộ (probe 250ms, giữ máy mát num_ctx=2048, tắt thinking), tự động failover sang Cloud NIM với Circuit-Breaker 3 phút rồi về Offline động nếu mất mạng.',
    highlightsVi: [
      'Local-first auto: probe 250ms Ollama/LM Studio trước khi gọi Cloud',
      'Khóa trần token gọn (<380 local / <220 cloud) + lọc sạch <think>',
      'Hỗ trợ tag cảm xúc Katana ZERO & cắt tag an toàn trước khi ra Lichess',
    ],
  },
  {
    filename: 'shiro_lichess_gate.py',
    titleVi: 'Cổng BOT Lichess Chính Thức (ND-JSON · Homemade · UCI)',
    badge: 'Lichess Gate',
    descriptionVi:
      'Kết nối trực tiếp Lichess Bot API (ND-JSON, 0 Auto-Click chuột màn hình): tự nhận thách đấu cờ tiêu chuẩn (max_concurrent_games=1), chat Talk-Then-Move chống spam (≥6s, <140 ký tự), tương thích lichess-bot homemade.py và chế độ --uci.',
    highlightsVi: [
      'Lệnh --upgrade-bot kiểm tra & nâng cấp tài khoản BOT có xác nhận an toàn',
      'Vòng lặp ND-JSON gameFull/gameState/chatLine nhớ mặt theo opponent_username & cầu chì <15s',
      'Kèm adapter ShiroLichessHomemade & chế độ dòng lệnh --uci chuẩn quốc tế',
    ],
  },
  {
    filename: 'generate_phantom_icon.py',
    titleVi: 'Trình Tạo Icon Chuẩn Windows (.ICO 7 Độ Phân Giải 16..256px)',
    badge: 'Zero-Dep ICO',
    descriptionVi:
      'Tự vẽ huy hiệu Shiro (khiên vàng đồng + quân Mã bóng đêm) sắc nét bằng Python chuẩn (không cần Pillow), xuất file phantom_chess.ico để PyInstaller nhúng vào file .EXE.',
    highlightsVi: [
      'Xuất chuẩn Windows ICO gồm 7 cỡ: 16, 24, 32, 48, 64, 128, 256px',
      'Không cần cài thêm thư viện ngoài (chỉ dùng math, struct, zlib)',
      'build.bat tự động gọi script này nếu chưa thấy phantom_chess.ico',
    ],
  },
  {
    filename: 'build.bat',
    titleVi: 'Script Build .EXE v4.1 Siêu Nhẹ (Loại trừ Torch/Maia3 + Nhúng Icon)',
    badge: 'v4.1 PyInstaller',
    descriptionVi:
      'Đóng gói ChessAssistant.exe siêu nhẹ (giữ nguyên loại trừ torch, torchvision, torchaudio, maia3), kiểm tra sẵn UofTCSSLab__Maia3-79M & stockfish-windows-x86-64-universal.exe, nhúng phantom_chess.ico.',
    highlightsVi: [
      'Loại trừ torch / torchvision / torchaudio / maia3 giữ file .EXE gọn nhẹ',
      'Tự kiểm tra thư mục UofTCSSLab__Maia3-79M (fallback 23M) và Stockfish Universal',
      'Nhúng --icon + --add-data + làm mới Windows Icon Cache tự động',
    ],
  },
];

/**
 * Pure transformer applying runtime export config directly onto the real repo file contents
 * (Single Source of Truth — zero duplicated Python strings inside TS).
 */
export function buildPythonSuiteFromSources(
  sources: Record<PythonSuiteFilename, string>,
  config: PythonSuiteConfig = {}
): LocalPythonFile[] {
  const sfName = config.stockfishName || 'stockfish-windows-x86-64-universal.exe';
  const maiaDir = config.maiaModelDir || 'UofTCSSLab__Maia3-79M';
  const humLevel = config.defaultHumiliation || 'humiliate';
  const targetElo = config.defaultElo || 2050;

  return PYTHON_SUITE_META.map((meta) => {
    let code = sources[meta.filename] ?? '';
    if (meta.filename === 'human_logic.py') {
      code = code
        .replaceAll('humiliation_level: str = "humiliate"', `humiliation_level: str = "${humLevel}"`)
        .replaceAll('intensity: str = "humiliate"', `intensity: str = "${humLevel}"`)
        .replaceAll('elo: int = 2050', `elo: int = ${targetElo}`);
    } else if (meta.filename === 'local_upgrade_bridge.py' || meta.filename === 'build.bat') {
      code = code
        .replaceAll('stockfish-windows-x86-64-universal.exe', sfName)
        .replaceAll('UofTCSSLab__Maia3-79M', maiaDir);
    }
    return { ...meta, code };
  });
}

const RAW_FILE_LOADERS: Record<PythonSuiteFilename, () => Promise<{ default: string }>> = {
  'human_logic.py': () => import('../../human_logic.py?raw'),
  'local_upgrade_bridge.py': () => import('../../local_upgrade_bridge.py?raw'),
  'shiro_neural_core.py': () => import('../../shiro_neural_core.py?raw'),
  'shiro_facets_plan.py': () => import('../../shiro_facets_plan.py?raw'),
  'shiro_avatar_director.py': () => import('../../shiro_avatar_director.py?raw'),
  'shiro_nim_client.py': () => import('../../shiro_nim_client.py?raw'),
  'shiro_lichess_gate.py': () => import('../../shiro_lichess_gate.py?raw'),
  'generate_phantom_icon.py': () => import('../../generate_phantom_icon.py?raw'),
  'build.bat': () => import('../../build.bat?raw'),
};

let cachedRawSourcesPromise: Promise<Record<PythonSuiteFilename, string>> | null = null;

async function loadRawSuiteSources(): Promise<Record<PythonSuiteFilename, string>> {
  if (!cachedRawSourcesPromise) {
    cachedRawSourcesPromise = Promise.all(
      PYTHON_SUITE_META.map(async (meta) => {
        const mod = await RAW_FILE_LOADERS[meta.filename]();
        return [meta.filename, mod.default] as const;
      })
    )
      .then((entries) => Object.fromEntries(entries) as Record<PythonSuiteFilename, string>)
      .catch((err) => {
        cachedRawSourcesPromise = null;
        throw err;
      });
  }
  return cachedRawSourcesPromise;
}

/**
 * Lazy-loads the real .py and .bat source files via Vite ?raw dynamic imports
 * so the main bundle stays light and always exports the exact tested repo files.
 */
export async function loadUpgradedPythonSuite(config: PythonSuiteConfig = {}): Promise<LocalPythonFile[]> {
  const sources = await loadRawSuiteSources();
  return buildPythonSuiteFromSources(sources, config);
}
