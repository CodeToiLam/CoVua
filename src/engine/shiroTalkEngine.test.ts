import assert from 'node:assert/strict';
import test from 'node:test';
import {
  DEFAULT_NIM_MODELS,
  DEFAULT_SHIRO_CHAT_LANGUAGE,
  DEFAULT_VOICE_ENABLED,
  FAILOVER_HTTP_STATUSES,
  HESITATE_MARKER,
  NimModelCircuitBreaker,
  OFFLINE_SHIRO_BANK_EN,
  SHIRO_HARD_TIMEOUT_MS,
  SHIRO_ASYNC_TALK_TIMEOUT_MS,
  SHIRO_MODEL_COOLDOWN_MS,
  SHIRO_MOVE_WAIT_BUDGET_MS,
  SHIRO_TTFT_TIMEOUT_MS,
  SHIRO_MODEL,
  ShiroClientQuotaGuard,
  ShuffleBag,
  resolveNimModels,
  buildOfflineShiroReply,
  buildShiroNimPayload,
  classifyFadingMemory,
  computePostStreamWaitMs,
  computeTalkSyncPlan,
  describeMoveNaturalEn,
  describeMoveNaturalVi,
  detectSweetTrap,
  estimateHumanNaturalProb,
  estimatePromptTokens,
  extractCaissaLiteFact,
  extractHesitateMarker,
  extractKingZoneChunk,
  parseSseDeltaChunk,
  shouldInvokeShiroLlm,
  stripThinkingBlocks,
} from './shiroTalkEngine';

test('buildShiroNimPayload disables reasoning/thinking and enforces compact streaming limits', () => {
  const payload = buildShiroNimPayload({
    moodLabel: 'Hihi Săn Vua~ ♡',
    tilt: 7.4,
    confidence: 6.1,
    fatigue: 2.0,
    evalText: '+1.40',
    eventDesc: 'King\'s Gambit Muzio',
    decidedMoveDesc: 'nhập thành ngắn cho Vua an toàn (thí quân kiểu Gambit)',
    userMessage: 'Dám thí Mã không em?',
  });

  assert.equal(payload.model, SHIRO_MODEL);
  assert.equal(payload.stream, true);
  assert.equal(payload.max_tokens, 75);
  assert.equal(payload.temperature, 0.78);
  assert.equal(payload.top_p, 0.9);
  assert.equal(payload.frequency_penalty, 0.35);
  assert.equal(payload.presence_penalty, 0.15);
  assert.equal('enable_thinking' in payload, false);
  assert.equal(payload.reasoning_effort, 'none');
  assert.deepEqual(payload.chat_template_kwargs, { enable_thinking: false });
  assert.equal(SHIRO_HARD_TIMEOUT_MS, 3500);
  assert.equal(SHIRO_MOVE_WAIT_BUDGET_MS, 1800);
  assert.equal(SHIRO_ASYNC_TALK_TIMEOUT_MS, 4500);
  assert.match(payload.messages[1].content, /Dám thí Mã không em/);
});

test('shouldInvokeShiroLlm enforces clock <15s, fast recapture <400ms, quota, and 100% user chat priority', () => {
  // Missing API key or toggle off
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: false, cloudConfigured: true, secsLeft: 120, isUserChat: true }),
    { ok: false, reason: 'ai_chat_off' }
  );
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: false, secsLeft: 120, isUserChat: true }),
    { ok: false, reason: 'missing_api_key' }
  );
  // Low clock bypass
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 12.5, isUserChat: true }),
    { ok: false, reason: 'low_clock_bypass' }
  );
  // Fast recapture bypass (<400ms)
  assert.deepEqual(
    shouldInvokeShiroLlm({
      aiChatEnabled: true,
      cloudConfigured: true,
      secsLeft: 90,
      plannedDelayMs: 280,
      isRecaptureOrPremove: true,
      isPeakEvent: true,
    }),
    { ok: false, reason: 'fast_recapture_bypass' }
  );
  // 100% priority on user chat when allowed
  assert.deepEqual(
    shouldInvokeShiroLlm({
      aiChatEnabled: true,
      cloudConfigured: true,
      secsLeft: 60,
      plannedDelayMs: 120,
      isRecaptureOrPremove: true,
      isUserChat: true,
    }),
    { ok: true, reason: 'user_chat_priority' }
  );
  // High-salience gating: calm transitional moves stay quiet until 4 quiet moves pass
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, quietMovesSinceLastTalk: 2 }),
    { ok: false, reason: 'calm_move_throttled' }
  );
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, quietMovesSinceLastTalk: 4 }),
    { ok: true, reason: 'periodic_quiet_talk' }
  );
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, moveBadge: '!!' }),
    { ok: true, reason: 'salience_badge' }
  );
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, evalSwing: -0.95 }),
    { ok: true, reason: 'salience_eval_swing' }
  );
  assert.deepEqual(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, facetSwitched: true }),
    { ok: true, reason: 'salience_facet_shift' }
  );
  // Optional legacy probabilistic override still works when explicitly provided
  assert.equal(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, autoSpeakProb: 0.4, rng: () => 0.15 }).ok,
    true
  );
  assert.equal(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, autoSpeakProb: 0.4, rng: () => 0.85 }).ok,
    false
  );

  // Quota guard sliding 60s window
  const q = new ShiroClientQuotaGuard(2);
  q.record(1000);
  q.record(2000);
  assert.equal(q.canConsume(3000), false);
  assert.equal(q.canConsume(62_000), true);
});

