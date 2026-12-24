export const BOND_GRUDGE_AFFINITY = -35;
export const BOND_RIVAL_DERE_AFFINITY = 40;
export const BOND_RIVAL_DERE_RESPECT = 50;
export const EPISODIC_MAX_LRU = 80;
export const EPISODIC_SUMMARY_MAX_WORDS = 18;
export const HABITS_MAX_COUNT = 3;
export const DEFAULT_OPPONENT_ID = 'local_player';

export const SIGNATURE_GAMBITS = ['kings_gambit', 'smith_morra', 'stafford', 'budapest'] as const;
export type SignatureGambitKey = (typeof SIGNATURE_GAMBITS)[number];

export const SIGNATURE_GAMBIT_LABELS: Record<SignatureGambitKey, string> = {
  kings_gambit: "King's/Muzio",
  smith_morra: 'Smith-Morra',
  stafford: 'Stafford/Rousseau',
  budapest: 'Budapest/Fajarowicz',
};

export interface GambitHistoryEntry {
  seen: number;
  accepted: number;
  declined: number;
  wins: number;
  losses: number;
  draws: number;
}

export type GambitHistoryMap = Record<SignatureGambitKey, GambitHistoryEntry>;

export const RELATIONAL_STORAGE_KEY = 'phantom_chess_shiro_rel_memory_v1';

export type RelationshipTier =
  | 'Stranger'
  | 'Toy'
  | 'Worthy Rival'
  | 'Arch-Nemesis'
  | 'Secretly Fond';

export type EpisodicEventType =
  | 'comeback'
  | 'promotion_win'
  | 'streak_win'
  | 'streak_loss'
  | 'rematch'
  | 'upset_win'
  | 'dominant_loss'
  | 'game_end';

export type RelationalInteractionEvent =
  | 'pat'
  | 'tease'
  | 'gambit_played'
  | 'praise'
  | 'stall'
  | 'interrupt'
  | 'brilliant_move'
  | 'great_move'
  | 'blunder';

export type BlunderPhase = 'opening' | 'middlegame' | 'endgame';

export interface PlayerRelationship {
  opponentId: string;
  gamesPlayed: number;
  wins: number; // Player wins
  losses: number; // Player losses (Shiro wins)
  draws: number;
  streak: number; // + player win streak, - player loss streak
  affinity: number; // -100..+100
  respect: number; // 0..100
  knownHabits: string[]; // max 3
  openingCounts: Record<string, number>;
  queenTradeOpps: number;
  queenTradeTaken: number;
  blunderPhases: Record<BlunderPhase, number>;
  gambitHistory: GambitHistoryMap;
  updatedAt: number;
}

export interface EpisodicMemoryRecord {
  id: string;
  opponentId: string;
  openingTag: string;
  gambitTag: SignatureGambitKey | '';
  eventType: EpisodicEventType;
  summaryEn: string; // <= 18 words
  salienceScore: number;
  createdAt: number;
  lastRecalledAt: number;
  lastRecalledGameKey: string;
}

export interface RelationalMemoryStore {
  version: number;
  activeOpponentId: string;
  relationships: Record<string, PlayerRelationship>;
  memories: EpisodicMemoryRecord[];
}

export interface RelationshipTierInfo {
  tier: RelationshipTier;
  isRivalDere: boolean;
  isGrudge: boolean;
  labelShort: string;
}

export function normalizeOpponentId(raw?: string | null): string {
  const cleaned = String(raw || '').trim();
  if (!cleaned || cleaned.toLowerCase() === DEFAULT_OPPONENT_ID) {
    return DEFAULT_OPPONENT_ID;
  }
  const stripped = cleaned.replace(/^@+/, '').replace(/[^a-zA-Z0-9_\-]/g, '').toLowerCase().slice(0, 32);
  return stripped ? `@${stripped}` : DEFAULT_OPPONENT_ID;
}

export function clampAffinity(val: number): number {
  if (!Number.isFinite(val)) return 0;
  return Math.max(-100, Math.min(100, Math.round(val * 10) / 10));
}

export function clampRespect(val: number): number {
  if (!Number.isFinite(val)) return 25;
  return Math.max(0, Math.min(100, Math.round(val * 10) / 10));
}

export function detectSignatureGambitTag(openingTag?: string | null): SignatureGambitKey | '' {
  const low = String(openingTag || '').trim().toLowerCase();
  if (!low) return '';
  if (low.includes('king') || low.includes('muzio') || low.includes('falkbeer')) return 'kings_gambit';
  if (low.includes('morra') || low.includes('smith')) return 'smith_morra';
  if (low.includes('stafford') || low.includes('rousseau') || low.includes('petrov')) return 'stafford';
  if (low.includes('budapest') || low.includes('fajarowicz')) return 'budapest';
  return '';
}

export function createDefaultGambitHistory(): GambitHistoryMap {
  return {
    kings_gambit: { seen: 0, accepted: 0, declined: 0, wins: 0, losses: 0, draws: 0 },
    smith_morra: { seen: 0, accepted: 0, declined: 0, wins: 0, losses: 0, draws: 0 },
    stafford: { seen: 0, accepted: 0, declined: 0, wins: 0, losses: 0, draws: 0 },
    budapest: { seen: 0, accepted: 0, declined: 0, wins: 0, losses: 0, draws: 0 },
  };
}

