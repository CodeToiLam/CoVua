/**
 * brainSoulArm.ts (v4.1) — Kiến trúc "Tách Não – Nối Dây" cho Web Workspace (0% LLM, <2ms)
 *
 * Gồm 3 tầng độc lập nhưng truyền tín hiệu trực tiếp:
 *   1. BỘ NÃO (Brain): mistake_memory (LRU 500, Ebbinghaus forgetting curve),
 *      phase_feedback, Maia Top-K human fix filter, Accuracy Ceiling (~89-90%),
 *      và Attention Trade-off (gồng né bẫy sớm làm fatigue tăng nhanh hơn cuối ván).
 *   2. TÍNH CÁCH (Soul): mood_state (tilt / confidence / fatigue 0.0..10.0),
 *      quán tính liên ván, kho thoại tiếng Việt có cooldown 15–20 ván (<20s cực ngắn),
 *      và 3 nút tương tác nhanh (Chọc quê / Hối đi nhanh / Gạ hòa).
 *   3. CÁNH TAY (Arm) + Khóa An Toàn 4 Lớp (4-Layer Safety Locks):
 *      ArmCommand chuẩn hóa + Failsafe (0,0) / ESC / F12 + Human Touch Interrupt (>25px)
 *      + Bounding Box ROI + Vision Sanity Guard (>4 ô lệch).
 */

export type CognitivePhase = 'opening' | 'middlegame' | 'endgame' | 'time_trouble';
export type CursorStyle =
  | 'normal'
  | 'post_blunder_shock'
  | 'memory_double_take'
  | 'muscle_memory_snap'
  | 'tilted_flick'
  | 'recapture_snap';
export type WeaknessMotif = 'fork' | 'pin' | 'back_rank' | 'king_safety' | 'time_trouble_blunder';
export type GambitBranchKey = 'kings_gambit' | 'smith_morra' | 'stafford' | 'budapest';
export type MuscleMemoryTier = 'NONE' | 'LEARNING' | 'MASTERED';
export type MilestoneTagKind = 'DODGED_OLD_TRAP' | 'EXPLOITED_WEAKNESS' | 'GAMBIT_POUT_PIVOT' | 'MUSCLE_MEMORY_SNAP';
export type PlayerReactionAction = 'pat' | 'tease' | 'hurry' | 'offer_draw';
export type BarkCategory =
  | 'gambit_offer'
  | 'gambit_pivot'
  | 'late_night'
  | 'long_break'
  | 'personal_habit'
  | 'predator'
  | 'queen_trade_hate'
  | 'blunder_self'
  | 'trap_memory'
  | 'yandere_tilt'
  | 'time_trouble'
  | 'pat'
  | 'tease'
  | 'hurry'
  | 'draw_accept'
  | 'draw_decline';

export const GAMBIT_BOOK_SUMMARY = {
  white: ["King's Gambit (Muzio khi Yandere)", 'Smith-Morra Gambit (vs 1...c5)'],
  black: ['Stafford Gambit (né → Rousseau ...f5)', 'Budapest Gambit (+ bẫy Fajarowicz)'],
  whiteSidelines: ['Caro-Kann Fantasy / Hillbilly', 'French Sharp (3.Nc3)'],
  saltyPivotBark: 'Hứ, bài kia anh thuộc rồi chứ gì, nay em đổi vị xíu thôi~',
} as const;

export function shouldSaltyPivotOpening(params: {
  moveNumber: number;
  lossStreak: number;
  hasOpeningMemoryPenalty: boolean;
  openingWeightMult?: number;
  alreadyPivoted?: boolean;
  fatigue?: number;
}): boolean {
  const {
    moveNumber,
    lossStreak,
    hasOpeningMemoryPenalty,
    openingWeightMult = 1,
    alreadyPivoted = false,
    fatigue = 0,
  } = params;
  if (alreadyPivoted || (moveNumber !== 3 && moveNumber !== 4)) return false;
  const scared = lossStreak >= 2 || (lossStreak >= 1 && fatigue >= 5.5);
  const penalized = hasOpeningMemoryPenalty || openingWeightMult < 0.72;
  return scared && penalized;
}

export interface CuteMoodDisplay {
  labelVi: string;
  tone: 'sweet' | 'hunt' | 'oops' | 'yandere';
  isYandere: boolean;
  isAutopilot: boolean;
}

/** Biểu cảm Anime sống động theo tâm trạng (Cute Brutal Gambit Girl). */
export function getCuteMoodDisplay(
  soul: Pick<SoulState, 'tilt' | 'confidence' | 'fatigue'>,
  options: { isGambitHunt?: boolean; isAfterBlunder?: boolean } = {}
): CuteMoodDisplay {
  const isYandere = soul.tilt >= 7.0;
  const isAutopilot = soul.confidence >= 8.0 && !isYandere;
  if (isYandere) {
    return { labelVi: '🔪 Yandere Khô Máu ♡', tone: 'yandere', isYandere: true, isAutopilot: false };
  }
  if (options.isAfterBlunder) {
    return { labelVi: '🥺 Trượt tay xíu thôi mà...', tone: 'oops', isYandere: false, isAutopilot };
  }
  if (options.isGambitHunt || soul.tilt >= 5.0) {
    return { labelVi: '😈 Hihi Săn Vua~ ♡', tone: 'hunt', isYandere: false, isAutopilot };
  }
  return { labelVi: '🌸 Ngọt ngào rình mồi', tone: 'sweet', isYandere: false, isAutopilot };
}

export interface MistakeMemoryRecord {
  fenKey: string;
  phase: CognitivePhase;
  badMove: string;
  humanFixMove: string;
  motifTag: string;
  epLoss: number;
  hitCount: number;
  stability: number;
  lastSeenGameId: number;
  lastTs: number;
}

export interface PhaseFeedbackRecord {
  phase: CognitivePhase;
  plays: number;
  mistakes: number;
  sumEpLoss: number;
}

export interface SoulState {
  tilt: number; // 0.0..10.0 (cay cú)
  confidence: number; // 0.0..10.0 (tự tin/gáy)
  fatigue: number; // 0.0..10.0 (mệt mỏi trong phiên)
  winStreak: number;
  gamesInSession: number;
  lastPlayedAt: number;
  recentAccs: number[]; // Rolling 10 games
  barkCooldowns: Record<string, number>; // key -> lastGameId
}

export interface ArmCommand {
  move: string;
  temptedBadMove: string;
  preDelaySec: number;
  cursorStyle: CursorStyle;
  barkText: string;
}

export interface VulnerableOpeningEntry {
  losses: number;
  plays: number;
  lastGameId: number;
}

export interface OpponentWeaknessProfile {
  motifs: Record<WeaknessMotif, number>;
  vulnerableOpenings: Record<string, VulnerableOpeningEntry>;
  recentExploitHits: number;
}

