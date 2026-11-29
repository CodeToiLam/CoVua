import { Chess, PieceSymbol } from 'chess.js';
import {
  EngineCandidate,
  MoveClassification,
  PIECE_NAMES_VI,
  PIECE_VALUES,
  clamp,
} from './chessCore';

export type HumiliationLevel = 'subtle' | 'ruthless' | 'humiliate';

export type TauntTrigger =
  | 'BLUNDER_HANG_QUEEN'
  | 'BLUNDER_HANG_PIECE'
  | 'BLUNDER_GENERAL'
  | 'MISTAKE'
  | 'MISSED_MATE'
  | 'FORK_PUNISH'
  | 'PIN_PUNISH'
  | 'UNDERPROMOTE_FLEX'
  | 'KING_HUNT'
  | 'CRUSHING_LEAD'
  | 'CHECKMATE_WIN'
  | 'BOT_INACCURACY_EXCUSE'
  | 'OPENING_ROAST';

export interface HumiliationTaunt {
  id: string;
  trigger: TauntTrigger;
  text: string;
  typingDelayMs: number;
  crueltyDelta: number;
  severity: 'smirk' | 'bite' | 'brutal';
}

export interface PredatorEval {
  predatorActive: boolean;
  crueltyScore: number; // Bonus added to candidate move weight
  disrespectLabel: string | null;
  isDisrespectUnderpromotion: boolean;
}