export function normalizeGambitHistory(raw: unknown): GambitHistoryMap {
  const out = createDefaultGambitHistory();
  if (!raw || typeof raw !== 'object') return out;
  const obj = raw as Record<string, Partial<GambitHistoryEntry>>;
  for (const gk of SIGNATURE_GAMBITS) {
    const src = obj[gk];
    if (!src || typeof src !== 'object') continue;
    out[gk] = {
      seen: Math.max(0, Number(src.seen) || 0),
      accepted: Math.max(0, Number(src.accepted) || 0),
      declined: Math.max(0, Number(src.declined) || 0),
      wins: Math.max(0, Number(src.wins) || 0),
      losses: Math.max(0, Number(src.losses) || 0),
      draws: Math.max(0, Number(src.draws) || 0),
    };
  }
  return out;
}

export function createDefaultRelationship(opponentId: string = DEFAULT_OPPONENT_ID): PlayerRelationship {
  return {
    opponentId: normalizeOpponentId(opponentId),
    gamesPlayed: 0,
    wins: 0,
    losses: 0,
    draws: 0,
    streak: 0,
    affinity: 0,
    respect: 25,
    knownHabits: [],
    openingCounts: {},
    queenTradeOpps: 0,
    queenTradeTaken: 0,
    blunderPhases: { opening: 0, middlegame: 0, endgame: 0 },
    gambitHistory: createDefaultGambitHistory(),
    updatedAt: Date.now(),
  };
}

export function createDefaultRelationalStore(): RelationalMemoryStore {
  return {
    version: 1,
    activeOpponentId: DEFAULT_OPPONENT_ID,
    relationships: {
      [DEFAULT_OPPONENT_ID]: createDefaultRelationship(DEFAULT_OPPONENT_ID),
    },
    memories: [],
  };
}

export function resolveRelationshipTier(
  rel: Pick<PlayerRelationship, 'gamesPlayed' | 'affinity' | 'respect'>
): RelationshipTierInfo {
  const games = Math.max(0, Math.round(rel.gamesPlayed || 0));
  const aff = clampAffinity(rel.affinity ?? 0);
  const res = clampRespect(rel.respect ?? 0);
  const isGrudge = aff <= BOND_GRUDGE_AFFINITY;
  const isRivalDere = aff >= BOND_RIVAL_DERE_AFFINITY && res >= BOND_RIVAL_DERE_RESPECT;

  let tier: RelationshipTier = 'Stranger';
  if (isGrudge) {
    tier = 'Arch-Nemesis';
  } else if (isRivalDere) {
    tier = 'Worthy Rival';
  } else if (aff >= 45) {
    tier = 'Secretly Fond';
  } else if (games >= 1 && res >= 55) {
    tier = 'Worthy Rival';
  } else if (games >= 2 && res < 35) {
    tier = 'Toy';
  } else if (games >= 3 && aff >= 15) {
    tier = 'Secretly Fond';
  } else if (games === 0 && aff === 0) {
    tier = 'Stranger';
  }

  return {
    tier,
    isRivalDere,
    isGrudge,
    labelShort: isRivalDere ? 'Rival-Dere' : isGrudge ? 'Grudge' : tier,
  };
}

export function extractKnownHabits(
  rel: Pick<PlayerRelationship, 'openingCounts' | 'queenTradeOpps' | 'queenTradeTaken' | 'blunderPhases'>
): string[] {
  const habits: string[] = [];

  const openings = Object.entries(rel.openingCounts || {})
    .filter(([k, cnt]) => k.trim().length > 0 && cnt > 0)
    .sort((a, b) => b[1] - a[1]);
  if (openings.length > 0) {
    const [topName] = openings[0];
    habits.push(`Loves ${topName.slice(0, 22)}`);
  }

  const opps = Math.max(0, rel.queenTradeOpps || 0);
  const taken = Math.max(0, rel.queenTradeTaken || 0);
  if (opps >= 2) {
    const rate = taken / opps;
    if (rate >= 0.5) {
      habits.push('Trades queens early');
    } else if (rate <= 0.15) {
      habits.push('Avoids queen trades');
    }
  }

  const phases: Array<[BlunderPhase, number]> = [
    ['opening', rel.blunderPhases?.opening ?? 0],
    ['middlegame', rel.blunderPhases?.middlegame ?? 0],
    ['endgame', rel.blunderPhases?.endgame ?? 0],
  ];
  phases.sort((a, b) => b[1] - a[1]);
  if (phases[0][1] >= 2) {
    habits.push(`Blunders in ${phases[0][0]}`);
  }

  return habits.slice(0, HABITS_MAX_COUNT);
}

export function applyRelationalInteractionDelta(
  affinity: number,
  respect: number,
  event: RelationalInteractionEvent
): { affinity: number; respect: number } {
  let da = 0;
  let dr = 0;
  switch (event) {
    case 'pat':
      da = 6;
      dr = 1;
      break;
    case 'praise':
      da = 5;
      dr = 1;
      break;
    case 'gambit_played':
      da = 5;
      dr = 3;
      break;
    case 'tease':
      da = -7;
      dr = 0;
      break;
    case 'stall':
      da = -8;
      dr = -2;
      break;
    case 'interrupt':
      da = -1;
      dr = 0;
      break;
    case 'brilliant_move':
      da = 2;
      dr = 6;
      break;
    case 'great_move':
      da = 1;
      dr = 3;
      break;
    case 'blunder':
      da = 0;
      dr = -2.5;
      break;
    default:
      break;
  }
  return {
    affinity: clampAffinity(affinity + da),
    respect: clampRespect(respect + dr),
  };
}

export function trimSummaryWords(summary: string, maxWords: number = EPISODIC_SUMMARY_MAX_WORDS): string {
  const words = String(summary || '')
    .replace(/\s+/g, ' ')
    .trim()
    .split(' ')
    .filter(Boolean);
  if (words.length <= maxWords) return words.join(' ');
  return words.slice(0, maxWords).join(' ');
}