test('describeMoveNaturalVi translates moves into natural Vietnamese without robotic coordinates', () => {
  const castle = describeMoveNaturalVi({ san: 'O-O', uci: 'e1g1', isCastling: true, isGambitSac: true });
  assert.match(castle, /nhập thành ngắn/);
  assert.match(castle, /Gambit/);
  assert.doesNotMatch(castle, /e1g1/);

  const chk = describeMoveNaturalVi({ san: 'Qxf7+', uci: 'd5f7', isCapture: true, isCheck: true });
  assert.match(chk, /Hậu/);
  assert.match(chk, /chiếu thẳng mặt Vua/);
});

test('parseSseDeltaChunk parses proxy deltas, raw NIM deltas, fallback markers, and DONE', () => {
  assert.deepEqual(parseSseDeltaChunk('data: {"delta":"Hihi "}'), { delta: 'Hihi ', done: false });
  assert.deepEqual(
    parseSseDeltaChunk('data: {"choices":[{"delta":{"content":"anh ơi~"}}]}'),
    { delta: 'anh ơi~', done: false }
  );
  assert.deepEqual(parseSseDeltaChunk('data: {"fallback":true,"reason":"timeout_3_5s"}'), {
    fallback: true,
    reason: 'timeout_3_5s',
    done: true,
  });
  assert.deepEqual(parseSseDeltaChunk('data: [DONE]'), { done: true });
});

test('buildOfflineShiroReply stays in Cute Brutal Gambit Girl voice', () => {
  const patReply = buildOfflineShiroReply({ userMessage: 'Em ngoan giỏi lắm', tilt: 2, confidence: 7, fatigue: 1, chatLanguage: 'vi', rng: () => 0.1 });
  assert.match(patReply, /cảm ơn|nghiêm túc|vui|nhường/i);

  const teaseYandere = buildOfflineShiroReply({ userMessage: 'gà quá haha', tilt: 8, confidence: 5, fatigue: 1, chatLanguage: 'vi', rng: () => 0.1 });
  assert.match(teaseYandere, /gắt|hở|Vua/i);
});

test('streamer mode caps recentHistory to 6, avoids question spam, and blends math delay with stream time', () => {
  const recentHistory = Array.from({ length: 10 }, (_, i) => ({
    role: (i % 2 === 0 ? 'user' : 'assistant') as 'user' | 'assistant',
    content: `turn ${i}`,
  }));
  const payload = buildShiroNimPayload({
    moodLabel: 'Ngọt ngào rình mồi',
    tilt: 1.5,
    confidence: 5.5,
    fatigue: 1.0,
    decidedMoveDesc: 'đẩy Tốt mở trận',
    recentHistory,
    chatLanguage: 'vi',
  });
  assert.equal(payload.messages.length, 8);
  assert.match(payload.messages[0].content, /STREAMER/);
  assert.match(payload.messages[0].content, /HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI/);
  assert.equal(computePostStreamWaitMs(2400, 900), 1500);
  assert.equal(computePostStreamWaitMs(1500, 2200), 0);
  assert.equal(computePostStreamWaitMs(300, 200), 600);
});