export interface AdaptiveGambitWeight {
  key: GambitBranchKey;
  labelVi: string;
  wins: number;
  draws: number;
  losses: number;
  consecutiveHeavyLosses: number;
  weightMult: number; // 0.35..1.15
  isPouting: boolean;
  lastLossGameId: number;
  lastUpdatedGameId: number;
}

export interface MuscleMemoryProfile {
  tier: MuscleMemoryTier;
  cursorStyle: CursorStyle;
  urgencyMult: number;
  pullbackPauseMs: number;
  confidenceNoteVi: string;
}

export interface BrainSoulPersistedState {
  version: '4.1' | '4.2';
  currentGameId: number;
  mistakes: MistakeMemoryRecord[];
  phaseFeedback: Record<CognitivePhase, PhaseFeedbackRecord>;
  soul: SoulState;
  opponentWeaknesses: OpponentWeaknessProfile;
  gambitWeights: Record<GambitBranchKey, AdaptiveGambitWeight>;
  lastReactionNote: string;
}

export const MISTAKE_MEMORY_LRU_LIMIT = 500;
export const BARK_COOLDOWN_GAMES = 16;
export const HUMAN_TOUCH_INTERRUPT_PX = 25;
export const FAILSAFE_CORNER_PX = 4;
export const MAX_VISION_MISMATCH = 4;
export const BRAIN_SOUL_STORAGE_KEY = 'phantom_chess_brain_soul_v41';

const clamp = (v: number, lo: number, hi: number): number => Math.max(lo, Math.min(hi, v));

/** Chuẩn hóa FEN (bỏ bộ đếm 50 nước & số lượt) để khớp thế cờ lặp lại. */
export function normalizeFenKey(fen: string): string {
  const parts = String(fen || '').trim().split(/\s+/);
  if (parts.length >= 4) return parts.slice(0, 4).join(' ');
  return parts.join(' ');
}

/** [ANTI-STOCKFISH LOCK 1] Đường cong quên Ebbinghaus: retention = exp(-delta_games / stability). */
export function ebbinghausRetention(deltaGames: number, stability: number): number {
  const dg = Math.max(0, Number(deltaGames) || 0);
  const st = Math.max(1.0, Number(stability) || 6.0);
  return clamp(Math.exp(-dg / st), 0.0, 1.0);
}

/** Gặp lại đúng bẫy đó -> tăng stability để nhớ dai hơn (spaced repetition). */
export function updateStabilityOnRehit(prevStability: number, hitCount: number): number {
  const base = Math.max(2.0, Number(prevStability) || 6.0);
  const gain = 2.6 + Math.min(3.5, Math.max(0, hitCount - 1) * 0.65);
  return Math.min(48.0, Number((base * 1.28 + gain).toFixed(2)));
}

/** Chỉ ghi nhận tối đa 1–2 lỗi đắt giá nhất mỗi ván (epLoss >= 0.08). */
export function selectWorstMistakes(
  candidates: Array<{
    fenKey: string;
    phase: CognitivePhase;
    badMove: string;
    humanFixMove: string;
    motifTag: string;
    epLoss: number;
  }>,
  minEpLoss = 0.08,
  maxItems = 2
) {
  const seen = new Set<string>();
  return candidates
    .filter((c) => c && c.fenKey && c.badMove && c.epLoss >= minEpLoss)
    .sort((a, b) => b.epLoss - a.epLoss)
    .filter((c) => {
      const k = normalizeFenKey(c.fenKey);
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    })
    .slice(0, Math.max(1, maxItems));
}

/**
 * [ANTI-STOCKFISH LOCK 2] Maia Top-K Filter:
 * human_fix_move BẮT BUỘC phải chọn từ nhóm ứng viên tự nhiên Top-3..Top-5 của Maia3-79M
 * (có xác suất Maia hợp lý và an toàn theo SF), tuyệt đối không chọn nước máy dị hợm.
 */
export function selectHumanFixMove(
  maiaProbs: Record<string, number>,
  sfEvalMap: Record<string, number>,
  badMove: string,
  topK = 5,
  minProb = 0.04,
  maxEpGap = 0.16
): string {
  const ranked = Object.entries(maiaProbs || {})
    .filter(([u]) => u && u !== badMove)
    .sort((a, b) => b[1] - a[1])
    .slice(0, Math.max(3, Math.min(5, topK)));

  const natural = ranked.filter(([, prob]) => prob >= minProb);
  if (natural.length === 0) return '';

  const naturalEvals = natural
    .map(([uci]) => sfEvalMap?.[uci])
    .filter((ev): ev is number => ev !== undefined);
  const bestEval = naturalEvals.length > 0 ? Math.max(...naturalEvals) : 0;

  let bestFix = '';
  let bestScore = -1e9;
  for (const [uci, prob] of natural) {
    const ev = sfEvalMap[uci];
    if (ev === undefined) continue;
    const epGap = Math.max(0, bestEval - ev);
    if (epGap <= maxEpGap) {
      const score = prob * 1.4 - epGap * 1.8;
      if (score > bestScore) {
        bestScore = score;
        bestFix = uci;
      }
    }
  }
  return bestFix;
}

/**
 * [ANTI-STOCKFISH LOCK 3] Accuracy Ceiling:
 * Theo dõi Rolling Accuracy 10 ván gần nhất; vượt ngưỡng ~89–90% tự động nới lỏng nhẹ
 * Temperature của Maia-3 để mô phỏng tâm lý chủ quan tự nhiên (bounded clamp).
 */
export function computeAccuracyCeilingTempBump(recentAccs: number[], ceiling = 89.5): number {
  const win = (recentAccs || []).slice(-10);
  if (win.length < 3) return 0;
  const avg = win.reduce((acc, v) => acc + v, 0) / win.length;
  if (avg <= ceiling) return 0;
  const excess = avg - ceiling;
  return clamp(Number((excess * 0.032).toFixed(3)), 0, 0.22);
}

/**
 * [ANTI-STOCKFISH LOCK 4] Attention Trade-off:
 * Gồng mình tập trung né bẫy ở đầu/giữa ván sẽ làm tăng fatigue nhanh hơn ở cuối ván.
 */
export function computeAttentionFatigueCost(phase: CognitivePhase, suppressedTrap: boolean): number {
  if (!suppressedTrap) return 0;
  if (phase === 'opening') return 0.35;
  if (phase === 'middlegame') return 0.45;
  if (phase === 'endgame') return 0.22;
  return 0.15;
}

// ==============================================================================
// [UNIFIED COGNITIVE LOOP] 4 SỢI DÂY THẦN KINH (0% Vector DB, 0% LLM thừa)
// ==============================================================================
export const EXPLOIT_BIAS_MAX_CAP = 0.28;
export const GAMBIT_POUT_LOSS_THRESHOLD = 3;