export function buildEpisodicSummaryEn(input: {
  eventType: EpisodicEventType;
  openingTag?: string;
  maxEvalSwing?: number;
  streak?: number;
  opponentId?: string;
  playerWon?: boolean;
}): { summaryEn: string; salienceScore: number } {
  const opClean = String(input.openingTag || '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 22);
  const opPhrase = opClean || 'sharp opening';
  const swing = Math.abs(input.maxEvalSwing ?? 0);
  const stk = Math.abs(input.streak ?? 0);
  const opp = normalizeOpponentId(input.opponentId);
  const who = opp === DEFAULT_OPPONENT_ID ? 'They' : opp;

  let text = '';
  let salience = 3.0;
  switch (input.eventType) {
    case 'comeback':
      text = input.playerWon
        ? `Pulled off wild ${swing.toFixed(1)} swing comeback in ${opPhrase}`
        : `Flipped ${swing.toFixed(1)} swing comeback on them in ${opPhrase}`;
      salience = Math.min(10, 7.5 + swing * 0.25);
      break;
    case 'promotion_win':
      text = input.playerWon
        ? `Promoted a pawn to win their ${opPhrase} game`
        : `Won via pawn promotion against them in ${opPhrase}`;
      salience = 8.4;
      break;
    case 'streak_win':
      text = `${who} hit a ${Math.max(3, stk)}-game win streak vs Shiro`;
      salience = Math.min(9.6, 7.2 + stk * 0.35);
      break;
    case 'streak_loss':
      text = `Shiro crushed them ${Math.max(3, stk)} games in a row`;
      salience = Math.min(9.0, 6.8 + stk * 0.3);
      break;
    case 'rematch':
      text = `Rematched returning rival ${who} in ${opPhrase}`;
      salience = 6.2;
      break;
    case 'upset_win':
      text = `Lost to their ${opPhrase} trap`;
      salience = 7.4;
      break;
    case 'dominant_loss':
      text = `Outplayed them cleanly in ${opPhrase}`;
      salience = 6.0;
      break;
    case 'game_end':
    default:
      text = input.playerWon
        ? `Lost a close battle in ${opPhrase}`
        : `Won a fun battle in ${opPhrase}`;
      salience = 3.8;
      break;
  }

  return {
    summaryEn: trimSummaryWords(text, EPISODIC_SUMMARY_MAX_WORDS),
    salienceScore: Math.round(salience * 100) / 100,
  };
}

export function buildEpisodicMemory(input: {
  opponentId?: string;
  openingTag?: string;
  gambitTag?: SignatureGambitKey | '';
  eventType: EpisodicEventType;
  summaryEn?: string;
  salienceScore?: number;
  maxEvalSwing?: number;
  streak?: number;
  playerWon?: boolean;
  nowMs?: number;
}): EpisodicMemoryRecord {
  const nowMs = input.nowMs ?? Date.now();
  const opp = normalizeOpponentId(input.opponentId);
  const openingTag = String(input.openingTag || '').trim().slice(0, 28);
  const gambitTag = input.gambitTag || detectSignatureGambitTag(openingTag);
  const built = buildEpisodicSummaryEn({
    eventType: input.eventType,
    openingTag,
    maxEvalSwing: input.maxEvalSwing,
    streak: input.streak,
    opponentId: opp,
    playerWon: input.playerWon,
  });
  const summaryEn = trimSummaryWords(input.summaryEn || built.summaryEn, EPISODIC_SUMMARY_MAX_WORDS);
  const salienceScore =
    typeof input.salienceScore === 'number' && Number.isFinite(input.salienceScore)
      ? Math.max(0.5, Math.min(10, Math.round(input.salienceScore * 100) / 100))
      : built.salienceScore;

  return {
    id: `ep-${nowMs}-${Math.random().toString(36).slice(2, 7)}`,
    opponentId: opp,
    openingTag,
    gambitTag,
    eventType: input.eventType,
    summaryEn,
    salienceScore,
    createdAt: nowMs,
    lastRecalledAt: 0,
    lastRecalledGameKey: '',
  };
}

export function pruneEpisodicMemories(
  memories: readonly EpisodicMemoryRecord[],
  maxLru: number = EPISODIC_MAX_LRU
): EpisodicMemoryRecord[] {
  const cap = Math.max(1, Math.round(maxLru));
  const sorted = [...memories].sort((a, b) => {
    if (b.salienceScore !== a.salienceScore) return b.salienceScore - a.salienceScore;
    return b.createdAt - a.createdAt;
  });
  return sorted.slice(0, cap);
}

export function selectRecallableMemory(
  memories: readonly EpisodicMemoryRecord[],
  params: {
    opponentId?: string;
    openingTag?: string;
    recalledIdsInGame?: ReadonlySet<string>;
    currentGameKey?: string;
  }
): EpisodicMemoryRecord | null {
  const opp = normalizeOpponentId(params.opponentId);
  const opLow = String(params.openingTag || '').trim().toLowerCase();
  const excluded = params.recalledIdsInGame;
  const gKey = String(params.currentGameKey || '').trim();

  let best: EpisodicMemoryRecord | null = null;
  let bestRank = -1;

  for (const m of memories) {
    if (!m || !m.summaryEn) continue;
    if (excluded && excluded.has(m.id)) continue;
    if (gKey && m.lastRecalledGameKey === gKey) continue;

    let rank = m.salienceScore;
    if (m.opponentId === opp) rank += 5.0;
    else if (opp !== DEFAULT_OPPONENT_ID && m.opponentId !== opp) rank -= 2.0;

    if (opLow && m.openingTag && m.openingTag.toLowerCase().includes(opLow)) {
      rank += 3.0;
    } else if (opLow && m.openingTag && opLow.includes(m.openingTag.toLowerCase())) {
      rank += 3.0;
    }

    if (rank > bestRank) {
      bestRank = rank;
      best = m;
    }
  }

  return best;
}

export function formatBondMemoryBlock(
  rel: PlayerRelationship,
  memory: EpisodicMemoryRecord | null = null
): string {
  const tierInfo = resolveRelationshipTier(rel);
  const resTag = rel.respect >= 60 ? 'High-Respect' : rel.respect < 30 ? 'Low-Respect' : 'Balanced';
  const extras = tierInfo.isRivalDere ? ', Rival-Dere' : tierInfo.isGrudge ? ', Grudge' : '';
  const bondPart = `[BOND] ${rel.gamesPlayed}g (You ${rel.wins}-${rel.losses}), ${tierInfo.tier}, ${resTag}${extras}`;
  if (!memory || !memory.summaryEn) {
    return bondPart;
  }
  const shortMem = trimSummaryWords(memory.summaryEn, 12);
  return `${bondPart} | [MEMORY] ${shortMem}`;
}

export function formatGambitLoreBlock(
  rel: PlayerRelationship,
  activeGambit?: string | null,
  memory: EpisodicMemoryRecord | null = null
): string {
  const base = formatBondMemoryBlock(rel, null);
  const gKey =
    activeGambit && (SIGNATURE_GAMBITS as readonly string[]).includes(activeGambit)
      ? (activeGambit as SignatureGambitKey)
      : detectSignatureGambitTag(activeGambit);
  const parts = [base];
  if (gKey && rel.gambitHistory?.[gKey]?.seen > 0) {
    const st = rel.gambitHistory[gKey];
    parts.push(`[GAMBIT_LORE] ${SIGNATURE_GAMBIT_LABELS[gKey]}: ${st.seen}g A${st.accepted}/D${st.declined} W${st.wins}-L${st.losses}`);
  }
  if (memory && memory.summaryEn) {
    parts.push(`[MEMORY] ${trimSummaryWords(memory.summaryEn, 12)}`);
  }
  return parts.join(' | ');
}

export function recordGameRelationship(
  prev: PlayerRelationship,
  input: {
    outcome: 'player_win' | 'player_loss' | 'draw';
    openingTag?: string;
    gambitTag?: SignatureGambitKey | '';
    gambitPlayed?: boolean;
    gambitAccepted?: boolean;
    queenTradeOpps?: number;
    queenTradeTaken?: number;
    blunderPhase?: BlunderPhase | '';
    brilliantCount?: number;
    blunderCount?: number;
    nowMs?: number;
  }
): PlayerRelationship {
  const nowMs = input.nowMs ?? Date.now();
  const gamesPlayed = prev.gamesPlayed + 1;
  const wins = prev.wins + (input.outcome === 'player_win' ? 1 : 0);
  const losses = prev.losses + (input.outcome === 'player_loss' ? 1 : 0);
  const draws = prev.draws + (input.outcome === 'draw' ? 1 : 0);

  let streak = prev.streak;
  if (input.outcome === 'player_win') streak = streak >= 0 ? streak + 1 : 1;
  else if (input.outcome === 'player_loss') streak = streak <= 0 ? streak - 1 : -1;
  else streak = 0;

  let aff = prev.affinity;
  let res = prev.respect;
  if (input.gambitPlayed) {
    aff += 4;
    res += 2;
  }
  if (input.outcome === 'player_win') {
    res += 8;
    aff += 1.5;
  } else if (input.outcome === 'player_loss') {
    res -= 1;
    aff += 0.5;
  } else {
    res += 2;
    aff += 2;
  }
  res += Math.min(3, Math.max(0, input.brilliantCount ?? 0)) * 4;
  res -= Math.min(3, Math.max(0, input.blunderCount ?? 0)) * 2;

  const openingCounts = { ...prev.openingCounts };
  const opClean = String(input.openingTag || '').trim().slice(0, 28);
  if (opClean) {
    openingCounts[opClean] = (openingCounts[opClean] || 0) + 1;
  }

  const gambitHistory = normalizeGambitHistory(prev.gambitHistory);
  const gKey = input.gambitTag || detectSignatureGambitTag(opClean);
  if (gKey && gambitHistory[gKey]) {
    const entry = { ...gambitHistory[gKey] };
    entry.seen += 1;
    if (input.gambitAccepted === true) entry.accepted += 1;
    else if (input.gambitAccepted === false) entry.declined += 1;
    if (input.outcome === 'player_win') entry.wins += 1;
    else if (input.outcome === 'player_loss') entry.losses += 1;
    else entry.draws += 1;
    gambitHistory[gKey] = entry;
  }

  const queenTradeOpps = prev.queenTradeOpps + Math.max(0, Math.round(input.queenTradeOpps ?? 0));
  const queenTradeTaken = prev.queenTradeTaken + Math.max(0, Math.round(input.queenTradeTaken ?? 0));

  const blunderPhases: Record<BlunderPhase, number> = {
    opening: prev.blunderPhases?.opening ?? 0,
    middlegame: prev.blunderPhases?.middlegame ?? 0,
    endgame: prev.blunderPhases?.endgame ?? 0,
  };
  if (input.blunderPhase && (input.blunderPhase === 'opening' || input.blunderPhase === 'middlegame' || input.blunderPhase === 'endgame')) {
    blunderPhases[input.blunderPhase] += 1;
  }

  const next: PlayerRelationship = {
    opponentId: prev.opponentId,
    gamesPlayed,
    wins,
    losses,
    draws,
    streak,
    affinity: clampAffinity(aff),
    respect: clampRespect(res),
    knownHabits: [],
    openingCounts,
    queenTradeOpps,
    queenTradeTaken,
    blunderPhases,
    gambitHistory,
    updatedAt: nowMs,
  };
  next.knownHabits = extractKnownHabits(next);
  return next;
}

export function getOrCreateRelationship(
  store: RelationalMemoryStore,
  opponentId?: string
): PlayerRelationship {
  const key = normalizeOpponentId(opponentId || store.activeOpponentId);
  return store.relationships[key] ?? createDefaultRelationship(key);
}

export function applyBondInteractionToStore(
  store: RelationalMemoryStore,
  event: RelationalInteractionEvent,
  opponentId?: string
): RelationalMemoryStore {
  const key = normalizeOpponentId(opponentId || store.activeOpponentId);
  const cur = getOrCreateRelationship(store, key);
  const delta = applyRelationalInteractionDelta(cur.affinity, cur.respect, event);
  const updated: PlayerRelationship = {
    ...cur,
    affinity: delta.affinity,
    respect: delta.respect,
    updatedAt: Date.now(),
  };
  return {
    ...store,
    activeOpponentId: key,
    relationships: {
      ...store.relationships,
      [key]: updated,
    },
  };
}

export function recordGameBondAndEpisode(
  store: RelationalMemoryStore,
  input: {
    opponentId?: string;
    outcome: 'player_win' | 'player_loss' | 'draw';
    openingTag?: string;
    gambitPlayed?: boolean;
    queenTradeOpps?: number;
    queenTradeTaken?: number;
    blunderPhase?: BlunderPhase | '';
    brilliantCount?: number;
    blunderCount?: number;
    maxEvalSwing?: number;
    promotionWin?: boolean;
    isRematch?: boolean;
    nowMs?: number;
  }
): { nextStore: RelationalMemoryStore; relationship: PlayerRelationship; newMemory: EpisodicMemoryRecord } {
  const nowMs = input.nowMs ?? Date.now();
  const key = normalizeOpponentId(input.opponentId || store.activeOpponentId);
  const cur = getOrCreateRelationship(store, key);
  const nextRel = recordGameRelationship(cur, {
    outcome: input.outcome,
    openingTag: input.openingTag,
    gambitPlayed: input.gambitPlayed,
    queenTradeOpps: input.queenTradeOpps,
    queenTradeTaken: input.queenTradeTaken,
    blunderPhase: input.blunderPhase,
    brilliantCount: input.brilliantCount,
    blunderCount: input.blunderCount,
    nowMs,
  });

  let eventType: EpisodicEventType = 'game_end';
  if (input.promotionWin) {
    eventType = 'promotion_win';
  } else if (Math.abs(input.maxEvalSwing ?? 0) > 4.0) {
    eventType = 'comeback';
  } else if (nextRel.streak >= 3) {
    eventType = 'streak_win';
  } else if (nextRel.streak <= -3) {
    eventType = 'streak_loss';
  } else if (input.isRematch && key !== DEFAULT_OPPONENT_ID) {
    eventType = 'rematch';
  } else if (input.outcome === 'player_win') {
    eventType = 'upset_win';
  } else if (input.outcome === 'player_loss' && (input.blunderCount ?? 0) >= 2) {
    eventType = 'dominant_loss';
  }

  const newMemory = buildEpisodicMemory({
    opponentId: key,
    openingTag: input.openingTag,
    eventType,
    maxEvalSwing: input.maxEvalSwing,
    streak: nextRel.streak,
    playerWon: input.outcome === 'player_win',
    nowMs,
  });

  const nextMemories = pruneEpisodicMemories([newMemory, ...store.memories], EPISODIC_MAX_LRU);
  const nextStore: RelationalMemoryStore = {
    version: 1,
    activeOpponentId: key,
    relationships: {
      ...store.relationships,
      [key]: nextRel,
    },
    memories: nextMemories,
  };
  return { nextStore, relationship: nextRel, newMemory };
}

export function markMemoryRecalledInStore(
  store: RelationalMemoryStore,
  memoryId: string,
  gameKey: string,
  nowMs: number = Date.now()
): RelationalMemoryStore {
  return {
    ...store,
    memories: store.memories.map((m) =>
      m.id === memoryId ? { ...m, lastRecalledAt: nowMs, lastRecalledGameKey: gameKey } : m
    ),
  };
}

export function getTopMemories(
  store: RelationalMemoryStore,
  opponentId?: string,
  limit = 3
): EpisodicMemoryRecord[] {
  const key = normalizeOpponentId(opponentId || store.activeOpponentId);
  const matching = store.memories.filter((m) => m.opponentId === key);
  const source = matching.length > 0 ? matching : store.memories;
  return [...source]
    .sort((a, b) => {
      if (b.salienceScore !== a.salienceScore) return b.salienceScore - a.salienceScore;
      return b.createdAt - a.createdAt;
    })
    .slice(0, Math.max(1, limit));
}

export function loadRelationalMemory(): RelationalMemoryStore {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return createDefaultRelationalStore();
    }
    const raw = window.localStorage.getItem(RELATIONAL_STORAGE_KEY);
    if (!raw) return createDefaultRelationalStore();
    const parsed = JSON.parse(raw) as Partial<RelationalMemoryStore>;
    if (!parsed || typeof parsed !== 'object') return createDefaultRelationalStore();
    const relationships: Record<string, PlayerRelationship> = {};
    if (parsed.relationships && typeof parsed.relationships === 'object') {
      for (const [k, v] of Object.entries(parsed.relationships)) {
        if (!v || typeof v !== 'object') continue;
        const normKey = normalizeOpponentId(k);
        const rel: PlayerRelationship = {
          opponentId: normKey,
          gamesPlayed: Math.max(0, Number(v.gamesPlayed) || 0),
          wins: Math.max(0, Number(v.wins) || 0),
          losses: Math.max(0, Number(v.losses) || 0),
          draws: Math.max(0, Number(v.draws) || 0),
          streak: Number(v.streak) || 0,
          affinity: clampAffinity(Number(v.affinity) || 0),
          respect: clampRespect(v.respect !== undefined ? Number(v.respect) : 25),
          knownHabits: Array.isArray(v.knownHabits) ? v.knownHabits.slice(0, HABITS_MAX_COUNT).map(String) : [],
          openingCounts: v.openingCounts && typeof v.openingCounts === 'object' ? { ...v.openingCounts } : {},
          queenTradeOpps: Math.max(0, Number(v.queenTradeOpps) || 0),
          queenTradeTaken: Math.max(0, Number(v.queenTradeTaken) || 0),
          blunderPhases: {
            opening: Math.max(0, Number(v.blunderPhases?.opening) || 0),
            middlegame: Math.max(0, Number(v.blunderPhases?.middlegame) || 0),
            endgame: Math.max(0, Number(v.blunderPhases?.endgame) || 0),
          },
          gambitHistory: normalizeGambitHistory(v.gambitHistory),
          updatedAt: Number(v.updatedAt) || Date.now(),
        };
        if (rel.knownHabits.length === 0) {
          rel.knownHabits = extractKnownHabits(rel);
        }
        relationships[normKey] = rel;
      }
    }
    if (!relationships[DEFAULT_OPPONENT_ID]) {
      relationships[DEFAULT_OPPONENT_ID] = createDefaultRelationship(DEFAULT_OPPONENT_ID);
    }
    const memories = Array.isArray(parsed.memories)
      ? pruneEpisodicMemories(
          parsed.memories
            .filter((m): m is EpisodicMemoryRecord => Boolean(m && typeof m === 'object' && m.summaryEn))
            .map((m) => {
              const openingTag = String(m.openingTag || '').slice(0, 28);
              return {
                id: String(m.id || `ep-${Date.now()}`),
                opponentId: normalizeOpponentId(m.opponentId),
                openingTag,
                gambitTag: m.gambitTag || detectSignatureGambitTag(openingTag),
                eventType: (m.eventType || 'game_end') as EpisodicEventType,
                summaryEn: trimSummaryWords(String(m.summaryEn), EPISODIC_SUMMARY_MAX_WORDS),
                salienceScore: Math.max(0.5, Math.min(10, Number(m.salienceScore) || 3)),
                createdAt: Number(m.createdAt) || Date.now(),
                lastRecalledAt: Number(m.lastRecalledAt) || 0,
                lastRecalledGameKey: String(m.lastRecalledGameKey || ''),
              };
            }),
          EPISODIC_MAX_LRU
        )
      : [];
    return {
      version: 1,
      activeOpponentId: normalizeOpponentId(parsed.activeOpponentId),
      relationships,
      memories,
    };
  } catch {
    return createDefaultRelationalStore();
  }
}