test('Human Trap Detector triggers SWEET_TRAP only when Maia3_prob >= 0.25 and eval_drop >= 1.2', () => {
  const trap = detectSweetTrap(0.32, 1.55);
  assert.equal(trap.isSweetTrap, true);
  assert.equal(trap.eventFlag, 'SWEET_TRAP');
  assert.match(trap.badgeVi, /Maia 32%/);
  assert.match(trap.promptHint, /SWEET_TRAP/);

  assert.equal(detectSweetTrap(0.24, 2.5).isSweetTrap, false);
  assert.equal(detectSweetTrap(0.45, 1.1).isSweetTrap, false);
  assert.equal(detectSweetTrap(0.25, 1.2).isSweetTrap, true);

  const prob = estimateHumanNaturalProb(
    [
      { uci: 'e1g1', san: 'O-O', myEval: 0.4 },
      { uci: 'h2h3', san: 'h3', myEval: -0.2 },
    ],
    'e1g1'
  );
  assert.ok(prob > 0.6);
});

test('Ebbinghaus Fading Memory + CHREST 3x3 King-zone chunk cue differentiates clear vs fading memory', () => {
  const clearCue = classifyFadingMemory(0.72, { motifLabel: 'Bắt đôi' });
  assert.equal(clearCue.tier, 'CLEAR_MEMORY');
  assert.equal(clearCue.requiresHesitateMarker, false);
  assert.equal(clearCue.extraPauseMs, 0);
  assert.match(clearCue.promptHint, /Nhớ rất rõ/);

  const fadingCue = classifyFadingMemory(0.38, { motifLabel: 'Hở Vua', isKingZoneChunk: true });
  assert.equal(fadingCue.tier, 'FADING_MEMORY');
  assert.equal(fadingCue.requiresHesitateMarker, true);
  assert.ok(fadingCue.extraPauseMs >= 500);
  assert.match(fadingCue.promptHint, /\[HESITATE\]/);
  assert.match(fadingCue.promptHint, /3x3/);

  const noneCue = classifyFadingMemory(0.12);
  assert.equal(noneCue.tier, 'NONE');

  // Danger King-zone chunk vs safe starting position (broken shield + Black Q on f3 & N on g4 hitting King on g1 zone)
  const safeKz = extractKingZoneChunk('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', 'w');
  assert.ok(safeKz && safeKz.dangerScore < 4.2);
  const dangerKz = extractKingZoneChunk('r4rk1/ppp2ppp/8/8/6n1/5q2/PPPP3P/RNBQR1K1 w - - 0 12', 'w');
  assert.ok(dangerKz && dangerKz.dangerScore >= 4.2);
});

test('Caïssa-Lite extracts exact grounded facts (quiet, capture, check, pin, fork) without hallucination', () => {
  // Quiet opening move: e2e4
  const quiet = extractCaissaLiteFact('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', 'e2e4');
  assert.ok(quiet);
  assert.equal(quiet.line, 'Tốt→e4 | ăn:không | chiếu:không | chiến thuật:không');

  // Capture + fork: Knight takes f7 forking Queen (d8) and Rook (h8)
  const forkFen = 'r1bqk2r/pppp1ppp/2n2n2/2b1p1N1/2B1P3/8/PPPP1PPP/RNBQK2R w KQkq - 4 4';
  const fork = extractCaissaLiteFact(forkFen, 'g5f7');
  assert.ok(fork);
  assert.equal(fork.capturedVi, 'Tốt');
  assert.equal(fork.isFork, true);
  assert.match(fork.line, /Mã→f7 \| ăn:Tốt \| chiếu:không \| chiến thuật:bắt đôi/);

  // True pin: Bishop to b5 pinning Knight on c6 to King on e8 (d7 square is EMPTY!)
  const pinFen = 'r1bqkbnr/ppp2ppp/2n5/3pp3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3';
  const pin = extractCaissaLiteFact(pinFen, 'f1b5');
  assert.ok(pin);
  assert.equal(pin.isPin, true);
  assert.match(pin.line, /ghim/);

  // Check move: Qxf7# (Scholar's Mate)
  const checkFen = 'r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 2 3';
  const chk = extractCaissaLiteFact(checkFen, 'h5f7');
  assert.ok(chk);
  assert.equal(chk.isCheckmate, true);
  assert.match(chk.line, /chiếu:chiếu hết/);
});