export const GAMBIT_BRANCH_LABELS: Record<GambitBranchKey, string> = {
  kings_gambit: "King's Gambit",
  smith_morra: 'Smith-Morra',
  stafford: 'Stafford Gambit',
  budapest: 'Budapest Gambit',
};

export function createInitialOpponentWeaknesses(): OpponentWeaknessProfile {
  return {
    motifs: {
      fork: 0,
      pin: 0,
      back_rank: 0,
      king_safety: 0,
      time_trouble_blunder: 0,
    },
    vulnerableOpenings: {},
    recentExploitHits: 0,
  };
}

export function createInitialGambitWeights(gameId = 1): Record<GambitBranchKey, AdaptiveGambitWeight> {
  const mk = (key: GambitBranchKey): AdaptiveGambitWeight => ({
    key,
    labelVi: GAMBIT_BRANCH_LABELS[key],
    wins: 0,
    draws: 0,
    losses: 0,
    consecutiveHeavyLosses: 0,
    weightMult: 1.0,
    isPouting: false,
    lastLossGameId: 0,
    lastUpdatedGameId: gameId,
  });
  return {
    kings_gambit: mk('kings_gambit'),
    smith_morra: mk('smith_morra'),
    stafford: mk('stafford'),
    budapest: mk('budapest'),
  };
}

export function inferGambitBranchKey(openingLineVi?: string | null): GambitBranchKey | null {
  const low = String(openingLineVi || '').toLowerCase();
  if (!low) return null;
  if (low.includes("king's") || low.includes('muzio') || low.includes('kieseritzky') || low.includes('falkbeer')) {
    return 'kings_gambit';
  }
  if (low.includes('morra')) return 'smith_morra';
  if (low.includes('stafford') || low.includes('rousseau')) return 'stafford';
  if (low.includes('budapest') || low.includes('fajarowicz')) return 'budapest';
  return null;
}

export function formatWeaknessMotifVi(motif: WeaknessMotif): string {
  const map: Record<WeaknessMotif, string> = {
    fork: 'bắt đôi',
    pin: 'đòn ghim',
    back_rank: 'hàng ngang cuối',
    king_safety: 'hở Vua',
    time_trouble_blunder: 'rớt quân cạn giờ',
  };
  return map[motif] || motif;
}

export function recordOpponentWeakness(
  profile: OpponentWeaknessProfile,
  motif: WeaknessMotif,
  openingKey?: string,
  gameId = 1
): OpponentWeaknessProfile {
  const nextMotifs: Record<WeaknessMotif, number> = {
    ...profile.motifs,
    [motif]: Math.min(999, (profile.motifs[motif] || 0) + 1),
  };
  const nextOpenings: Record<string, VulnerableOpeningEntry> = { ...profile.vulnerableOpenings };
  const opKey = String(openingKey || '').trim().toLowerCase().slice(0, 32);
  if (opKey) {
    const prev = nextOpenings[opKey] || { losses: 0, plays: 0, lastGameId: gameId };
    nextOpenings[opKey] = {
      losses: prev.losses + 1,
      plays: prev.plays + 1,
      lastGameId: gameId,
    };
  }
  return {
    motifs: nextMotifs,
    vulnerableOpenings: nextOpenings,
    recentExploitHits: profile.recentExploitHits,
  };
}

export function getTopOpponentWeaknessMotif(
  profile: OpponentWeaknessProfile | undefined | null
): { motif: WeaknessMotif | null; count: number } {
  if (!profile?.motifs) return { motif: null, count: 0 };
  let bestMotif: WeaknessMotif | null = null;
  let bestCount = 0;
  for (const key of ['fork', 'pin', 'back_rank', 'king_safety', 'time_trouble_blunder'] as WeaknessMotif[]) {
    const cnt = Number(profile.motifs[key] || 0);
    if (cnt > bestCount) {
      bestCount = cnt;
      bestMotif = key;
    }
  }
  return { motif: bestMotif, count: bestCount };
}

/**
 * [LINK 1] Cộng điểm +exploit_bias nhẹ và KẸP TRẦN (<= 0.28) cho ứng viên Top-4 Maia3
 * nhắm đúng nhóm chiến thuật người chơi hay sập bẫy nhất (không biến bot thành Stockfish).
 */
export function computeOpponentExploitBias(
  profile: OpponentWeaknessProfile | undefined | null,
  candidateMotifs: string[],
  maxBias = EXPLOIT_BIAS_MAX_CAP
): { bias: number; matchedMotif: WeaknessMotif | null } {
  if (!profile?.motifs || !Array.isArray(candidateMotifs) || candidateMotifs.length === 0) {
    return { bias: 0, matchedMotif: null };
  }
  const cap = clamp(maxBias, 0.05, EXPLOIT_BIAS_MAX_CAP);
  const totalWeak = Object.values(profile.motifs).reduce((s, v) => s + Math.max(0, Number(v) || 0), 0);
  if (totalWeak <= 0) return { bias: 0, matchedMotif: null };

  const normalize = (raw: string): WeaknessMotif | null => {
    const t = String(raw || '').toLowerCase();
    if (t.includes('fork') || t.includes('bắt đôi') || t.includes('double')) return 'fork';
    if (t.includes('pin') || t.includes('ghim')) return 'pin';
    if (t.includes('back_rank') || t.includes('back rank') || t.includes('hàng ngang')) return 'back_rank';
    if (t.includes('king') || t.includes('vua') || t.includes('check') || t.includes('chiếu')) return 'king_safety';
    if (t.includes('time') || t.includes('cạn giờ')) return 'time_trouble_blunder';
    return null;
  };

  let bestBias = 0;
  let bestMotif: WeaknessMotif | null = null;
  for (const raw of candidateMotifs) {
    const m = normalize(raw);
    if (!m) continue;
    const cnt = Math.max(0, Number(profile.motifs[m] || 0));
    if (cnt <= 0) continue;
    const share = cnt / Math.max(3, totalWeak);
    const val = clamp((0.08 + share * 0.24) * Math.min(1, cnt / 2), 0, cap);
    if (val > bestBias) {
      bestBias = val;
      bestMotif = m;
    }
  }
  return { bias: Number(bestBias.toFixed(3)), matchedMotif: bestMotif };
}

/**
 * [LINK 2] Tự điều chỉnh trọng số 4 bài tủ Gambit.
 * Nếu bị thua đậm >= 3 ván liên tiếp -> giảm tạm trọng số xuống ~0.35 và bật cờ "dỗi" (isPouting)
 * để rẽ nhánh phụ hiểm hơn ở nước 3–5.
 */
