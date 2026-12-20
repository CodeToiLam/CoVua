import { Chess } from 'chess.js';

export type RepertoireCategory =
  | 'KINGS_GAMBIT'
  | 'SMITH_MORRA_GAMBIT'
  | 'STAFFORD_GAMBIT'
  | 'ROUSSEAU_GAMBIT'
  | 'BUDAPEST_GAMBIT'
  | 'FORCED_SIDELINE'
  | 'SALTY_PIVOT';

export interface RepertoireMoveChoice {
  uci: string;
  weight: number;
  lineNameVi: string;
  category: RepertoireCategory;
}

export interface RepertoireLookup {
  fenKey: string;
  side: 'w' | 'b';
  lineNameVi: string;
  category: RepertoireCategory;
  isFixedCounter: boolean;
  choices: RepertoireMoveChoice[];
}

interface RawRepertoireLine {
  movesBefore: string[];
  choices: [string, number, string, RepertoireCategory][];
}

export const REPERTOIRE_SUMMARY = {
  whitePrimary: "King's Gambit (1.e4 e5 2.f4 · Muzio khi Yandere)",
  whiteSecondary: 'Smith-Morra Gambit (vs 1...c5)',
  whiteSidelines: ['Caro-Kann Fantasy / Hillbilly', 'French Sharp (3.Nc3)'] as const,
  blackCore: [
    'Stafford Gambit (vs 1.e4 · né thì Rousseau ...f5)',
    'Budapest Gambit (vs 1.d4 · kèm bẫy Fajarowicz)',
  ] as const,
  styleLabelVi: 'Cute Brutal Gambit Girl · 4 thế tủ cố định',
} as const;

/**
 * Bộ 4 thế tủ cố định chuẩn 1 người chơi thật (đã tắt Jobava London, Najdorf, Danish, Scotch, Englund, Evans, Benko):
 *
 * TRẮNG (LUÔN mở 1.e4):
 *   1. King's Gambit (1.e4 e5 2.f4 — giữ biến Muzio thí Mã khi máu chiến / Yandere)
 *   2. Smith-Morra Gambit (vs 1...c5: 2.d4 cxd4 3.c3)
 *   + Nhánh phụ nhỏ khi đối thủ ép: Caro-Kann Fantasy/Hillbilly & French Sharp
 *
 * ĐEN:
 *   3. Stafford Gambit (vs 1.e4: 1...e5 2.Nf3 Nf6 3.Nxe5 Nc6; nếu Trắng né thì chuyển mượt sang Rousseau ...f5)
 *   4. Budapest Gambit (vs 1.d4: 1...Nf6 2.c4 e5, kèm bẫy Fajarowicz ...Ne4)
 */
