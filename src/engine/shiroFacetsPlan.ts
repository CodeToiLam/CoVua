import { Chess, Move, PieceSymbol, Square } from 'chess.js';

export const MAX_PLAN_PLY = 3;
export const FACET_HYSTERESIS_MOVES = 4;
export const PLAN_DISRUPTED_PAUSE_MIN_S = 0.9;
export const PLAN_DISRUPTED_PAUSE_MAX_S = 1.4;
export const OPPORTUNITY_BLUNDER_EVAL_JUMP = 1.8;
export const PLAN_SAFE_EVAL_TOL = 0.8;
export const LATE_NIGHT_START_HOUR = 23;
export const LATE_NIGHT_END_HOUR = 4;
export const SINGLE_TURN_TOKEN_CEILING = 220;
export const BOND_GRUDGE_AFFINITY = -35;
export const BOND_RIVAL_DERE_AFFINITY = 40;
export const BOND_RIVAL_DERE_RESPECT = 50;
export const EPISODIC_MAX_LRU = 80;
export const EPISODIC_SUMMARY_MAX_WORDS = 18;
export const HABITS_MAX_COUNT = 3;

export type ShiroFacet = 'TRICKSTER' | 'COLD_PRODIGY' | 'YANDERE_BERSERK' | 'SLEEPY_DEREDERE';
export type PlanStatus = 'NONE' | 'SNAP' | 'DISRUPTED' | 'OPPORTUNITY_OVERRIDE';

export const ALL_FACETS: readonly ShiroFacet[] = [
  'TRICKSTER',
  'COLD_PRODIGY',
  'YANDERE_BERSERK',
  'SLEEPY_DEREDERE',
];

const PIECE_NAME_EN: Record<PieceSymbol, string> = {
  p: 'Pawn',
  n: 'Knight',
  b: 'Bishop',
  r: 'Rook',
  q: 'Queen',
  k: 'King',
};

const PIECE_VAL: Record<PieceSymbol, number> = {
  p: 1.0,
  n: 3.2,
  b: 3.3,
  r: 5.0,
  q: 9.5,
  k: 100.0,
};

// Strips ALL emojis, dingbats, hearts, stars, Korean crying chars, and tildes for COLD_PRODIGY
const COLD_STRIP_RE = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2300}-\u{23FF}\u{2B00}-\u{2BFF}\u{FE0F}\u{200D}~♡♥☆★♪♫♬ㅠㅠㅜㅜ]+/gu;
const RAW_UCI_RE = /\b[a-h][1-8][a-h][1-8][qrbn]?\b/gi;

export const FACET_QUIET_STREAMER_EN: Record<ShiroFacet, string[]> = {
  TRICKSTER: [
    'Developing with tempo, setting up a juicy little trap~',
    'Looks innocent, right? Wait till you miss the tactic~ ☆',
    'Quiet move, maximum hope chess bait. Your turn!',
  ],
  COLD_PRODIGY: [
    'Improving the piece. Zero weaknesses, keeping the tempo.',
    'Simple move. If you rush, you are dead lost.',
    'Clean positional squeeze. Your move.',
  ],
  YANDERE_BERSERK: [
    'Every piece stares at your king now~ nowhere to hide ♡',
    'Forget safety, I am sacking whatever opens the file~',
    'Tick-tock. One slip and it is takes, takes, check, game over.',
  ],
  SLEEPY_DEREDERE: [
    'Yawn... just pushing a piece on autopilot, still winning~',
    'Too late for deep math, simple tempo move for me~',
    'Sleepy brain says solid square... let me nap soon.',
  ],
};

