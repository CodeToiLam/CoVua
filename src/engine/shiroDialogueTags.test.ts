import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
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