export function updateAdaptiveGambitWeight(
  entry: AdaptiveGambitWeight,
  outcome: 'win' | 'draw' | 'loss',
  gameId: number,
  heavyLoss = false
): AdaptiveGambitWeight {
  const next: AdaptiveGambitWeight = { ...entry, lastUpdatedGameId: gameId };
  if (outcome === 'win') {
    next.wins += 1;
    next.consecutiveHeavyLosses = 0;
    next.weightMult = Number(clamp(next.weightMult + 0.12, 0.35, 1.15).toFixed(3));
    if (next.weightMult >= 0.78) next.isPouting = false;
  } else if (outcome === 'loss') {
    next.losses += 1;
    next.lastLossGameId = gameId;
    if (heavyLoss) {
      next.consecutiveHeavyLosses += 1;
    } else {
      next.consecutiveHeavyLosses = Math.max(1, next.consecutiveHeavyLosses);
    }
    if (next.consecutiveHeavyLosses >= GAMBIT_POUT_LOSS_THRESHOLD) {
      const extraDrop = Math.min(0.2, (next.consecutiveHeavyLosses - GAMBIT_POUT_LOSS_THRESHOLD) * 0.06);
      next.weightMult = Number(clamp(0.45 - extraDrop, 0.35, 0.55).toFixed(3));
      next.isPouting = true;
    } else {
      next.weightMult = Number(clamp(next.weightMult - 0.1, 0.35, 1.15).toFixed(3));
    }
  } else {
    next.draws += 1;
    next.weightMult = Number(clamp(next.weightMult + 0.03, 0.35, 1.15).toFixed(3));
  }
  return next;
}

/** Hồi phục dần trọng số 4 bài tủ Gambit về 1.0 theo đường cong quên qua nhiều ván. */
export function decayGambitWeights(
  weights: Record<GambitBranchKey, AdaptiveGambitWeight>,
  currentGameId: number
): Record<GambitBranchKey, AdaptiveGambitWeight> {
  const out = {} as Record<GambitBranchKey, AdaptiveGambitWeight>;
  for (const key of ['kings_gambit', 'smith_morra', 'stafford', 'budapest'] as GambitBranchKey[]) {
    const cur = weights?.[key] || createInitialGambitWeights(currentGameId)[key];
    const gap = Math.max(0, currentGameId - (cur.lastUpdatedGameId || currentGameId));
    if (gap <= 0) {
      out[key] = { ...cur };
      continue;
    }
    const recovery = Math.exp(-gap / 8.0);
    const nextMult = Number(clamp(1.0 + (cur.weightMult - 1.0) * recovery, 0.35, 1.15).toFixed(3));
    const stillPouting = cur.isPouting && nextMult < 0.78;
    out[key] = {
      ...cur,
      weightMult: nextMult,
      isPouting: stillPouting,
      consecutiveHeavyLosses: stillPouting ? cur.consecutiveHeavyLosses : 0,
    };
  }
  return out;
}

export function getEffectiveGambitWeight(
  weights: Record<GambitBranchKey, AdaptiveGambitWeight> | undefined | null,
  branchKey: GambitBranchKey | null,
  currentGameId: number
): { weightMult: number; isPouting: boolean; consecutiveHeavyLosses: number } {
  if (!weights || !branchKey || !weights[branchKey]) {
    return { weightMult: 1.0, isPouting: false, consecutiveHeavyLosses: 0 };
  }
  const decayed = decayGambitWeights(weights, currentGameId)[branchKey];
  return {
    weightMult: decayed.weightMult,
    isPouting: decayed.isPouting,
    consecutiveHeavyLosses: decayed.consecutiveHeavyLosses,
  };
}

/**
 * [LINK 3] Nhãn cột mốc siêu ngắn (~8–12 token) gửi vào Qwen4 để Shiro khoe trí nhớ / bắt bài.
 */
export function buildMilestoneTag(params: {
  kind: MilestoneTagKind;
  motif?: WeaknessMotif | string;
  isFirstDodge?: boolean;
}): string {
  if (params.kind === 'DODGED_OLD_TRAP') {
    return params.isFirstDodge
      ? '[Ký ức: Lần đầu né được bẫy cũ của anh]'
      : '[Ký ức: Vừa né được bẫy cũ của anh]';
  }
  if (params.kind === 'EXPLOITED_WEAKNESS') {
    const label = params.motif ? formatWeaknessMotifVi(params.motif as WeaknessMotif) : 'chiến thuật';
    return `[Bắt bài: Anh lại hở đòn ${label} quen thuộc]`.slice(0, 64);
  }
  if (params.kind === 'GAMBIT_POUT_PIVOT') {
    return '[Dỗi bài: Em rẽ nhánh né bị anh bắt bài]';
  }
  if (params.kind === 'MUSCLE_MEMORY_SNAP') {
    return '[Phản xạ: Đã thuộc làu bẫy cũ này rồi]';
  }
  return '';
}

/**
 * [LINK 4] Phản xạ cơ bắp SigmaDrift từ độ bền trí nhớ Ebbinghaus (stability + hitCount).
 * - Mới nhớ (stability thấp / retention trung bình): chậm lại, Double-Take pullback.
 * - Đã thuộc nằm lòng (hitCount >= 3 & stability cao): lướt mượt, nhanh, tự tin thẳng vào humanFixMove.
 */
export function classifyMuscleMemory(
  hitCount: number,
  stability: number,
  retention: number
): MuscleMemoryProfile {
  const hits = Math.max(0, Number(hitCount) || 0);
  const stab = Math.max(0, Number(stability) || 0);
  const ret = clamp(Number(retention) || 0, 0, 1);

  if (hits >= 3 && stab >= 10.0 && ret >= 0.45) {
    return {
      tier: 'MASTERED',
      cursorStyle: 'muscle_memory_snap',
      urgencyMult: 1.42,
      pullbackPauseMs: 0,
      confidenceNoteVi: 'Phản xạ cơ bắp (đã thuộc nằm lòng bẫy cũ)',
    };
  }
  if (ret >= 0.2) {
    return {
      tier: 'LEARNING',
      cursorStyle: 'memory_double_take',
      urgencyMult: 0.86,
      pullbackPauseMs: 850,
      confidenceNoteVi: 'Khựng nhớ (Double-Take rụt tay né bẫy cũ)',
    };
  }
  return {
    tier: 'NONE',
    cursorStyle: 'normal',
    urgencyMult: 1.0,
    pullbackPauseMs: 0,
    confidenceNoteVi: 'Bình thường',
  };
}

/** Gắn nhãn loại bẫy ngắn gọn tiếng Việt để hiển thị trong Tab Tự học. */
export function formatMotifLabelVi(tag: string): string {
  const map: Record<string, string> = {
    fork_double_attack: 'Bắt đôi',
    king_safety: 'Hở Vua',
    back_rank: 'Hàng ngang cuối',
    queen_hang: 'Mất Hậu',
    piece_hang: 'Treo quân',
    endgame_drift: 'Hụt tàn cuộc',
    tactical_blunder: 'Bẫy chiến thuật',
  };
  return map[tag] || tag;
}