export const FACET_OFFLINE_EN: Record<ShiroFacet, Record<string, string[]>> = {
  TRICKSTER: {
    gambit_offer: [
      'Take the juicer, senpai~ totally not poisoned prep ♡',
      'Free pawn? Go ahead, bite the hope chess bait~ ☆',
    ],
    sweet_trap: [
      'Caught you! Everyone plays that move straight into the trap~ ☆',
      'Boom, textbook hope chess! My eval bar is dancing~',
    ],
    opportunity: [
      'Ooh, a hanging piece! Dropping my old plan—yoink, free juicer~ ☆',
      'Wait, did you just hang that? New plan: takes, takes, win!',
    ],
    disrupted: [
      'Huh, sneaky detour! Gimme a sec to cook a fresh trap~',
      'Okay, plot twist off my line—recalculating the mischief now~',
    ],
    snap: [
      'Right on script~ snapping my plan move in!',
      'Exactly what I wanted. Keeping the tempo rolling~ ☆',
    ],
    generic: [
      'Ooh, juicy position~ setting a sneaky trap for you ☆',
      'Watch this tempo move, senpai~ ♡',
    ],
  },
  COLD_PRODIGY: {
    gambit_offer: [
      'Sacrificing a pawn for initiative. Precision only.',
      'Compensation is clear. Take it if you want to defend.',
    ],
    sweet_trap: [
      'Natural human move, completely refuted. Checking the punishment line.',
      'You walked straight into the tactical trap. Eval just spiked.',
    ],
    opportunity: [
      'Hanging material. Dropping the previous plan and taking the win.',
      'Blunder spotted. Takes, takes, game over.',
    ],
    disrupted: [
      'Unexpected move. Pausing to recalculate from scratch.',
      'Off my plan. Re-evaluating the position cleanly.',
    ],
    snap: [
      'Predicted reply. Continuing the plan with tempo.',
      'On script. Executing the follow-up immediately.',
    ],
    generic: [
      'Calculated cleanly. Keeping pressure on the weak squares.',
      'No fluff, just solid tempo.',
    ],
  },
  YANDERE_BERSERK: {
    gambit_offer: [
      'Sacking everything for your king~ take it, I dare you ♡',
      'Material is boring—your king is the only juicer I want~',
    ],
    sweet_trap: [
      'Yes, fall right in~ now it is takes, takes, check, goodnight ♡',
      'You stepped into the slaughter line. No escapes left~',
    ],
    opportunity: [
      'You left that hanging right in front of me? Old plan gone—shredding now ♡',
      'Oh, thank you for the gift! Full king hunt engaged~',
    ],
    disrupted: [
      "Trying to run from my line? Fine—I will hunt your king a nastier way~",
      "Cute detour. Doesn't save your king, just delays the checkmate ♡",
    ],
    snap: [
      'Hook, line, and sinker~ straight down the mating net!',
      'Exactly where I wanted you. No mercy now~',
    ],
    generic: [
      'No more playing nice—every piece aims at your king ♡',
      'All-in attack mode. Try to survive the next three moves~',
    ],
  },
  SLEEPY_DEREDERE: {
    gambit_offer: [
      'Yawn... here, take a pawn, maybe it opens something~',
      'Sleepy gambit time. Too tired to play boring lines~',
    ],
    sweet_trap: [
      "Whoa, wait—you walked into a free trap while I'm half asleep~",
      'Nice, even sleepy Shiro spotted that blunder...',
    ],
    opportunity: [
      'Yawn... oh, free juicer? Dropping my plan and snatching it~',
      "Can't sleep past a hanging piece. Thanks!",
    ],
    disrupted: [
      'Huh? You moved somewhere weird... lemme blink and re-read...',
      'Wait, my sleepy brain lost the script. Checking again...',
    ],
    snap: [
      'Just as expected... fast autopilot move done~',
      'Mm, on my line. Clicking fast so I can rest~',
    ],
    generic: [
      'Yawn... simple move, still fine. Wake me up in the endgame~',
      'Running on sleepy autopilot right now...',
    ],
  },
};

export interface FacetState {
  facet: ShiroFacet;
  desiredFacet: ShiroFacet;
  movesHeld: number;
  minHoldMoves: number;
  locked: boolean;
  switched: boolean;
  bypassedLock: boolean;
  dailySeed: number;
  sacBiasMult: number;
  kingHuntBiasMult: number;
  tempoMult: number;
  allowEasyDraw: boolean;
  isColdNoEmoji: boolean;
  isRivalDere: boolean;
  isGrudge: boolean;
  badgeLabel: string;
}

export interface PlanStep {
  ply: number;
  side: 'bot' | 'opp';
  uci: string;
  san: string;
  piece: string;
  isCapture: boolean;
  isCheck: boolean;
  isCastle: boolean;
}

export interface ActivePlan {
  steps: PlanStep[];
  expectedOppUci: string;
  followupBotUci: string;
  targetEval: number;
  moveHistoryUci: string[];
  createdPly: number;
}

export interface PlanContinuityResult {
  status: PlanStatus;
  keepPlan: boolean;
  extraPauseSec: number;
  tempoMult: number;
  reason: string;
}