export function saveRelationalMemory(store: RelationalMemoryStore): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    window.localStorage.setItem(RELATIONAL_STORAGE_KEY, JSON.stringify(store));
  } catch {
    // Ignore storage quota errors
  }
}

export function clearRelationalMemory(): RelationalMemoryStore {
  const fresh = createDefaultRelationalStore();
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      window.localStorage.removeItem(RELATIONAL_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors
  }
  return fresh;
}

// ==============================================================================
// v4.6 / v5: WEAKNESS & GRUDGE PUZZLES (localStorage, LRU 120, Ebbinghaus +1d/+3d/+7d/+14d)
// ==============================================================================

export const WEAKNESS_PUZZLES_STORAGE_KEY = 'phantom_chess_weakness_puzzles_v5';
export const WEAKNESS_PUZZLES_MAX_LRU = 120;
export const EBBINGHAUS_STAGES_DAYS = [1, 3, 7, 14] as const;

export const WEAKNESS_MOTIFS_V5 = [
  'HUNG_PIECE',
  'MISSED_FORK_OR_PIN',
  'BACK_RANK_WEAKNESS',
  'GREEDY_PAWN_GRAB',
  'KING_SAFETY_COLLAPSE',
  'TIME_SCRAMBLE_BLUNDER',
] as const;