export function formatPhaseLabelVi(phase: CognitivePhase): string {
  const map: Record<CognitivePhase, string> = {
    opening: 'Khai cuộc',
    middlegame: 'Trung cuộc',
    endgame: 'Tàn cuộc',
    time_trouble: 'Cạn giờ',
  };
  return map[phase] || phase;
}

/** Kho thoại tiếng Việt "Cute Anime Sadist" (em - anh, 0% LLM, cooldown 15–20 ván, <20s cực ngắn). */
export const VIETNAMESE_BARK_BANK: Record<BarkCategory, string[]> = {
  gambit_offer: [
    'Em tặng anh con Tốt làm quà làm quen nè~ ăn đi đừng ngại hihi ♡',
    'Nè anh ơi, đồ ăn miễn phí trước mặt kia kìa~ thử ăn xem nào ☆',
    'Em nhường anh chút xíu nha... đổi lại cho em mượn Vua anh nhé hihi~',
  ],
  gambit_pivot: [
    'Hứ, bài kia anh thuộc rồi chứ gì, nay em đổi vị xíu thôi~',
    'Biết anh soi bài em rồi nha~ nay em rẽ nhánh nhẹ một xíu cho anh bất ngờ ♡',
    'Ư~ thua bài kia hoài quê quá đi, nay em đổi vị một chút thôi nha hihi!',
  ],
  late_night: [
    '1–3h sáng rồi anh chưa chịu ngủ hả~ coi chừng ngủ gật treo Hậu đó nha ♡',
    'Khuya thế này mà anh còn nhớ tới em à? Hihi thương quá nên em săn Vua nhẹ tay xíu~ ☆',
  ],
  long_break: [
    'Ư~ anh bỏ rơi em lâu thế nay mới chịu vào à? Em dỗi lắm đó ㅠㅠ',
    'Lâu rồi không gặp anh ơi~ em tặng anh cái bẫy siêu cay bù lại nha ♡',
  ],
  personal_habit: [
    'Em biết tỏng thói quen khai cuộc của anh rồi nha~ đổi bài đi không em bắt bài đó hihi ♡',
    'Đúng kiểu quen tay của anh luôn~ em ghi hết vào sổ tay nhỏ rồi đó ☆',
  ],
  predator: [
    'Hihi~ thế này thì thành Vua của anh sắp bị em lột sạch rồi đó nha ♡',
    'Anh ơi, chạy đi đâu cho thoát đây~ lưới chiếu của em xinh chưa nè? ☆',
  ],
  queen_trade_hate: [
    'Ư~ anh gạ đổi Hậu làm gì chứ! Nhạt nhẽo muốn khóc luôn á, em không thèm đổi đâu ㅠㅠ',
    'Phồng má rồi đó nha! Anh sợ em quá nên cứ đòi đổi Hậu cầu an hả? Không cho đâu hihi~',
  ],
  blunder_self: [
    'Huhu trượt tay xíu thôi mà... anh đừng có cười em nha ㅠㅠ',
    'Ơ kìa... con chuột hư tự dưng nhảy bậy á! Anh bắt nạt con gái là xấu lắm nha 🥺',
  ],
  trap_memory: [
    'Hứ~ em ghi cái bẫy này vào sổ thù vặt rồi nha! Anh tưởng lừa được em nữa hả ♡',
    'Chu môi rồi đó nha! Ván trước em ngã ở đây rồi, lần này anh tự chịu đi ☆',
  ],
  yandere_tilt: [
    'Hihi... anh làm em giận rồi đó♡ em thí hết bàn cờ này để săn Vua anh cho bằng được nha~',
    'Ngoan nào anh ơi, đứng yên để em chiếu hết nhé~ em không muốn thấy Vua anh chạy nữa đâu ♡',
  ],
  time_trouble: ['Á gấp!', 'Nhanh~', 'Huhu!', 'Úi ♡'],
  pat: [
    'Hihi~ được anh xoa đầu sướng quá đi mất ♡ em tự tin bắn cờ luôn đây nè ☆',
    'Ư~ khen nữa đi anh ơi, em vui quá nên đánh nhanh khỏi thèm nghĩ sâu luôn hihi~',
    'Thích ghê á~ anh dễ thương nhất! Em hứa không săn Vua anh ác quá... chắc thế hihi ♡',
  ],
  tease: [
    'Hứ~ anh dám chọc quê em hả?! Được rồi, em hết nương tay rồi đó nha ♡',
    'Ư... anh xấu tính quá đi! Chuẩn bị đỡ đòn Gambit khô máu của em nhé hihi~',
    'Cười em hả anh? Em ghi thêm một gạch vào sổ thù vặt rồi nha ☆',
  ],
  hurry: [
    'Ư~ giục em hoài à, đi liền đây nè hihi~',
    'Ok thích nhanh thì em chiều anh ngay luôn đây ☆',
  ],
  draw_accept: [
    'Ư... hôm nay em hơi mệt rồi đó ㅠㅠ thôi nể anh nên em gật đầu tha cho ván này nha ♡',
    'Buồn ngủ xíu rồi... bắt tay hòa nghỉ tí đi anh, ván sau em đòi lại cả vốn lẫn lời đó~',
  ],
  draw_decline: [
    'Hòa á? Không đời nào đâu anh ơi~ em đang vui mà, chơi tới chiếu hết luôn đi hihi ♡',
    'Phồng má từ chối luôn! Đang máu săn Vua ai cho anh bỏ chạy thế ☆',
  ],
};

/** Chọn thoại tiếng Việt với cooldown 15–20 ván và quy tắc im/cực ngắn khi <20s. */
export function pickContextualBark(
  category: BarkCategory,
  soul: SoulState,
  currentGameId: number,
  secsLeft = 180,
  rng: () => number = Math.random
): { text: string; typingSec: number } {
  const effCategory: BarkCategory = secsLeft < 20 ? 'time_trouble' : category;
  const pool = VIETNAMESE_BARK_BANK[effCategory] || [];
  if (pool.length === 0) return { text: '', typingSec: 0 };

  const fresh = pool.filter((_, idx) => {
    const key = `${effCategory}:${idx}`;
    const lastG = soul.barkCooldowns[key];
    return lastG === undefined || currentGameId - lastG >= BARK_COOLDOWN_GAMES;
  });
  const usable = fresh.length > 0 ? fresh : pool;
  const chosen = usable[Math.floor(rng() * usable.length)];
  const chosenIdx = pool.indexOf(chosen);
  if (chosenIdx >= 0) {
    soul.barkCooldowns[`${effCategory}:${chosenIdx}`] = currentGameId;
  }
  const typingSec = secsLeft < 20 ? 0.25 : Number((0.6 + rng() * 0.6).toFixed(2));
  return { text: chosen, typingSec };
}

