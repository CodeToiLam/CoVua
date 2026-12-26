import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DIALOGUE_SCHEMA_VERSION,
  OVERDRIVE_MAX_PER_GAME,
  SHIRO_DIALOGUE_BANK_V47,
  ShiroCommentaryDirector,
  buildV47SystemPrompt,
  computeSilenceCooldownPly,
  findBannedDialogueTerms,
  listAllBankLinesV47,
  selectRotatedFewShot,
} from './shiroCommentaryDirector';
import {
  SHIRO_IDLE_CHATTER_EN,
  SHIRO_IDLE_CHATTER_VI,
  SHIRO_TRIGGER_BANK_EN,
  SHIRO_TRIGGER_BANK_VI,
} from './shiroTauntBanks';
import { VIETNAMESE_BARK_BANK } from './brainSoulArm';
import { buildShiroNimPayload } from './shiroTalkEngine';

test('v4.7 dialogue bank has schema 4.7.0, >=160 lines, and zero banned pollution terms', () => {
  assert.equal(DIALOGUE_SCHEMA_VERSION, '4.7.0');
  assert.equal(SHIRO_DIALOGUE_BANK_V47.schemaVersion, '4.7.0');

  const allLines = listAllBankLinesV47();
  assert.ok(allLines.length >= 160, `Expected >= 160 v4.7 lines, got ${allLines.length}`);

  const polluted: Array<{ line: string; terms: string[] }> = [];
  for (const line of allLines) {
    const hits = findBannedDialogueTerms(line);
    if (hits.length > 0) polluted.push({ line, terms: hits });
  }
  assert.deepEqual(polluted, [], `Found banned legacy terms in v4.7 bank: ${JSON.stringify(polluted)}`);
});

test('CASUAL_PRO tier lines never contain [shake] or [glitch] tags', () => {
  for (const lang of ['vi', 'en'] as const) {
    for (const facetMap of Object.values(SHIRO_DIALOGUE_BANK_V47.tiers.CASUAL_PRO[lang])) {
      for (const [sit, lines] of Object.entries(facetMap)) {
        for (const line of lines) {
          assert.equal(
            /\[(?:shake|glitch)\]/i.test(line),
            false,
            `CASUAL_PRO ${lang}/${sit} leaked shake/glitch tag: ${line}`
          );
        }
      }
    }
  }
});

test('derived taunt banks and VIETNAMESE_BARK_BANK contain zero banned legacy terms', () => {
  const pools: string[] = [];
  const maps: Array<Record<string, string[]>> = [
    SHIRO_TRIGGER_BANK_EN,
    SHIRO_TRIGGER_BANK_VI,
    SHIRO_IDLE_CHATTER_EN,
    SHIRO_IDLE_CHATTER_VI,
    VIETNAMESE_BARK_BANK,
  ];
  for (const map of maps) {
    for (const lines of Object.values(map)) {
      pools.push(...lines);
    }
  }
  for (const line of pools) {
    const hits = findBannedDialogueTerms(line);
    assert.deepEqual(hits, [], `Banned legacy term in derived bank line "${line}": ${hits.join(', ')}`);
    assert.equal(/[♡☆ㅠㅠ]/.test(line), false, `Legacy cute glyph in line: "${line}"`);
  }
});

test('Silence Budget enforces 3-5 ply quiet cooldown after speaking', () => {
  const dir = new ShiroCommentaryDirector();
  const rng = () => 0.25;

  const first = dir.decide({ ply: 2, evalDeltaCp: 10, facet: 'TRICKSTER', lang: 'vi', rng });
  assert.equal(first.shouldSpeak, true);
  assert.equal(first.tier, 'CASUAL_PRO');
  const expectedCooldown = computeSilenceCooldownPly(2);
  assert.ok(expectedCooldown >= 3 && expectedCooldown <= 5);
  assert.equal(first.cooldownRemaining, expectedCooldown);

  for (let i = 1; i <= expectedCooldown; i++) {
    const quiet = dir.decide({ ply: 2 + i, evalDeltaCp: 25, facet: 'TRICKSTER', lang: 'vi', rng });
    assert.equal(quiet.shouldSpeak, false, `Expected SILENT on quiet ply offset ${i}`);
    assert.equal(quiet.tier, 'SILENT');
    assert.equal(quiet.reason, 'silence_budget');
  }

  const next = dir.decide({ ply: 2 + expectedCooldown + 1, evalDeltaCp: 12, facet: 'TRICKSTER', lang: 'vi', rng });
  assert.equal(next.shouldSpeak, true);
  assert.equal(next.tier, 'CASUAL_PRO');
});