export type WeaknessMotifTagV5 = (typeof WEAKNESS_MOTIFS_V5)[number];

export interface WeaknessPuzzleRecord {
  id: number;
  playerId: string;
  fenBefore: string;
  playerBlunderUci: string;
  bestSolutionPv: string;
  motifTag: WeaknessMotifTagV5;
  phase: string;
  evalDropCp: number;
  ebbinghausStage: number;
  nextDueTs: number;
  solvedCount: number;
  failCount: number;
  createdTs: number;
}

export interface WeaknessPuzzleStore {
  version: 5;
  nextId: number;
  puzzles: WeaknessPuzzleRecord[];
  weaknessProfile: Record<WeaknessMotifTagV5, number>;
}

export const GRUDGE_ROAST_LINES_VI: Record<WeaknessMotifTagV5, string[]> = {
  HUNG_PIECE: [
    '[shake]Lại treo quân nữa rồi!![/shake] Lần trước sập hố cũng y chang kiểu này luôn~',
    '[glitch]Ôi trời ơi...[/glitch] quân để không cho em ăn miễn phí thế à? [wave]Học lại đi nha ♡[/wave]',
  ],
  MISSED_FORK_OR_PIN: [
    '[shake]Dính bắt đôi/ghim tập hai rồi![/shake] Mắt anh để đi đâu thế hả~',
    '[glitch]Cú ghim này quen lắm đúng không?[/glitch] Sai lại đúng bài cũ rồi nhé ☆',
  ],
  BACK_RANK_WEAKNESS: [
    '[shake]Hàng ngang cuối vẫn hở toang!![/shake] Em chiếu hết anh mấy lần vì lỗi này rồi đó!',
    '[wave]Thoát hiểm bằng cách mở cửa sổ cho Vua đi anh ơi~[/wave] [glitch]Chưa rút kinh nghiệm gì hết![/glitch]',
  ],
  GREEDY_PAWN_GRAB: [
    '[shake]Tham ăn tốt nữa rồi!![/shake] Mồi độc của em mà cứ đớp hoài à~',
    '[glitch]Miếng phô mai miễn phí[/glitch] luôn nằm trong bẫy chuột nha anh ♡',
  ],
  KING_SAFETY_COLLAPSE: [
    '[shake]Vua còn đứng giữa bàn cờ kìa![/shake] Nhập thành giùm em đi trước khi bị xé toạc~',
    '[glitch]Thành Vua nát bét lại rồi![/glitch] Đừng phá khiên Tốt nữa nhé.',
  ],
  TIME_SCRAMBLE_BLUNDER: [
    '[shake]Cạn giờ lại run tay rồi!![/shake] Dưới 15 giây mà anh bấm vội thế này thì thua em chắc~',
    '[glitch]Áp lực đồng hồ nuốt chửng rồi kìa![/glitch] Bình tĩnh nhìn kỹ nước này đi!',
  ],
};