/** Áp dụng 3 nút tương tác nhanh Cute Anime (Xoa đầu khen / Chọc quê bé / Xin bé tha Hòa). */
export function applyPlayerReaction(
  state: BrainSoulPersistedState,
  action: PlayerReactionAction,
  options: { myEval?: number; recentSelfBlunder?: boolean; secsLeft?: number; rng?: () => number } = {}
): {
  nextState: BrainSoulPersistedState;
  acceptedDraw: boolean;
  hurryNextMove: boolean;
  isAutopilot: boolean;
  isYandere: boolean;
  barkText: string;
  typingSec: number;
  noteVi: string;
} {
  const rng = options.rng || Math.random;
  const myEval = options.myEval ?? 0;
  const secsLeft = options.secsLeft ?? 180;
  const soul: SoulState = {
    ...state.soul,
    barkCooldowns: { ...state.soul.barkCooldowns },
  };

  let acceptedDraw = false;
  let hurryNextMove = false;
  let barkCat: BarkCategory = 'tease';
  let noteVi = '';

  if (action === 'pat') {
    soul.tilt = Number(clamp(soul.tilt - 2.0, 0, 10).toFixed(2));
    soul.confidence = Number(clamp(soul.confidence + 2.2, 0, 10).toFixed(2));
    barkCat = 'pat';
    noteVi = `🍬 Xoa đầu khen: Tự tin +2.2 (${soul.confidence.toFixed(1)}/10)${soul.confidence >= 8 ? ' · Autopilot!' : ''}`;
  } else if (action === 'tease') {
    const extra = options.recentSelfBlunder ? 0.5 : 0;
    soul.tilt = Number(clamp(soul.tilt + 2.0 + extra, 0, 10).toFixed(2));
    soul.confidence = Number(clamp(soul.confidence - 0.5, 0, 10).toFixed(2));
    barkCat = soul.tilt >= 7.0 ? 'yandere_tilt' : 'tease';
    noteVi = `😜 Chọc quê bé: Cay cú +${(2.0 + extra).toFixed(1)} (${soul.tilt.toFixed(1)}/10)${soul.tilt >= 7 ? ' · Yandere!' : ''}`;
  } else if (action === 'hurry') {
    soul.tilt = Number(clamp(soul.tilt + 0.8, 0, 10).toFixed(2));
    soul.fatigue = Number(clamp(soul.fatigue + 0.15, 0, 10).toFixed(2));
    hurryNextMove = true;
    barkCat = 'hurry';
    noteVi = `Hối đi nhanh: Cay cú +0.8, bé đi gấp nước kế`;
  } else {
    // Xin bé tha (Hòa): từ chối phũ phàng dễ thương khi ưu thế hoặc Yandere; mệt/lép thì miễn cưỡng tha
    const isYandere = soul.tilt >= 7.0;
    const isWinning = myEval >= 0.9;
    const acceptScore = (soul.fatigue >= 5.5 ? 2.0 : 0) + (myEval <= -0.5 ? 1.5 : -1.0) - (soul.tilt >= 5.5 ? 2.4 : 0) - (isWinning ? 2.2 : 0);
    acceptedDraw = !isYandere && !isWinning && acceptScore >= 0.6;
    barkCat = acceptedDraw ? 'draw_accept' : 'draw_decline';
    noteVi = acceptedDraw
      ? '🏳️ Xin bé tha: Bé mệt/hơi lép nên miễn cưỡng tha~'
      : '🏳️ Xin bé tha: Bé từ chối phũ phàng luôn hihi!';
  }

  const bark = pickContextualBark(barkCat, soul, state.currentGameId, secsLeft, rng);
  return {
    nextState: { ...state, soul, lastReactionNote: noteVi },
    acceptedDraw,
    hurryNextMove,
    isAutopilot: soul.confidence >= 8.0 && soul.tilt < 7.0,
    isYandere: soul.tilt >= 7.0,
    barkText: bark.text,
    typingSec: bark.typingSec,
    noteVi,
  };
}

/** Ghi nhận tối đa 1–2 lỗi đắt nhất mỗi ván (LRU 500) + cập nhật mood carry-over liên ván. */
export function finalizeGameBrainSoul(
  state: BrainSoulPersistedState,
  outcome: 'win' | 'draw' | 'loss',
  accuracyPct: number,
  gameMistakes: Array<{
    fenKey: string;
    phase: CognitivePhase;
    badMove: string;
    humanFixMove: string;
    motifTag: string;
    epLoss: number;
  }>,
  extras?: {
    gambitKey?: GambitBranchKey | null;
    heavyLoss?: boolean;
    opponentWeaknessEvents?: Array<{ motif: WeaknessMotif; openingKey?: string }>;
    exploitHitsAdded?: number;
  }
): BrainSoulPersistedState {
  const nextGameId = state.currentGameId + 1;
  const now = Date.now();
  const picked = selectWorstMistakes(gameMistakes, 0.08, 2);

  const mistakesMap = new Map<string, MistakeMemoryRecord>();
  for (const m of state.mistakes) {
    mistakesMap.set(normalizeFenKey(m.fenKey), m);
  }
  const phaseFeedback: Record<CognitivePhase, PhaseFeedbackRecord> = {
    opening: { ...state.phaseFeedback.opening },
    middlegame: { ...state.phaseFeedback.middlegame },
    endgame: { ...state.phaseFeedback.endgame },
    time_trouble: { ...state.phaseFeedback.time_trouble },
  };

  for (const c of picked) {
    const fk = normalizeFenKey(c.fenKey);
    const prev = mistakesMap.get(fk);
    if (prev) {
      const hitCount = prev.hitCount + 1;
      mistakesMap.set(fk, {
        ...prev,
        phase: c.phase,
        badMove: c.badMove,
        humanFixMove: c.humanFixMove || prev.humanFixMove,
        motifTag: c.motifTag || prev.motifTag,
        epLoss: Math.max(prev.epLoss, c.epLoss),
        hitCount,
        stability: updateStabilityOnRehit(prev.stability, hitCount),
        lastSeenGameId: nextGameId,
        lastTs: now,
      });
    } else {
      mistakesMap.set(fk, {
        fenKey: fk,
        phase: c.phase,
        badMove: c.badMove,
        humanFixMove: c.humanFixMove,
        motifTag: c.motifTag,
        epLoss: c.epLoss,
        hitCount: 1,
        stability: 6.0,
        lastSeenGameId: nextGameId,
        lastTs: now,
      });
    }
    phaseFeedback[c.phase].plays += 1;
    phaseFeedback[c.phase].mistakes += 1;
    phaseFeedback[c.phase].sumEpLoss += c.epLoss;
  }

  // LRU giữ tối đa 500 bản ghi mới nhất
  const nextMistakes = Array.from(mistakesMap.values())
    .sort((a, b) => b.lastTs - a.lastTs)
    .slice(0, MISTAKE_MEMORY_LRU_LIMIT);

  // Mood carry-over liên ván
  const soul: SoulState = { ...state.soul, barkCooldowns: { ...state.soul.barkCooldowns } };
  soul.gamesInSession += 1;
  soul.lastPlayedAt = now;
  soul.fatigue = Number(clamp(soul.fatigue + 0.85, 0, 10).toFixed(2));
  soul.recentAccs = [...soul.recentAccs, clamp(accuracyPct, 40, 100)].slice(-10);

  if (outcome === 'win') {
    soul.winStreak = soul.winStreak >= 0 ? soul.winStreak + 1 : 1;
    soul.tilt = Number(clamp(soul.tilt * 0.55 - 0.8, 0, 10).toFixed(2));
    soul.confidence = Number(clamp(soul.confidence + 0.9 + Math.min(0.6, soul.winStreak * 0.15), 0, 10).toFixed(2));
  } else if (outcome === 'loss') {
    soul.winStreak = soul.winStreak <= 0 ? soul.winStreak - 1 : -1;
    const streakBoost = Math.abs(soul.winStreak) >= 2 ? 1.15 : 0;
    soul.tilt = Number(clamp(soul.tilt * 0.78 + 2.1 + streakBoost, 0, 10).toFixed(2));
    soul.confidence = Number(clamp(soul.confidence - 1.1, 0, 10).toFixed(2));
  } else {
    soul.tilt = Number(clamp(soul.tilt * 0.72, 0, 10).toFixed(2));
    soul.confidence = Number(clamp(soul.confidence + 0.1, 0, 10).toFixed(2));
  }

  let opponentWeaknesses: OpponentWeaknessProfile = state.opponentWeaknesses
    ? {
        motifs: { ...state.opponentWeaknesses.motifs },
        vulnerableOpenings: { ...state.opponentWeaknesses.vulnerableOpenings },
        recentExploitHits: (state.opponentWeaknesses.recentExploitHits || 0) + (extras?.exploitHitsAdded || 0),
      }
    : createInitialOpponentWeaknesses();
  for (const ev of extras?.opponentWeaknessEvents || []) {
    opponentWeaknesses = recordOpponentWeakness(opponentWeaknesses, ev.motif, ev.openingKey, nextGameId);
  }

  let gambitWeights = decayGambitWeights(
    state.gambitWeights || createInitialGambitWeights(state.currentGameId),
    nextGameId
  );
  if (extras?.gambitKey && gambitWeights[extras.gambitKey]) {
    gambitWeights = {
      ...gambitWeights,
      [extras.gambitKey]: updateAdaptiveGambitWeight(
        gambitWeights[extras.gambitKey],
        outcome,
        nextGameId,
        Boolean(extras.heavyLoss)
      ),
    };
  }

  return {
    ...state,
    version: '4.2',
    currentGameId: nextGameId,
    mistakes: nextMistakes,
    phaseFeedback,
    soul,
    opponentWeaknesses,
    gambitWeights,
  };
}

