import bankRaw from '../../shared_shiro_dialogue_bank_v47.json';

export const DIALOGUE_SCHEMA_VERSION = '4.7.0';
export const SILENCE_QUIET_EVAL_DELTA_CP = 70;
export const SILENCE_COOLDOWN_MIN_PLY = 3;
export const SILENCE_COOLDOWN_MAX_PLY = 5;
export const BREAK_COOLDOWN_BLUNDER_CP = 150;
export const OVERDRIVE_HANG_DROP_CP = 350;
export const OVERDRIVE_MAX_PER_GAME = 2;
export const OVERDRIVE_TIME_SCRAMBLE_MS = 10000;
export const TIME_SCRAMBLE_BREAK_MS = 15000;

export type CommentaryTier = 'SILENT' | 'CASUAL_PRO' | 'SPICY_REACT' | 'OVERDRIVE_HYPE';
export type CommentaryFacet = 'COLD_PRODIGY' | 'TRICKSTER' | 'SLEEPY_DEREDERE' | 'YANDERE_BERSERK';
export type CommentaryLang = 'vi' | 'en';

export interface CommentaryEventInput {
  ply: number;
  evalDeltaCp?: number;
  evalDropCp?: number;
  remainingMs?: number;
  isCaptureMajor?: boolean;
  isCheck?: boolean;
  isBookExit?: boolean;
  isSacrifice?: boolean;
  isBrilliantOpp?: boolean;
  isEvalFlip?: boolean;
  isHungQueen?: boolean;
  isForcedMate?: boolean;
  isCheckmate?: boolean;
  isWeaknessRepeat?: boolean;
  isForkOrPin?: boolean;
  isSweetTrap?: boolean;
  isBotSlip?: boolean;
  isOpening?: boolean;
  isEndgame?: boolean;
  isIdle?: boolean;
  isArrow?: boolean;
  facet?: string;
  lang?: CommentaryLang;
  rng?: () => number;
}

export interface CommentaryDecision {
  shouldSpeak: boolean;
  tier: CommentaryTier;
  situation: string;
  facet: CommentaryFacet;
  text: string;
  reason: string;
  avatarReaction: boolean;
  cooldownRemaining: number;
  overdriveCount: number;
}

type TierKey = 'CASUAL_PRO' | 'SPICY_REACT' | 'OVERDRIVE_HYPE';
type SituationMap = Record<string, string[]>;
type FacetMap = Record<CommentaryFacet, SituationMap>;
type LangMap = Record<CommentaryLang, FacetMap>;

export interface DialogueBankV47 {
  schemaVersion: string;
  bannedPatterns: string[];
  fewShot: Record<CommentaryLang, Array<{ tier: TierKey; facet: CommentaryFacet; fact: string; reply: string }>>;
  tiers: Record<TierKey, LangMap>;
  grudgeRoasts: Record<CommentaryLang, Record<string, string[]>>;
  chat: Record<CommentaryLang, Record<string, string[]>>;
}

export const SHIRO_DIALOGUE_BANK_V47: DialogueBankV47 = bankRaw as DialogueBankV47;

export function normalizeCommentaryFacet(raw?: string): CommentaryFacet {
  const up = String(raw || '').trim().toUpperCase();
  if (up === 'COLD_PRODIGY' || up === 'SLEEPY_DEREDERE' || up === 'YANDERE_BERSERK') {
    return up;
  }
  return 'TRICKSTER';
}

/** Deterministic cooldown length in [3, 5] ply matching Python 1-1. */
export function computeSilenceCooldownPly(ply: number): number {
  const span = SILENCE_COOLDOWN_MAX_PLY - SILENCE_COOLDOWN_MIN_PLY + 1;
  return SILENCE_COOLDOWN_MIN_PLY + (Math.abs(Math.trunc(ply)) % span);
}

/** Return any banned legacy/chuunibyou terms found in a dialogue string. */
export function findBannedDialogueTerms(text: string): string[] {
  const low = String(text || '').toLowerCase();
  return SHIRO_DIALOGUE_BANK_V47.bannedPatterns.filter((pat) => low.includes(pat.toLowerCase()));
}

/** Flatten every line in the v4.7 bank for automated zero-pollution testing. */
export function listAllBankLinesV47(): string[] {
  const out: string[] = [];
  for (const tier of Object.values(SHIRO_DIALOGUE_BANK_V47.tiers)) {
    for (const langMap of Object.values(tier)) {
      for (const facetMap of Object.values(langMap)) {
        for (const lines of Object.values(facetMap)) {
          out.push(...lines);
        }
      }
    }
  }
  for (const langMap of Object.values(SHIRO_DIALOGUE_BANK_V47.grudgeRoasts)) {
    for (const lines of Object.values(langMap)) {
      out.push(...lines);
    }
  }
  for (const langMap of Object.values(SHIRO_DIALOGUE_BANK_V47.chat)) {
    for (const lines of Object.values(langMap)) {
      out.push(...lines);
    }
  }
  for (const exList of Object.values(SHIRO_DIALOGUE_BANK_V47.fewShot)) {
    for (const ex of exList) {
      out.push(ex.reply);
    }
  }
  return out;
}

