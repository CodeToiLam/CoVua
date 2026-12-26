import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  autoInjectKatanaTags,
  buildTypewriterTimeline,
  decorateOfflineDialogue,
  getFacetBlipProfile,
  parseDialogueTags,
  stripDialogueTags,
} from './shiroDialogueTags';
import {
  applyRelationalInteractionDelta,
  createDefaultRelationship,
  detectSignatureGambitTag,
  EPISODIC_MAX_LRU,
  formatGambitLoreBlock,
  recordGameRelationship,
} from './shiroRelationalMemory';

describe('Katana ZERO Dialogue Tags & Stripper', () => {
  it('strips all kinetic tags cleanly so public chat never leaks brackets', () => {
    const raw = '[shake]No way![/shake] [pause] [wave]Free juicer~[/wave] [glitch]Mate in 3.[/glitch]';
    const clean = stripDialogueTags(raw);
    assert.equal(clean, 'No way! Free juicer~ Mate in 3.');
    assert.equal(/\[\/?(?:shake|wave|glitch|pause)\]/i.test(clean), false);
  });

  it('parses balanced, nested, and malformed/unclosed tags safely', () => {
    const segs = parseDialogueTags('[shake]Whoa![/shake] [pause] [wave]Nice try');
    assert.equal(segs[0].effect, 'shake');
    assert.equal(segs[0].text, 'Whoa!');
    assert.equal(segs[1].effect, 'none');
    assert.equal(segs[2].effect, 'pause');
    assert.equal(segs.some((s) => s.effect === 'wave' && s.text.includes('Nice try')), true);
  });

  it('inserts 220ms pause delay on [pause] and ellipsis in typewriter timeline', () => {
    const chars = buildTypewriterTimeline('Wait... [pause] go!', 16, 220);
    const hasPause = chars.some((c) => c.delayMs >= 220);
    assert.equal(hasPause, true);
  });

  it('provides distinct WebAudio blip profiles per facet', () => {
    const tr = getFacetBlipProfile('TRICKSTER');
    const cp = getFacetBlipProfile('COLD_PRODIGY');
    const yb = getFacetBlipProfile('YANDERE_BERSERK');
    const sl = getFacetBlipProfile('SLEEPY_DEREDERE');
    assert.ok(tr.freqHz > cp.freqHz);
    assert.ok(yb.durationMs <= 25 && sl.durationMs <= 25);
  });

  it('decorates offline lines cleanly with kinetic tags', () => {
    const intr = decorateOfflineDialogue("Stop cutting me off.", 'TRICKSTER', 'interrupt');
    assert.ok(intr.includes('[shake]'));
    assert.ok(intr.includes('[pause]'));
  });

  it('sanitizes partial streaming brackets and unknown local-AI tags without leaking markup', () => {
    const streamMid = parseDialogueTags('Hold on [sha', true);
    assert.equal(streamMid.map((s) => s.text).join(''), 'Hold on ');

    const hallucinated = stripDialogueTags('[smirk]Nice blunder [color=#f00]there[/color] [wave]buddy~[/wave]');
    assert.equal(hallucinated, 'Nice blunder there buddy~');

    const runaway = parseDialogueTags('[shake]This is way too long to violently shake every single letter across the whole box.[/shake]');
    assert.ok(runaway[0].effect === 'shake' && runaway[0].text.length <= 36);
    assert.ok(runaway.length >= 2 && runaway[1].effect === 'none');

    const unclosedRunaway = parseDialogueTags('[shake]Whoa wait a minute, why did this unclosed shake tag keep running forever across the entire chat bubble!');
    assert.ok(unclosedRunaway[0].effect === 'shake' && unclosedRunaway[0].text.length <= 36);
    assert.ok(unclosedRunaway.length >= 2 && unclosedRunaway[1].effect === 'none');

    const longPartial = parseDialogueTags('Check out this move [unclosed_super_long_hallucinated_tag_from_local_llm', true);
    assert.equal(longPartial.map((s) => s.text).join(''), 'Check out this move ');
  });

  it('autoInjectKatanaTags highlights plain-text moves/hype while preserving existing tags', () => {
    const plain = 'Sharp Qxf7+ blunder on the board!';
    const styled = autoInjectKatanaTags(plain, 'TRICKSTER', { eventKind: 'blunder' });
    assert.ok(styled.includes('[shake]') || styled.includes('[accent]'));
    assert.equal(stripDialogueTags(styled), plain);

    const already = '[wave]Easy tempo~[/wave]';
    assert.equal(autoInjectKatanaTags(already, 'TRICKSTER'), already);

    const calm = 'Holding the center steadily right now.';
    const calmStyled = autoInjectKatanaTags(calm, 'COLD_PRODIGY');
    assert.equal(calmStyled, calm);
    assert.equal(/\[(?:slow|pause|wave|shake|glitch)\]/i.test(calmStyled), false);

    const calmMove = 'Developing Nf3 keeps things flexible.';
    const calmMoveStyled = autoInjectKatanaTags(calmMove, 'TRICKSTER');
    assert.equal(calmMoveStyled, 'Developing [accent]Nf3[/accent] keeps things flexible.');
  });

  it('supports [fast], [slow], [whisper], [accent] and punctuation pacing', () => {
    const fastChars = buildTypewriterTimeline('[fast]run[/fast][slow]Wait, now.[/slow]', 20, 220);
    assert.ok(fastChars[0].delayMs < 20);
    assert.ok(fastChars.some((c) => c.delayMs >= 35));
    assert.ok(fastChars.some((c) => c.ch === ',' && c.delayMs >= 80));

    const tone = parseDialogueTags('[whisper]psst[/whisper] [accent]mate[/accent]');
    assert.equal(tone[0].effect, 'whisper');
    assert.equal(tone[2].effect, 'accent');
  });
});