const RAW_REPERTOIRE_LINES: RawRepertoireLine[] = [
  // =========================================================================
  // TRẮNG — LUÔN MỞ 1.e4
  // =========================================================================
  {
    movesBefore: [],
    choices: [['e4', 1.0, '1.e4 Tủ Gambit', 'KINGS_GAMBIT']],
  },

  // --- 1. King's Gambit (1.e4 e5 2.f4) ---
  {
    movesBefore: ['e4', 'e5'],
    choices: [['f4', 1.0, "King's Gambit!!", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4'],
    choices: [
      ['Nf3', 0.85, "King's Gambit Accepted", 'KINGS_GAMBIT'],
      ['Bc4', 0.15, "King's Gambit · Bishop", 'KINGS_GAMBIT'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5'],
    choices: [
      ['Bc4', 0.78, "King's Gambit · Muzio Setup", 'KINGS_GAMBIT'],
      ['h4', 0.22, "King's Gambit · Kieseritzky", 'KINGS_GAMBIT'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5', 'Bc4', 'g4'],
    choices: [['O-O', 1.0, "King's Gambit · Muzio thí Mã!!", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5', 'Bc4', 'g4', 'O-O', 'gxf3'],
    choices: [['Qxf3', 1.0, 'Muzio Gambit · Săn Vua f7!', 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5', 'Bc4', 'g4', 'O-O', 'gxf3', 'Qxf3', 'Qf6'],
    choices: [['e5', 0.92, 'Muzio Gambit · Phá tung trung tâm!', 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5', 'h4', 'g4'],
    choices: [['Ne5', 0.95, 'Kieseritzky · Nhảy Mã gắt', 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'd6'],
    choices: [['Bc4', 0.88, "King's Gambit Accepted · Bc4", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'd6', 'Bc4', 'h6'],
    choices: [['d4', 0.95, "King's Gambit Accepted · d4", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'Nf6'],
    choices: [['e5', 0.94, "King's Gambit · Schallopp e5", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'Be7'],
    choices: [['Bc4', 0.92, "King's Gambit · Chống Cunningham", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Bc4', 'Qh4+'],
    choices: [['Kf1', 1.0, "King's Gambit · Bishop Kf1", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'Bc5'],
    choices: [['Nf3', 0.95, "King's Gambit Declined", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'Bc5', 'Nf3', 'd6'],
    choices: [['c3', 0.92, "King's Gambit Declined · d4", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'd5'],
    choices: [['exd5', 0.96, "King's Gambit · Falkbeer", 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'd5', 'exd5', 'e4'],
    choices: [['d3', 0.94, 'Falkbeer Counter · Đập e4', 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'd5', 'exd5', 'exf4'],
    choices: [['Nf3', 0.94, 'Falkbeer · Phát triển nhanh', 'KINGS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'Nc6'],
    choices: [['Nf3', 0.94, "King's Gambit · Chống Nc6", 'KINGS_GAMBIT']],
  },

  // --- 2. Smith-Morra Gambit (vs 1...c5) ---
  {
    movesBefore: ['e4', 'c5'],
    choices: [['d4', 1.0, 'Smith-Morra Gambit Setup', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4'],
    choices: [['c3', 1.0, 'Smith-Morra Gambit!!', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'dxc3'],
    choices: [['Nxc3', 1.0, 'Smith-Morra Accepted · Mở cột c/d', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'dxc3', 'Nxc3', 'Nc6'],
    choices: [['Nf3', 0.96, 'Smith-Morra · Lên Mã f3', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'dxc3', 'Nxc3', 'Nc6', 'Nf3', 'd6'],
    choices: [['Bc4', 0.96, 'Smith-Morra · Nhắm f7!', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'dxc3', 'Nxc3', 'Nc6', 'Nf3', 'e6'],
    choices: [['Bc4', 0.96, 'Smith-Morra · Nhắm f7!', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'dxc3', 'Nxc3', 'd6'],
    choices: [['Nf3', 0.96, 'Smith-Morra · Phát triển nhanh', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'Nf6'],
    choices: [['e5', 0.95, 'Smith-Morra Declined · Đuổi Mã e5', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'Nf6', 'e5', 'Nd5'],
    choices: [['cxd4', 0.95, 'Smith-Morra · Chiếm trọn trung tâm', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'd3'],
    choices: [['Bxd3', 0.94, 'Smith-Morra Declined · Bxd3', 'SMITH_MORRA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3', 'd5'],
    choices: [['exd5', 0.92, 'Smith-Morra · Phá d5', 'SMITH_MORRA_GAMBIT']],
  },

  // --- Nhánh phụ nhỏ khi đối thủ ép Caro-Kann / French ---
  {
    movesBefore: ['e4', 'c6'],
    choices: [
      ['d4', 0.72, 'Caro-Kann Fantasy Setup', 'FORCED_SIDELINE'],
      ['Bc4', 0.28, 'Caro-Kann Hillbilly Attack', 'FORCED_SIDELINE'],
    ],
  },
  {
    movesBefore: ['e4', 'c6', 'd4', 'd5'],
    choices: [['f3', 1.0, 'Caro-Kann Fantasy Gambit!', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'c6', 'd4', 'd5', 'f3', 'dxe4'],
    choices: [['fxe4', 0.96, 'Fantasy Gambit Accepted', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'c6', 'd4', 'd5', 'f3', 'dxe4', 'fxe4', 'e5'],
    choices: [['Nf3', 0.94, 'Fantasy · Lên Mã phản công', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'c6', 'Bc4', 'd5'],
    choices: [['exd5', 0.95, 'Hillbilly Attack', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'c6', 'Bc4', 'd5', 'exd5', 'cxd5'],
    choices: [['Bb3', 0.95, 'Hillbilly · Rút Tượng Bb3', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'e6'],
    choices: [['d4', 1.0, 'French Sharp Setup', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5'],
    choices: [['Nc3', 1.0, 'French Sharp (3.Nc3)', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5', 'Nc3', 'Bb4'],
    choices: [['e5', 0.96, 'French Winawer · e5 gắt', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5', 'Nc3', 'Bb4', 'e5', 'c5'],
    choices: [['a3', 0.94, 'French Winawer · Ép Tượng a3', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5', 'Nc3', 'Nf6'],
    choices: [['Bg5', 0.94, 'French Classical · Ghim Mã Bg5', 'FORCED_SIDELINE']],
  },
  // Nhánh phụ nhỏ khác vs 1...d5 / 1...d6 / 1...Nf6
  {
    movesBefore: ['e4', 'd5'],
    choices: [['exd5', 0.98, 'Phá Scandinavian', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'd5', 'exd5', 'Qxd5'],
    choices: [['Nc3', 0.96, 'Đuổi Hậu Nc3', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'd6'],
    choices: [['d4', 0.96, 'Chiếm trung tâm vs Pirc', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['e4', 'g6'],
    choices: [['d4', 0.96, 'Chiếm trung tâm vs Modern', 'FORCED_SIDELINE']],
  },

  // =========================================================================
  // ĐEN — 3. STAFFORD GAMBIT (vs 1.e4, né → ROUSSEAU ...f5) | 4. BUDAPEST (+ FAJAROWICZ vs 1.d4)
  // =========================================================================
  {
    movesBefore: ['e4'],
    choices: [['e5', 1.0, 'Stafford / Rousseau Gambit', 'STAFFORD_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3'],
    choices: [
      ['Nf6', 0.84, 'Stafford Gambit Setup', 'STAFFORD_GAMBIT'],
      ['Nc6', 0.16, 'Rousseau Gambit Setup', 'ROUSSEAU_GAMBIT'],
    ],
  },
  // Stafford Gambit (1.e4 e5 2.Nf3 Nf6 3.Nxe5 Nc6!)
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Nxe5'],
    choices: [['Nc6', 1.0, 'Stafford Gambit!!', 'STAFFORD_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Nxe5', 'Nc6', 'Nxc6'],
    choices: [['dxc6', 1.0, 'Stafford Gambit · Mở 2 đường chéo!', 'STAFFORD_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Nxe5', 'Nc6', 'Nxc6', 'dxc6', 'd3'],
    choices: [['Bc5', 0.96, 'Stafford Gambit · Nhắm f2!', 'STAFFORD_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Nxe5', 'Nc6', 'Nxc6', 'dxc6', 'e5'],
    choices: [['Ne4', 0.96, 'Stafford Gambit · Bẫy Ne4!', 'STAFFORD_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Nxe5', 'Nc6', 'Nxc6', 'dxc6', 'Nc3'],
    choices: [['Bc5', 0.96, 'Stafford Gambit · Bc5 nhắm f2', 'STAFFORD_GAMBIT']],
  },
  // Nếu Trắng né không ăn Tốt e5 -> 3...Nc6 (nếu White 3.Bc4 sau 2...Nf6 thì ...f6 có Mã chặn, nên đi ...Nxe4 / ...Nc6 sắc bén!)
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Bc4'],
    choices: [
      ['Nxe4', 0.65, 'Stafford Declined · Đớp Tốt e4!', 'STAFFORD_GAMBIT'],
      ['Nc6', 0.35, 'Two Knights · Chờ bẫy', 'STAFFORD_GAMBIT'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'd3'],
    choices: [['Bc5', 0.86, 'Stafford Declined · Bc5 gắt', 'STAFFORD_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Nc3'],
    choices: [['Nc6', 0.86, 'Stafford Declined · Đối công', 'STAFFORD_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4'],
    choices: [['f5', 1.0, 'Rousseau Gambit (...f5)!!', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'f5', 'd3'],
    choices: [['Nf6', 0.94, 'Rousseau Gambit · Phát triển', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'f5', 'd4'],
    choices: [['fxe4', 0.95, 'Rousseau Gambit · Phá e4', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'f5', 'exf5'],
    choices: [['d5', 0.95, 'Rousseau Gambit · Đè trung tâm', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Bc4'],
    choices: [['Nc6', 0.95, 'Chuẩn bị Rousseau (...f5)', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Bc4', 'Nc6', 'Nf3'],
    choices: [['f5', 1.0, 'Rousseau Gambit (...f5)!!', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3'],
    choices: [['Nf6', 0.92, 'Đối công Vienna', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4'],
    choices: [['d5', 0.95, 'Phản đòn ...d5 chống Vienna', 'ROUSSEAU_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4'],
    choices: [['exf4', 0.85, "Nhận King's Gambit phản công", 'STAFFORD_GAMBIT']],
  },

  // --- 4. Budapest Gambit (vs 1.d4, kèm bẫy Fajarowicz ...Ne4) ---
  {
    movesBefore: ['d4'],
    choices: [['Nf6', 1.0, 'Budapest Gambit Setup', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4'],
    choices: [['e5', 1.0, 'Budapest Gambit!!', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5'],
    choices: [
      ['Ng4', 0.65, 'Budapest Gambit · Mainline Ng4', 'BUDAPEST_GAMBIT'],
      ['Ne4', 0.35, 'Budapest · Bẫy Fajarowicz!', 'BUDAPEST_GAMBIT'],
    ],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5', 'Ng4', 'Bf4'],
    choices: [['Nc6', 0.96, 'Budapest · Gây áp lực e5', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5', 'Ng4', 'Bf4', 'Nc6', 'Nf3'],
    choices: [['Bb4+', 0.96, 'Budapest · Chiếu Bb4+!', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5', 'Ng4', 'Nf3'],
    choices: [['Bc5', 0.96, 'Budapest · Nhắm thẳng f2!', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5', 'Ng4', 'e4'],
    choices: [['Nxe5', 0.95, 'Budapest · Thu hồi e5', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5', 'Ne4', 'Qc2'],
    choices: [['d5', 0.92, 'Fajarowicz · Phản đòn d5!', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5', 'Ne4', 'Nf3'],
    choices: [['b6', 0.88, 'Fajarowicz · Mở đường chéo Bb7', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5', 'Ne4', 'a3'],
    choices: [['d6', 0.90, 'Fajarowicz · Phá e5', 'BUDAPEST_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'd5'],
    choices: [['Bc5', 0.94, 'Budapest Declined · Nhắm f2', 'BUDAPEST_GAMBIT']],
  },
  // Khi Trắng né 2.c4 (vd London / Colle / Torre)
  {
    movesBefore: ['d4', 'Nf6', 'Nf3'],
    choices: [['c5', 0.88, 'Phản đòn c5 chống d4+Nf3', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Bf4'],
    choices: [['c5', 0.88, 'Phản đòn c5 chống London', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Bg5'],
    choices: [['Ne4', 0.92, 'Phản đòn Ne4 chống Trompowsky', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['c4'],
    choices: [['e5', 0.95, 'Phản đòn e5 chống English', 'FORCED_SIDELINE']],
  },
  {
    movesBefore: ['f4'],
    choices: [['e5', 0.95, "From's Gambit chống Bird", 'FORCED_SIDELINE']],
  },
];

/**
 * Nhánh phụ "đổi vị" ở nước 3–4 CHỈ kích hoạt khi bot vừa thua liên tiếp
 * và bị mistake_memory phạt nặng ở đúng thế Gambit này.
 */
const RAW_SALTY_PIVOT_LINES: RawRepertoireLine[] = [
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4'],
    choices: [['Bc4', 1.0, "King's Gambit · Bishop (đổi vị)", 'SALTY_PIVOT']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5'],
    choices: [['h4', 1.0, "King's Gambit · h4 (đổi vị)", 'SALTY_PIVOT']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4'],
    choices: [['Nf3', 1.0, 'Sicilian · đổi vị nhẹ', 'SALTY_PIVOT']],
  },
  {
    movesBefore: ['e4', 'c6', 'd4', 'd5'],
    choices: [['e5', 1.0, 'Caro-Kann · đổi vị nhẹ', 'SALTY_PIVOT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6', 'Nxe5'],
    choices: [['d6', 1.0, 'Petrov (đổi vị né bẫy)', 'SALTY_PIVOT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4'],
    choices: [['Bc5', 1.0, 'Italian · Bc5 (đổi vị)', 'SALTY_PIVOT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'dxe5'],
    choices: [['Ne4', 1.0, 'Fajarowicz (đổi vị bẫy)', 'SALTY_PIVOT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'e5', 'd5'],
    choices: [['Bc5', 1.0, 'Budapest Declined (đổi vị)', 'SALTY_PIVOT']],
  },
];

function normalizeKey(fen: string): string {
  const parts = fen.trim().split(/\s+/);
  return `${parts[0]} ${parts[1]}`;
}

function compileLines(lines: RawRepertoireLine[]): Map<string, RepertoireLookup> {
  const map = new Map<string, RepertoireLookup>();
  for (const line of lines) {
    const chess = new Chess();
    let valid = true;
    for (const san of line.movesBefore) {
      const moved = chess.move(san);
      if (!moved) {
        valid = false;
        break;
      }
    }
    if (!valid) continue;

    const fenKey = normalizeKey(chess.fen());
    const side = chess.turn();
    const compiledChoices: RepertoireMoveChoice[] = [];

    for (const [san, weight, lineNameVi, category] of line.choices) {
      const sim = new Chess(chess.fen());
      const mv = sim.move(san);
      if (!mv) continue;
      compiledChoices.push({
        uci: `${mv.from}${mv.to}${mv.promotion || ''}`,
        weight,
        lineNameVi,
        category,
      });
    }

    if (compiledChoices.length === 0) continue;
    compiledChoices.sort((a, b) => b.weight - a.weight);

    const existing = map.get(fenKey);
    if (!existing) {
      map.set(fenKey, {
        fenKey,
        side,
        lineNameVi: compiledChoices[0].lineNameVi,
        category: compiledChoices[0].category,
        isFixedCounter: compiledChoices[0].category === 'FORCED_SIDELINE',
        choices: compiledChoices,
      });
    }
  }
  return map;
}

let cachedRepertoire: Map<string, RepertoireLookup> | null = null;
let cachedSaltyPivots: Map<string, RepertoireLookup> | null = null;

export function getCompiledRepertoire(): Map<string, RepertoireLookup> {
  if (!cachedRepertoire) {
    cachedRepertoire = compileLines(RAW_REPERTOIRE_LINES);
  }
  return cachedRepertoire;
}

export function getCompiledSaltyPivots(): Map<string, RepertoireLookup> {
  if (!cachedSaltyPivots) {
    cachedSaltyPivots = compileLines(RAW_SALTY_PIVOT_LINES);
  }
  return cachedSaltyPivots;
}

export function lookupRepertoire(fen: string): RepertoireLookup | null {
  return getCompiledRepertoire().get(normalizeKey(fen)) || null;
}

export function lookupSaltyPivot(fen: string): RepertoireLookup | null {
  return getCompiledSaltyPivots().get(normalizeKey(fen)) || null;
}

export function exportRepertoireAsPlainBook(): Record<string, [string, number][]> {
  const rep = getCompiledRepertoire();
  const out: Record<string, [string, number][]> = {};
  for (const [fenKey, entry] of rep.entries()) {
    out[fenKey] = entry.choices.map((ch) => [ch.uci, ch.weight]);
  }
  return out;
}