export function computeDailyMoodSeed(dateStr?: string): number {
  const d = dateStr?.trim() || new Date().toISOString().slice(0, 10);
  // Deterministic FNV-1a 32-bit hash in [0, 1)
  let h = 2166136261;
  const s = `shiro-daily:${d}`;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) / 4294967296;
}

export function sanitizeFacetText(text: string, facet?: ShiroFacet | string): string {
  const s = String(text || '');
  if (String(facet || '').toUpperCase() !== 'COLD_PRODIGY') {
    return s.trim();
  }
  return s
    .replace(COLD_STRIP_RE, '')
    .replace(/\s{2,}/g, ' ')
    .replace(/\s+([,.!?;:])/g, '$1')
    .trim();
}

export function isLateNightHour(hour: number): boolean {
  const h = ((Math.trunc(hour) % 24) + 24) % 24;
  return h >= LATE_NIGHT_START_HOUR || h < LATE_NIGHT_END_HOUR;
}

function getFacetModifiers(facet: ShiroFacet, movesHeld: number, locked: boolean) {
  const heldClamped = Math.min(FACET_HYSTERESIS_MOVES, Math.max(1, movesHeld));
  const badgeLabel = locked ? `${facet} ${heldClamped}/${FACET_HYSTERESIS_MOVES}` : facet;
  if (facet === 'YANDERE_BERSERK') {
    return {
      sacBiasMult: 1.65,
      kingHuntBiasMult: 1.55,
      tempoMult: 0.86,
      allowEasyDraw: false,
      isColdNoEmoji: false,
      badgeLabel,
    };
  }
  if (facet === 'COLD_PRODIGY') {
    return {
      sacBiasMult: 0.65,
      kingHuntBiasMult: 0.9,
      tempoMult: 1.08,
      allowEasyDraw: false,
      isColdNoEmoji: true,
      badgeLabel,
    };
  }
  if (facet === 'SLEEPY_DEREDERE') {
    return {
      sacBiasMult: 0.78,
      kingHuntBiasMult: 0.8,
      tempoMult: 0.74,
      allowEasyDraw: true,
      isColdNoEmoji: false,
      badgeLabel,
    };
  }
  return {
    sacBiasMult: 1.2,
    kingHuntBiasMult: 1.15,
    tempoMult: 0.95,
    allowEasyDraw: false,
    isColdNoEmoji: false,
    badgeLabel,
  };
}

export class FacetController {
  public currentFacet: ShiroFacet;
  public readonly minHoldMoves: number;
  public movesHeld: number;

  constructor(initialFacet: ShiroFacet = 'TRICKSTER', minHoldMoves = FACET_HYSTERESIS_MOVES) {
    this.currentFacet = ALL_FACETS.includes(initialFacet) ? initialFacet : 'TRICKSTER';
    this.minHoldMoves = Math.max(1, Math.trunc(minHoldMoves));
    this.movesHeld = 0;
  }

  private selectCandidate(params: {
    dopamine: number;
    cortisol: number;
    adrenaline: number;
    yandereSpike: boolean;
    yandereRefractory: boolean;
    hour: number;
    planStatus: PlanStatus;
    isEndgame: boolean;
    evalAbs: number;
    dailySeed: number;
    affinity?: number;
    respect?: number;
  }): ShiroFacet {
    const hasAff = typeof params.affinity === 'number' && Number.isFinite(params.affinity);
    const hasRes = typeof params.respect === 'number' && Number.isFinite(params.respect);
    const aff = hasAff ? (params.affinity as number) : 0;
    const res = hasRes ? (params.respect as number) : 25;
    const isGrudge = hasAff && aff <= BOND_GRUDGE_AFFINITY;
    const isRivalDere = hasAff && hasRes && aff >= BOND_RIVAL_DERE_AFFINITY && res >= BOND_RIVAL_DERE_RESPECT;

    if (params.yandereSpike) return 'YANDERE_BERSERK';
    if (isLateNightHour(params.hour) || params.yandereRefractory) return 'SLEEPY_DEREDERE';
    if (isGrudge) {
      // Long-term grudge biases toward colder prodigy or fiercer yandere tone
      if (params.cortisol >= 0.42 || params.adrenaline >= 0.48) {
        return 'YANDERE_BERSERK';
      }
      return 'COLD_PRODIGY';
    }
    if (params.planStatus === 'DISRUPTED' || (params.isEndgame && params.evalAbs <= 2.2) || params.cortisol >= 0.6) {
      return 'COLD_PRODIGY';
    }
    if (isRivalDere) {
      if (params.hour >= 21 || params.dopamine >= 0.72) {
        return 'SLEEPY_DEREDERE';
      }
      return 'TRICKSTER';
    }
    if (params.dailySeed >= 0.86 && params.dopamine < 0.55 && params.adrenaline < 0.55) {
      return 'COLD_PRODIGY';
    }
    if (params.dailySeed <= 0.12 && params.adrenaline < 0.45 && params.hour >= 21) {
      return 'SLEEPY_DEREDERE';
    }
    return 'TRICKSTER';
  }