describe('Signature Gambits Bond Memory (LRU 80) & Interrupt Penalty', () => {
  it('enforces EPISODIC_MAX_LRU === 80', () => {
    assert.equal(EPISODIC_MAX_LRU, 80);
  });

  it('detects all 4 signature gambits cleanly', () => {
    assert.equal(detectSignatureGambitTag("King's Gambit Accepted"), 'kings_gambit');
    assert.equal(detectSignatureGambitTag('Smith-Morra Gambit'), 'smith_morra');
    assert.equal(detectSignatureGambitTag('Stafford Gambit'), 'stafford');
    assert.equal(detectSignatureGambitTag('Budapest Fajarowicz'), 'budapest');
    assert.equal(detectSignatureGambitTag('London System'), '');
  });

  it('tracks accept/decline and W-L inside gambitHistory and formats [GAMBIT_LORE]', () => {
    let rel = createDefaultRelationship('local_player');
    rel = recordGameRelationship(rel, {
      outcome: 'player_loss',
      openingTag: 'Stafford Gambit',
      gambitPlayed: true,
      gambitAccepted: true,
      nowMs: 1000,
    });
    rel = recordGameRelationship(rel, {
      outcome: 'player_win',
      openingTag: 'Stafford Gambit',
      gambitPlayed: true,
      gambitAccepted: false,
      nowMs: 2000,
    });
    assert.equal(rel.gambitHistory.stafford.seen, 2);
    assert.equal(rel.gambitHistory.stafford.accepted, 1);
    assert.equal(rel.gambitHistory.stafford.declined, 1);
    assert.equal(rel.gambitHistory.stafford.wins, 1);
    assert.equal(rel.gambitHistory.stafford.losses, 1);

    const lore = formatGambitLoreBlock(rel, 'stafford', null);
    assert.ok(lore.includes('[BOND]'));
    assert.ok(lore.includes('[GAMBIT_LORE]'));
    assert.ok(lore.includes('A1/D1'));
  });

  it('applies -1 affinity on interrupt event', () => {
    const res = applyRelationalInteractionDelta(10, 50, 'interrupt');
    assert.equal(res.affinity, 9);
    assert.equal(res.respect, 50);
  });
});
