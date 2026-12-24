import type { HumiliationLevel, TauntTrigger } from './humiliationEngine';
import {
  normalizeCommentaryFacet,
  SHIRO_DIALOGUE_BANK_V47,
  type CommentaryFacet,
} from './shiroCommentaryDirector';

/**
 * Shiro Natural Commentary v4.7 — Single Source of Truth adapter.
 * All lines originate from shared_shiro_dialogue_bank_v47.json (zero legacy pool pollution).
 */

export type FacetBanterKey = CommentaryFacet;

export type CoachTriggerKey =
  | 'en_passant'
  | 'castling'
  | 'promotion'
  | 'player_gives_check'
  | 'player_forced_move'
  | 'enter_endgame'
  | 'marathon_50_moves'
  | 'player_brilliant'
  | 'player_great'
  | 'player_book'
  | 'player_inaccuracy'
  | 'player_blunder';

function tierBucket(
  tier: 'CASUAL_PRO' | 'SPICY_REACT' | 'OVERDRIVE_HYPE',
  lang: 'vi' | 'en',
  facet: FacetBanterKey,
  situation: string
): string[] {
  const fMap = SHIRO_DIALOGUE_BANK_V47.tiers[tier][lang][facet];
  return [...(fMap[situation] || Object.values(fMap)[0] || [])];
}

function buildTauntBank(lang: 'vi' | 'en'): Record<TauntTrigger, Record<HumiliationLevel, string[]>> {
  const cMid = tierBucket('CASUAL_PRO', lang, 'COLD_PRODIGY', 'middlegame');
  const cOpen = tierBucket('CASUAL_PRO', lang, 'TRICKSTER', 'opening');
  const cEnd = tierBucket('CASUAL_PRO', lang, 'COLD_PRODIGY', 'endgame');
  const sMistake = tierBucket('SPICY_REACT', lang, 'TRICKSTER', 'mistake_opp');
  const sMistakeCold = tierBucket('SPICY_REACT', lang, 'COLD_PRODIGY', 'mistake_opp');
  const sFork = tierBucket('SPICY_REACT', lang, 'TRICKSTER', 'fork_pin');
  const sForkCold = tierBucket('SPICY_REACT', lang, 'COLD_PRODIGY', 'fork_pin');
  const sTrap = tierBucket('SPICY_REACT', lang, 'TRICKSTER', 'sweet_trap');
  const sSlip = tierBucket('SPICY_REACT', lang, 'SLEEPY_DEREDERE', 'bot_slip');
  const oHangQ = tierBucket('OVERDRIVE_HYPE', lang, 'TRICKSTER', 'hang_queen_blunder');
  const oHangQCold = tierBucket('OVERDRIVE_HYPE', lang, 'COLD_PRODIGY', 'hang_queen_blunder');
  const oSac = tierBucket('OVERDRIVE_HYPE', lang, 'YANDERE_BERSERK', 'rook_queen_sac');
  const oMate = tierBucket('OVERDRIVE_HYPE', lang, 'TRICKSTER', 'checkmate_win');
  const oMateCold = tierBucket('OVERDRIVE_HYPE', lang, 'COLD_PRODIGY', 'checkmate_win');
  const oForced = tierBucket('OVERDRIVE_HYPE', lang, 'YANDERE_BERSERK', 'forced_mate_found');
  const gHung = [...SHIRO_DIALOGUE_BANK_V47.grudgeRoasts[lang].HUNG_PIECE];
  const gKing = [...SHIRO_DIALOGUE_BANK_V47.grudgeRoasts[lang].KING_SAFETY_COLLAPSE];

  return {
    BLUNDER_HANG_QUEEN: { subtle: sMistakeCold, ruthless: oHangQCold, humiliate: oHangQ },
    BLUNDER_HANG_PIECE: { subtle: sMistakeCold, ruthless: sMistake, humiliate: gHung },
    OPP_SLOW_BLUNDER: { subtle: sMistakeCold, ruthless: sMistake, humiliate: sTrap },
    BLUNDER_GENERAL: { subtle: sMistakeCold, ruthless: sMistake, humiliate: gKing },
    MISTAKE: { subtle: cMid.slice(0, 2), ruthless: sMistakeCold, humiliate: sMistake },
    MISSED_MATE: { subtle: sSlip, ruthless: tierBucket('SPICY_REACT', lang, 'TRICKSTER', 'brilliant_opp'), humiliate: sTrap },
    FORK_PUNISH: { subtle: sForkCold, ruthless: sFork, humiliate: sFork },
    PIN_PUNISH: { subtle: sForkCold, ruthless: sFork, humiliate: sFork },
    UNDERPROMOTE_FLEX: { subtle: cEnd.slice(0, 2), ruthless: oSac.slice(0, 1), humiliate: oForced.slice(0, 1) },
    KING_HUNT: { subtle: tierBucket('CASUAL_PRO', lang, 'YANDERE_BERSERK', 'middlegame').slice(0, 2), ruthless: gKing, humiliate: oSac },
    CRUSHING_LEAD: { subtle: cEnd.slice(0, 2), ruthless: sMistakeCold, humiliate: oForced },
    CHECKMATE_WIN: { subtle: oMateCold, ruthless: oMate, humiliate: oMate },
    BOT_INACCURACY_EXCUSE: { subtle: sSlip, ruthless: tierBucket('SPICY_REACT', lang, 'COLD_PRODIGY', 'bot_slip'), humiliate: tierBucket('SPICY_REACT', lang, 'TRICKSTER', 'bot_slip') },
    OPENING_ROAST: { subtle: cOpen.slice(0, 2), ruthless: tierBucket('SPICY_REACT', lang, 'TRICKSTER', 'book_exit'), humiliate: tierBucket('SPICY_REACT', lang, 'YANDERE_BERSERK', 'book_exit') },
    OPENING_GL: { subtle: cOpen.slice(0, 2), ruthless: cOpen.slice(1, 3), humiliate: cOpen.slice(0, 2) },
  };
}