  update(params: {
    dopamine?: number;
    cortisol?: number;
    adrenaline?: number;
    yandereSpike?: boolean;
    yandereRefractory?: boolean;
    hour?: number;
    planStatus?: PlanStatus;
    isEndgame?: boolean;
    evalAbs?: number;
    dailySeed?: number;
    affinity?: number;
    respect?: number;
  } = {}): FacetState {
    const hour = params.hour === undefined ? new Date().getHours() : ((Math.trunc(params.hour) % 24) + 24) % 24;
    const dailySeed = params.dailySeed === undefined ? computeDailyMoodSeed() : params.dailySeed;
    const yandereSpike = Boolean(params.yandereSpike);
    const isGrudge = typeof params.affinity === 'number' && Number.isFinite(params.affinity) && params.affinity <= BOND_GRUDGE_AFFINITY;
    const isRivalDere =
      typeof params.affinity === 'number' &&
      typeof params.respect === 'number' &&
      Number.isFinite(params.affinity) &&
      Number.isFinite(params.respect) &&
      params.affinity >= BOND_RIVAL_DERE_AFFINITY &&
      params.respect >= BOND_RIVAL_DERE_RESPECT;

    const desired = this.selectCandidate({
      dopamine: params.dopamine ?? 0.5,
      cortisol: params.cortisol ?? 0.2,
      adrenaline: params.adrenaline ?? 0.3,
      yandereSpike,
      yandereRefractory: Boolean(params.yandereRefractory),
      hour,
      planStatus: params.planStatus ?? 'NONE',
      isEndgame: Boolean(params.isEndgame),
      evalAbs: params.evalAbs ?? 0,
      dailySeed,
      affinity: params.affinity,
      respect: params.respect,
    });

    let bypassedLock = false;
    let switched = false;
    if (yandereSpike && this.currentFacet !== 'YANDERE_BERSERK') {
      // Emergency Spike ALWAYS bypasses Hysteresis Lock immediately
      this.currentFacet = 'YANDERE_BERSERK';
      this.movesHeld = 1;
      bypassedLock = true;
      switched = true;
    } else if (desired !== this.currentFacet && this.movesHeld >= this.minHoldMoves) {
      this.currentFacet = desired;
      this.movesHeld = 1;
      switched = true;
    } else {
      this.movesHeld += 1;
    }

    const locked = this.movesHeld < this.minHoldMoves;
    const mods = getFacetModifiers(this.currentFacet, this.movesHeld, locked);
    return {
      facet: this.currentFacet,
      desiredFacet: desired,
      movesHeld: this.movesHeld,
      minHoldMoves: this.minHoldMoves,
      locked,
      switched,
      bypassedLock,
      dailySeed: Number(dailySeed.toFixed(4)),
      ...mods,
      isRivalDere,
      isGrudge,
      badgeLabel: isRivalDere ? `${mods.badgeLabel} · Rival-Dere` : isGrudge ? `${mods.badgeLabel} · Grudge` : mods.badgeLabel,
    };
  }

  snapshot(): FacetState {
    const locked = this.movesHeld < this.minHoldMoves;
    return {
      facet: this.currentFacet,
      desiredFacet: this.currentFacet,
      movesHeld: this.movesHeld,
      minHoldMoves: this.minHoldMoves,
      locked,
      switched: false,
      bypassedLock: false,
      dailySeed: computeDailyMoodSeed(),
      ...getFacetModifiers(this.currentFacet, Math.max(1, this.movesHeld), locked),
      isRivalDere: false,
      isGrudge: false,
    };
  }
}