export const GRUDGE_ROAST_LINES_EN: Record<WeaknessMotifTagV5, string[]> = {
  HUNG_PIECE: [
    '[shake]Hanging another piece?![/shake] Exact same mistake as last time~',
    '[glitch]Free juicer alert![/glitch] Did you seriously forget this tactic? [wave]Try again ♡[/wave]',
  ],
  MISSED_FORK_OR_PIN: [
    '[shake]Walked straight into the fork/pin again![/shake] My eyes are wide open~',
    '[glitch]Déjà vu![/glitch] Same tactical blindspot as before ☆',
  ],
  BACK_RANK_WEAKNESS: [
    '[shake]Back rank wide open again!![/shake] Give your king some air!',
    '[wave]Remember luft?[/wave] [glitch]That back rank just cost you twice.[/glitch]',
  ],
  GREEDY_PAWN_GRAB: [
    '[shake]Still grabbing poisoned pawns?![/shake] Classic greed trap~',
    '[glitch]Free cheese[/glitch] is only in mousetraps, senpai ♡',
  ],
  KING_SAFETY_COLLAPSE: [
    '[shake]King stuck in the center again![/shake] Castle before it blows up~',
    '[glitch]Shield shredded![/glitch] Don\'t repeat that blunder.',
  ],
  TIME_SCRAMBLE_BLUNDER: [
    '[shake]Flag panic hit hard![/shake] Under 15 seconds and still misclicking~',
    '[glitch]Clock pressure ate that move![/glitch] Look sharper this time!',
  ],
};