class DeterministicShuffleBag {
  private readonly items: string[];
  private bag: string[] = [];
  private last = '';

  constructor(items: string[]) {
    this.items = [...items];
  }

  draw(rng: () => number): string {
    if (this.items.length === 0) return '';
    if (this.bag.length === 0) {
      this.bag = [...this.items];
      for (let i = this.bag.length - 1; i > 0; i--) {
        const j = Math.floor(rng() * (i + 1)) % (i + 1);
        const tmp = this.bag[i];
        this.bag[i] = this.bag[j];
        this.bag[j] = tmp;
      }
      if (this.bag.length > 1 && this.bag[this.bag.length - 1] === this.last) {
        const lastIdx = this.bag.length - 1;
        const tmp = this.bag[0];
        this.bag[0] = this.bag[lastIdx];
        this.bag[lastIdx] = tmp;
      }
    }
    const picked = this.bag.pop() || this.items[0];
    this.last = picked;
    return picked;
  }
}

export class ShiroCommentaryDirector {
  private cooldownRemaining = 0;
  private overdriveCount = 0;
  private readonly bags = new Map<string, DeterministicShuffleBag>();

  reset(): void {
    this.cooldownRemaining = 0;
    this.overdriveCount = 0;
  }

  getState(): { cooldownRemaining: number; overdriveCount: number } {
    return {
      cooldownRemaining: this.cooldownRemaining,
      overdriveCount: this.overdriveCount,
    };
  }

  private drawLine(
    tier: TierKey,
    lang: CommentaryLang,
    facet: CommentaryFacet,
    situation: string,
    rng: () => number
  ): string {
    const langMap = SHIRO_DIALOGUE_BANK_V47.tiers[tier][lang];
    const facetMap = langMap[facet] || langMap.TRICKSTER;
    const keys = Object.keys(facetMap);
    const resolvedSit = facetMap[situation] ? situation : (keys[0] || 'quiet');
    const pool = facetMap[resolvedSit] || [];
    const bagKey = `${tier}:${lang}:${facet}:${resolvedSit}`;
    let bag = this.bags.get(bagKey);
    if (!bag) {
      bag = new DeterministicShuffleBag(pool);
      this.bags.set(bagKey, bag);
    }
    return bag.draw(rng);
  }

  pickChatLine(bucket: string, lang: CommentaryLang = 'en', rng: () => number = Math.random): string {
    const langChat = SHIRO_DIALOGUE_BANK_V47.chat[lang];
    const pool = langChat[bucket] || langChat.generic;
    const bagKey = `CHAT:${lang}:${bucket}`;
    let bag = this.bags.get(bagKey);
    if (!bag) {
      bag = new DeterministicShuffleBag(pool);
      this.bags.set(bagKey, bag);
    }
    return bag.draw(rng);
  }

  pickGrudgeRoast(motifTag: string, lang: CommentaryLang = 'vi', rng: () => number = Math.random): string {
    const langBank = SHIRO_DIALOGUE_BANK_V47.grudgeRoasts[lang];
    const key = String(motifTag || 'HUNG_PIECE').trim().toUpperCase();
    const resolved = langBank[key] ? key : 'HUNG_PIECE';
    const bagKey = `GRUDGE:${lang}:${resolved}`;
    let bag = this.bags.get(bagKey);
    if (!bag) {
      bag = new DeterministicShuffleBag(langBank[resolved]);
      this.bags.set(bagKey, bag);
    }
    return bag.draw(rng);
  }