function heuristicPickReply(chess: Chess): Move | null {
  const moves = chess.moves({ verbose: true });
  if (moves.length === 0) return null;
  let best = moves[0];
  let bestScore = -1e9;
  for (const mv of moves) {
    let sc = 0;
    if (mv.captured) sc += PIECE_VAL[mv.captured] * 1.1;
    if (mv.san.includes('+') || mv.san.includes('#')) sc += 1.4;
    if (mv.flags.includes('k') || mv.flags.includes('q')) sc += 1.1;
    if (mv.piece === 'n' || mv.piece === 'b') sc += 0.35;
    const file = mv.to.charCodeAt(0) - 97;
    const rank = parseInt(mv.to[1], 10) - 1;
    if (file >= 2 && file <= 5 && rank >= 2 && rank <= 5) sc += 0.25;
    if (sc > bestScore) {
      bestScore = sc;
      best = mv;
    }
  }
  return best;
}

/**
 * Greedy 1-Line Rollout strictly capped at MAX_PLAN_PLY (3 plies: bot -> opp -> bot).
 * NO branching tree search (CPU safe).
 */
export function buildGreedyShortPlan(params: {
  fen: string;
  firstMove: Move | string;
  maxPly?: number;
  currentEval?: number;
  moveHistoryUci?: string[];
  replyPicker?: (fen: string, side: 'bot' | 'opp') => string | null;
}): ActivePlan {
  const cappedPly = Math.max(1, Math.min(MAX_PLAN_PLY, Math.trunc(params.maxPly ?? MAX_PLAN_PLY)));
  const hist = [...(params.moveHistoryUci || [])];
  let chess: Chess;
  try {
    chess = new Chess(params.fen);
  } catch {
    return {
      steps: [],
      expectedOppUci: '',
      followupBotUci: '',
      targetEval: params.currentEval ?? 0,
      moveHistoryUci: hist,
      createdPly: hist.length,
    };
  }

  const steps: PlanStep[] = [];
  const tryPlay = (mvInput: Move | string): Move | null => {
    try {
      if (typeof mvInput === 'string') {
        const s = mvInput.trim();
        if (s.length >= 4) {
          const played = chess.move({
            from: s.slice(0, 2) as Square,
            to: s.slice(2, 4) as Square,
            promotion: (s[4] as PieceSymbol | undefined) || undefined,
          });
          if (played) return played;
        }
        return chess.move(s);
      }
      return chess.move({ from: mvInput.from, to: mvInput.to, promotion: mvInput.promotion });
    } catch {
      return null;
    }
  };

  let nextMove: Move | string | null = params.firstMove;
  for (let i = 0; i < cappedPly; i++) {
    if (!nextMove) break;
    const played = tryPlay(nextMove);
    if (!played) break;
    const side: 'bot' | 'opp' = i % 2 === 0 ? 'bot' : 'opp';
    const isCastle = played.flags.includes('k') || played.flags.includes('q');
    const uci = `${played.from}${played.to}${played.promotion || ''}`;
    steps.push({
      ply: i + 1,
      side,
      uci,
      san: played.san,
      piece: PIECE_NAME_EN[played.piece] || 'Piece',
      isCapture: Boolean(played.captured),
      isCheck: chess.inCheck(),
      isCastle,
    });
    if (chess.isGameOver() || i + 1 >= cappedPly) break;
    const nextSide: 'bot' | 'opp' = (i + 1) % 2 === 0 ? 'bot' : 'opp';
    if (params.replyPicker) {
      nextMove = params.replyPicker(chess.fen(), nextSide);
    } else {
      nextMove = heuristicPickReply(chess);
    }
  }

  return {
    steps,
    expectedOppUci: steps[1]?.uci || '',
    followupBotUci: steps[2]?.uci || '',
    targetEval: Number((params.currentEval ?? 0).toFixed(2)),
    moveHistoryUci: hist,
    createdPly: hist.length,
  };
}

/**
 * Continuity guardrail for Short-Horizon Plan:
 * 1) OPPORTUNITY_OVERRIDE: opponent hung a major piece or blundered >= 1.8 pawns -> cancel plan immediately.
 * 2) DISRUPTED: unexpected reply or unsafe follow-up -> cancel plan & pause +0.9..1.4s.
 * 3) SNAP: expected reply & Stockfish-safe follow-up -> keep plan & fast tempo.
 */
