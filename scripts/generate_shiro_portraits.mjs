import fs from 'node:fs';
import path from 'node:path';
import { createAvatar } from '@dicebear/core';
import * as lorelei from '@dicebear/lorelei';

const OUT_DIR = path.resolve('public/assets/shiro_portraits');
fs.mkdirSync(OUT_DIR, { recursive: true });

// Locked base identity for Kurogane Shiro across all 4 facets & 3 states
const BASE_OPTIONS = {
  seed: 'kurogane-shiro-v1',
  head: ['variant02'],
  hair: ['variant42'],
  nose: ['variant03'],
  earringsProbability: 0,
  frecklesProbability: 0,
  glassesProbability: 0,
  beardProbability: 0,
  hairAccessoriesProbability: 0,
  skinColor: ['f5e6df'],
  eyesColor: ['1f2937'],
  eyebrowsColor: ['2c3242'],
  hairColor: ['dce3f0'],
  mouthColor: ['9f3a52'],
  backgroundType: ['solid'],
};

// 4 curated persona presets x 3 states (idle, talk, blink) = 12 crisp artist portraits
const FACET_PRESETS = {
  trickster: {
    backgroundColor: ['1e2230'],
    idle: { eyes: ['variant09'], eyebrows: ['variant07'], mouth: ['happy04'] },
    talk: { eyes: ['variant09'], eyebrows: ['variant07'], mouth: ['happy13'] },
    blink: { eyes: ['variant19'], eyebrows: ['variant07'], mouth: ['happy04'] },
  },
  cold_prodigy: {
    backgroundColor: ['161c28'],
    idle: { eyes: ['variant11'], eyebrows: ['variant02'], mouth: ['happy01'] },
    talk: { eyes: ['variant11'], eyebrows: ['variant02'], mouth: ['happy02'] },
    blink: { eyes: ['variant19'], eyebrows: ['variant02'], mouth: ['happy01'] },
  },
  yandere_berserk: {
    backgroundColor: ['24161b'],
    idle: { eyes: ['variant20'], eyebrows: ['variant11'], mouth: ['happy16'] },
    talk: { eyes: ['variant20'], eyebrows: ['variant11'], mouth: ['sad07'] },
    blink: { eyes: ['variant19'], eyebrows: ['variant11'], mouth: ['happy16'] },
  },
  sleepy_deredere: {
    backgroundColor: ['1b1f29'],
    idle: { eyes: ['variant15'], eyebrows: ['variant04'], mouth: ['happy02'] },
    talk: { eyes: ['variant15'], eyebrows: ['variant04'], mouth: ['happy08'] },
    blink: { eyes: ['variant19'], eyebrows: ['variant04'], mouth: ['happy02'] },
  },
};

const manifest = {};
let count = 0;

for (const [facetKey, preset] of Object.entries(FACET_PRESETS)) {
  manifest[facetKey] = {};
  for (const stateKey of ['idle', 'talk', 'blink']) {
    const stateOpts = preset[stateKey];
    const avatar = createAvatar(lorelei, {
      ...BASE_OPTIONS,
      backgroundColor: preset.backgroundColor,
      eyes: stateOpts.eyes,
      eyebrows: stateOpts.eyebrows,
      mouth: stateOpts.mouth,
      size: 512,
    });
    const svg = avatar.toString();
    const filename = `${facetKey}_${stateKey}.svg`;
    fs.writeFileSync(path.join(OUT_DIR, filename), svg, 'utf8');
    manifest[facetKey][stateKey] = `/assets/shiro_portraits/${filename}`;
    count += 1;
  }
}

fs.writeFileSync(
  path.join(OUT_DIR, 'manifest.json'),
  JSON.stringify(
    {
      generator: '@dicebear/lorelei',
      seed: BASE_OPTIONS.seed,
      portraits: manifest,
    },
    null,
    2
  ),
  'utf8'
);

console.log(`Generated ${count} artist portraits in ${OUT_DIR}`);