test('Cognitive payload stays pure text (NO JSON) and strips [HESITATE] marker smoothly', () => {
  const payload = buildShiroNimPayload({
    moodLabel: 'Hihi Săn Vua~ ♡',
    tilt: 3.0,
    confidence: 6.5,
    fatigue: 2.0,
    eventFlag: 'SWEET_TRAP',
    maiaTrapProb: 0.34,
    evalDrop: 1.9,
    memoryTier: 'FADING_MEMORY',
    memoryRetention: 0.42,
    memoryMotifLabel: 'Hở Vua',
    boardFact: 'Tốt→e4 | ăn:không | chiếu:không | chiến thuật:không',
    decidedMoveDesc: 'đẩy Tốt mở trận xông lên',
    chatLanguage: 'vi',
  });
  assert.equal(payload.stream, true);
  assert.match(payload.messages[0].content, /không JSON/i);
  assert.match(payload.messages[1].content, /SWEET_TRAP/);
  assert.match(payload.messages[1].content, /KÝ ỨC MỜ NHẠT 42%/);
  assert.match(payload.messages[1].content, /SỰ THẬT BÀN CỜ/);

  const parsed = extractHesitateMarker(`Ủa quen quen ghê ${HESITATE_MARKER} mà quên nhánh sau rồi~`);
  assert.equal(parsed.hasHesitate, true);
  assert.doesNotMatch(parsed.cleanText, /\[HESITATE\]/);
  assert.match(parsed.cleanText, /\.\.\./);

  const offFade = buildOfflineShiroReply({
    tilt: 2,
    confidence: 5,
    fatigue: 2,
    memoryTier: 'FADING_MEMORY',
    chatLanguage: 'vi',
  });
  assert.match(offFade, /\[HESITATE\]/);
});