const TAUNT_BANK: Record<TauntTrigger, Record<HumiliationLevel, string[]>> = {
  BLUNDER_HANG_QUEEN: {
    subtle: [
      'Ủa Hậu để đó cho mình mượn luôn hả?',
      'Hậu miễn phí thế này ngại quá, mình xin nhé.',
      'Chắc vừa trượt tay nhầm ô rồi đúng không?',
    ],
    ruthless: [
      'Cảm ơn con Hậu miễn phí, bạn hào phóng quá thể.',
      'Mất Hậu rồi, giờ đánh bằng niềm tin hay đánh bằng gì đây?',
      'Ơ kìa, tặng Hậu giữa ban ngày thế này tôi không khách sáo đâu.',
    ],
    humiliate: [
      'Ủa tặng Hậu luôn hả? Chơi cờ vua hay làm từ thiện vậy bạn hiền?',
      'Hậu đi xa quá, Hậu đi xa anh quá... Xin gọn nhé, khỏi cảm ơn.',
      'Thả Hậu kiểu này chắc tay bấm nhanh hơn não 3 nhịp rồi.',
      'Cảm ơn món quà sinh nhật sớm, con Hậu này thơm quá.',
    ],
  },
  BLUNDER_HANG_PIECE: {
    subtle: [
      'Quân đó đứng hơi cô đơn đấy, mình dọn giúp nhé.',
      'Tặng quân sớm vậy bạn?',
      'Hình như bạn quên bảo vệ ô đó rồi.',
    ],
    ruthless: [
      'Ăn trắng một quân, cảm ơn vì đã mở đường.',
      'Treo quân kiểu đó mà đòi đánh đôi công với mình sao?',
      'Xin nhẹ con này trước, lát tính tiếp phần còn lại.',
    ],
    humiliate: [
      'Tặng quân đều tay quá, nhà còn dư quân nào nữa đưa luôn đi.',
      'Ủa đánh cờ mà cứ rải quân như rải thóc thế này sao gỡ?',
      'Nhìn kỹ lại bàn cờ xem, vừa biếu không tôi một quân đấy.',
      'Nước này đỉnh thật — đỉnh của sự tự hủy.',
    ],
  },
  BLUNDER_GENERAL: {
    subtle: [
      'Nước vừa rồi hơi mạo hiểm đấy.',
      'Chắc chắn muốn đi nước đó chứ?',
      'Ôi, thế cờ vừa mở toang ra rồi.',
    ],
    ruthless: [
      'Sai một ly đi cả ván cờ rồi bạn ơi.',
      'Cơ hội kiểu này tôi không bao giờ bỏ lỡ đâu.',
      'Đang yên đang lành tự dưng tự bóp thế này.',
    ],
    humiliate: [
      'Nước đó đi bằng chuột hay đi bằng cảm xúc vậy?',
      'Bạn vừa tự tay đào hố chôn thế cờ của mình rồi đấy.',
      'Gặp sai lầm thế này không trừng phạt thì có lỗi với môn cờ vua quá.',
      'Suy nghĩ cả buổi rồi chốt hạ bằng nước này á? Thật luôn?',
    ],
  },
  MISTAKE: {
    subtle: [
      'Hơi lỏng tay rồi đấy.',
      'Nước này chưa chặt lắm đâu.',
    ],
    ruthless: [
      'Bắt đầu lộ sơ hở rồi nhé, chuẩn bị đỡ đòn đi.',
      'Đi nước yếu là ăn đòn ngay, không có chuyện nương tay đâu.',
    ],
    humiliate: [
      'Hơi run tay rồi đúng không? Nhìn nước đi là biết đang hoảng.',
      'Lỏng lẻo quá, tầm này tôi ép cho nghẹt thở luôn.',
      'Đi kiểu phòng thủ nửa vời thế này chỉ kéo dài nỗi đau thôi.',
    ],
  },
  MISSED_MATE: {
    subtle: [
      'Suýt nữa thì mình xong phim rồi, may bạn bỏ qua.',
      'Vừa bỏ lỡ một đòn rất đau đấy.',
    ],
    ruthless: [
      'Có cơ hội kết liễu mà không nhìn ra, giờ tới lượt tôi.',
      'Thả hổ về rừng rồi bạn ơi, chuẩn bị trả giá nhé.',
    ],
    humiliate: [
      'Cơ hội dâng tận miệng còn hất đi, giờ ngồi xem tôi lật kèo nhé.',
      'Bỏ lỡ đòn chí mạng rồi — ván này xem như bạn tự dâng chiến thắng.',
    ],
  },
  FORK_PUNISH: {
    subtle: [
      'Bắt đôi rồi, bạn chọn giữ quân nào đây?',
      'Một mũi tên trúng hai đích nhé.',
    ],
    ruthless: [
      'Bắt đôi ngọt lịm, chọn một con bỏ một con đi.',
      'Đứng chung một hàng thế kia không bắt đôi hơi phí.',
    ],
    humiliate: [
      'Bắt đôi sạch sẽ! Thử chọn xem cứu con nào bỏ con nào đi bạn hiền.',
      'Hai quân đứng chụp ảnh chung đẹp quá, cho tôi xin một con nhé.',
      'Bẫy bắt đôi lộ liễu thế mà vẫn bước vào, ngọt thật sự.',
    ],
  },
  PIN_PUNISH: {
    subtle: [
      'Quân đó bị ghim cứng rồi nhé.',
      'Giờ nhúc nhích hơi khó đấy.',
    ],
    ruthless: [
      'Ghim chết tại chỗ, lát tôi chồng quân lên ăn luôn.',
      'Bị ghim kiểu này chỉ còn nước đứng nhìn thôi.',
    ],
    humiliate: [
      'Ghim cứng ngắc rồi, nhúc nhích thử xem bay màu ngay.',
      'Đứng im làm tượng ở đó nhé, tôi từ từ qua hốt.',
    ],
  },
  UNDERPROMOTE_FLEX: {
    subtle: [
      'Không cần Hậu đâu, quân này là đủ rồi.',
    ],
    ruthless: [
      'Phong Hậu làm gì cho thừa, con này đủ kết liễu bạn rồi.',
    ],
    humiliate: [
      'Phong Hậu phí lắm, tặng bạn cái kết bằng phong cấp thiếu cho nhớ đời.',
      'Chấp luôn không thèm phong Hậu, xem bạn đỡ nổi không nhé.',
    ],
  },
  KING_HUNT: {
    subtle: [
      'Vua của bạn đang hơi lạnh gáy đấy.',
      'Vua đi dạo hơi xa nhà rồi.',
    ],
    ruthless: [
      'Vua chạy đi đâu cho thoát, lưới chiếu đã giăng sẵn rồi.',
      'Cứ chạy đi, mỗi nước chiếu là tiến gần cửa tử hơn đấy.',
    ],
    humiliate: [
      'Vua đi phượt giữa bàn cờ luôn hả? Đợi tôi tiễn một đoạn.',
      'Chạy nữa đi, xem còn mấy ô nữa để thở nào.',
      'Săn Vua kiểu này vui thật, bạn cứ né tiếp đi nhé.',
    ],
  },
  CRUSHING_LEAD: {
    subtle: [
      'Thế cờ này có vẻ ngã ngũ rồi nhỉ.',
      'Còn muốn đánh tiếp không bạn?',
    ],
    ruthless: [
      'Chênh lệch thế này mà vẫn cố đánh tiếp à? Kiên trì đấy.',
      'Nút đầu hàng nằm ngay góc dưới kìa, đỡ tốn thời gian.',
    ],
    humiliate: [
      'Đánh tiếp hay bấm đầu hàng cho đỡ tốn điện đây bạn ơi?',
      'Cờ nát bét rồi mà vẫn gồng, tôi thích sự ngoan cố này đấy.',
      'Để xem bạn trụ thêm được mấy nước nữa trước khi bay màu.',
    ],
  },
  CHECKMATE_WIN: {
    subtle: [
      'Chiếu hết. Ván cờ hay lắm.',
      'Hết đường rồi, hẹn ván sau nhé.',
    ],
    ruthless: [
      'Chiếu hết gọn gàng. Về luyện thêm chiến thuật rồi quay lại nhé.',
      'Hết nước đỡ. Quá chênh lệch.',
    ],
    humiliate: [
      'Chiếu hết! Ván sau nhớ lau kính trước khi ngồi vào bàn nhé.',
      'Xong phim. Quá nhanh, quá tàn nhẫn — muốn phục thù thì bấm chơi lại đi.',
      'GG ez. Thế cờ này tôi đánh nhắm một mắt cũng thắng.',
    ],
  },
  BOT_INACCURACY_EXCUSE: {
    subtle: [
      'Ơ vừa đi hơi vội, để tính kỹ lại.',
    ],
    ruthless: [
      'Lag chuột xíu thôi, đừng vội mừng.',
    ],
    humiliate: [
      'Trượt chuột tí cho bạn có hy vọng đấy, đừng tưởng bở.',
      'Nhường nhẹ một nhịp thôi, chuẩn bị ăn phản công này.',
    ],
  },
  OPENING_ROAST: {
    subtle: [
      'Khai cuộc lạ đấy, để xem bạn định làm gì.',
    ],
    ruthless: [
      'Khai cuộc kiểu gì thế này? Tự nhốt quân mình à?',
    ],
    humiliate: [
      'Khai cuộc tự chế hả? Sách vở nào dạy nước này vậy bạn?',
      'Mới mấy nước đầu đã tự bóp thế cờ rồi, thú vị đấy.',
    ],
  },
};