export const SHIRO_TAUNT_BANK_VI = buildTauntBank('vi');
export const SHIRO_TAUNT_BANK_EN = buildTauntBank('en');

export const SHIRO_MICRO_BANK_VI: Record<TauntTrigger, string[]> = {
  BLUNDER_HANG_QUEEN: ['??', 'hở Hậu rồi', 'ôi trời'],
  BLUNDER_HANG_PIECE: ['lỏng rồi', 'treo quân', 'để quên kìa'],
  OPP_SLOW_BLUNDER: ['nghĩ lâu mà hở', '??', 'lỏng nhịp'],
  BLUNDER_GENERAL: ['?', 'hở sườn rồi', 'sai nhịp'],
  MISTAKE: ['hơi lỏng', 'chưa chặt', 'hơi vội'],
  MISSED_MATE: ['suýt thua', 'hú hồn', 'thoát rồi'],
  FORK_PUNISH: ['bắt đôi', 'dính đòn'],
  PIN_PUNISH: ['ghim rồi', 'kẹt cứng'],
  UNDERPROMOTE_FLEX: ['khỏi Hậu', 'gọn thôi'],
  KING_HUNT: ['công Vua', 'mỏng cánh'],
  CRUSHING_LEAD: ['gần xong rồi', 'ưu thế lớn'],
  CHECKMATE_WIN: ['gg', 'chiếu hết', 'ván hay'],
  BOT_INACCURACY_EXCUSE: ['đi hơi ẩu', 'lệch tay'],
  OPENING_ROAST: ['nhánh lạ', 'tự soạn à'],
  OPENING_GL: ['chào nhé', 'chơi vui'],
};

export const SHIRO_MICRO_BANK_EN: Record<TauntTrigger, string[]> = {
  BLUNDER_HANG_QUEEN: ['??', 'free queen', 'wait what'],
  BLUNDER_HANG_PIECE: ['hanging', 'loose piece', 'left open'],
  OPP_SLOW_BLUNDER: ['all that time?', '??', 'rough slip'],
  BLUNDER_GENERAL: ['?', 'loose move', 'off beat'],
  MISTAKE: ['bit loose', 'sloppy', 'hasty'],
  MISSED_MATE: ['phew', 'lucky escape', 'close call'],
  FORK_PUNISH: ['forked', 'tough pick'],
  PIN_PUNISH: ['pinned', 'stuck'],
  UNDERPROMOTE_FLEX: ['no queen needed', 'clean finish'],
  KING_HUNT: ['thin king', 'pressure on'],
  CRUSHING_LEAD: ['wrapping up', 'big edge'],
  CHECKMATE_WIN: ['gg', 'checkmate', 'good game'],
  BOT_INACCURACY_EXCUSE: ['bit sloppy', 'my slip'],
  OPENING_ROAST: ['rare line', 'sideline'],
  OPENING_GL: ['gl hf', 'good game'],
};

export const SHIRO_FOLLOWUP_EN: Partial<Record<TauntTrigger, string[]>> = {
  BLUNDER_HANG_QUEEN: ['tough break', 'wrapping up'],
  OPP_SLOW_BLUNDER: ['clock hurts'],
  FORK_PUNISH: ['pick one'],
  CRUSHING_LEAD: ['steady finish'],
  CHECKMATE_WIN: ['rematch?'],
};