test('high-salience events bypass cooldown immediately and route to SPICY_REACT or OVERDRIVE_HYPE', () => {
  const dir = new ShiroCommentaryDirector();
  const rng = () => 0.3;

  // Prime cooldown on quiet move
  dir.decide({ ply: 4, evalDeltaCp: 5, lang: 'vi', rng });
  assert.ok(dir.getState().cooldownRemaining >= 3);

  // Blunder drop >= 150cp breaks cooldown into SPICY_REACT
  const blunder = dir.decide({ ply: 5, evalDropCp: 180, lang: 'vi', rng });
  assert.equal(blunder.shouldSpeak, true);
  assert.equal(blunder.tier, 'SPICY_REACT');
  assert.equal(blunder.reason, 'salience_break');

  // Brilliant move breaks cooldown
  const brilliant = dir.decide({ ply: 6, isBrilliantOpp: true, lang: 'vi', rng });
  assert.equal(brilliant.shouldSpeak, true);
  assert.equal(brilliant.tier, 'SPICY_REACT');
  assert.equal(brilliant.situation, 'brilliant_opp');

  // Weakness repeat breaks cooldown
  const weak = dir.decide({ ply: 7, isWeaknessRepeat: true, lang: 'vi', rng });
  assert.equal(weak.shouldSpeak, true);
  assert.equal(weak.tier, 'SPICY_REACT');
  assert.equal(weak.situation, 'weakness_repeat');

  // Check breaks cooldown
  const check = dir.decide({ ply: 8, isCheck: true, lang: 'vi', rng });
  assert.equal(check.shouldSpeak, true);
  assert.equal(check.tier, 'SPICY_REACT');

  // Time scramble < 15s breaks cooldown
  const scramble = dir.decide({ ply: 9, remainingMs: 12000, lang: 'vi', rng });
  assert.equal(scramble.shouldSpeak, true);
  assert.equal(scramble.tier, 'SPICY_REACT');
  assert.equal(scramble.situation, 'time_scramble');

  // OVERDRIVE_HYPE climax capped at 2 per game; 3rd downgrades to SPICY_REACT
  const od1 = dir.decide({ ply: 10, isSacrifice: true, lang: 'vi', rng });
  assert.equal(od1.tier, 'OVERDRIVE_HYPE');
  assert.equal(od1.avatarReaction, true);
  assert.equal(od1.overdriveCount, 1);

  const od2 = dir.decide({ ply: 11, isForcedMate: true, lang: 'vi', rng });
  assert.equal(od2.tier, 'OVERDRIVE_HYPE');
  assert.equal(od2.avatarReaction, true);
  assert.equal(od2.overdriveCount, OVERDRIVE_MAX_PER_GAME);

  const od3 = dir.decide({ ply: 12, isHungQueen: true, lang: 'vi', rng });
  assert.equal(od3.tier, 'SPICY_REACT');
  assert.equal(od3.reason, 'overdrive_capped_downgrade');
  assert.equal(od3.avatarReaction, false);
  assert.equal(od3.overdriveCount, OVERDRIVE_MAX_PER_GAME);
});

test('buildV47SystemPrompt embeds all 6 few-shot examples, active tier, facet, and anti-chuunibyou rules', () => {
  for (const lang of ['vi', 'en'] as const) {
    assert.equal(SHIRO_DIALOGUE_BANK_V47.fewShot[lang].length, 6);
    const prompt = buildV47SystemPrompt({ lang, tier: 'SPICY_REACT', facet: 'COLD_PRODIGY' });
    assert.ok(prompt.includes('SPICY_REACT'));
    assert.ok(prompt.includes('COLD_PRODIGY'));
    assert.ok(prompt.includes('CASUAL_PRO'));
    for (const ex of SHIRO_DIALOGUE_BANK_V47.fewShot[lang]) {
      assert.ok(prompt.includes(ex.reply), `Missing few-shot example "${ex.reply}" in ${lang} prompt`);
    }
  }

  const wired = buildShiroNimPayload({
    moodLabel: 'Calm',
    tilt: 2,
    confidence: 6,
    fatigue: 1,
    chatLanguage: 'vi',
    commentaryTier: 'OVERDRIVE_HYPE',
    useFewShotV47: true,
    facet: 'YANDERE_BERSERK',
  });
  assert.ok(wired.messages[0].content.includes('OVERDRIVE_HYPE'));
  assert.ok(wired.messages[0].content.includes('YANDERE_BERSERK'));
  assert.ok(wired.messages[1].content.includes('[TẦNG:OVERDRIVE_HYPE|MẶT_NẠ:YANDERE_BERSERK]'));

  const rotA = selectRotatedFewShot({ lang: 'en', tier: 'CASUAL_PRO', facet: 'TRICKSTER', rotationSeed: 1, maxExamples: 3 });
  const rotB = selectRotatedFewShot({ lang: 'en', tier: 'OVERDRIVE_HYPE', facet: 'YANDERE_BERSERK', rotationSeed: 42, maxExamples: 3 });
  assert.equal(rotA.length, 3);
  assert.equal(rotB.length, 3);
  assert.notEqual(rotA.map((e) => e.reply).join('|'), rotB.map((e) => e.reply).join('|'));
});