  decide(input: CommentaryEventInput): CommentaryDecision {
    const ply = Math.max(0, Math.trunc(input.ply));
    const facet = normalizeCommentaryFacet(input.facet);
    const lang: CommentaryLang = input.lang === 'vi' ? 'vi' : 'en';
    const rng = input.rng ?? Math.random;
    const evalDeltaCp = Math.abs(input.evalDeltaCp ?? 0);
    const evalDropCp = input.evalDropCp ?? 0;
    const remainingMs = input.remainingMs;

    // 1. Check Tier 3 OVERDRIVE_HYPE triggers (extreme climax moments only)
    const isOverdriveCandidate = Boolean(
      input.isSacrifice ||
        input.isHungQueen ||
        input.isForcedMate ||
        input.isCheckmate ||
        evalDropCp >= OVERDRIVE_HANG_DROP_CP ||
        (input.isEvalFlip && typeof remainingMs === 'number' && remainingMs < OVERDRIVE_TIME_SCRAMBLE_MS)
    );

    if (isOverdriveCandidate) {
      const sit = input.isCheckmate
        ? 'checkmate_win'
        : input.isForcedMate
          ? 'forced_mate_found'
          : input.isSacrifice
            ? 'rook_queen_sac'
            : input.isHungQueen || evalDropCp >= OVERDRIVE_HANG_DROP_CP
              ? 'hang_queen_blunder'
              : 'time_scramble_flip';

      if (this.overdriveCount < OVERDRIVE_MAX_PER_GAME) {
        this.overdriveCount += 1;
        this.cooldownRemaining = computeSilenceCooldownPly(ply);
        return {
          shouldSpeak: true,
          tier: 'OVERDRIVE_HYPE',
          situation: sit,
          facet,
          text: this.drawLine('OVERDRIVE_HYPE', lang, facet, sit, rng),
          reason: 'overdrive_climax',
          avatarReaction: true,
          cooldownRemaining: this.cooldownRemaining,
          overdriveCount: this.overdriveCount,
        };
      }
      // Overdrive cap reached (max 2/game) — step down cleanly to SPICY_REACT
      this.cooldownRemaining = computeSilenceCooldownPly(ply);
      return {
        shouldSpeak: true,
        tier: 'SPICY_REACT',
        situation: input.isSacrifice || input.isForcedMate ? 'brilliant_opp' : 'mistake_opp',
        facet,
        text: this.drawLine('SPICY_REACT', lang, facet, 'mistake_opp', rng),
        reason: 'overdrive_capped_downgrade',
        avatarReaction: false,
        cooldownRemaining: this.cooldownRemaining,
        overdriveCount: this.overdriveCount,
      };
    }

    // 2. Check high-salience cooldown breakers -> Tier 2 SPICY_REACT
    const isTimeScramble = typeof remainingMs === 'number' && remainingMs < TIME_SCRAMBLE_BREAK_MS;
    const isHighSalienceBreak = Boolean(
      input.isBrilliantOpp ||
        evalDropCp >= BREAK_COOLDOWN_BLUNDER_CP ||
        input.isEvalFlip ||
        input.isCaptureMajor ||
        input.isCheck ||
        input.isWeaknessRepeat ||
        input.isForkOrPin ||
        input.isSweetTrap ||
        input.isBotSlip ||
        input.isBookExit ||
        isTimeScramble
    );

    if (isHighSalienceBreak) {
      let sit = 'mistake_opp';
      if (input.isBrilliantOpp) sit = 'brilliant_opp';
      else if (input.isWeaknessRepeat) sit = 'weakness_repeat';
      else if (input.isForkOrPin) sit = 'fork_pin';
      else if (input.isSweetTrap) sit = 'sweet_trap';
      else if (input.isBotSlip) sit = 'bot_slip';
      else if (isTimeScramble) sit = 'time_scramble';
      else if (input.isBookExit) sit = 'book_exit';

      this.cooldownRemaining = computeSilenceCooldownPly(ply);
      return {
        shouldSpeak: true,
        tier: 'SPICY_REACT',
        situation: sit,
        facet,
        text: this.drawLine('SPICY_REACT', lang, facet, sit, rng),
        reason: 'salience_break',
        avatarReaction: false,
        cooldownRemaining: this.cooldownRemaining,
        overdriveCount: this.overdriveCount,
      };
    }

    // 3. Quiet turn -> enforce Silence Budget cooldown (3..5 ply)
    const isQuiet = evalDeltaCp < SILENCE_QUIET_EVAL_DELTA_CP;
    if (isQuiet && !input.isIdle && !input.isArrow && this.cooldownRemaining > 0) {
      this.cooldownRemaining = Math.max(0, this.cooldownRemaining - 1);
      return {
        shouldSpeak: false,
        tier: 'SILENT',
        situation: 'quiet',
        facet,
        text: '',
        reason: 'silence_budget',
        avatarReaction: false,
        cooldownRemaining: this.cooldownRemaining,
        overdriveCount: this.overdriveCount,
      };
    }

    // 4. Cooldown expired (or idle/arrow) -> Tier 1 CASUAL_PRO (never uses [shake]/[glitch])
    const sit = input.isArrow
      ? 'arrow'
      : input.isIdle
        ? 'idle'
        : input.isOpening
          ? 'opening'
          : input.isEndgame
            ? 'endgame'
            : evalDeltaCp >= 25
              ? 'middlegame'
              : 'quiet';

    if (!input.isIdle && !input.isArrow) {
      this.cooldownRemaining = computeSilenceCooldownPly(ply);
    }

    return {
      shouldSpeak: true,
      tier: 'CASUAL_PRO',
      situation: sit,
      facet,
      text: this.drawLine('CASUAL_PRO', lang, facet, sit, rng),
      reason: input.isArrow ? 'arrow_note' : input.isIdle ? 'idle_check_in' : 'casual_rhythm',
      avatarReaction: false,
      cooldownRemaining: this.cooldownRemaining,
      overdriveCount: this.overdriveCount,
    };
  }
}