export const SHIRO_FOLLOWUP_VI: Partial<Record<TauntTrigger, string[]>> = {
  BLUNDER_HANG_QUEEN: ['khó gỡ rồi', 'cảm ơn nhé'],
  OPP_SLOW_BLUNDER: ['tốn giờ thật'],
  FORK_PUNISH: ['chọn bỏ một con'],
  CRUSHING_LEAD: ['giữ chắc tay'],
  CHECKMATE_WIN: ['làm ván nữa?'],
};

export const SHIRO_QUICK_EN: Record<HumiliationLevel, string[]> = {
  subtle: tierBucket('CASUAL_PRO', 'en', 'COLD_PRODIGY', 'quiet').slice(0, 2),
  ruthless: tierBucket('CASUAL_PRO', 'en', 'TRICKSTER', 'middlegame').slice(0, 2),
  humiliate: tierBucket('SPICY_REACT', 'en', 'TRICKSTER', 'mistake_opp').slice(0, 2),
};

export const SHIRO_QUICK_VI: Record<HumiliationLevel, string[]> = {
  subtle: tierBucket('CASUAL_PRO', 'vi', 'COLD_PRODIGY', 'quiet').slice(0, 2),
  ruthless: tierBucket('CASUAL_PRO', 'vi', 'TRICKSTER', 'middlegame').slice(0, 2),
  humiliate: tierBucket('SPICY_REACT', 'vi', 'TRICKSTER', 'mistake_opp').slice(0, 2),
};

export const SHIRO_TRIGGER_BANK_EN: Record<CoachTriggerKey, string[]> = {
  en_passant: ['En passant! Always fun to see on the board.'],
  castling: tierBucket('CASUAL_PRO', 'en', 'SLEEPY_DEREDERE', 'opening').slice(2, 4),
  promotion: tierBucket('OVERDRIVE_HYPE', 'en', 'TRICKSTER', 'forced_mate_found').slice(0, 1),
  player_gives_check: ['Check—okay, let me tuck the king safely first.'],
  player_forced_move: ['Forced reply, only one legal square left.'],
  enter_endgame: tierBucket('CASUAL_PRO', 'en', 'COLD_PRODIGY', 'endgame'),
  marathon_50_moves: ['Past move 50 already—real stamina game now.'],
  player_brilliant: tierBucket('SPICY_REACT', 'en', 'COLD_PRODIGY', 'brilliant_opp'),
  player_great: tierBucket('SPICY_REACT', 'en', 'TRICKSTER', 'brilliant_opp'),
  player_book: tierBucket('CASUAL_PRO', 'en', 'COLD_PRODIGY', 'opening').slice(0, 2),
  player_inaccuracy: tierBucket('SPICY_REACT', 'en', 'COLD_PRODIGY', 'mistake_opp'),
  player_blunder: tierBucket('SPICY_REACT', 'en', 'TRICKSTER', 'mistake_opp'),
};

export const SHIRO_TRIGGER_BANK_VI: Record<CoachTriggerKey, string[]> = {
  en_passant: ['Bắt Tốt qua đường luôn, luật hiếm mà nhớ kỹ ghê.'],
  castling: tierBucket('CASUAL_PRO', 'vi', 'SLEEPY_DEREDERE', 'opening').slice(2, 4),
  promotion: tierBucket('OVERDRIVE_HYPE', 'vi', 'TRICKSTER', 'forced_mate_found').slice(0, 1),
  player_gives_check: ['Chiếu rồi—để tôi né Vua về chỗ an toàn trước đã.'],
  player_forced_move: ['Nước bắt buộc rồi, còn đúng một ô để đi.'],
  enter_endgame: tierBucket('CASUAL_PRO', 'vi', 'COLD_PRODIGY', 'endgame'),
  marathon_50_moves: ['Qua 50 nước rồi, ván này đúng kiểu bào sức thật.'],
  player_brilliant: tierBucket('SPICY_REACT', 'vi', 'COLD_PRODIGY', 'brilliant_opp'),
  player_great: tierBucket('SPICY_REACT', 'vi', 'TRICKSTER', 'brilliant_opp'),
  player_book: tierBucket('CASUAL_PRO', 'vi', 'COLD_PRODIGY', 'opening').slice(0, 2),
  player_inaccuracy: tierBucket('SPICY_REACT', 'vi', 'COLD_PRODIGY', 'mistake_opp'),
  player_blunder: tierBucket('SPICY_REACT', 'vi', 'TRICKSTER', 'mistake_opp'),
};

export const SHIRO_POST_GAME_CLOSERS_EN: Record<'win' | 'loss' | 'draw', { rating: string; line: string }> = {
  win: { rating: 'GG WP', line: 'Good game! Want to run it back?' },
  loss: { rating: 'Nice win!', line: 'Clean game, you outplayed me there. Rematch?' },
  draw: { rating: 'Even game', line: 'Solid draw—plenty of good chess on both sides.' },
};