export function createEmptyWeaknessProfile(): Record<WeaknessMotifTagV5, number> {
  return {
    HUNG_PIECE: 0,
    MISSED_FORK_OR_PIN: 0,
    BACK_RANK_WEAKNESS: 0,
    GREEDY_PAWN_GRAB: 0,
    KING_SAFETY_COLLAPSE: 0,
    TIME_SCRAMBLE_BLUNDER: 0,
  };
}

export function createDefaultWeaknessStore(): WeaknessPuzzleStore {
  return {
    version: 5,
    nextId: 1,
    puzzles: [],
    weaknessProfile: createEmptyWeaknessProfile(),
  };
}

export function pickGrudgeRoastLine(motifTag: string, lang: 'vi' | 'en' = 'vi', rng: () => number = Math.random): string {
  const key = (WEAKNESS_MOTIFS_V5.includes(motifTag as WeaknessMotifTagV5)
    ? motifTag
    : 'HUNG_PIECE') as WeaknessMotifTagV5;
  const pool = lang === 'vi' ? GRUDGE_ROAST_LINES_VI[key] : GRUDGE_ROAST_LINES_EN[key];
  return pool[Math.floor(rng() * pool.length) % pool.length];
}

export function computeEbbinghausNextDue(
  currentStage: number,
  solved: boolean,
  nowSec: number
): { nextStage: number; nextDueTs: number } {
  if (!solved) {
    return { nextStage: 0, nextDueTs: Math.trunc(nowSec) };
  }
  const idx = Math.max(0, Math.min(EBBINGHAUS_STAGES_DAYS.length - 1, Math.trunc(currentStage)));
  const nextStage = Math.min(EBBINGHAUS_STAGES_DAYS.length, Math.trunc(currentStage) + 1);
  return {
    nextStage,
    nextDueTs: Math.trunc(nowSec) + EBBINGHAUS_STAGES_DAYS[idx] * 86400,
  };
}

export function getTopWeaknessMotif(profile: Partial<Record<string, number>> | null | undefined): WeaknessMotifTagV5 | '' {
  if (!profile) return '';
  let best: WeaknessMotifTagV5 | '' = '';
  let bestCount = 0;
  for (const m of WEAKNESS_MOTIFS_V5) {
    const c = Math.max(0, Number(profile[m]) || 0);
    if (c > bestCount) {
      bestCount = c;
      best = m;
    }
  }
  return best;
}