test('milestoneTag forwarding, offline reply, and Move-60 prompt token ceiling', () => {
  const longHistory = Array.from({ length: 12 }, (_, i) => ({
    role: (i % 2 === 0 ? 'user' : 'assistant') as 'user' | 'assistant',
    content: 'a'.repeat(260),
  }));
  const payload = buildShiroNimPayload({
    moodLabel: 'Yandere Khô Máu ♡',
    tilt: 8.5,
    confidence: 7.0,
    fatigue: 6.2,
    evalText: '+3.40',
    eventDesc: 'Cao trào nước 60 tàn cuộc Xe Hậu',
    eventFlag: 'SWEET_TRAP',
    maiaTrapProb: 0.38,
    evalDrop: 2.4,
    memoryTier: 'FADING_MEMORY',
    memoryRetention: 0.34,
    memoryMotifLabel: 'hàng ngang cuối',
    kingZoneSummary: 'cụm Vua 3x3 nguy hiểm (5 ô bị ép, khiên 0 Tốt)',
    boardFact: 'Xe→d8 | ăn:không | chiếu:có | chiến thuật:ghim',
    milestoneTag: '[Bắt bài: Anh lại hở đòn đòn ghim quen thuộc]',
    decidedMoveDesc: 'đưa Xe xuống chiếu ép hàng cuối',
    userMessage: 'x'.repeat(300),
    recentHistory: longHistory,
    chatLanguage: 'vi',
  });
  assert.equal(payload.messages.length, 8);
  assert.match(payload.messages[payload.messages.length - 1].content, /\[Bắt bài:/);
  assert.ok(estimatePromptTokens(payload) <= 1150);

  const offExploit = buildOfflineShiroReply({
    tilt: 2,
    confidence: 6,
    fatigue: 1,
    milestoneTag: '[Bắt bài: Anh lại hở đòn đòn ghim quen thuộc]',
    chatLanguage: 'vi',
  });
  assert.match(offExploit, /bắt bài|quen/i);
});

test('Default EN VTuber chat config, voice OFF default, EN grounding, and full Offline EN bank', () => {
  assert.equal(DEFAULT_SHIRO_CHAT_LANGUAGE, 'en');
  assert.equal(DEFAULT_VOICE_ENABLED, false);

  const payloadEn = buildShiroNimPayload({
    moodLabel: 'Sweet Predator',
    tilt: 5.5,
    confidence: 7.0,
    fatigue: 1.5,
    evalText: '+1.60',
    eventFlag: 'SWEET_TRAP',
    maiaTrapProb: 0.36,
    evalDrop: 1.8,
    memoryTier: 'FADING_MEMORY',
    memoryRetention: 0.35,
    memoryMotifLabel: 'fork',
    neuralTagEn: '[Brain: Yandere spike!]',
    kingZoneSummary: 'King 3x3 danger (4 attacked, 1 shield pawns)',
    boardFact: 'Knight→f7 | cap:Pawn | check:none | tactic:fork',
    decidedMoveDesc: describeMoveNaturalEn({ san: 'Nxf7', uci: 'g5f7', isCapture: true, isGambitSac: true }),
    userMessage: 'nuoc nay ngon ko em',
  });
  assert.match(payloadEn.messages[0].content, /STREAMER/i);
  assert.match(payloadEn.messages[0].content, /v4\.7/);
  assert.match(payloadEn.messages[1].content, /SWEET_TRAP\(/);
  assert.match(payloadEn.messages[1].content, /\[FACT\]:/);
  assert.match(payloadEn.messages[1].content, /U:"nuoc nay ngon ko em"/);
  assert.ok(estimatePromptTokens(payloadEn) <= 220);

  const factEn = extractCaissaLiteFact('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', 'e2e4', 'en');
  assert.equal(factEn?.line, 'Pawn→e4 | cap:none | check:none | tactic:none');

  // Even when player writes Vietnamese without diacritics in EN mode, Shiro answers in English
  const viInEn = buildOfflineShiroReply({ userMessage: 'em gioi qua khen ne', tilt: 1, confidence: 6, fatigue: 1, rng: () => 0.1 });
  assert.match(viInEn, /appreciate|seriously|thanks|sharp|playing/i);

  for (const key of Object.keys(OFFLINE_SHIRO_BANK_EN) as Array<keyof typeof OFFLINE_SHIRO_BANK_EN>) {
    const line = buildOfflineShiroReply({ eventKey: key, tilt: 2, confidence: 5, fatigue: 1, rng: () => 0.1 });
    assert.ok(line.length > 10, `Expected EN fallback line for ${key}`);
  }
});

test('stripThinkingBlocks, computeTalkSyncPlan, 4-line anti-repetition prompt, and 25-turn ShuffleBag fallback', () => {
  assert.equal(stripThinkingBlocks('<think>secret reasoning</think>Takes, takes, check!'), 'Takes, takes, check!');
  assert.equal(stripThinkingBlocks('Nice try.<think>cut off mid thought'), 'Nice try.');
  assert.equal(stripThinkingBlocks('Tempo <thi', { hidePartialTag: true }), 'Tempo');

  const richPlan = computeTalkSyncPlan({ secsLeft: 120, isFirstMove: false });
  assert.equal(richPlan.moveFirstImmediate, false);
  assert.equal(richPlan.waitBudgetMs, 1800);
  assert.equal(richPlan.asyncTimeoutMs, 4500);

  const lowClockPlan = computeTalkSyncPlan({ secsLeft: 45, isFirstMove: false });
  assert.equal(lowClockPlan.moveFirstImmediate, true);
  assert.equal(lowClockPlan.waitBudgetMs, 0);
  assert.equal(lowClockPlan.asyncTimeoutMs, 4500);

  const firstMovePlan = computeTalkSyncPlan({ secsLeft: 180, isFirstMove: true });
  assert.equal(firstMovePlan.moveFirstImmediate, true);
  assert.equal(firstMovePlan.waitBudgetMs, 0);

  const hist = [
    { role: 'assistant' as const, content: 'Line one opener.' },
    { role: 'assistant' as const, content: 'Line two bishop.' },
    { role: 'assistant' as const, content: 'Line three rook.' },
    { role: 'assistant' as const, content: 'Line four queen.' },
    { role: 'assistant' as const, content: 'Line five knight.' },
  ];
  const antiRepPayload = buildShiroNimPayload({
    moodLabel: 'Trickster',
    tilt: 1,
    confidence: 6,
    fatigue: 1,
    boardFact: 'Knight→f7 | cap:Pawn | check:none | tactic:fork',
    recentHistory: hist,
    chatLanguage: 'en',
  });
  const promptText = antiRepPayload.messages[antiRepPayload.messages.length - 1].content;
  assert.match(promptText, /\[RECENT_LINES_DO_NOT_REPEAT\]:/);
  assert.match(promptText, /Line five knight\./);
  assert.match(promptText, /Line two bishop\./);
  assert.doesNotMatch(promptText, /Line one opener\./);

  // ShuffleBag guarantees full cycle with zero repeats
  const items = Array.from({ length: 25 }, (_, i) => `item_${i}`);
  const bag = new ShuffleBag(items);
  const drawn = new Set(Array.from({ length: 25 }, () => bag.draw()));
  assert.equal(drawn.size, 25);

  // Dynamic offline templates inject concrete move/gambit/eval/plan facts and never repeat across 25 turns
  const dynEn = buildOfflineShiroReply({
    tilt: 2,
    confidence: 6,
    fatigue: 1,
    isMoveContext: true,
    boardFact: 'Knight→f7 | cap:Pawn | check:none | tactic:fork',
    gambitName: 'Muzio Gambit',
    evalText: '+2.30',
    ifLine: 'If-Plan: if King moves, Rook enters.',
    chatLanguage: 'en',
  });
  assert.match(dynEn, /Knight to f7/);
  assert.match(dynEn, /Pawn/);
  assert.match(dynEn, /\+2\.30/);

  const seenEn = new Set(
    Array.from({ length: 25 }, () =>
      buildOfflineShiroReply({
        tilt: 1,
        confidence: 6,
        fatigue: 1,
        isMoveContext: true,
        boardFact: 'Bishop→c4 | cap:none | check:none | tactic:none',
        gambitName: "King's Gambit",
        evalText: '+0.9',
        chatLanguage: 'en',
      })
    )
  );
  assert.equal(seenEn.size, 25);

  const seenVi = new Set(
    Array.from({ length: 25 }, () =>
      buildOfflineShiroReply({
        tilt: 1,
        confidence: 6,
        fatigue: 1,
        isMoveContext: true,
        boardFact: 'Mã→f3 | ăn:không | chiếu:không | chiến thuật:không',
        gambitName: 'Stafford Gambit',
        evalText: '+0.5',
        chatLanguage: 'vi',
      })
    )
  );
  assert.equal(seenVi.size, 25);
});

test('Nemotron 3.5 multi-model failover circuit breaker cools down 3m and reopens primary #1', () => {
  assert.deepEqual([...DEFAULT_NIM_MODELS], [
    'nvidia/nemotron-3.5-lightning-30b-a3b',
    'nvidia/nemotron-3.5-bolt-e4b',
    'nvidia/nemotron-3.5-super-vl-120b-a12b',
  ]);
  assert.equal(SHIRO_MODEL, DEFAULT_NIM_MODELS[0]);
  assert.equal(SHIRO_MODEL_COOLDOWN_MS, 180_000);
  assert.equal(SHIRO_TTFT_TIMEOUT_MS, 2200);
  for (const st of [202, 429, 500, 502, 503, 504]) {
    assert.equal(FAILOVER_HTTP_STATUSES.has(st), true);
  }

  assert.deepEqual(resolveNimModels('custom/override-model'), [
    'custom/override-model',
    ...DEFAULT_NIM_MODELS,
  ]);
  assert.deepEqual(resolveNimModels(DEFAULT_NIM_MODELS[1]), [
    DEFAULT_NIM_MODELS[1],
    DEFAULT_NIM_MODELS[0],
    DEFAULT_NIM_MODELS[2],
  ]);

  const cb = new NimModelCircuitBreaker(SHIRO_MODEL_COOLDOWN_MS);
  const t0 = 1_000_000;
  assert.equal(cb.getActiveModel(DEFAULT_NIM_MODELS, t0), DEFAULT_NIM_MODELS[0]);

  // #1 fails -> failover to #2
  cb.markFailed(DEFAULT_NIM_MODELS[0], 'http_202', t0);
  assert.equal(cb.getActiveModel(DEFAULT_NIM_MODELS, t0 + 1000), DEFAULT_NIM_MODELS[1]);
  assert.deepEqual(cb.getCandidates(DEFAULT_NIM_MODELS, t0 + 1000), [
    DEFAULT_NIM_MODELS[1],
    DEFAULT_NIM_MODELS[2],
  ]);

  // #2 fails -> failover to #3
  cb.markFailed(DEFAULT_NIM_MODELS[1], 'ttft_timeout', t0 + 2000);
  assert.equal(cb.getActiveModel(DEFAULT_NIM_MODELS, t0 + 3000), DEFAULT_NIM_MODELS[2]);
  assert.deepEqual(cb.getCandidates(DEFAULT_NIM_MODELS, t0 + 3000), [DEFAULT_NIM_MODELS[2]]);

  // #3 fails -> no healthy candidates (caller falls back to Dynamic Offline Fallback)
  cb.markFailed(DEFAULT_NIM_MODELS[2], 'http_503', t0 + 4000);
  assert.deepEqual(cb.getCandidates(DEFAULT_NIM_MODELS, t0 + 5000), []);

  // After 3 minutes, #1 automatically reopens first to restore top quality
  assert.equal(cb.getActiveModel(DEFAULT_NIM_MODELS, t0 + 180_001), DEFAULT_NIM_MODELS[0]);
  assert.equal(cb.isOpen(DEFAULT_NIM_MODELS[0], t0 + 180_001), false);
});

test('buildOfflineShiroReply handles natural conversational Q&A in VI and EN using live board context', () => {
  // Vietnamese greetings, identity, move hint, eval, explain move, threats, thanks
  assert.match(
    buildOfflineShiroReply({ userMessage: 'chào em', tilt: 1, confidence: 5, fatigue: 1, chatLanguage: 'vi', moveNumber: 3, rng: () => 0.1 }),
    /Chào|Shiro/i
  );
  assert.match(
    buildOfflineShiroReply({ userMessage: 'em tên gì vậy?', tilt: 1, confidence: 5, fatigue: 1, chatLanguage: 'vi' }),
    /Kurogane Shiro/i
  );
  assert.match(
    buildOfflineShiroReply({
      userMessage: 'nên đi nước nào bây giờ?',
      tilt: 1,
      confidence: 5,
      fatigue: 1,
      chatLanguage: 'vi',
      topMoveSan: 'Nf3',
      evalText: '+0.65',
    }),
    /Nf3/
  );
  assert.match(
    buildOfflineShiroReply({
      userMessage: 'ai đang thắng?',
      tilt: 1,
      confidence: 5,
      fatigue: 1,
      chatLanguage: 'vi',
      evalWhite: 2.1,
      playerColor: 'w',
      evalText: '+2.10',
      moveNumber: 12,
    }),
    /anh đang dẫn|\+2\.10/i
  );
  assert.match(
    buildOfflineShiroReply({
      userMessage: 'sao em đi nước đó?',
      tilt: 1,
      confidence: 5,
      fatigue: 1,
      chatLanguage: 'vi',
      lastBotMoveSan: 'Bc5',
      boardFact: 'Tượng→c5',
    }),
    /Bc5/
  );
  assert.match(
    buildOfflineShiroReply({
      userMessage: 'có quân nào treo không?',
      tilt: 1,
      confidence: 5,
      fatigue: 1,
      chatLanguage: 'vi',
      hangingSummary: 'd5, f7',
    }),
    /d5, f7/
  );
  assert.match(
    buildOfflineShiroReply({ userMessage: 'cảm ơn em nhé', tilt: 1, confidence: 5, fatigue: 1, chatLanguage: 'vi' }),
    /Không có gì/i
  );

  // English Q&A stays strictly English
  assert.match(
    buildOfflineShiroReply({ userMessage: 'who are you?', tilt: 1, confidence: 5, fatigue: 1, chatLanguage: 'en' }),
    /Kurogane Shiro/i
  );
  assert.match(
    buildOfflineShiroReply({
      userMessage: 'what should I play?',
      tilt: 1,
      confidence: 5,
      fatigue: 1,
      chatLanguage: 'en',
      topMoveSan: 'e4',
      evalText: '+0.40',
    }),
    /e4/
  );
  assert.match(
    buildOfflineShiroReply({
      userMessage: 'who is winning?',
      tilt: 1,
      confidence: 5,
      fatigue: 1,
      chatLanguage: 'en',
      evalWhite: -1.8,
      playerColor: 'w',
      evalText: '-1.80',
    }),
    /my favor|-1\.80/i
  );
});