/** Gói lệnh Cánh Tay chuẩn hóa (Arm Command Payload). */
export function buildArmCommand(params: {
  move: string;
  temptedBadMove?: string;
  baseDelaySec: number;
  isMemoryAvoid?: boolean;
  memoryHitCount?: number;
  memoryStability?: number;
  memoryRetention?: number;
  isPostBlunderShock?: boolean;
  isRecapture?: boolean;
  tilt: number;
  hurryNextMove?: boolean;
  barkText?: string;
  rng?: () => number;
}): ArmCommand {
  const rng = params.rng || Math.random;
  let preDelaySec = Math.max(0.15, params.baseDelaySec);
  let cursorStyle: CursorStyle = 'normal';

  if (params.isPostBlunderShock) {
    cursorStyle = 'post_blunder_shock';
    preDelaySec = Number((2.5 + rng() * 1.0).toFixed(2)); // 2.5–3.5s sững sờ
  } else if (params.isMemoryAvoid) {
    const mm = classifyMuscleMemory(
      params.memoryHitCount ?? 1,
      params.memoryStability ?? 6.0,
      params.memoryRetention ?? 0.55
    );
    if (mm.tier === 'MASTERED') {
      cursorStyle = 'muscle_memory_snap';
      preDelaySec = Number(clamp(preDelaySec * 0.62, 0.22, 0.52).toFixed(2)); // lướt mượt tự tin
    } else if (params.temptedBadMove) {
      cursorStyle = 'memory_double_take';
      preDelaySec = Math.max(preDelaySec, Number((0.75 + rng() * 0.35).toFixed(2))); // 0.7–1.1s khựng nhớ bẫy
    }
  } else if (params.tilt >= 7.0 || params.isRecapture || params.hurryNextMove) {
    cursorStyle = params.isRecapture ? 'recapture_snap' : 'tilted_flick';
    preDelaySec = Number((0.2 + rng() * 0.3).toFixed(2)); // 0.2–0.5s dứt khoát
  }

  return {
    move: params.move,
    temptedBadMove: cursorStyle === 'muscle_memory_snap' ? '' : params.temptedBadMove || '',
    preDelaySec,
    cursorStyle,
    barkText: params.barkText || '',
  };
}

// ==============================================================================
// [SAFETY LOCK 2..4] CÁC HÀM KHÓA AN TOÀN 4 LỚP (TƯƠNG ĐỒNG local_upgrade_bridge.py)
// ==============================================================================
export function isFailsafeCorner(x: number, y: number, cornerPx = FAILSAFE_CORNER_PX): boolean {
  return x <= cornerPx && y <= cornerPx;
}

export function detectHumanTouchDrift(
  actual: { x: number; y: number },
  expected: { x: number; y: number },
  thresholdPx = HUMAN_TOUCH_INTERRUPT_PX
): boolean {
  return Math.hypot(actual.x - expected.x, actual.y - expected.y) > thresholdPx;
}

export function isPointInBoardBbox(
  x: number,
  y: number,
  roi: { left: number; top: number; width: number; height: number },
  padPx = 2
): boolean {
  if (!roi || roi.width < 100 || roi.height < 100) return false;
  return (
    x >= roi.left - padPx &&
    x <= roi.left + roi.width + padPx &&
    y >= roi.top - padPx &&
    y <= roi.top + roi.height + padPx
  );
}

export function verifyVisionSanity(
  obsCells: string[] | null,
  boardCells: string[] | null,
  maxMismatch = MAX_VISION_MISMATCH
): { ok: boolean; mismatch: number; reason: string } {
  if (!obsCells || !boardCells || obsCells.length !== 64 || boardCells.length !== 64) {
    return { ok: false, mismatch: 64, reason: 'vision_obscured_or_invalid' };
  }
  let mismatch = 0;
  for (let i = 0; i < 64; i += 1) {
    if (obsCells[i] !== boardCells[i]) mismatch += 1;
  }
  if (mismatch > maxMismatch) {
    return { ok: false, mismatch, reason: `vision_mismatch_${mismatch}_squares` };
  }
  return { ok: true, mismatch, reason: 'ok' };
}

