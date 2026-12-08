import { Chess } from 'chess.js';

export type RepertoireCategory =
  | 'VIENNA_GAMBIT'
  | 'EVANS_GAMBIT'
  | 'SICILIAN_DRAGON'
  | 'BENKO_GAMBIT'
  | 'MARSHALL_ATTACK'
  | 'FIXED_COUNTER';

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
  movesBefore: string[]; // SAN moves leading to the target position
  choices: [string, number, string, RepertoireCategory][]; // [SAN move, weight, Vietnamese line label, category]
}

export const REPERTOIRE_SUMMARY = {
  whitePrimary: 'Vienna Gambit',
  whiteSecondary: 'Evans Gambit',
  blackCore: ['Sicilian Dragon', 'Benko Gambit', 'Marshall Attack'] as const,
  styleLabelVi: 'Điên cuồng (Thí quân · Săn Vua · Tấn công tổng lực)',
} as const;

/**
 * Declarative SAN opening trees compiled at load-time via chess.js into exact FEN keys.
 * Guarantees 100% legal UCI moves, zero FEN typos, and automatic transposition matching.
 *
 * WHITE:
 *   - Primary (~82% vs 1...e5): Vienna Gambit (1.e4 e5 2.Nc3 -> 3.f4!)
 *   - Secondary (~18% vs 1...e5): Evans Gambit (1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5 4.b4!!)
 *   - Fixed Non-Random Counters vs non-e5: Grand Prix Attack (vs c5), Fantasy Gambit (vs c6),
 *     Classical/f4 Attack (vs e6), Austrian Attack (vs d6/g6), Four Pawns Attack (vs Nf6), Fried Liver (vs 3...Nf6).
 *
 * BLACK:
 *   - Core 1 (vs 1.e4, 62%): Sicilian Dragon (1...c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4 Nf6 5.Nc3 g6!)
 *   - Core 2 (vs 1.e4, 38%): Marshall Attack (1...e5 2.Nf3 Nc6 3.Bb5 a6 4.Ba4 Nf6 5.O-O Be7 6.Re1 b5 7.Bb3 O-O 8.c3 d5!!)
 *   - Core 3 (vs 1.d4, 98%): Benko Gambit (1...Nf6 2.c4 c5 3.d5 b5!! 4.cxb5 a6!)
 *   - Fixed Non-Random Counters vs deviations: London c5+Qb6, Trompowsky Ne4+c5, Jobava d5+c5,
 *     Colle c5->Benko, Anti-Marshall Bb7, Alapin Nf6, Grand Prix Tal d5, Two Knights Na5,
 *     English 1...e5, Reti 1...Nf6+c5, Bird From's Gambit 1...e5!!, Nimzo-Larsen 1...e5.
 */