export interface FewShotExampleV47 {
  tier: string;
  facet: string;
  fact: string;
  reply: string;
}

/**
 * Deterministic few-shot rotation helper: prioritizes examples matching active
 * tier/facet, then deterministically shuffles the remainder via rotationSeed.
 */
export function selectRotatedFewShot(params: {
  lang: CommentaryLang;
  tier: CommentaryTier;
  facet: CommentaryFacet;
  rotationSeed: number;
  maxExamples?: number;
}): FewShotExampleV47[] {
  const pool = [...SHIRO_DIALOGUE_BANK_V47.fewShot[params.lang]] as FewShotExampleV47[];
  const k = Math.max(1, Math.min(pool.length, params.maxExamples ?? 4));
  let s = (Math.trunc(params.rotationSeed) >>> 0) || 1;
  const nextRand = () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 0x100000000;
  };
  for (let i = pool.length - 1; i > 0; i--) {
    const j = Math.floor(nextRand() * (i + 1)) % (i + 1);
    const tmp = pool[i];
    pool[i] = pool[j];
    pool[j] = tmp;
  }
  const scored = pool.map((ex, idx) => ({
    ex,
    idx,
    score: (ex.tier === params.tier ? 2 : 0) + (ex.facet === params.facet ? 1 : 0),
  }));
  scored.sort((a, b) => b.score - a.score || a.idx - b.idx);
  return scored.slice(0, k).map((item) => item.ex);
}

export function buildV47SystemPrompt(params: {
  lang: CommentaryLang;
  tier: CommentaryTier;
  facet: CommentaryFacet;
  rotationSeed?: number;
  maxExamples?: number;
}): string {
  const examples =
    params.rotationSeed !== undefined
      ? selectRotatedFewShot({
          lang: params.lang,
          tier: params.tier,
          facet: params.facet,
          rotationSeed: params.rotationSeed,
          maxExamples: params.maxExamples,
        })
      : SHIRO_DIALOGUE_BANK_V47.fewShot[params.lang];
  const exLines = examples
    .map((e) => `[${e.tier} | ${e.facet}] ${e.fact} -> ${e.reply}`)
    .join('\n');

  if (params.lang === 'vi') {
    return (
      `Bạn là Shiro, một người chơi cờ vua nói chuyện đời thường như tuyển thủ / streamer Việt Nam (schema v${DIALOGUE_SCHEMA_VERSION}). ` +
      `CƯỜNG ĐỘ HIỆN TẠI: ${params.tier}. MẶT NẠ: ${params.facet}. ` +
      `QUY TẮC CỨNG:\n` +
      `- Chỉ trả về ĐÚNG 1 CÂU NGẮN (6–18 từ), tự nhiên, khẩu ngữ cờ vua Việt Nam đời thường (kẹt Tượng, khó thở, đổi Hậu cho nhẹ đầu, cấu trúc Tốt nát, cù nhầy).\n` +
      `- CẤM văn phong dịch thuật/tiểu thuyết/anime trung nhị ("kẻ phàm trần", "định mệnh", "hủy diệt", "sức mạnh tối thượng", "senpai", "hihi~").\n` +
      `- CẤM bịa tọa độ ô cờ không có trong Grounded Facts.\n` +
      `- CASUAL_PRO tuyệt đối KHÔNG dùng [shake]/[glitch]. CHỈ OVERDRIVE_HYPE mới được dùng [shake] hoặc [glitch].\n` +
      `- Chỉ xuất câu thoại thuần túy, không markdown, không JSON, không <think>.\n` +
      `VÍ DỤ MẪU:\n${exLines}`
    );
  }

  return (
    `You are Shiro, a grounded, natural chess player and streamer (schema v${DIALOGUE_SCHEMA_VERSION}). ` +
    `CURRENT TIER: ${params.tier}. ACTIVE FACET: ${params.facet}. ` +
    `STRICT RULES:\n` +
    `- Output EXACTLY 1 short sentence (6-18 words), casual chess talk (cramped bishop, weak squares, pawn structure, trading queens, tempo).\n` +
    `- NO cringe anime/chuunibyou phrasing (no "mortal", "destiny", "annihilate", "ultimate power", "senpai", "hihi~").\n` +
    `- NEVER invent chess coordinates not listed in Grounded Facts.\n` +
    `- NEVER use [shake] or [glitch] in CASUAL_PRO. Reserve [shake]/[glitch] ONLY for OVERDRIVE_HYPE.\n` +
    `- Plain text only. No markdown, no JSON, no <think>.\n` +
    `FEW-SHOT EXAMPLES:\n${exLines}`
  );
}
