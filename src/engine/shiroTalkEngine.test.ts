import assert from 'node:assert/strict';
import test from 'node:test';
import {
  SHIRO_HARD_TIMEOUT_MS,
  SHIRO_MODEL,
  ShiroClientQuotaGuard,
  buildOfflineShiroReply,
  buildShiroNimPayload,
  computePostStreamWaitMs,
  describeMoveNaturalVi,
  parseSseDeltaChunk,
  shouldInvokeShiroLlm,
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
  assert.equal(payload.max_tokens, 90);
  assert.equal(payload.temperature, 0.75);
  assert.equal(payload.reasoning_effort, 'none');
  assert.deepEqual(payload.chat_template_kwargs, { enable_thinking: false });
  assert.equal(SHIRO_HARD_TIMEOUT_MS, 3500);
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
  // Calm move throttle (~40%)
  assert.equal(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, rng: () => 0.15 }).ok,
    true
  );
  assert.equal(
    shouldInvokeShiroLlm({ aiChatEnabled: true, cloudConfigured: true, secsLeft: 120, rng: () => 0.85 }).ok,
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
  const patReply = buildOfflineShiroReply({ userMessage: 'Em ngoan giỏi lắm', tilt: 2, confidence: 7, fatigue: 1, rng: () => 0.1 });
  assert.match(patReply, /em|anh/i);

  const teaseYandere = buildOfflineShiroReply({ userMessage: 'gà quá haha', tilt: 8, confidence: 5, fatigue: 1, rng: () => 0.1 });
  assert.match(teaseYandere, /khô máu|Vua/i);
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
  });
  assert.equal(payload.messages.length, 8);
  assert.match(payload.messages[0].content, /STREAMER/);
  assert.match(payload.messages[0].content, /HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI/);
  assert.equal(computePostStreamWaitMs(2400, 900), 1500);
  assert.equal(computePostStreamWaitMs(1500, 2200), 0);
  assert.equal(computePostStreamWaitMs(300, 200), 600);
});