/** Dữ liệu khởi tạo mặc định (mẫu bẫy thực tế để Tab Tự học có ngay dữ liệu trực quan). */
export function createInitialBrainSoulState(): BrainSoulPersistedState {
  const now = Date.now();
  return {
    version: '4.2',
    currentGameId: 12,
    mistakes: [
      {
        fenKey: 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq -',
        phase: 'opening',
        badMove: 'f3g5',
        humanFixMove: 'd2d3',
        motifTag: 'fork_double_attack',
        epLoss: 0.14,
        hitCount: 2,
        stability: 9.8,
        lastSeenGameId: 11,
        lastTs: now - 1000 * 60 * 18,
      },
      {
        fenKey: 'r2q1rk1/ppp2ppp/2n1bn2/3pp3/3PP3/2N2N2/PPP1BPPP/R1BQ1RK1 b - -',
        phase: 'middlegame',
        badMove: 'e5d4',
        humanFixMove: 'f6e4',
        motifTag: 'king_safety',
        epLoss: 0.11,
        hitCount: 1,
        stability: 6.0,
        lastSeenGameId: 8,
        lastTs: now - 1000 * 60 * 75,
      },
      {
        fenKey: '6k1/5ppp/8/8/8/4P3/5PPP/3R2K1 w - -',
        phase: 'endgame',
        badMove: 'g1f1',
        humanFixMove: 'd1d7',
        motifTag: 'back_rank',
        epLoss: 0.19,
        hitCount: 1,
        stability: 6.0,
        lastSeenGameId: 4,
        lastTs: now - 1000 * 60 * 240,
      },
    ],
    phaseFeedback: {
      opening: { phase: 'opening', plays: 38, mistakes: 2, sumEpLoss: 0.23 },
      middlegame: { phase: 'middlegame', plays: 46, mistakes: 4, sumEpLoss: 0.52 },
      endgame: { phase: 'endgame', plays: 19, mistakes: 2, sumEpLoss: 0.31 },
      time_trouble: { phase: 'time_trouble', plays: 11, mistakes: 2, sumEpLoss: 0.27 },
    },
    soul: {
      tilt: 1.8,
      confidence: 6.4,
      fatigue: 2.2,
      winStreak: 1,
      gamesInSession: 2,
      lastPlayedAt: now,
      recentAccs: [84.2, 86.5, 85.1, 88.0, 87.3, 86.9],
      barkCooldowns: {},
    },
    opponentWeaknesses: createInitialOpponentWeaknesses(),
    gambitWeights: createInitialGambitWeights(12),
    lastReactionNote: 'Sẵn sàng • Không dùng LLM (< 2ms RAM)',
  };
}

export function loadBrainSoulState(): BrainSoulPersistedState {
  try {
    const raw = typeof window !== 'undefined' ? window.localStorage.getItem(BARK_KEY_SAFE()) : null;
    if (!raw) return createInitialBrainSoulState();
    const parsed = JSON.parse(raw) as Partial<BrainSoulPersistedState>;
    if (!parsed || !parsed.soul || !Array.isArray(parsed.mistakes)) {
      return createInitialBrainSoulState();
    }
    const defaultWeak = createInitialOpponentWeaknesses();
    const parsedWeak = parsed.opponentWeaknesses;
    const curGid = Math.max(1, Number(parsed.currentGameId || 1));
    const defaultGambits = createInitialGambitWeights(curGid);
    const mergedGambits = { ...defaultGambits };
    if (parsed.gambitWeights && typeof parsed.gambitWeights === 'object') {
      for (const k of ['kings_gambit', 'smith_morra', 'stafford', 'budapest'] as GambitBranchKey[]) {
        if (parsed.gambitWeights[k]) {
          mergedGambits[k] = { ...defaultGambits[k], ...parsed.gambitWeights[k] };
        }
      }
    }
    return {
      version: '4.2',
      currentGameId: curGid,
      mistakes: parsed.mistakes.slice(0, MISTAKE_MEMORY_LRU_LIMIT),
      phaseFeedback: parsed.phaseFeedback || createInitialBrainSoulState().phaseFeedback,
      soul: {
        tilt: clamp(Number(parsed.soul.tilt || 0), 0, 10),
        confidence: clamp(Number(parsed.soul.confidence ?? 4.5), 0, 10),
        fatigue: clamp(Number(parsed.soul.fatigue || 0), 0, 10),
        winStreak: Number(parsed.soul.winStreak || 0),
        gamesInSession: Number(parsed.soul.gamesInSession || 0),
        lastPlayedAt: Number(parsed.soul.lastPlayedAt || Date.now()),
        recentAccs: Array.isArray(parsed.soul.recentAccs) ? parsed.soul.recentAccs.slice(-10) : [],
        barkCooldowns: parsed.soul.barkCooldowns || {},
      },
      opponentWeaknesses: parsedWeak
        ? {
            motifs: { ...defaultWeak.motifs, ...(parsedWeak.motifs || {}) },
            vulnerableOpenings: parsedWeak.vulnerableOpenings || {},
            recentExploitHits: Number(parsedWeak.recentExploitHits || 0),
          }
        : defaultWeak,
      gambitWeights: mergedGambits,
      lastReactionNote: String(parsed.lastReactionNote || ''),
    };
  } catch {
    return createInitialBrainSoulState();
  }
}

function BARK_KEY_SAFE(): string {
  return BRAIN_SOUL_STORAGE_KEY;
}

export function saveBrainSoulState(state: BrainSoulPersistedState): void {
  try {
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(BRAIN_SOUL_STORAGE_KEY, JSON.stringify(state));
    }
  } catch {
    // ignore quota errors
  }
}

export function clearBrainSoulState(): BrainSoulPersistedState {
  const empty: BrainSoulPersistedState = {
    version: '4.2',
    currentGameId: 1,
    mistakes: [],
    phaseFeedback: {
      opening: { phase: 'opening', plays: 0, mistakes: 0, sumEpLoss: 0 },
      middlegame: { phase: 'middlegame', plays: 0, mistakes: 0, sumEpLoss: 0 },
      endgame: { phase: 'endgame', plays: 0, mistakes: 0, sumEpLoss: 0 },
      time_trouble: { phase: 'time_trouble', plays: 0, mistakes: 0, sumEpLoss: 0 },
    },
    soul: {
      tilt: 0,
      confidence: 4.5,
      fatigue: 0,
      winStreak: 0,
      gamesInSession: 0,
      lastPlayedAt: Date.now(),
      recentAccs: [],
      barkCooldowns: {},
    },
    opponentWeaknesses: createInitialOpponentWeaknesses(),
    gambitWeights: createInitialGambitWeights(1),
    lastReactionNote: 'Đã dọn sạch bộ nhớ tự học & đặt lại tâm lý.',
  };
  saveBrainSoulState(empty);
  return empty;
}