export function recordWeaknessPuzzle(
  store: WeaknessPuzzleStore,
  input: {
    playerId?: string;
    fenBefore: string;
    playerBlunderUci: string;
    bestSolutionPv: string;
    motifTag: string;
    phase?: string;
    evalDropCp: number;
    nowSec?: number;
  }
): { nextStore: WeaknessPuzzleStore; record: WeaknessPuzzleRecord } {
  const nowSec = Math.trunc(input.nowSec ?? Date.now() / 1000);
  const motif = (WEAKNESS_MOTIFS_V5.includes(input.motifTag as WeaknessMotifTagV5)
    ? input.motifTag
    : 'HUNG_PIECE') as WeaknessMotifTagV5;

  const record: WeaknessPuzzleRecord = {
    id: store.nextId,
    playerId: normalizeOpponentId(input.playerId),
    fenBefore: input.fenBefore.trim(),
    playerBlunderUci: input.playerBlunderUci.trim().toLowerCase(),
    bestSolutionPv: input.bestSolutionPv.trim(),
    motifTag: motif,
    phase: (input.phase || 'middlegame').trim().toLowerCase(),
    evalDropCp: Math.max(0, Math.round(input.evalDropCp)),
    ebbinghausStage: 0,
    nextDueTs: nowSec,
    solvedCount: 0,
    failCount: 0,
    createdTs: nowSec,
  };

  const nextPuzzles = [record, ...store.puzzles]
    .sort((a, b) => {
      if (b.evalDropCp !== a.evalDropCp) return b.evalDropCp - a.evalDropCp;
      if (b.createdTs !== a.createdTs) return b.createdTs - a.createdTs;
      return b.id - a.id;
    })
    .slice(0, WEAKNESS_PUZZLES_MAX_LRU);

  const nextProfile: Record<WeaknessMotifTagV5, number> = {
    ...createEmptyWeaknessProfile(),
    ...store.weaknessProfile,
  };
  nextProfile[motif] = (nextProfile[motif] || 0) + 1;

  return {
    record,
    nextStore: {
      version: 5,
      nextId: store.nextId + 1,
      puzzles: nextPuzzles,
      weaknessProfile: nextProfile,
    },
  };
}

export function listDueWeaknessPuzzles(
  store: WeaknessPuzzleStore,
  nowSec: number = Math.trunc(Date.now() / 1000),
  limit = 10
): WeaknessPuzzleRecord[] {
  return [...store.puzzles]
    .filter((p) => p.nextDueTs <= nowSec)
    .sort((a, b) => {
      if (a.nextDueTs !== b.nextDueTs) return a.nextDueTs - b.nextDueTs;
      if (b.evalDropCp !== a.evalDropCp) return b.evalDropCp - a.evalDropCp;
      return b.id - a.id;
    })
    .slice(0, Math.max(1, limit));
}

export function gradeWeaknessPuzzle(
  store: WeaknessPuzzleStore,
  puzzleId: number,
  solved: boolean,
  options?: { nowSec?: number; lang?: 'vi' | 'en' }
): {
  nextStore: WeaknessPuzzleStore;
  updated: WeaknessPuzzleRecord | null;
  roast: string;
  respectDelta: number;
  affinityDelta: number;
} {
  const nowSec = Math.trunc(options?.nowSec ?? Date.now() / 1000);
  const lang = options?.lang ?? 'vi';
  let updated: WeaknessPuzzleRecord | null = null;

  const puzzles = store.puzzles.map((p) => {
    if (p.id !== puzzleId) return p;
    const { nextStage, nextDueTs } = computeEbbinghausNextDue(p.ebbinghausStage, solved, nowSec);
    updated = {
      ...p,
      ebbinghausStage: nextStage,
      nextDueTs,
      solvedCount: solved ? p.solvedCount + 1 : p.solvedCount,
      failCount: solved ? p.failCount : p.failCount + 1,
    };
    return updated;
  });

  return {
    nextStore: { ...store, puzzles },
    updated,
    roast: updated && !solved ? pickGrudgeRoastLine((updated as WeaknessPuzzleRecord).motifTag, lang) : '',
    respectDelta: updated && solved ? 3.0 : 0,
    affinityDelta: updated && solved ? 2.0 : 0,
  };
}

export function loadWeaknessPuzzleStore(): WeaknessPuzzleStore {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return createDefaultWeaknessStore();
    }
    const raw = window.localStorage.getItem(WEAKNESS_PUZZLES_STORAGE_KEY);
    if (!raw) return createDefaultWeaknessStore();
    const parsed = JSON.parse(raw) as Partial<WeaknessPuzzleStore>;
    if (!parsed || typeof parsed !== 'object') return createDefaultWeaknessStore();
    const puzzles = Array.isArray(parsed.puzzles)
      ? (parsed.puzzles as WeaknessPuzzleRecord[]).slice(0, WEAKNESS_PUZZLES_MAX_LRU)
      : [];
    const profile = { ...createEmptyWeaknessProfile() };
    if (parsed.weaknessProfile && typeof parsed.weaknessProfile === 'object') {
      for (const m of WEAKNESS_MOTIFS_V5) {
        profile[m] = Math.max(0, Number(parsed.weaknessProfile[m]) || 0);
      }
    }
    return {
      version: 5,
      nextId: Math.max(1, Number(parsed.nextId) || puzzles.length + 1),
      puzzles,
      weaknessProfile: profile,
    };
  } catch {
    return createDefaultWeaknessStore();
  }
}

export function saveWeaknessPuzzleStore(store: WeaknessPuzzleStore): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return;
    window.localStorage.setItem(WEAKNESS_PUZZLES_STORAGE_KEY, JSON.stringify(store));
  } catch {
    // Ignore storage quota errors
  }
}