/**
 * Evaluates how ruthlessly & cruelly a candidate move punishes an opponent's mistake
 * while NEVER throwing away a winning advantage (human-like calculated cruelty).
 */
export function scoreHumiliationMove(params: {
  chess: Chess;
  candidate: EngineCandidate;
  bestCandidate: EngineCandidate;
  intensity: HumiliationLevel;
  oppLastClassification: MoveClassification | null;
  oppHungPieceValue: number;
}): PredatorEval {
  const { chess, candidate, bestCandidate, intensity, oppLastClassification, oppHungPieceValue } = params;

  const oppBlundered =
    (oppLastClassification &&
      (oppLastClassification.sym === '??' ||
        oppLastClassification.sym === '?' ||
        oppLastClassification.sym === '✖' ||
        oppLastClassification.epLoss >= 0.085)) ||
    oppHungPieceValue >= 300;

  const crushing = bestCandidate.myEval >= 3.2 || (bestCandidate.myMate !== null && bestCandidate.myMate > 0);
  const predatorActive = Boolean(oppBlundered || crushing);

  if (!predatorActive) {
    return {
      predatorActive: false,
      crueltyScore: 0,
      disrespectLabel: null,
      isDisrespectUnderpromotion: false,
    };
  }

  const cpLoss = Math.max(0, bestCandidate.myEval - candidate.myEval);
  const intensityScale = intensity === 'humiliate' ? 1.45 : intensity === 'ruthless' ? 1.05 : 0.65;

  // Never choose a move that throws away a clear advantage
  const maxAllowedCpLoss = crushing ? 0.55 : 0.25;
  if (cpLoss > maxAllowedCpLoss && candidate.myMate === null) {
    return {
      predatorActive,
      crueltyScore: -2.0,
      disrespectLabel: null,
      isDisrespectUnderpromotion: false,
    };
  }

  let cruelty = 0;
  let disrespectLabel: string | null = null;
  let isDisrespectUnderpromotion = false;

  // 1. Tactical Motif cruelty bonuses
  for (const motif of candidate.motifs) {
    if (motif.type === 'CHECKMATE') {
      cruelty += 3.5 * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'FORK') {
      cruelty += 1.45 * intensityScale;
      disrespectLabel = 'Trừng phạt bắt đôi';
    } else if (motif.type === 'DISCOVERED_CHECK') {
      cruelty += 1.55 * intensityScale;
      disrespectLabel = 'Chiếu mở chí mạng';
    } else if (motif.type === 'PIN' || motif.type === 'SKEWER') {
      cruelty += 1.15 * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'KING_HUNT') {
      cruelty += 1.1 * intensityScale;
      disrespectLabel = 'Săn Vua không khoan nhượng';
    } else if (motif.type === 'HANGING_CAPTURE') {
      cruelty += 1.2 * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'SACRIFICE' && cpLoss <= 0.15) {
      cruelty += 1.6 * intensityScale;
      disrespectLabel = 'Thí quân hủy diệt';
    }
  }

  // 2. When crushing (+3.5 to +6.5) with Queens still on board, ruthless/humiliate bots prefer keeping attack over boring queen trades unless forced
  if (
    intensity !== 'subtle' &&
    bestCandidate.myEval >= 3.2 &&
    bestCandidate.myEval < 8.0 &&
    candidate.move.piece === 'q' &&
    candidate.move.captured === 'q' &&
    cpLoss <= 0.2
  ) {
    cruelty -= 0.45 * intensityScale;
  }

  // 3. Calculated Disrespect Underpromotion (ONLY in Humiliate mode when completely winning >= +6.5 or forced mate, and promotion stays winning!)
  if (
    intensity === 'humiliate' &&
    candidate.move.promotion &&
    candidate.move.promotion !== 'q' &&
    (candidate.myEval >= 6.0 || (candidate.myMate !== null && candidate.myMate > 0))
  ) {
    cruelty += 2.1;
    disrespectLabel = `Phong ${PIECE_NAMES_VI[candidate.move.promotion]} sỉ nhục`;
    isDisrespectUnderpromotion = true;
  }

  // 4. Forcing check pressure when opponent just blundered
  if (oppBlundered && candidate.san.includes('+') && cpLoss <= 0.18) {
    cruelty += 0.55 * intensityScale;
  }

  // 5. Suffocation bonus: reducing opponent's legal moves sharply
  if (crushing && cpLoss <= 0.22) {
    const sim = new Chess(chess.fen());
    try {
      sim.move({ from: candidate.move.from, to: candidate.move.to, promotion: candidate.move.promotion });
      const oppMobility = sim.moves().length;
      if (oppMobility <= 5 && oppMobility > 0) {
        cruelty += 0.65 * intensityScale;
        if (!disrespectLabel) disrespectLabel = 'Siết cổ (Zugzwang)';
      }
    } catch {
      // ignore
    }
  }

  return {
    predatorActive,
    crueltyScore: clamp(cruelty, -2.0, 5.0),
    disrespectLabel,
    isDisrespectUnderpromotion,
  };
}

