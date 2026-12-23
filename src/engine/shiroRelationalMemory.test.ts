import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  applyRelationalInteractionDelta,
  BOND_GRUDGE_AFFINITY,
  BOND_RIVAL_DERE_AFFINITY,
  BOND_RIVAL_DERE_RESPECT,
  buildEpisodicMemory,
  createDefaultRelationalStore,
  createDefaultRelationship,
  EPISODIC_MAX_LRU,
  EPISODIC_SUMMARY_MAX_WORDS,
  extractKnownHabits,
  formatBondMemoryBlock,
  HABITS_MAX_COUNT,
  markMemoryRecalledInStore,
  normalizeOpponentId,
  pruneEpisodicMemories,
  recordGameBondAndEpisode,
  resolveRelationshipTier,
  selectRecallableMemory,
} from './shiroRelationalMemory';
import { FacetController, SINGLE_TURN_TOKEN_CEILING } from './shiroFacetsPlan';
import { buildShiroNimPayload, estimatePromptTokens } from './shiroTalkEngine';

describe('shiroRelationalMemory', () => {
  it('normalizes opponent IDs cleanly', () => {
    assert.equal(normalizeOpponentId(''), 'local_player');
    assert.equal(normalizeOpponentId('local_player'), 'local_player');
    assert.equal(normalizeOpponentId('Magnus_Carlsen'), '@magnus_carlsen');
    assert.equal(normalizeOpponentId('@@Hikaru!'), '@hikaru');
  });

  it('resolves relationship tiers, Grudge, and Rival-Dere thresholds', () => {
    assert.equal(resolveRelationshipTier({ gamesPlayed: 0, affinity: 0, respect: 25 }).tier, 'Stranger');
    assert.equal(resolveRelationshipTier({ gamesPlayed: 4, affinity: 10, respect: 20 }).tier, 'Toy');

    const grudge = resolveRelationshipTier({ gamesPlayed: 5, affinity: BOND_GRUDGE_AFFINITY, respect: 40 });
    assert.equal(grudge.tier, 'Arch-Nemesis');
    assert.equal(grudge.isGrudge, true);
    assert.equal(grudge.isRivalDere, false);

    const rd = resolveRelationshipTier({
      gamesPlayed: 8,
      affinity: BOND_RIVAL_DERE_AFFINITY,
      respect: BOND_RIVAL_DERE_RESPECT,
    });
    assert.equal(rd.tier, 'Worthy Rival');
    assert.equal(rd.isRivalDere, true);
    assert.equal(rd.isGrudge, false);
  });

  it('clamps affinity [-100..100] and respect [0..100] across interactions', () => {
    let aff = 98;
    let res = 99;
    ({ affinity: aff, respect: res } = applyRelationalInteractionDelta(aff, res, 'pat'));
    assert.equal(aff, 100);
    assert.equal(res, 100);

    aff = -98;
    res = 1;
    ({ affinity: aff, respect: res } = applyRelationalInteractionDelta(aff, res, 'stall'));
    assert.equal(aff, -100);
    assert.equal(res, 0);
  });

  it('extracts at most 3 known habits (opening, queen-trade rate, blunder phase)', () => {
    const habits = extractKnownHabits({
      openingCounts: { 'Smith-Morra': 5, 'Stafford': 1 },
      queenTradeOpps: 4,
      queenTradeTaken: 3,
      blunderPhases: { opening: 0, middlegame: 4, endgame: 1 },
    });
    assert.ok(habits.length <= HABITS_MAX_COUNT);
    assert.equal(habits.length, 3);
    assert.ok(habits[0].includes('Smith-Morra'));
    assert.equal(habits[1], 'Trades queens early');
    assert.equal(habits[2], 'Blunders in middlegame');
  });

  it('enforces <= 18 words per episodic summary and LRU cap 100 keeping highest salience', () => {
    const longMem = buildEpisodicMemory({
      eventType: 'comeback',
      openingTag: 'Smith-Morra Gambit',
      maxEvalSwing: 6.4,
      summaryEn:
        'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty',
      nowMs: 1000,
    });
    assert.ok(longMem.summaryEn.split(/\s+/).length <= EPISODIC_SUMMARY_MAX_WORDS);

    const many = Array.from({ length: 130 }, (_, idx) =>
      buildEpisodicMemory({
        eventType: 'game_end',
        openingTag: `Line ${idx}`,
        salienceScore: idx === 5 ? 9.9 : 1.0 + (idx % 5) * 0.5,
        nowMs: 1000 + idx,
      })
    );
    const pruned = pruneEpisodicMemories(many, EPISODIC_MAX_LRU);
    assert.equal(pruned.length, 80);
    assert.equal(pruned[0].salienceScore, 9.9);
  });

  it('never recalls the same episodic memory twice in the same game', () => {
    let store = createDefaultRelationalStore();
    const res1 = recordGameBondAndEpisode(store, {
      opponentId: '@rival_bot',
      outcome: 'player_win',
      openingTag: 'Smith-Morra',
      maxEvalSwing: 5.2,
      nowMs: 1000,
    });
    store = res1.nextStore;
    const gameKey = 'game-42';

    const firstPick = selectRecallableMemory(store.memories, {
      opponentId: '@rival_bot',
      openingTag: 'Smith-Morra',
      currentGameKey: gameKey,
    });
    assert.ok(firstPick !== null);
    assert.equal(firstPick.id, res1.newMemory.id);

    store = markMemoryRecalledInStore(store, firstPick.id, gameKey, 2000);
    const secondPick = selectRecallableMemory(store.memories, {
      opponentId: '@rival_bot',
      openingTag: 'Smith-Morra',
      currentGameKey: gameKey,
    });
    assert.equal(secondPick, null);

    // Allowed again in a new game
    const nextGamePick = selectRecallableMemory(store.memories, {
      opponentId: '@rival_bot',
      openingTag: 'Smith-Morra',
      currentGameKey: 'game-43',
    });
    assert.ok(nextGamePick !== null);
  });

  it('biases FacetController persona drift for Grudge and Rival-Dere', () => {
    const fc = new FacetController('TRICKSTER', 1);
    fc.update({ hour: 14, dailySeed: 0.5 });
    const coldGrudge = fc.update({
      affinity: -40,
      respect: 30,
      cortisol: 0.2,
      adrenaline: 0.2,
      hour: 14,
      dailySeed: 0.5,
    });
    assert.equal(coldGrudge.facet, 'COLD_PRODIGY');
    assert.equal(coldGrudge.isGrudge, true);

    const fierceGrudge = fc.update({
      affinity: -45,
      respect: 30,
      cortisol: 0.55,
      adrenaline: 0.6,
      hour: 14,
      dailySeed: 0.5,
    });
    assert.equal(fierceGrudge.facet, 'YANDERE_BERSERK');
    assert.equal(fierceGrudge.isGrudge, true);

    const rivalDere = fc.update({
      affinity: 50,
      respect: 65,
      dopamine: 0.5,
      cortisol: 0.2,
      adrenaline: 0.3,
      hour: 14,
      dailySeed: 0.5,
    });
    assert.equal(rivalDere.isRivalDere, true);
    assert.ok(rivalDere.badgeLabel.includes('Rival-Dere'));
    assert.ok(rivalDere.facet === 'TRICKSTER' || rivalDere.facet === 'SLEEPY_DEREDERE');
  });

  it('keeps EN payload strictly < 220 tokens even with [BOND] + [MEMORY] and long history', () => {
    const rel = {
      ...createDefaultRelationship('@strong_rival'),
      gamesPlayed: 14,
      wins: 9,
      losses: 5,
      affinity: 52,
      respect: 78,
    };
    const mem = buildEpisodicMemory({
      opponentId: '@strong_rival',
      openingTag: 'Smith-Morra Gambit',
      eventType: 'upset_win',
      playerWon: true,
    });
    const bondLine = formatBondMemoryBlock(rel, mem);
    assert.ok(bondLine.includes('[BOND]'));
    assert.ok(bondLine.includes('[MEMORY]'));

    const payload = buildShiroNimPayload({
      moodLabel: 'Sweet Gambit Hunter',
      tilt: 3,
      confidence: 7,
      fatigue: 2,
      evalText: '+1.4',
      boardFact: 'Knight→f7 | cap:pawn | check:yes | tactic:fork',
      ifLine: 'If-Plan: takes, takes, fork on the queen',
      facet: 'TRICKSTER',
      chatLanguage: 'en',
      bondMemoryLine: bondLine,
      userMessage: 'Remember that trap I played on you last time?',
      recentHistory: Array.from({ length: 6 }, (_, i) => ({
        role: i % 2 === 0 ? 'user' : 'assistant',
        content: `Turn ${i} some really long conversation text about gambits and sharp attacks on the king side!`,
      })),
    });
    const tokens = estimatePromptTokens(payload);
    assert.ok(tokens < SINGLE_TURN_TOKEN_CEILING, `Expected tokens < ${SINGLE_TURN_TOKEN_CEILING}, got ${tokens}`);
  });
});