const RAW_REPERTOIRE_LINES: RawRepertoireLine[] = [
  // =========================================================================
  // WHITE REPERTOIRE — PRIMARY: VIENNA GAMBIT | SECONDARY: EVANS GAMBIT
  // =========================================================================
  {
    movesBefore: [],
    choices: [['e4', 1.0, 'Vienna / Evans Gambit', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5'],
    choices: [
      ['Nc3', 0.82, 'Vienna Gambit (Chủ đạo)', 'VIENNA_GAMBIT'],
      ['Nf3', 0.18, 'Evans Gambit (Lối phụ)', 'EVANS_GAMBIT'],
    ],
  },

  // --- Vienna Gambit Main Trees (1.e4 e5 2.Nc3 ...) ---
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6'],
    choices: [['f4', 0.96, 'Vienna Gambit', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'exf4'],
    choices: [['e5', 0.96, 'Vienna Gambit Accepted · Đuổi Mã', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'exf4', 'e5', 'Qe7'],
    choices: [['Qe2', 0.96, 'Vienna Gambit · Ghim Mã', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'exf4', 'e5', 'Ng8'],
    choices: [
      ['Nf3', 0.78, 'Vienna Gambit · Đè chết đối thủ', 'VIENNA_GAMBIT'],
      ['d4', 0.22, 'Vienna Gambit · Chiếm trung tâm', 'VIENNA_GAMBIT'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5'],
    choices: [['fxe5', 0.96, 'Vienna Gambit Mainline', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5', 'fxe5', 'Nxe4'],
    choices: [
      ['Qf3', 0.72, 'Vienna Gambit · Biến Hậu điên cuồng', 'VIENNA_GAMBIT'],
      ['Nf3', 0.28, 'Vienna Gambit · Phát triển sắc', 'VIENNA_GAMBIT'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5', 'fxe5', 'Nxe4', 'Qf3', 'Nc6'],
    choices: [['Bb5', 0.92, 'Vienna Gambit · Ghim Mã c6', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5', 'fxe5', 'Nxe4', 'Qf3', 'f5'],
    choices: [['d3', 0.92, 'Vienna Gambit · Phá ổ trung tâm', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5', 'fxe5', 'Nxe4', 'Nf3', 'Be7'],
    choices: [['d4', 0.92, 'Vienna Gambit · Đập trung tâm', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5', 'fxe5', 'Nxe4', 'Nf3', 'Bc5'],
    choices: [['d4', 0.94, 'Vienna Gambit · Ép Tượng c5', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5', 'fxe5', 'Nxe4', 'Nf3', 'Bg4'],
    choices: [['Qe2', 0.92, 'Vienna Gambit · Bẫy Mã e4', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'Nc6'],
    choices: [['fxe5', 0.94, 'Vienna Gambit · Hốt e5', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'Nc6', 'fxe5', 'Nxe5'],
    choices: [['d4', 0.96, 'Vienna Gambit · Đuổi Mã lấy không gian', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'Bc5'],
    choices: [['fxe5', 0.95, 'Vienna Gambit · Trừng phạt Bc5', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd6'],
    choices: [['Nf3', 0.92, 'Vienna Gambit Declined', 'VIENNA_GAMBIT']],
  },

  // --- Vienna Gambit vs 2...Nc6 (Hamppe-Muzio / Pierce / Copycat Qg4) ---
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6'],
    choices: [
      ['f4', 0.86, 'Vienna Gambit · Hamppe-Muzio', 'VIENNA_GAMBIT'],
      ['Bc4', 0.14, 'Vienna Attack · Bẫy Qg4', 'VIENNA_GAMBIT'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'exf4'],
    choices: [['Nf3', 0.95, 'Vienna Gambit · Pierce / Muzio', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'exf4', 'Nf3', 'g5'],
    choices: [
      ['Bc4', 0.68, 'Hamppe-Muzio Gambit · Thí Mã điên cuồng', 'VIENNA_GAMBIT'],
      ['h4', 0.32, 'Pierce Attack · Xé cánh Vua', 'VIENNA_GAMBIT'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'exf4', 'Nf3', 'g5', 'Bc4', 'g4'],
    choices: [['O-O', 0.94, 'Hamppe-Muzio!! Thí Mã nổ tung cột f', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'exf4', 'Nf3', 'g5', 'Bc4', 'Bg7'],
    choices: [['d4', 0.92, 'Vienna Gambit · Tràn trung tâm', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'exf4', 'Nf3', 'd6'],
    choices: [['d4', 0.92, 'Vienna Gambit · Chiếm trung tâm', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'exf4', 'Nf3', 'Be7'],
    choices: [['Bc4', 0.92, 'Vienna Gambit · Ngắm thẳng f7', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'Bc5'],
    choices: [['Nf3', 0.94, 'Vienna Gambit · Giữ áp lực f4', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'f4', 'd6'],
    choices: [['Nf3', 0.94, 'Vienna Gambit · Chuẩn bị Bc4', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'Bc4', 'Bc5'],
    choices: [['Qg4', 0.95, 'Vienna Qg4!! Tấn công g7 tức thì', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nc6', 'Bc4', 'Nf6'],
    choices: [['f4', 0.78, 'Vienna Gambit · Trì hoãn f4', 'VIENNA_GAMBIT'], ['d3', 0.22, 'Vienna · Chuẩn bị f4', 'VIENNA_GAMBIT']],
  },

  // --- Vienna Gambit vs 2...Bc5 / 2...d6 / 2...Bb4 ---
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Bc5'],
    choices: [['f4', 0.94, 'Vienna Gambit vs Bc5', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Bc5', 'f4', 'd6'],
    choices: [['Nf3', 0.94, 'Vienna Gambit · Ép cánh Vua', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Bc5', 'f4', 'exf4'],
    choices: [['Nf3', 0.94, 'Vienna Gambit Accepted', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'd6'],
    choices: [['f4', 0.94, 'Vienna Gambit vs Philidor', 'VIENNA_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Bb4'],
    choices: [['Qg4', 0.85, 'Vienna Qg4 · Phạt Bb4', 'VIENNA_GAMBIT'], ['f4', 0.15, 'Vienna Gambit', 'VIENNA_GAMBIT']],
  },

  // --- Evans Gambit Secondary Tree (1.e4 e5 2.Nf3 ...) ---
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6'],
    choices: [['Bc4', 0.98, 'Evans Gambit Setup', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5'],
    choices: [['b4', 0.98, 'Evans Gambit!!', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'b4', 'Bxb4'],
    choices: [['c3', 0.98, 'Evans Gambit Accepted', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'b4', 'Bxb4', 'c3', 'Ba5'],
    choices: [['d4', 0.96, 'Evans Gambit · Đập trung tâm d4!', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'b4', 'Bxb4', 'c3', 'Ba5', 'd4', 'exd4'],
    choices: [['O-O', 0.94, 'Evans Gambit · Nhập thành thí thêm Tốt!', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'b4', 'Bxb4', 'c3', 'Bc5'],
    choices: [['d4', 0.96, 'Evans Gambit · Đập c5 + trung tâm', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'b4', 'Bxb4', 'c3', 'Be7'],
    choices: [['d4', 0.96, 'Evans Gambit · Xé trung tâm', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'b4', 'Bxb4', 'c3', 'Bd6'],
    choices: [['d4', 0.96, 'Evans Gambit · Đè trung tâm', 'EVANS_GAMBIT']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Bc5', 'b4', 'Bb6'],
    choices: [
      ['a4', 0.80, 'Evans Declined · Đẩy bão Tốt cánh Hậu', 'EVANS_GAMBIT'],
      ['b5', 0.20, 'Evans Declined · Đuổi Mã c6', 'EVANS_GAMBIT'],
    ],
  },
  // Black dodges Evans with 3...Nf6 -> Fixed Manic Fried Liver!
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Nf6'],
    choices: [['Ng5', 0.95, 'Ứng biến cố định: Fried Liver Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Nf6', 'Ng5', 'd5'],
    choices: [['exd5', 0.98, 'Ứng biến cố định: Fried Liver', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Nf6', 'Ng5', 'd5', 'exd5', 'Nxd5'],
    choices: [['Nxf7', 0.96, 'Fried Liver!! Thí Mã băm Vua f7', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Nf6', 'Ng5', 'd5', 'exd5', 'Na5'],
    choices: [['Bb5+', 0.96, 'Ứng biến cố định: Ép chiếu Bb5+', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nf6'],
    choices: [['Nc3', 0.85, 'Ứng biến cố định: Chuyển về Vienna', 'VIENNA_GAMBIT'], ['Nxe5', 0.15, 'Ứng biến cố định: Đập Petroff', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'd6'],
    choices: [['d4', 0.96, 'Ứng biến cố định: Phá Philidor', 'FIXED_COUNTER']],
  },

  // --- WHITE FIXED ANTI-DEVIATIONS (Non-1...e5 — Fixed Vienna/Manic DNA, Never Random) ---
  // vs Sicilian (1...c5): Grand Prix Attack (Nc3 + f4!)
  {
    movesBefore: ['e4', 'c5'],
    choices: [['Nc3', 0.96, 'Ứng biến cố định: Grand Prix Attack (DNA Vienna)', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'Nc6'],
    choices: [['f4', 0.96, 'Ứng biến cố định: Grand Prix f4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'd6'],
    choices: [['f4', 0.96, 'Ứng biến cố định: Grand Prix f4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'e6'],
    choices: [['f4', 0.96, 'Ứng biến cố định: Grand Prix f4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'g6'],
    choices: [['f4', 0.96, 'Ứng biến cố định: Grand Prix f4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'Nc6', 'f4', 'g6'],
    choices: [['Nf3', 0.94, 'Grand Prix · Chuẩn bị Bb5/Bc4', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'Nc6', 'f4', 'g6', 'Nf3', 'Bg7'],
    choices: [['Bb5', 0.72, 'Grand Prix · Tấn công trực diện', 'FIXED_COUNTER'], ['Bc4', 0.28, 'Grand Prix · Nhắm f7', 'FIXED_COUNTER']],
  },

  // vs Caro-Kann (1...c6): Fantasy Gambit (2.d4 d5 3.f3!!)
  {
    movesBefore: ['e4', 'c6'],
    choices: [['d4', 0.96, 'Ứng biến cố định: Caro-Kann Fantasy', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c6', 'd4', 'd5'],
    choices: [['f3', 0.95, 'Ứng biến cố định: Fantasy Gambit f3!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c6', 'd4', 'd5', 'f3', 'dxe4'],
    choices: [['fxe4', 0.96, 'Fantasy Gambit · Chiếm trung tâm', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c6', 'd4', 'd5', 'f3', 'e6'],
    choices: [['Nc3', 0.94, 'Fantasy Gambit · Triển khai nhanh', 'FIXED_COUNTER']],
  },

  // vs French (1...e6): Sharp Steinitz + f4!
  {
    movesBefore: ['e4', 'e6'],
    choices: [['d4', 0.96, 'Ứng biến cố định: French Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5'],
    choices: [['Nc3', 0.96, 'Ứng biến cố định: French Classical Nc3', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5', 'Nc3', 'Nf6'],
    choices: [['e5', 0.78, 'Ứng biến cố định: French Steinitz e5-f4!', 'FIXED_COUNTER'], ['Bg5', 0.22, 'Ứng biến cố định: French Bg5', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5', 'Nc3', 'Nf6', 'e5', 'Nfd7'],
    choices: [['f4', 0.96, 'French Steinitz · Xung phong f4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5', 'Nc3', 'Bb4'],
    choices: [['e5', 0.96, 'Ứng biến cố định: Winawer e5!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e6', 'd4', 'd5', 'Nc3', 'dxe4'],
    choices: [['Nxe4', 0.98, 'Ứng biến cố định: Đánh Rubinstein', 'FIXED_COUNTER']],
  },

  // vs Scandinavian (1...d5)
  {
    movesBefore: ['e4', 'd5'],
    choices: [['exd5', 0.98, 'Ứng biến cố định: Phạt Scandinavian', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'd5', 'exd5', 'Qxd5'],
    choices: [['Nc3', 0.98, 'Ứng biến cố định: Đuổi Hậu lấy nhịp', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'd5', 'exd5', 'Nf6'],
    choices: [['d4', 0.85, 'Ứng biến cố định: Đè trung tâm', 'FIXED_COUNTER'], ['c4', 0.15, 'Ứng biến cố định: Giữ Tốt d5', 'FIXED_COUNTER']],
  },

  // vs Pirc / Modern (1...d6 / 1...g6): Austrian Attack (d4 + Nc3 + f4!)
  {
    movesBefore: ['e4', 'd6'],
    choices: [['d4', 0.96, 'Ứng biến cố định: Austrian Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'd6', 'd4', 'Nf6'],
    choices: [['Nc3', 0.96, 'Ứng biến cố định: Austrian Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'd6', 'd4', 'Nf6', 'Nc3', 'g6'],
    choices: [['f4', 0.96, 'Ứng biến cố định: Austrian Attack f4!!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'g6'],
    choices: [['d4', 0.96, 'Ứng biến cố định: Austrian Attack vs Modern', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'g6', 'd4', 'Bg7'],
    choices: [['Nc3', 0.96, 'Ứng biến cố định: Austrian Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'g6', 'd4', 'Bg7', 'Nc3', 'd6'],
    choices: [['f4', 0.96, 'Ứng biến cố định: Austrian Attack f4!!', 'FIXED_COUNTER']],
  },

  // vs Alekhine (1...Nf6): Four Pawns Attack!
  {
    movesBefore: ['e4', 'Nf6'],
    choices: [['e5', 0.96, 'Ứng biến cố định: Four Pawns Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'Nf6', 'e5', 'Nd5'],
    choices: [['d4', 0.96, 'Ứng biến cố định: Four Pawns Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'Nf6', 'e5', 'Nd5', 'd4', 'd6'],
    choices: [['c4', 0.96, 'Ứng biến cố định: Four Pawns Attack', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'Nf6', 'e5', 'Nd5', 'd4', 'd6', 'c4', 'Nb6'],
    choices: [['f4', 0.96, 'Ứng biến cố định: Four Pawns f4!!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'b6'],
    choices: [['d4', 0.96, 'Ứng biến cố định: Phá Owen', 'FIXED_COUNTER']],
  },

  // =========================================================================
  // BLACK REPERTOIRE — 3 CORE SYSTEMS: SICILIAN DRAGON · BENKO GAMBIT · MARSHALL ATTACK
  // + FIXED NON-RANDOM COUNTERS FOR ALL DEVIATIONS
  // =========================================================================
  {
    movesBefore: ['e4'],
    choices: [
      ['c5', 0.62, 'Sicilian Dragon', 'SICILIAN_DRAGON'],
      ['e5', 0.38, 'Marshall Attack', 'MARSHALL_ATTACK'],
    ],
  },

  // --- CORE 1 (BLACK): SICILIAN DRAGON ---
  {
    movesBefore: ['e4', 'c5', 'Nf3'],
    choices: [['d6', 0.94, 'Sicilian Dragon Setup', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4'],
    choices: [['cxd4', 1.0, 'Sicilian Dragon', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4'],
    choices: [['Nf6', 1.0, 'Sicilian Dragon', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3'],
    choices: [['g6', 1.0, 'Sicilian Dragon!!', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'Be3'],
    choices: [['Bg7', 1.0, 'Sicilian Dragon · Tượng Rồng g7', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'Be3', 'Bg7', 'f3'],
    choices: [['O-O', 1.0, 'Sicilian Dragon · Yugoslav Battle', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'Be3', 'Bg7', 'f3', 'O-O', 'Qd2'],
    choices: [['Nc6', 1.0, 'Sicilian Dragon · Chuẩn bị d5/Rc8', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'Be3', 'Bg7', 'f3', 'O-O', 'Qd2', 'Nc6', 'O-O-O'],
    choices: [['d5', 0.90, 'Sicilian Dragon · Nổ trung tâm d5!!', 'SICILIAN_DRAGON'], ['Nxd4', 0.10, 'Sicilian Dragon · Đổi phá lá chắn', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'Be3', 'Bg7', 'f3', 'O-O', 'Qd2', 'Nc6', 'Bc4'],
    choices: [['Bd7', 0.78, 'Sicilian Dragon · Chuẩn bị Rc8-Ne5', 'SICILIAN_DRAGON'], ['Nxd4', 0.22, 'Sicilian Dragon · Phá trung tâm', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'Be2'],
    choices: [['Bg7', 1.0, 'Sicilian Dragon Classical', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'Bc4'],
    choices: [['Bg7', 1.0, 'Sicilian Dragon', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'f4'],
    choices: [['Bg7', 0.85, 'Sicilian Dragon · Levenfish', 'SICILIAN_DRAGON'], ['Nc6', 0.15, 'Sicilian Dragon · Phản kích', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'd4', 'cxd4', 'Nxd4', 'Nf6', 'Nc3', 'g6', 'g3'],
    choices: [['Bg7', 1.0, 'Sicilian Dragon', 'SICILIAN_DRAGON']],
  },
  // Anti-Sicilians -> Fixed Dragon/Sharp Counters
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'Bb5+'],
    choices: [['Bd7', 0.94, 'Ứng biến cố định: Đổi Tượng Moscow', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nf3', 'd6', 'Bc4'],
    choices: [['Nf6', 0.94, 'Ứng biến cố định: Ép e4', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3'],
    choices: [['Nc6', 0.94, 'Ứng biến cố định: Khung Dragon chống Nc3', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'Nc6', 'f4'],
    choices: [['g6', 0.95, 'Ứng biến cố định: Dragon chống Grand Prix', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'Nc6', 'g3'],
    choices: [['g6', 0.95, 'Ứng biến cố định: Dragon chống Closed Sicilian', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'Nc3', 'Nc6', 'Nf3'],
    choices: [['g6', 0.92, 'Sicilian Dragon · Kéo về fianchetto', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['e4', 'c5', 'c3'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: Phá Alapin bằng Nf6!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'c3', 'Nf6', 'e5'],
    choices: [['Nd5', 0.98, 'Ứng biến cố định: Alapin Counter', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'f4'],
    choices: [['d5', 0.95, 'Ứng biến cố định: Tal Gambit chống f4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'Bc4'],
    choices: [['e6', 0.94, 'Ứng biến cố định: Phá Bowdler bằng e6-d5', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4'],
    choices: [['cxd4', 0.98, 'Ứng biến cố định: Nhận Smith-Morra', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'c5', 'd4', 'cxd4', 'c3'],
    choices: [['dxc3', 0.95, 'Ứng biến cố định: Hốt Tốt Smith-Morra', 'FIXED_COUNTER']],
  },

  // --- CORE 2 (BLACK): MARSHALL ATTACK (1.e4 e5 2.Nf3 Nc6 3.Bb5 ...) ---
  {
    movesBefore: ['e4', 'e5', 'Nf3'],
    choices: [['Nc6', 0.98, 'Marshall Attack Setup', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5'],
    choices: [['a6', 0.98, 'Marshall Attack · Morphy a6', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4'],
    choices: [['Nf6', 0.98, 'Marshall Attack · Triển khai Nf6', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O'],
    choices: [['Be7', 0.98, 'Marshall Attack · Chuẩn bị b5-O-O-d5', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1'],
    choices: [['b5', 0.98, 'Marshall Attack · Đuổi Tượng b5', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3'],
    choices: [['O-O', 0.98, 'Marshall Attack · Chờ 8.c3 để nổ d5!!', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'c3'],
    choices: [['d5', 1.0, 'Marshall Attack!! Thí Tốt d5 tổng lực', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'c3', 'd5', 'exd5'],
    choices: [['Nxd5', 1.0, 'Marshall Attack · Nổ trung tâm', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'c3', 'd5', 'exd5', 'Nxd5', 'Nxe5'],
    choices: [['Nxe5', 1.0, 'Marshall Attack · Mở đường cho Tượng & Hậu', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'c3', 'd5', 'exd5', 'Nxd5', 'Nxe5', 'Nxe5', 'Rxe5'],
    choices: [['c6', 0.98, 'Marshall Attack Mainline · Chuẩn bị Bd6-Qh4!', 'MARSHALL_ATTACK']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'c3', 'd5', 'exd5', 'Nxd5', 'Nxe5', 'Nxe5', 'Rxe5', 'c6', 'd4'],
    choices: [['Bd6', 0.98, 'Marshall Attack · Đuổi Xe chuẩn bị Qh4!!', 'MARSHALL_ATTACK']],
  },
  // Anti-Marshall fixed counters
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'a4'],
    choices: [['Bb7', 0.95, 'Ứng biến cố định: Chống Anti-Marshall a4', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'h3'],
    choices: [['Bb7', 0.95, 'Ứng biến cố định: Chống Anti-Marshall h3', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Ba4', 'Nf6', 'O-O', 'Be7', 'Re1', 'b5', 'Bb3', 'O-O', 'd4'],
    choices: [['d6', 0.94, 'Ứng biến cố định: Chống Anti-Marshall d4', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bb5', 'a6', 'Bxc6'],
    choices: [['dxc6', 0.98, 'Ứng biến cố định: Chống Exchange Ruy Lopez', 'FIXED_COUNTER']],
  },
  // White dodges Ruy Lopez after 1.e4 e5 2.Nf3 Nc6 -> Fixed Aggressive Counters
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: Two Knights Phản Công', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Nf6', 'Ng5'],
    choices: [['d5', 0.98, 'Ứng biến cố định: Đập Ng5 bằng d5!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Nf6', 'Ng5', 'd5', 'exd5'],
    choices: [
      ['Na5', 0.78, 'Ứng biến cố định: Polerio Counter', 'FIXED_COUNTER'],
      ['b5', 0.22, 'Ứng biến cố định: Ulvestad Gambit Điên Cuồng!', 'FIXED_COUNTER'],
    ],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Bc4', 'Nf6', 'Nc3'],
    choices: [['Nxe4', 0.92, 'Ứng biến cố định: Fork Trick Nxe4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'd4'],
    choices: [['exd4', 0.98, 'Ứng biến cố định: Chống Scotch', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'd4', 'exd4', 'Nxd4'],
    choices: [['Nf6', 0.94, 'Ứng biến cố định: Scotch Schmidt Nf6!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Nc3'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: Four Knights', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nf3', 'Nc6', 'Nc3', 'Nf6', 'Bb5'],
    choices: [['Nd4', 0.94, 'Ứng biến cố định: Rubinstein Nd4! Phản công', 'FIXED_COUNTER']],
  },
  // White plays Vienna / Bishop / King's Gambit vs 1...e5 -> Fixed Counters
  {
    movesBefore: ['e4', 'e5', 'Nc3'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: Phá Vienna bằng Nf6-d5', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4'],
    choices: [['d5', 0.98, 'Ứng biến cố định: Đập Vienna Gambit bằng d5!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Nc3', 'Nf6', 'f4', 'd5', 'fxe5'],
    choices: [['Nxe4', 0.98, 'Ứng biến cố định: Đóng cọc Mã e4', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'Bc4'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: Ép e4 vs Bishop Opening', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4'],
    choices: [['exf4', 0.94, 'Ứng biến cố định: Nhận & Đập King Gambit', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'f4', 'exf4', 'Nf3'],
    choices: [['g5', 0.92, 'Ứng biến cố định: Giữ Tốt f4 & Xung phong g5!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['e4', 'e5', 'd4'],
    choices: [['exd4', 0.98, 'Ứng biến cố định: Nhận Center Game', 'FIXED_COUNTER']],
  },

  // --- CORE 3 (BLACK): BENKO GAMBIT (1.d4 Nf6 2.c4 c5 3.d5 b5!!) ---
  {
    movesBefore: ['d4'],
    choices: [['Nf6', 0.98, 'Benko Gambit Setup', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4'],
    choices: [['c5', 0.98, 'Benko Gambit · Khiêu chiến d5', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5'],
    choices: [['b5', 1.0, 'Benko Gambit!! Thí Tốt mở 2 cột a-b', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'cxb5'],
    choices: [['a6', 1.0, 'Benko Gambit Accepted · Xé toang cánh Hậu', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'cxb5', 'a6', 'bxa6'],
    choices: [
      ['g6', 0.65, 'Benko Gambit Mainline · Tượng Rồng a1-h8', 'BENKO_GAMBIT'],
      ['Bxa6', 0.35, 'Benko Gambit · Cắt quyền nhập thành', 'BENKO_GAMBIT'],
    ],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'cxb5', 'a6', 'bxa6', 'g6', 'Nc3'],
    choices: [['Bxa6', 0.96, 'Benko Gambit · Tước nhập thành Trắng', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'cxb5', 'a6', 'b6'],
    choices: [
      ['d6', 0.65, 'Benko Half-Accepted · Giữ sức ép b6', 'BENKO_GAMBIT'],
      ['Qxb6', 0.35, 'Benko Half-Accepted · Hốt Tốt b6', 'BENKO_GAMBIT'],
    ],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'cxb5', 'a6', 'e3'],
    choices: [['g6', 0.90, 'Benko Gambit · Fianchetto g6-Bg7', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'cxb5', 'a6', 'f3'],
    choices: [['e6', 0.92, 'Benko Gambit · Đánh sập trung tâm e6!', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'cxb5', 'a6', 'Nc3'],
    choices: [['axb5', 0.96, 'Benko Gambit · Tràn Tốt cánh Hậu', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'Nf3'],
    choices: [['g6', 0.78, 'Benko Declined · Khung Dragon-Benko', 'BENKO_GAMBIT'], ['bxc4', 0.22, 'Benko Declined · Phá c4', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'a4'],
    choices: [['b4', 0.94, 'Benko Declined · Khóa chết cánh Hậu', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'd5', 'b5', 'Qc2'],
    choices: [['bxc4', 0.92, 'Benko Declined · Ăn c4 mở cột', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'Nf3'],
    choices: [['cxd4', 0.94, 'Ứng biến cố định: Đổi d4 phá kết cấu', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'Nf3', 'cxd4', 'Nxd4'],
    choices: [['e5', 0.80, 'Ứng biến cố định: Đuổi Mã e5!', 'FIXED_COUNTER'], ['g6', 0.20, 'Ứng biến cố định: Chuyển Dragon g6', 'SICILIAN_DRAGON']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'e3'],
    choices: [['cxd4', 0.94, 'Ứng biến cố định: Phá trung tâm', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'c4', 'c5', 'dxc5'],
    choices: [['e6', 0.94, 'Ứng biến cố định: Lấy lại c5 + phát triển', 'FIXED_COUNTER']],
  },

  // --- BLACK FIXED COUNTERS VS NON-BENKO 1.d4 LINES (London / Trompowsky / Jobava / Colle) ---
  {
    movesBefore: ['d4', 'Nf6', 'Bf4'],
    choices: [['c5', 0.96, 'Ứng biến cố định: Phá London bằng c5-Qb6', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Bf4', 'c5', 'e3'],
    choices: [['Qb6', 0.96, 'Ứng biến cố định: Đánh thẳng b2 phá London!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Bf4', 'c5', 'c3'],
    choices: [['Qb6', 0.94, 'Ứng biến cố định: Ép cánh Hậu London', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Bf4', 'c5', 'd5'],
    choices: [['Qb6', 0.94, 'Ứng biến cố định: Phản công b2', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Bg5'],
    choices: [['Ne4', 0.96, 'Ứng biến cố định: Phản công Trompowsky Ne4!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Bg5', 'Ne4', 'Bf4'],
    choices: [['c5', 0.96, 'Ứng biến cố định: Đập cánh Hậu Trompowsky', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Nc3'],
    choices: [['d5', 0.96, 'Ứng biến cố định: Chống Jobava London', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Nc3', 'd5', 'Bf4'],
    choices: [['c5', 0.96, 'Ứng biến cố định: Đập trung tâm Jobava', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Nf3'],
    choices: [['c5', 0.96, 'Ứng biến cố định: Kéo Colle/Torre về Benko!', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Nf3', 'c5', 'd5'],
    choices: [['b5', 0.98, 'Benko Gambit!! Chuyển thế thành công', 'BENKO_GAMBIT']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'Nf3', 'c5', 'e3'],
    choices: [['g6', 0.94, 'Ứng biến cố định: Fianchetto chống Colle', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['d4', 'Nf6', 'e3'],
    choices: [['c5', 0.96, 'Ứng biến cố định: Phá Colle bằng c5', 'FIXED_COUNTER']],
  },

  // --- BLACK FIXED COUNTERS VS NON-e4 / NON-d4 MOVE 1 (English / Reti / Bird / Larsen / g3) ---
  {
    movesBefore: ['c4'],
    choices: [['e5', 0.96, 'Ứng biến cố định: Đảo Sicilian chống English', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['c4', 'e5', 'Nc3'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: English Counter Nf6', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['c4', 'e5', 'Nc3', 'Nf6', 'g3'],
    choices: [['d5', 0.94, 'Ứng biến cố định: Nổ trung tâm d5!', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['c4', 'e5', 'g3'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: Chuẩn bị d5 chống English', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['Nf3'],
    choices: [['Nf6', 0.96, 'Ứng biến cố định: Hướng Benko chống Réti', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['Nf3', 'Nf6', 'c4'],
    choices: [['c5', 0.96, 'Ứng biến cố định: Phản công c5 chống Réti', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['Nf3', 'Nf6', 'g3'],
    choices: [['d5', 0.96, 'Ứng biến cố định: Chiếm trung tâm d5 chống Réti', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['f4'],
    choices: [['e5', 0.96, "Ứng biến cố định: From's Gambit Điên Cuồng!!", 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['f4', 'e5', 'fxe5'],
    choices: [['d6', 0.98, "From's Gambit · Xé toang cánh Vua Trắng", 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['f4', 'e5', 'fxe5', 'd6', 'exd6'],
    choices: [['Bxd6', 0.98, "From's Gambit · Ngắm thẳng h2!", 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['b3'],
    choices: [['e5', 0.96, 'Ứng biến cố định: Đè trung tâm chống Nimzo-Larsen', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['b3', 'e5', 'Bb2'],
    choices: [['Nc6', 0.96, 'Ứng biến cố định: Bảo vệ e5 & phát triển nhanh', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['g3'],
    choices: [['d5', 0.96, 'Ứng biến cố định: Chiếm trung tâm chống g3', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['g3', 'd5', 'Bg2'],
    choices: [['e5', 0.96, 'Ứng biến cố định: Cặp Tốt e5-d5 áp đảo', 'FIXED_COUNTER']],
  },
  {
    movesBefore: ['Nc3'],
    choices: [['d5', 0.96, 'Ứng biến cố định: Đẩy d5 chống Van Geet', 'FIXED_COUNTER']],
  },
];

let _compiledMap: Map<string, RepertoireLookup> | null = null;

function buildCompiledRepertoire(): Map<string, RepertoireLookup> {
  const map = new Map<string, RepertoireLookup>();
  for (const line of RAW_REPERTOIRE_LINES) {
    const chess = new Chess();
    let validPrefix = true;
    for (const san of line.movesBefore) {
      try {
        const res = chess.move(san);
        if (!res) {
          validPrefix = false;
          break;
        }
      } catch {
        validPrefix = false;
        break;
      }
    }
    if (!validPrefix) continue;

    const fenParts = chess.fen().split(' ');
    const fenKey = `${fenParts[0]} ${fenParts[1]}`;
    const side = chess.turn();

    const choices: RepertoireMoveChoice[] = [];
    for (const [sanChoice, weight, lineNameVi, category] of line.choices) {
      const sim = new Chess(chess.fen());
      try {
        const mv = sim.move(sanChoice);
        if (!mv) continue;
        const uci = `${mv.from}${mv.to}${mv.promotion || ''}`;
        choices.push({ uci, weight, lineNameVi, category });
      } catch {
        // skip invalid move
      }
    }
    if (choices.length === 0) continue;

    const existing = map.get(fenKey);
    if (!existing) {
      map.set(fenKey, {
        fenKey,
        side,
        lineNameVi: choices[0].lineNameVi,
        category: choices[0].category,
        isFixedCounter: choices[0].category === 'FIXED_COUNTER',
        choices,
      });
    } else {
      // Merge unique UCI choices without duplicating existing entries
      for (const ch of choices) {
        if (!existing.choices.some((e) => e.uci === ch.uci)) {
          existing.choices.push(ch);
        }
      }
    }
  }
  return map;
}

export function getCompiledRepertoire(): Map<string, RepertoireLookup> {
  if (!_compiledMap) {
    _compiledMap = buildCompiledRepertoire();
  }
  return _compiledMap;
}

export function lookupRepertoire(fen: string): RepertoireLookup | null {
  const parts = fen.split(' ');
  const fenKey = `${parts[0]} ${parts[1]}`;
  return getCompiledRepertoire().get(fenKey) || null;
}

/**
 * Exports the compiled repertoire in exact Python HUMAN_OPENING_BOOK format
 * (board_fen + side -> [(uci, weight), ...]) for 100% parity between Web and Python.
 */
export function exportRepertoireAsPlainBook(): Record<string, [string, number][]> {
  const map = getCompiledRepertoire();
  const out: Record<string, [string, number][]> = {};
  for (const [fenKey, entry] of map.entries()) {
    const totalW = entry.choices.reduce((s, c) => s + c.weight, 0) || 1;
    out[fenKey] = entry.choices.map((c) => [c.uci, Number((c.weight / totalW).toFixed(2))]);
  }
  return out;
}