/**
 * Generates a realistic, non-repetitive, context-aware Vietnamese humiliation taunt
 * with human-like typing delay so it never feels like an instant scripted bot.
 */
export function generateHumiliationTaunt(params: {
  intensity: HumiliationLevel;
  oppClassification: MoveClassification | null;
  botCandidate: EngineCandidate;
  capturedEnemyPiece?: PieceSymbol;
  moveNumber: number;
  usedIds: Set<string>;
  lastTauntMoveNumber: number;
  rng?: () => number;
}): HumiliationTaunt | null {
  const {
    intensity,
    oppClassification,
    botCandidate,
    capturedEnemyPiece,
    moveNumber,
    usedIds,
    lastTauntMoveNumber,
    rng = Math.random,
  } = params;

  // Determine highest-priority board trigger
  let trigger: TauntTrigger | null = null;
  let crueltyDelta = 0;
  let severity: 'smirk' | 'bite' | 'brutal' = 'smirk';

  const hasMotif = (t: string) => botCandidate.motifs.some((m) => m.type === t);

  if (hasMotif('CHECKMATE') && botCandidate.myMate === 1) {
    trigger = 'CHECKMATE_WIN';
    crueltyDelta = 28;
    severity = 'brutal';
  } else if (hasMotif('UNDERPROMOTION')) {
    trigger = 'UNDERPROMOTE_FLEX';
    crueltyDelta = 25;
    severity = 'brutal';
  } else if (capturedEnemyPiece === 'q' && botCandidate.seeGain >= 500) {
    trigger = 'BLUNDER_HANG_QUEEN';
    crueltyDelta = 24;
    severity = 'brutal';
  } else if (oppClassification?.sym === '✖') {
    trigger = 'MISSED_MATE';
    crueltyDelta = 18;
    severity = 'brutal';
  } else if (hasMotif('FORK')) {
    trigger = 'FORK_PUNISH';
    crueltyDelta = 18;
    severity = 'bite';
  } else if (hasMotif('PIN') && (oppClassification?.epLoss ?? 0) >= 0.06) {
    trigger = 'PIN_PUNISH';
    crueltyDelta = 14;
    severity = 'bite';
  } else if (capturedEnemyPiece && PIECE_VALUES[capturedEnemyPiece] >= 300 && botCandidate.seeGain >= 250) {
    trigger = 'BLUNDER_HANG_PIECE';
    crueltyDelta = 16;
    severity = 'brutal';
  } else if (oppClassification?.sym === '??') {
    trigger = 'BLUNDER_GENERAL';
    crueltyDelta = 18;
    severity = 'brutal';
  } else if (hasMotif('KING_HUNT') && botCandidate.myEval >= 3.0) {
    trigger = 'KING_HUNT';
    crueltyDelta = 14;
    severity = 'bite';
  } else if (oppClassification?.sym === '?' && (intensity !== 'subtle' || rng() < 0.55)) {
    trigger = 'MISTAKE';
    crueltyDelta = 10;
    severity = 'bite';
  } else if (botCandidate.myEval >= 5.5 && moveNumber - lastTauntMoveNumber >= 4) {
    trigger = 'CRUSHING_LEAD';
    crueltyDelta = 12;
    severity = 'bite';
  } else if (moveNumber <= 6 && oppClassification && oppClassification.epLoss >= 0.055 && rng() < 0.7) {
    trigger = 'OPENING_ROAST';
    crueltyDelta = 8;
    severity = 'smirk';
  }

  if (!trigger) return null;

  // Cooldown: do not spam chat every single turn unless it's a brutal checkmate / queen hang / underpromotion
  const minCooldown = intensity === 'humiliate' ? 1 : intensity === 'ruthless' ? 2 : 3;
  const bypassCooldown =
    trigger === 'CHECKMATE_WIN' ||
    trigger === 'BLUNDER_HANG_QUEEN' ||
    trigger === 'UNDERPROMOTE_FLEX' ||
    trigger === 'BLUNDER_GENERAL';

  if (!bypassCooldown && moveNumber - lastTauntMoveNumber < minCooldown) {
    return null;
  }

  // Probabilistic restraint in subtle/ruthless modes so it feels human, not scripted
  if (!bypassCooldown) {
    const speakChance = intensity === 'humiliate' ? 0.92 : intensity === 'ruthless' ? 0.72 : 0.45;
    if (rng() > speakChance) return null;
  }

  const pool = TAUNT_BANK[trigger][intensity];
  const unused = pool
    .map((text, idx) => ({ id: `${trigger}_${intensity}_${idx}`, text }))
    .filter((item) => !usedIds.has(item.id));

  const candidates =
    unused.length > 0
      ? unused
      : pool.map((text, idx) => ({ id: `${trigger}_${intensity}_${idx}`, text }));

  const picked = candidates[Math.floor(rng() * candidates.length)];

  // Human typing latency: reading/smirking beat (600-1400ms) + ~38ms per char
  const reactionMs = 650 + Math.round(rng() * 850);
  const typingMs = Math.round(picked.text.length * (30 + rng() * 18));
  const typingDelayMs = clamp(reactionMs + typingMs, 950, 3800);

  return {
    id: picked.id,
    trigger,
    text: picked.text,
    typingDelayMs,
    crueltyDelta,
    severity,
  };
}