export function evaluatePlanContinuity(params: {
  plan: ActivePlan | null | undefined;
  oppMoveUci: string;
  isFollowupLegal: boolean;
  followupEval: number;
  oppEvalJump?: number;
  oppHungMajor?: boolean;
  rng?: () => number;
}): PlanContinuityResult {
  const { plan } = params;
  if (!plan || plan.steps.length === 0) {
    return { status: 'NONE', keepPlan: false, extraPauseSec: 0, tempoMult: 1.0, reason: 'no_active_plan' };
  }

  if (params.oppHungMajor || (params.oppEvalJump ?? 0) >= OPPORTUNITY_BLUNDER_EVAL_JUMP) {
    return {
      status: 'OPPORTUNITY_OVERRIDE',
      keepPlan: false,
      extraPauseSec: 0,
      tempoMult: 0.78,
      reason: 'hanging_major_or_huge_blunder',
    };
  }

  const oppUci = params.oppMoveUci.trim().toLowerCase();
  const expUci = plan.expectedOppUci.trim().toLowerCase();
  const safeFloor = plan.targetEval - PLAN_SAFE_EVAL_TOL;

  if (!expUci || oppUci !== expUci || !params.isFollowupLegal || params.followupEval < safeFloor) {
    const r = params.rng ? params.rng() : Math.random();
    const extraPauseSec = Number(
      (PLAN_DISRUPTED_PAUSE_MIN_S + r * (PLAN_DISRUPTED_PAUSE_MAX_S - PLAN_DISRUPTED_PAUSE_MIN_S)).toFixed(3)
    );
    return {
      status: 'DISRUPTED',
      keepPlan: false,
      extraPauseSec,
      tempoMult: 1.0,
      reason: oppUci !== expUci ? 'unexpected_reply' : 'followup_unsafe_or_illegal',
    };
  }

  return {
    status: 'SNAP',
    keepPlan: true,
    extraPauseSec: 0,
    tempoMult: 0.68,
    reason: 'expected_reply_safe',
  };
}

function describeStepNoUci(step: PlanStep): string {
  let base: string;
  if (step.isCastle) {
    base = step.san === 'O-O' || step.san === '0-0' ? 'castles kingside' : 'castles queenside';
  } else if (step.isCapture) {
    base = `${step.piece} takes`;
  } else {
    base = `${step.piece} moves`;
  }
  if (step.isCheck) base += ', check';
  return base;
}

/**
 * 0-token Streamer If-Line translator:
 * Piece names only (no raw UCI coords), explicit hypothetical "If-Plan: if ..." framing for plies 2..3.
 */
export function translateIfLineEn(firstMoveFact: string, plan?: ActivePlan | null): string {
  const cleanFact = String(firstMoveFact || '').replace(RAW_UCI_RE, '').trim();
  if (!plan || plan.steps.length === 0) return cleanFact;

  const head = `Move: ${describeStepNoUci(plan.steps[0])}.`;
  if (plan.steps.length === 1) return head.replace(RAW_UCI_RE, '').trim();

  const oppClause = `if opponent ${describeStepNoUci(plan.steps[1])}`;
  const out =
    plan.steps.length >= 3
      ? `${head} If-Plan: ${oppClause}, then ${describeStepNoUci(plan.steps[2])}.`
      : `${head} If-Plan: ${oppClause}.`;
  return out.replace(RAW_UCI_RE, '').trim();
}

export function pickFacetQuietLineEn(facet: ShiroFacet, rng?: () => number): string {
  const arr = FACET_QUIET_STREAMER_EN[facet] || FACET_QUIET_STREAMER_EN.TRICKSTER;
  const r = rng ? rng() : Math.random();
  return sanitizeFacetText(arr[Math.floor(r * arr.length) % arr.length], facet);
}

export function pickFacetOfflineEn(facet: ShiroFacet, bucket: string, rng?: () => number): string {
  const fBank = FACET_OFFLINE_EN[facet] || FACET_OFFLINE_EN.TRICKSTER;
  const arr = fBank[bucket] || fBank.generic;
  const r = rng ? rng() : Math.random();
  return sanitizeFacetText(arr[Math.floor(r * arr.length) % arr.length], facet);
}

export function getFacetPromptStyleEn(facet: ShiroFacet): string {
  if (facet === 'COLD_PRODIGY') return 'COLD_PRODIGY: crisp Hikaru cadence, NO emoji, NO ~, NO cute symbols.';
  if (facet === 'YANDERE_BERSERK') return 'YANDERE_BERSERK: max king-hunt, sweetly dangerous, spicy sacrifice vibe.';
  if (facet === 'SLEEPY_DEREDERE') return 'SLEEPY_DEREDERE: late-night yawn, lazy autopilot, cozy teasing.';
  return 'TRICKSTER: playful GothamChess baiting, light ~ teasing.';
}