export const SHIRO_POST_GAME_CLOSERS_VI: Record<'win' | 'loss' | 'draw', { rating: string; line: string }> = {
  win: { rating: 'GG — Ván hay', line: 'Ván này đánh thoáng phết, làm thêm ván nữa không?' },
  loss: { rating: 'Nể thật sự', line: 'Hôm nay ông đánh chắc tay quá, tôi chịu thua. Gỡ ván sau nhé.' },
  draw: { rating: 'Hòa căng', line: 'Cờ cân tới cuối luôn, cả hai bên giữ chắc tay thật.' },
};

export const SHIRO_IDLE_CHATTER_EN: Record<FacetBanterKey, string[]> = {
  COLD_PRODIGY: tierBucket('CASUAL_PRO', 'en', 'COLD_PRODIGY', 'idle'),
  TRICKSTER: tierBucket('CASUAL_PRO', 'en', 'TRICKSTER', 'idle'),
  SLEEPY_DEREDERE: tierBucket('CASUAL_PRO', 'en', 'SLEEPY_DEREDERE', 'idle'),
  YANDERE_BERSERK: tierBucket('CASUAL_PRO', 'en', 'YANDERE_BERSERK', 'idle'),
};

export const SHIRO_IDLE_CHATTER_VI: Record<FacetBanterKey, string[]> = {
  COLD_PRODIGY: tierBucket('CASUAL_PRO', 'vi', 'COLD_PRODIGY', 'idle'),
  TRICKSTER: tierBucket('CASUAL_PRO', 'vi', 'TRICKSTER', 'idle'),
  SLEEPY_DEREDERE: tierBucket('CASUAL_PRO', 'vi', 'SLEEPY_DEREDERE', 'idle'),
  YANDERE_BERSERK: tierBucket('CASUAL_PRO', 'vi', 'YANDERE_BERSERK', 'idle'),
};

export const SHIRO_ARROW_BANTER_EN: Record<FacetBanterKey, string[]> = {
  COLD_PRODIGY: tierBucket('CASUAL_PRO', 'en', 'COLD_PRODIGY', 'arrow'),
  TRICKSTER: tierBucket('CASUAL_PRO', 'en', 'TRICKSTER', 'arrow'),
  SLEEPY_DEREDERE: tierBucket('CASUAL_PRO', 'en', 'SLEEPY_DEREDERE', 'arrow'),
  YANDERE_BERSERK: tierBucket('CASUAL_PRO', 'en', 'YANDERE_BERSERK', 'arrow'),
};

export const SHIRO_ARROW_BANTER_VI: Record<FacetBanterKey, string[]> = {
  COLD_PRODIGY: tierBucket('CASUAL_PRO', 'vi', 'COLD_PRODIGY', 'arrow'),
  TRICKSTER: tierBucket('CASUAL_PRO', 'vi', 'TRICKSTER', 'arrow'),
  SLEEPY_DEREDERE: tierBucket('CASUAL_PRO', 'vi', 'SLEEPY_DEREDERE', 'arrow'),
  YANDERE_BERSERK: tierBucket('CASUAL_PRO', 'vi', 'YANDERE_BERSERK', 'arrow'),
};

export function pickIdleChatterLine(
  facet: string,
  lang: 'en' | 'vi',
  recentLines: string[] = [],
  opts?: { arrowTag?: string; affinity?: number; isLateNight?: boolean; rng?: () => number }
): string {
  const key = normalizeCommentaryFacet(facet);
  const rng = opts?.rng ?? Math.random;
  if (opts?.arrowTag) {
    const arrowPool = (lang === 'vi' ? SHIRO_ARROW_BANTER_VI : SHIRO_ARROW_BANTER_EN)[key];
    const recentSet = new Set(recentLines.map((x) => x.trim().toLowerCase()));
    const freshArrow = arrowPool.filter((x) => !recentSet.has(x.trim().toLowerCase()));
    const src = freshArrow.length > 0 ? freshArrow : arrowPool;
    return src[Math.floor(rng() * src.length)] ?? src[0];
  }
  const pool = [...(lang === 'vi' ? SHIRO_IDLE_CHATTER_VI : SHIRO_IDLE_CHATTER_EN)[key]];
  if (opts?.isLateNight && key !== 'COLD_PRODIGY') {
    pool.push(
      lang === 'vi'
        ? 'Khuya rồi đấy, xong ván này nhớ nghỉ ngơi sớm.'
        : 'Getting pretty late—rest up right after this game.'
    );
  }
  const recentSet = new Set(recentLines.map((x) => x.trim().toLowerCase()));
  const fresh = pool.filter((x) => !recentSet.has(x.trim().toLowerCase()));
  const src = fresh.length > 0 ? fresh : pool;
  return src[Math.floor(rng() * src.length)] ?? src[0];
}
