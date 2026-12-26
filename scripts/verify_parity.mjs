import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

// 1) Parse TS <-> Python constants from disk
const tsBrain = fs.readFileSync('src/engine/brainSoulArm.ts', 'utf8');
const tsTalk = fs.readFileSync('src/engine/shiroTalkEngine.ts', 'utf8');
const tsAgency = fs.readFileSync('src/engine/shiroAgency.ts', 'utf8');
const tsNeural = fs.readFileSync('src/engine/shiroNeuralCore.ts', 'utf8');
const tsFacets = fs.readFileSync('src/engine/shiroFacetsPlan.ts', 'utf8');
const tsMimicry = fs.readFileSync('src/engine/humanMimicry.ts', 'utf8');
const tsAvatar = fs.readFileSync('src/engine/shiroAvatarDirector.ts', 'utf8');
const tsComm = fs.readFileSync('src/engine/shiroCommentaryDirector.ts', 'utf8');
const tsFairPlay = fs.readFileSync('src/engine/fairPlayMonitor.ts', 'utf8');
const pyBrain = fs.readFileSync('human_logic.py', 'utf8');
const pyNim = fs.readFileSync('shiro_nim_client.py', 'utf8');
const pyBridge = fs.readFileSync('local_upgrade_bridge.py', 'utf8');
const pyMain = fs.readFileSync('chess_assistant.py', 'utf8');
const pyNeural = fs.readFileSync('shiro_neural_core.py', 'utf8');
const pyFacets = fs.readFileSync('shiro_facets_plan.py', 'utf8');
const pyLichess = fs.readFileSync('shiro_lichess_gate.py', 'utf8');
const pyAvatar = fs.readFileSync('shiro_avatar_director.py', 'utf8');
const pyComm = fs.readFileSync('shiro_commentary_director.py', 'utf8');
const pyFairPlay = fs.readFileSync('fair_play_monitor.py', 'utf8');
const buildBat = fs.readFileSync('build.bat', 'utf8');

function assertMatch(label, reTs, srcTs, rePy, srcPy, transformTs = (x) => x, transformPy = (x) => x) {
  const mTs = srcTs.match(reTs);
  const mPy = srcPy.match(rePy);
  if (!mTs) throw new Error(`[PARITY] Missing TS constant for ${label}`);
  if (!mPy) throw new Error(`[PARITY] Missing Python constant for ${label}`);
  const vTs = transformTs(mTs[1]);
  const vPy = transformPy(mPy[1]);
  if (String(vTs) !== String(vPy)) {
    throw new Error(`[PARITY] Mismatch for ${label}: TS=${vTs} vs PY=${vPy}`);
  }
  console.log(`  OK  ${label}: ${vTs}`);
}

console.log('Checking TS <-> Python constant parity...');
assertMatch(
  'SHIRO_MODEL',
  /export const SHIRO_MODEL = '([^']+)'/,
  tsTalk,
  /^SHIRO_MODEL = "([^"]+)"/m,
  pyNim
);
assertMatch(
  'HARD_TIMEOUT (sec)',
  /export const SHIRO_HARD_TIMEOUT_MS = (\d+)/,
  tsTalk,
  /^HARD_TIMEOUT_SEC = ([\d.]+)/m,
  pyNim,
  (ms) => Number(ms) / 1000,
  (s) => Number(s)
);
assertMatch(
  'SWEET_TRAP_MIN_MAIA_PROB',
  /export const SWEET_TRAP_MIN_MAIA_PROB = ([\d.]+)/,
  tsTalk,
  /^SWEET_TRAP_MIN_MAIA_PROB = ([\d.]+)/m,
  pyNim,
  Number,
  Number
);
assertMatch(
  'SWEET_TRAP_MIN_EVAL_DROP',
  /export const SWEET_TRAP_MIN_EVAL_DROP = ([\d.]+)/,
  tsTalk,
  /^SWEET_TRAP_MIN_EVAL_DROP = ([\d.]+)/m,
  pyNim,
  Number,
  Number
);
assertMatch(
  'MEMORY_CLEAR_RETENTION',
  /export const MEMORY_CLEAR_RETENTION = ([\d.]+)/,
  tsTalk,
  /^MEMORY_CLEAR_RETENTION = ([\d.]+)/m,
  pyNim,
  Number,
  Number
);
assertMatch(
  'MEMORY_FADING_MIN_RETENTION',
  /export const MEMORY_FADING_MIN_RETENTION = ([\d.]+)/,
  tsTalk,
  /^MEMORY_FADING_MIN_RETENTION = ([\d.]+)/m,
  pyNim,
  Number,
  Number
);
assertMatch(
  'EXPLOIT_BIAS_MAX_CAP',
  /export const EXPLOIT_BIAS_MAX_CAP = ([\d.]+)/,
  tsBrain,
  /^EXPLOIT_BIAS_MAX_CAP = ([\d.]+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch(
  'GAMBIT_POUT_LOSS_THRESHOLD',
  /export const GAMBIT_POUT_LOSS_THRESHOLD = (\d+)/,
  tsBrain,
  /^GAMBIT_POUT_LOSS_THRESHOLD = (\d+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch(
  'HUMAN_TOUCH_INTERRUPT_PX',
  /export const HUMAN_TOUCH_INTERRUPT_PX = (\d+)/,
  tsBrain,
  /HUMAN_TOUCH_INTERRUPT_PX\s*=\s*(\d+(?:\.\d+)?)/,
  pyBridge,
  Number,
  Number
);
assertMatch(
  'FAILSAFE_CORNER_PX',
  /export const FAILSAFE_CORNER_PX = (\d+)/,
  tsBrain,
  /FAILSAFE_CORNER_PX\s*=\s*(\d+)/,
  pyBridge,
  Number,
  Number
);
assertMatch(
  'MAX_VISION_MISMATCH',
  /export const MAX_VISION_MISMATCH = (\d+)/,
  tsBrain,
  /MAX_VISION_MISMATCH\s*=\s*(\d+)/,
  pyBridge,
  Number,
  Number
);
assertMatch(
  'SHIRO_FLAVOR_MAX_EVAL_GAP',
  /export const SHIRO_FLAVOR_MAX_EVAL_GAP = ([\d.]+)/,
  tsAgency,
  /^SHIRO_FLAVOR_MAX_EVAL_GAP = ([\d.]+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch(
  'SHIRO_FLAVOR_MAX_EP_LOSS',
  /export const SHIRO_FLAVOR_MAX_EP_LOSS = ([\d.]+)/,
  tsAgency,
  /^SHIRO_FLAVOR_MAX_EP_LOSS = ([\d.]+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch(
  'SHIRO_TEMPO_MIN_MULT',
  /export const SHIRO_TEMPO_MIN_MULT = ([\d.]+)/,
  tsAgency,
  /^SHIRO_TEMPO_MIN_MULT = ([\d.]+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch(
  'SHIRO_TEMPO_MAX_MULT',
  /export const SHIRO_TEMPO_MAX_MULT = ([\d.]+)/,
  tsAgency,
  /^SHIRO_TEMPO_MAX_MULT = ([\d.]+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch(
  'SHIRO_TEMPO_MAX_WAIT_SEC',
  /export const SHIRO_TEMPO_MAX_WAIT_SEC = ([\d.]+)/,
  tsAgency,
  /^SHIRO_TEMPO_MAX_WAIT_SEC = ([\d.]+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch(
  'SHIRO_TEMPO_MIN_CLOCK_BULLET_SEC',
  /export const SHIRO_TEMPO_MIN_CLOCK_BULLET_SEC = ([\d.]+)/,
  tsAgency,
  /^SHIRO_TEMPO_MIN_CLOCK_BULLET_SEC = ([\d.]+)/m,
  pyBrain,
  Number,
  Number
);
assertMatch('NEURAL_ODE_UNFOLDS', /export const ODE_UNFOLDS = (\d+)/, tsNeural, /^ODE_UNFOLDS = (\d+)/m, pyNeural, Number, Number);
assertMatch('NEURAL_REFRACTORY_STEPS', /export const REFRACTORY_STEPS = (\d+)/, tsNeural, /^REFRACTORY_STEPS = (\d+)/m, pyNeural, Number, Number);
assertMatch('NEURAL_OJA_LR', /export const OJA_LR = ([\d.]+)/, tsNeural, /^OJA_LR = ([\d.]+)/m, pyNeural, Number, Number);
assertMatch('NEURAL_OJA_WEIGHT_DECAY', /export const OJA_WEIGHT_DECAY = ([\d.]+)/, tsNeural, /^OJA_WEIGHT_DECAY = ([\d.]+)/m, pyNeural, Number, Number);
assertMatch('NEURAL_WEIGHT_CLIP', /export const WEIGHT_CLIP = ([\d.]+)/, tsNeural, /^WEIGHT_CLIP = ([\d.]+)/m, pyNeural, Number, Number);

assertMatch('DEFAULT_CHAT_LANGUAGE', /export const DEFAULT_SHIRO_CHAT_LANGUAGE: ShiroChatLanguage = '([^']+)'/, tsTalk, /^DEFAULT_CHAT_LANGUAGE = "([^"]+)"/m, pyNim);
assertMatch('DEFAULT_VOICE_ENABLED', /export const DEFAULT_VOICE_ENABLED = (true|false)/, tsTalk, /^DEFAULT_VOICE_ENABLED = (True|False)/m, pyNim, (v) => v.toLowerCase(), (v) => v.toLowerCase());
assertMatch('MAX_PLAN_PLY', /export const MAX_PLAN_PLY = (\d+)/, tsFacets, /^MAX_PLAN_PLY = (\d+)/m, pyFacets, Number, Number);
assertMatch('FACET_HYSTERESIS_MOVES', /export const FACET_HYSTERESIS_MOVES = (\d+)/, tsFacets, /^FACET_HYSTERESIS_MOVES = (\d+)/m, pyFacets, Number, Number);
assertMatch('PLAN_DISRUPTED_PAUSE_MIN_S', /export const PLAN_DISRUPTED_PAUSE_MIN_S = ([\d.]+)/, tsFacets, /^PLAN_DISRUPTED_PAUSE_MIN_S = ([\d.]+)/m, pyFacets, Number, Number);
assertMatch('PLAN_DISRUPTED_PAUSE_MAX_S', /export const PLAN_DISRUPTED_PAUSE_MAX_S = ([\d.]+)/, tsFacets, /^PLAN_DISRUPTED_PAUSE_MAX_S = ([\d.]+)/m, pyFacets, Number, Number);
assertMatch('OPPORTUNITY_BLUNDER_EVAL_JUMP', /export const OPPORTUNITY_BLUNDER_EVAL_JUMP = ([\d.]+)/, tsFacets, /^OPPORTUNITY_BLUNDER_EVAL_JUMP = ([\d.]+)/m, pyFacets, Number, Number);
assertMatch('PLAN_SAFE_EVAL_TOL', /export const PLAN_SAFE_EVAL_TOL = ([\d.]+)/, tsFacets, /^PLAN_SAFE_EVAL_TOL = ([\d.]+)/m, pyFacets, Number, Number);
assertMatch('LATE_NIGHT_START_HOUR', /export const LATE_NIGHT_START_HOUR = (\d+)/, tsFacets, /^LATE_NIGHT_START_HOUR = (\d+)/m, pyFacets, Number, Number);
assertMatch('LATE_NIGHT_END_HOUR', /export const LATE_NIGHT_END_HOUR = (\d+)/, tsFacets, /^LATE_NIGHT_END_HOUR = (\d+)/m, pyFacets, Number, Number);
assertMatch('SINGLE_TURN_TOKEN_CEILING', /export const SINGLE_TURN_TOKEN_CEILING = (\d+)/, tsFacets, /^SINGLE_TURN_TOKEN_CEILING = (\d+)/m, pyFacets, Number, Number);
assertMatch('BOND_GRUDGE_AFFINITY', /export const BOND_GRUDGE_AFFINITY = (-?\d+)/, tsFacets, /^BOND_GRUDGE_AFFINITY = (-?\d+)/m, pyFacets, Number, Number);
assertMatch('BOND_RIVAL_DERE_AFFINITY', /export const BOND_RIVAL_DERE_AFFINITY = (\d+)/, tsFacets, /^BOND_RIVAL_DERE_AFFINITY = (\d+)/m, pyFacets, Number, Number);
assertMatch('BOND_RIVAL_DERE_RESPECT', /export const BOND_RIVAL_DERE_RESPECT = (\d+)/, tsFacets, /^BOND_RIVAL_DERE_RESPECT = (\d+)/m, pyFacets, Number, Number);
assertMatch('EPISODIC_MAX_LRU', /export const EPISODIC_MAX_LRU = (\d+)/, tsFacets, /^EPISODIC_MAX_LRU = (\d+)/m, pyFacets, Number, Number);
assertMatch('EPISODIC_SUMMARY_MAX_WORDS', /export const EPISODIC_SUMMARY_MAX_WORDS = (\d+)/, tsFacets, /^EPISODIC_SUMMARY_MAX_WORDS = (\d+)/m, pyFacets, Number, Number);
assertMatch('HABITS_MAX_COUNT', /export const HABITS_MAX_COUNT = (\d+)/, tsFacets, /^HABITS_MAX_COUNT = (\d+)/m, pyFacets, Number, Number);
assertMatch('THINK_CLOCK_SNAP_MIN_MS', /export const THINK_CLOCK_SNAP_MIN_MS = (\d+)/, tsMimicry, /^THINK_CLOCK_SNAP_MIN_MS = (\d+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_SNAP_MAX_MS', /export const THINK_CLOCK_SNAP_MAX_MS = (\d+)/, tsMimicry, /^THINK_CLOCK_SNAP_MAX_MS = (\d+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_TIME_SCRAMBLE_MS', /export const THINK_CLOCK_TIME_SCRAMBLE_MS = (\d+)/, tsMimicry, /^THINK_CLOCK_TIME_SCRAMBLE_MS = (\d+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_FIRST_MOVE_MAX_MS', /export const THINK_CLOCK_FIRST_MOVE_MAX_MS = (\d+)/, tsMimicry, /^THINK_CLOCK_FIRST_MOVE_MAX_MS = (\d+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_SAFETY_RESERVE_MS', /export const THINK_CLOCK_SAFETY_RESERVE_MS = (\d+)/, tsMimicry, /^THINK_CLOCK_SAFETY_RESERVE_MS = (\d+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_YANDERE_MULT', /export const THINK_CLOCK_YANDERE_MULT = ([\d.]+)/, tsMimicry, /^THINK_CLOCK_YANDERE_MULT = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_COLD_PRODIGY_MULT', /export const THINK_CLOCK_COLD_PRODIGY_MULT = ([\d.]+)/, tsMimicry, /^THINK_CLOCK_COLD_PRODIGY_MULT = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_KALADIN_FLAT_THRESHOLD', /export const THINK_CLOCK_KALADIN_FLAT_THRESHOLD = ([\d.]+)/, tsMimicry, /^THINK_CLOCK_KALADIN_FLAT_THRESHOLD = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD', /export const THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD = ([\d.]+)/, tsMimicry, /^THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_KALADIN_SIGMA_BOOST_MAX', /export const THINK_CLOCK_KALADIN_SIGMA_BOOST_MAX = ([\d.]+)/, tsMimicry, /^THINK_CLOCK_KALADIN_SIGMA_BOOST_MAX = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('THINK_CLOCK_KALADIN_JITTER_MS_MAX', /export const THINK_CLOCK_KALADIN_JITTER_MS_MAX = (\d+)/, tsMimicry, /^THINK_CLOCK_KALADIN_JITTER_MS_MAX = (\d+)/m, pyBrain, Number, Number);
assertMatch('WEAKNESS_EVAL_DROP_MIN_CP', /export const WEAKNESS_EVAL_DROP_MIN_CP = (\d+)/, tsMimicry, /^WEAKNESS_EVAL_DROP_MIN_CP = (\d+)/m, pyBrain, Number, Number);
assertMatch('WEAKNESS_PUZZLES_MAX_LRU', /export const WEAKNESS_PUZZLES_MAX_LRU = (\d+)/, tsMimicry, /^WEAKNESS_PUZZLES_MAX_LRU = (\d+)/m, pyBrain, Number, Number);
assertMatch('AVATAR_TALK_HOLD_MS', /export const AVATAR_TALK_HOLD_MS = (\d+)/, tsAvatar, /^AVATAR_TALK_HOLD_MS = (\d+)/m, pyAvatar, Number, Number);
assertMatch('AVATAR_BLINK_MIN_MS', /export const AVATAR_BLINK_MIN_MS = (\d+)/, tsAvatar, /^AVATAR_BLINK_MIN_MS = (\d+)/m, pyAvatar, Number, Number);
assertMatch('AVATAR_BLINK_MAX_MS', /export const AVATAR_BLINK_MAX_MS = (\d+)/, tsAvatar, /^AVATAR_BLINK_MAX_MS = (\d+)/m, pyAvatar, Number, Number);
assertMatch('AVATAR_BLINK_DURATION_MS', /export const AVATAR_BLINK_DURATION_MS = (\d+)/, tsAvatar, /^AVATAR_BLINK_DURATION_MS = (\d+)/m, pyAvatar, Number, Number);
assertMatch('AVATAR_CLIP_COUNT', /export const AVATAR_CLIP_COUNT = (\d+)/, tsAvatar, /^AVATAR_CLIP_COUNT = (\d+)/m, pyAvatar, Number, Number);
assertMatch('DIALOGUE_SCHEMA_VERSION', /export const DIALOGUE_SCHEMA_VERSION = '([^']+)'/, tsComm, /^DIALOGUE_SCHEMA_VERSION = "([^"]+)"/m, pyComm);
assertMatch('SILENCE_QUIET_EVAL_DELTA_CP', /export const SILENCE_QUIET_EVAL_DELTA_CP = (\d+)/, tsComm, /^SILENCE_QUIET_EVAL_DELTA_CP = (\d+)/m, pyComm, Number, Number);
assertMatch('SILENCE_COOLDOWN_MIN_PLY', /export const SILENCE_COOLDOWN_MIN_PLY = (\d+)/, tsComm, /^SILENCE_COOLDOWN_MIN_PLY = (\d+)/m, pyComm, Number, Number);
assertMatch('SILENCE_COOLDOWN_MAX_PLY', /export const SILENCE_COOLDOWN_MAX_PLY = (\d+)/, tsComm, /^SILENCE_COOLDOWN_MAX_PLY = (\d+)/m, pyComm, Number, Number);
assertMatch('OVERDRIVE_MAX_PER_GAME', /export const OVERDRIVE_MAX_PER_GAME = (\d+)/, tsComm, /^OVERDRIVE_MAX_PER_GAME = (\d+)/m, pyComm, Number, Number);

// 2) Verify Unified Cognitive Loop & Guardrail markers
for (const [label, src, markers] of [
  ['shiro_nim_client.py', pyNim, ['_NimKeepAliveClient', 'enable_thinking', 'reasoning_effort', 'milestone_tag', 'estimate_payload_tokens', 'SHIRO_SYSTEM_PROMPT_EN', 'OFFLINE_FALLBACK_EN', 'if_line', 'bond_memory_line', 'weakness_motif_tag', 'best_fix_move']],
  ['human_logic.py', pyBrain, ['compute_opponent_exploit_bias', 'update_adaptive_gambit_weight', 'build_milestone_tag', 'classify_muscle_memory', 'muscle_memory_snap', 'select_shiro_flavor_move', 'compute_shiro_tempo_override', 'ShiroNeuralCore', 'neural_tag_vi', 'mulberry32', 'compute_human_think_clock_v46', 'TacticalMotifClassifier']],
  ['local_upgrade_bridge.py', pyBridge, ['muscle_memory_snap', 'memory_double_take', 'DEFAULT_AUTO_PLAY_ON_BOOT', 'cursor_tremor_mult']],
  ['shiro_neural_core.py', pyNeural, ['step_liquid_ode', 'step_lif_spiking', 'apply_oja_plasticity', 'apply_sleep_consolidation', 'neural_tag_en']],
  ['shiro_facets_plan.py', pyFacets, ['FacetController', 'build_greedy_short_plan', 'evaluate_plan_continuity', 'sanitize_facet_text', 'translate_if_line_en', 'COLD_PRODIGY', 'OPPORTUNITY_OVERRIDE', 'ensure_relational_schema_v4', 'ensure_relational_schema_v5', 'weakness_puzzles', 'weakness_profile_json', 'format_bond_memory_block']],
  ['shiro_avatar_director.py', pyAvatar, ['ShiroAvatarDirector', 'compute_blink_interval_ms', 'resolve_reaction_clip_id', 'idle_trickster.webp', 'react_yandere_jumpscare.webp', 'react_defeat_glitch.webp']],
  ['shiro_lichess_gate.py', pyLichess, ['ShiroLichessGate', 'ShiroLichessHomemade', 'LichessChatRateLimiter', 'sanitize_lichess_chat', 'upgrade_bot_account', 'run_uci_loop', 'LICHESS_BOT_TOKEN', 'ShiroBot/1.0', 'mirror_callback', 'filter_online_bots', 'matchmaker_tick']],
  ['chess_assistant.py', pyMain, ['SCHEMA_VERSION = 5', 'PRAGMA journal_mode=WAL', 'PRAGMA user_version', 'opponent_weakness_profile', 'gambit_branch_stats', 'milestone_tag', 'neural_state', 'consolidate_sleep_memory', 'btn_chat_lang_tab', 'chat_language', 'voice_enabled', 'lbl_shiro_facet', 'move_history_uci', 'active_plan', 'btn_lichess_gate_tab', 'btn_open_lichess', 'lichess_gate_enabled', 'on_toggle_lichess_gate', 'update_lichess_spectator', 'detect_king_resign_or_flag_ex', 'detect_game_over_overlay', 'player_relationships', 'episodic_memories', 'weakness_puzzles', 'weakness_profile_json', 'btn_grudge_puzzle', 'ShiroAvatarWidget', 'CacheMode.CacheAll', 'setWindowTitle("Shiro")']],
  ['build.bat', buildBat, ['qwebp.dll', 'shiro_avatar_director', 'fair_play_monitor', 'public\\assets\\shiro_clips']],
]) {
  for (const mk of markers) {
    if (!src.includes(mk)) {
      throw new Error(`[PARITY] Missing marker "${mk}" in ${label}`);
    }
  }
  console.log(`  OK  ${label} markers (${markers.length})`);
}

// 2.5) Live Python <-> TypeScript numerical parity for 24-neuron Hybrid Liquid-Spiking Micro-Circuit
console.log('Checking live Python <-> TypeScript ShiroNeuralCore numerical parity...');
const seq = [
  { deltaEval: 1.5, secsLeft: 120, sweetTrapScore: 1, rewardPulse: 0.5, dt: 1.4 },
  { deltaEval: -2.4, secsLeft: 20, provokePulse: 1.0, oppTempoScore: 0.85, dt: 4.5 },
  { deltaEval: -3.2, secsLeft: 10, provokePulse: 1.0, oppTempoScore: 0.9, dt: 18.0 },
  { deltaEval: 2.8, secsLeft: 90, memoryHitRetention: 0.8, rewardPulse: 1.0, dt: 0.8 },
  { deltaEval: 0.2, secsLeft: 60, boredomScore: 0.7, oppTempoScore: 0.3, dt: 35.0 },
];
const pyBinEarly = process.platform === 'win32' ? 'python' : 'python3';
const pyOut = execFileSync(pyBinEarly, ['-c', `
import json, shiro_neural_core as snc
seq = json.loads(${JSON.stringify(JSON.stringify(seq))})
core = snc.ShiroNeuralCore()
out = []
t = 100.0
for step in seq:
    t += step["dt"]
    s = snc.build_sensory_vector(
        delta_eval=step.get("deltaEval", 0.0),
        secs_left=step.get("secsLeft", 180.0),
        memory_hit_retention=step.get("memoryHitRetention", 0.0),
        sweet_trap_score=step.get("sweetTrapScore", 0.0),
        reward_pulse=step.get("rewardPulse", 0.0),
        provoke_pulse=step.get("provokePulse", 0.0),
        boredom_score=step.get("boredomScore", 0.0),
        opp_tempo_score=step.get("oppTempoScore", 0.5),
    )
    out.append(core.step(s, dt_seconds=step["dt"], clamp_dt=True, now_ts=t))
print(json.dumps(out))
`], { encoding: 'utf8' });
const _ncTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-nc-'));
let tsOut;
try {
  const ncUrl = pathToFileURL(path.resolve('src/engine/shiroNeuralCore.ts')).href;
  const ncScriptPath = path.join(_ncTmpDir, '_nc.mjs');
  fs.writeFileSync(ncScriptPath, `
import { ShiroNeuralCore, buildSensoryVector } from ${JSON.stringify(ncUrl)};
const seq = ${JSON.stringify(seq)};
const core = new ShiroNeuralCore();
const out = [];
let t = 100.0;
for (const step of seq) {
  t += step.dt;
  const s = buildSensoryVector({ ...step, oppTempoScore: step.oppTempoScore ?? 0.5 });
  out.push(core.step(s, step.dt, true, t));
}
console.log(JSON.stringify(out));
`, 'utf8');
  const _tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  tsOut = fs.existsSync(_tsxCli)
    ? execFileSync(process.execPath, [_tsxCli, ncScriptPath], { encoding: 'utf8' })
    : execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['--yes', 'tsx', ncScriptPath], { encoding: 'utf8', shell: process.platform === 'win32' });
} finally {
  fs.rmSync(_ncTmpDir, { recursive: true, force: true });
}
const pyArr = JSON.parse(pyOut);
const tsArr = JSON.parse(tsOut);
let maxErr = 0;
for (let i = 0; i < seq.length; i++) {
  for (const [pk, tk] of [['dopamine', 'dopamine'], ['cortisol', 'cortisol'], ['adrenaline', 'adrenaline']]) {
    const err = Math.abs(pyArr[i][pk] - tsArr[i][tk]);
    maxErr = Math.max(maxErr, err);
    if (err > 1e-3) throw new Error(`[PARITY] Step ${i} ${pk} mismatch: PY=${pyArr[i][pk]} TS=${tsArr[i][tk]}`);
  }
  for (let j = 0; j < 12; j++) {
    const err = Math.abs(pyArr[i].liquid[j] - tsArr[i].liquid[j]);
    maxErr = Math.max(maxErr, err);
    if (err > 1e-3) throw new Error(`[PARITY] Step ${i} liquid[${j}] mismatch: PY=${pyArr[i].liquid[j]} TS=${tsArr[i].liquid[j]}`);
  }
  for (let k = 0; k < 4; k++) {
    const err = Math.abs(pyArr[i].motor_u[k] - tsArr[i].motorU[k]);
    maxErr = Math.max(maxErr, err);
    if (err > 1e-3) throw new Error(`[PARITY] Step ${i} motor_u[${k}] mismatch: PY=${pyArr[i].motor_u[k]} TS=${tsArr[i].motorU[k]}`);
  }
}
console.log(`  OK  Python <-> TS 24-neuron ODE/LIF numerical parity (maxErr=${maxErr.toExponential(2)})`);

// 2.6) Live Python <-> TypeScript numerical parity for HumanThinkClock v4.6
console.log('Checking live Python <-> TypeScript HumanThinkClock v4.6 parity...');
const clockCases = [
  { fen: 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1', ply: 1, remainingMs: 600000, incrementMs: 0, phase: 'opening', facet: 'TRICKSTER', maiaProbsTop5: [0.35, 0.25, 0.2, 0.12, 0.08], evalGapCp: 20 },
  { fen: 'r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3', ply: 5, remainingMs: 300000, incrementMs: 2000, inGambitBook: true, phase: 'opening', facet: 'TRICKSTER' },
  { fen: 'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7', ply: 14, remainingMs: 180000, incrementMs: 0, phase: 'middlegame', facet: 'COLD_PRODIGY', maiaProbsTop5: [0.23, 0.21, 0.2, 0.19, 0.17], multiPvEvalsCp: [35, 18, 12, 8, 2] },
  { fen: 'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7', ply: 22, remainingMs: 11000, incrementMs: 0, phase: 'middlegame', facet: 'YANDERE_BERSERK', tilt: 8 },
  { fen: '4r1k1/5ppp/8/8/8/8/5PPP/4R1K1 w - - 0 30', ply: 60, remainingMs: 90000, incrementMs: 3000, phase: 'endgame', facet: 'SLEEPY_DEREDERE', fatigue: 7, isQuietPosition: true },
  { fen: 'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7', ply: 18, remainingMs: 140000, incrementMs: 2000, phase: 'middlegame', facet: 'TRICKSTER', maiaProbsTop5: [0.32, 0.25, 0.20, 0.13, 0.10], kaladinFlatTimingScore: 0.82, kaladinCadenceClusterRatio: 0.78 },
  { fen: 'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7', ply: 24, remainingMs: 11000, incrementMs: 0, phase: 'middlegame', facet: 'YANDERE_BERSERK', tilt: 8, kaladinFlatTimingScore: 0.95, kaladinCadenceClusterRatio: 0.95 },
];
const pyClockOut = execFileSync(pyBinEarly, ['-c', `
import ast, json, math, sys
try:
    import human_logic as hl
    fn = hl.compute_human_think_clock_v46
except ModuleNotFoundError:
    with open("human_logic.py", "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src, filename="human_logic.py")
    keep_names = {
        "_clamp",
        "THINK_CLOCK_DEFAULT_REMAINING_MS", "THINK_CLOCK_DEFAULT_INCREMENT_MS",
        "THINK_CLOCK_SNAP_MIN_MS", "THINK_CLOCK_SNAP_MAX_MS",
        "THINK_CLOCK_RECAPTURE_PROB_MIN", "THINK_CLOCK_RECAPTURE_PLY_MIN",
        "THINK_CLOCK_FIRST_MOVE_MIN_MS", "THINK_CLOCK_FIRST_MOVE_MAX_MS",
        "THINK_CLOCK_OPENING_MIN_MS", "THINK_CLOCK_OPENING_MAX_MS",
        "THINK_CLOCK_OPENING_PLY_MAX", "THINK_CLOCK_NORMAL_MIN_MS",
        "THINK_CLOCK_NORMAL_MAX_MS", "THINK_CLOCK_DEEP_TANK_MIN_MS",
        "THINK_CLOCK_DEEP_TANK_MAX_MS", "THINK_CLOCK_NORMAL_CLOCK_MIN_MS",
        "THINK_CLOCK_DEEP_TANK_ENTROPY_MIN",
        "THINK_CLOCK_DEEP_TANK_EVAL_GAP_MAX_CP", "THINK_CLOCK_DEEP_TANK_MULT_MIN",
        "THINK_CLOCK_DEEP_TANK_MULT_MAX", "THINK_CLOCK_BASE_MIN_MS",
        "THINK_CLOCK_BASE_MAX_MS", "THINK_CLOCK_BASE_DIVISOR",
        "THINK_CLOCK_INC_WEIGHT", "THINK_CLOCK_TIME_SCRAMBLE_MS",
        "THINK_CLOCK_TIME_SCRAMBLE_CAP_MS", "THINK_CLOCK_TIME_SCRAMBLE_FRAC",
        "THINK_CLOCK_SAFETY_RESERVE_MS",
        "THINK_CLOCK_IDLE_CHATTER_MIN_MS", "THINK_CLOCK_DAYDREAM_PROB",
        "THINK_CLOCK_DAYDREAM_MIN_MS", "THINK_CLOCK_DAYDREAM_MAX_MS",
        "THINK_CLOCK_YANDERE_MULT", "THINK_CLOCK_TRICKSTER_TRAP_MULT",
        "THINK_CLOCK_COLD_PRODIGY_MULT", "THINK_CLOCK_COLD_PRODIGY_SIGMA",
        "THINK_CLOCK_DEFAULT_SIGMA", "THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN",
        "THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MAX", "THINK_CLOCK_SCRAMBLE_TEMP_BUMP_MAX",
        "THINK_CLOCK_KALADIN_FLAT_THRESHOLD", "THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD",
        "THINK_CLOCK_KALADIN_SIGMA_BOOST_MAX", "THINK_CLOCK_KALADIN_JITTER_MS_MAX",
        "_u32", "_imul32", "normalize_fen_for_seed", "compute_clock_bucket",
        "hash_seed_uint32", "mulberry32", "box_muller_normal",
        "compute_normalized_entropy", "compute_human_think_clock_v46",
    }
    body = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in keep_names:
            body.append(node)
        elif isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id in keep_names for t in node.targets):
                body.append(node)
    ns = {"math": math}
    exec(compile(ast.Module(body=body, type_ignores=[]), "human_logic.py", "exec"), ns)
    fn = ns["compute_human_think_clock_v46"]
cases = json.loads(${JSON.stringify(JSON.stringify(clockCases))})
out = []
for c in cases:
    out.append(fn(
        fen=c["fen"],
        ply=c["ply"],
        remaining_ms=c["remainingMs"],
        increment_ms=c.get("incrementMs", 0),
        in_gambit_book=c.get("inGambitBook", False),
        maia_probs_top5=c.get("maiaProbsTop5"),
        multipv_evals_cp=c.get("multiPvEvalsCp"),
        eval_gap_cp=c.get("evalGapCp"),
        phase=c.get("phase", "middlegame"),
        facet=c.get("facet", "TRICKSTER"),
        tilt=c.get("tilt", 0),
        fatigue=c.get("fatigue", 0),
        is_quiet_position=c.get("isQuietPosition", False),
        kaladin_flat_timing_score=c.get("kaladinFlatTimingScore", 0.0),
        kaladin_cadence_cluster_ratio=c.get("kaladinCadenceClusterRatio", 0.0),
    ))
print(json.dumps(out))
`], { encoding: 'utf8' });
const _clkTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-clk-'));
let tsClockOut;
try {
  const hmUrl = pathToFileURL(path.resolve('src/engine/humanMimicry.ts')).href;
  const clkScriptPath = path.join(_clkTmpDir, '_clk.mjs');
  fs.writeFileSync(clkScriptPath, `
import { computeHumanThinkClockV46 } from ${JSON.stringify(hmUrl)};
const cases = ${JSON.stringify(clockCases)};
console.log(JSON.stringify(cases.map((c) => computeHumanThinkClockV46(c))));
`, 'utf8');
  const _tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  tsClockOut = fs.existsSync(_tsxCli)
    ? execFileSync(process.execPath, [_tsxCli, clkScriptPath], { encoding: 'utf8' })
    : execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['--yes', 'tsx', clkScriptPath], { encoding: 'utf8', shell: process.platform === 'win32' });
} finally {
  fs.rmSync(_clkTmpDir, { recursive: true, force: true });
}
const pyClkArr = JSON.parse(pyClockOut);
const tsClkArr = JSON.parse(tsClockOut);
let maxClkErr = 0;
for (let i = 0; i < clockCases.length; i++) {
  if (pyClkArr[i].seed_uint32 !== tsClkArr[i].seedUint32) {
    throw new Error(`[PARITY] Clock case ${i} seed mismatch: PY=${pyClkArr[i].seed_uint32} TS=${tsClkArr[i].seedUint32}`);
  }
  if (pyClkArr[i].mode !== tsClkArr[i].mode) {
    throw new Error(`[PARITY] Clock case ${i} mode mismatch: PY=${pyClkArr[i].mode} TS=${tsClkArr[i].mode}`);
  }
  const msErr = Math.abs(pyClkArr[i].think_time_ms - tsClkArr[i].thinkTimeMs);
  maxClkErr = Math.max(maxClkErr, msErr);
  if (msErr > 0) {
    throw new Error(`[PARITY] Clock case ${i} think_time_ms mismatch: PY=${pyClkArr[i].think_time_ms} TS=${tsClkArr[i].thinkTimeMs}`);
  }
}
console.log(`  OK  Python <-> TS HumanThinkClock v4.6 parity (maxErr=${maxClkErr.toExponential(2)})`);

// 2.7) Live Python <-> TypeScript parity for ShiroAvatarDirector
console.log('Checking live Python <-> TypeScript ShiroAvatarDirector parity...');
const pyAvOut = execFileSync(pyBinEarly, ['-c', `
import json, shiro_avatar_director as sad
d = sad.ShiroAvatarDirector("TRICKSTER")
snaps = []
snaps.append(d.step(0).__dict__)
d.set_talking(True, 100)
snaps.append(d.step(150, 0.8).__dict__)
d.set_talking(False, 200)
snaps.append(d.step(350, 0.3).__dict__)
snaps.append(d.step(450, 0.0).__dict__)
d.trigger_reaction("react_yandere_jumpscare", 500)
snaps.append(d.step(700, 0.0).__dict__)
d.set_facet("COLD_PRODIGY", 2000)
snaps.append(d.step(2000, 0.0).__dict__)
blinks = [sad.compute_blink_interval_ms(i * 97) for i in range(1, 15)]
sticker_cases = [
    {"facet": "SLEEPY_DEREDERE"},
    {"facet": "SLEEPY_DEREDERE", "is_blinking": True},
    {"facet": "TRICKSTER", "is_thinking": True},
    {"facet": "TRICKSTER"},
    {"facet": "TRICKSTER", "is_talking": True},
    {"facet": "TRICKSTER", "mood": "shocked"},
    {"facet": "TRICKSTER", "is_talking": True, "text": "Wait, really?"},
    {"facet": "TRICKSTER", "is_talking": True, "text": "[HESITATE] Hmm"},
    {"facet": "SLEEPY_DEREDERE", "is_talking": True},
    {"facet": "YANDERE_BERSERK"},
    {"facet": "TRICKSTER", "active_reaction": "react_defeat_glitch"},
    {"facet": "COLD_PRODIGY"},
    {"facet": "TRICKSTER", "active_reaction": "react_gambit_brilliant"},
    {"facet": "TRICKSTER", "mood": "impressed"},
]
stickers = [sad.resolve_expression_sticker(**c) for c in sticker_cases]
print(json.dumps({"clips": list(sad.ALL_AVATAR_CLIP_FILENAMES), "stickerMap": sad.SHIRO_STICKER_FILENAMES, "stickers": stickers, "snaps": snaps, "blinks": blinks}))
`], { encoding: 'utf8' });
const _avTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-av-'));
let tsAvOut;
try {
  const avUrl = pathToFileURL(path.resolve('src/engine/shiroAvatarDirector.ts')).href;
  const avScriptPath = path.join(_avTmpDir, '_av.mjs');
  fs.writeFileSync(avScriptPath, `
import { ALL_AVATAR_CLIP_FILENAMES, SHIRO_STICKER_FILENAMES, computeBlinkIntervalMs, resolveExpressionSticker, ShiroAvatarDirector } from ${JSON.stringify(avUrl)};
const d = new ShiroAvatarDirector('TRICKSTER');
const snaps = [];
snaps.push(d.step(0));
d.setTalking(true, 100);
snaps.push(d.step(150, 0.8));
d.setTalking(false, 200);
snaps.push(d.step(350, 0.3));
snaps.push(d.step(450, 0.0));
d.triggerReaction('react_yandere_jumpscare', 500);
snaps.push(d.step(700, 0.0));
d.setFacet('COLD_PRODIGY', 2000);
snaps.push(d.step(2000, 0.0));
const blinks = Array.from({ length: 14 }, (_, idx) => computeBlinkIntervalMs((idx + 1) * 97));
const stickerCases = [
  { facet: 'SLEEPY_DEREDERE' },
  { facet: 'SLEEPY_DEREDERE', isBlinking: true },
  { facet: 'TRICKSTER', isThinking: true },
  { facet: 'TRICKSTER' },
  { facet: 'TRICKSTER', isTalking: true },
  { facet: 'TRICKSTER', mood: 'shocked' },
  { facet: 'TRICKSTER', isTalking: true, text: 'Wait, really?' },
  { facet: 'TRICKSTER', isTalking: true, text: '[HESITATE] Hmm' },
  { facet: 'SLEEPY_DEREDERE', isTalking: true },
  { facet: 'YANDERE_BERSERK' },
  { facet: 'TRICKSTER', activeReaction: 'react_defeat_glitch' },
  { facet: 'COLD_PRODIGY' },
  { facet: 'TRICKSTER', activeReaction: 'react_gambit_brilliant' },
  { facet: 'TRICKSTER', mood: 'impressed' },
];
const stickers = stickerCases.map((c) => resolveExpressionSticker(c));
console.log(JSON.stringify({ clips: [...ALL_AVATAR_CLIP_FILENAMES], stickerMap: SHIRO_STICKER_FILENAMES, stickers, snaps, blinks }));
`, 'utf8');
  const _tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  tsAvOut = fs.existsSync(_tsxCli)
    ? execFileSync(process.execPath, [_tsxCli, avScriptPath], { encoding: 'utf8' })
    : execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['--yes', 'tsx', avScriptPath], { encoding: 'utf8', shell: process.platform === 'win32' });
} finally {
  fs.rmSync(_avTmpDir, { recursive: true, force: true });
}
const pyAv = JSON.parse(pyAvOut);
const tsAv = JSON.parse(tsAvOut);
if (JSON.stringify(pyAv.clips) !== JSON.stringify(tsAv.clips)) {
  throw new Error('[PARITY] ShiroAvatarDirector clip list mismatch!');
}
if (JSON.stringify(pyAv.stickerMap) !== JSON.stringify(tsAv.stickerMap)) {
  throw new Error('[PARITY] ShiroAvatarDirector sticker map mismatch!');
}
if (JSON.stringify(pyAv.stickers) !== JSON.stringify(tsAv.stickers)) {
  throw new Error(`[PARITY] ShiroAvatarDirector sticker resolution mismatch:\nPY=${JSON.stringify(pyAv.stickers)}\nTS=${JSON.stringify(tsAv.stickers)}`);
}
for (const fn of Object.values(tsAv.stickerMap)) {
  const full = path.resolve('public/assets/shiro_stickers', String(fn));
  if (!fs.existsSync(full)) {
    throw new Error(`[PARITY] Missing sticker PNG on disk: ${full}`);
  }
}
let maxAvErr = 0;
for (let i = 0; i < pyAv.blinks.length; i++) {
  maxAvErr = Math.max(maxAvErr, Math.abs(pyAv.blinks[i] - tsAv.blinks[i]));
}
for (let i = 0; i < pyAv.snaps.length; i++) {
  if (pyAv.snaps[i].clip_id !== tsAv.snaps[i].clipId || pyAv.snaps[i].tier !== tsAv.snaps[i].tier || pyAv.snaps[i].mouth_shape !== tsAv.snaps[i].mouthShape) {
    throw new Error(`[PARITY] ShiroAvatarDirector snap ${i} mismatch: PY=${JSON.stringify(pyAv.snaps[i])} TS=${JSON.stringify(tsAv.snaps[i])}`);
  }
}
if (maxAvErr > 0) throw new Error(`[PARITY] Blink interval mismatch maxErr=${maxAvErr}`);
console.log(`  OK  Python <-> TS ShiroAvatarDirector parity (14 clips, 12 stickers, maxErr=${maxAvErr.toExponential(2)})`);

// 2.9) Live Python <-> TypeScript ShiroCommentaryDirector v4.7 parity
console.log('Checking live Python <-> TypeScript ShiroCommentaryDirector v4.7 parity...');
const pyCommOut = execFileSync(
  process.platform === 'win32' ? 'python' : 'python3',
  [
    '-c',
    `import json, shiro_commentary_director as cd
d = cd.ShiroCommentaryDirector()
rng = lambda: 0.25
seq = [
    {"ply": 2, "eval_delta_cp": 10, "facet": "TRICKSTER", "lang": "vi"},
    {"ply": 3, "eval_delta_cp": 15, "facet": "TRICKSTER", "lang": "vi"},
    {"ply": 4, "eval_delta_cp": 20, "facet": "TRICKSTER", "lang": "vi"},
    {"ply": 5, "eval_drop_cp": 180, "facet": "COLD_PRODIGY", "lang": "vi"},
    {"ply": 6, "is_sacrifice": True, "facet": "YANDERE_BERSERK", "lang": "vi"},
    {"ply": 7, "is_forced_mate": True, "facet": "TRICKSTER", "lang": "en"},
    {"ply": 8, "is_hung_queen": True, "facet": "TRICKSTER", "lang": "vi"},
]
out = []
for s in seq:
    res = d.decide(**s, rng_fn=rng)
    out.append({
        "shouldSpeak": res.should_speak,
        "tier": res.tier,
        "situation": res.situation,
        "facet": res.facet,
        "text": res.text,
        "reason": res.reason,
        "avatarReaction": res.avatar_reaction,
        "cooldownRemaining": res.cooldown_remaining,
        "overdriveCount": res.overdrive_count,
    })
print(json.dumps({"totalLines": len(cd.list_all_bank_lines_v47()), "seq": out}, ensure_ascii=False))`,
  ],
  { encoding: 'utf8' }
);
const _commTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-comm-'));
let tsCommOut = '';
try {
  const commUrl = pathToFileURL(path.resolve('src/engine/shiroCommentaryDirector.ts')).href;
  const commScript = `
    import { ShiroCommentaryDirector, listAllBankLinesV47 } from ${JSON.stringify(commUrl)};
    const d = new ShiroCommentaryDirector();
    const rng = () => 0.25;
    const seq = [
      { ply: 2, evalDeltaCp: 10, facet: 'TRICKSTER', lang: 'vi' },
      { ply: 3, evalDeltaCp: 15, facet: 'TRICKSTER', lang: 'vi' },
      { ply: 4, evalDeltaCp: 20, facet: 'TRICKSTER', lang: 'vi' },
      { ply: 5, evalDropCp: 180, facet: 'COLD_PRODIGY', lang: 'vi' },
      { ply: 6, isSacrifice: true, facet: 'YANDERE_BERSERK', lang: 'vi' },
      { ply: 7, isForcedMate: true, facet: 'TRICKSTER', lang: 'en' },
      { ply: 8, isHungQueen: true, facet: 'TRICKSTER', lang: 'vi' },
    ];
    const out = seq.map((s) => d.decide({ ...s, rng }));
    console.log(JSON.stringify({ totalLines: listAllBankLinesV47().length, seq: out }));
  `;
  const commPath = path.join(_commTmpDir, '_comm.mjs');
  fs.writeFileSync(commPath, commScript, 'utf8');
  const tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  tsCommOut = fs.existsSync(tsxCli)
    ? execFileSync(process.execPath, [tsxCli, commPath], { encoding: 'utf8' })
    : execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['--yes', 'tsx', commPath], { encoding: 'utf8', shell: process.platform === 'win32' });
} finally {
  fs.rmSync(_commTmpDir, { recursive: true, force: true });
}
const pyCommJson = JSON.parse(pyCommOut);
const tsCommJson = JSON.parse(tsCommOut);
if (pyCommJson.totalLines !== tsCommJson.totalLines) {
  throw new Error(`[PARITY] Commentary bank line count mismatch: PY=${pyCommJson.totalLines} TS=${tsCommJson.totalLines}`);
}
let maxCommErr = 0;
for (let i = 0; i < pyCommJson.seq.length; i++) {
  const a = pyCommJson.seq[i];
  const b = tsCommJson.seq[i];
  maxCommErr = Math.max(maxCommErr, Math.abs(a.cooldownRemaining - b.cooldownRemaining), Math.abs(a.overdriveCount - b.overdriveCount));
  if (a.shouldSpeak !== b.shouldSpeak || a.tier !== b.tier || a.situation !== b.situation || a.facet !== b.facet || a.text !== b.text || a.reason !== b.reason || a.avatarReaction !== b.avatarReaction) {
    throw new Error(`[PARITY] ShiroCommentaryDirector step ${i} mismatch:\nPY=${JSON.stringify(a)}\nTS=${JSON.stringify(b)}`);
  }
}
if (maxCommErr > 0) throw new Error(`[PARITY] Commentary cooldown/count error maxErr=${maxCommErr}`);
console.log(`  OK  Python <-> TS ShiroCommentaryDirector v4.7 parity (${pyCommJson.totalLines} lines, maxErr=${maxCommErr.toExponential(2)})`);

// 2.10) Shiro Human Calibration v4.8 constant + live Python <-> TypeScript parity
console.log('Checking Shiro Human Calibration v4.8 constant & live Python <-> TS parity...');
assertMatch('MAIA_CALIB_VERSION', /export const MAIA_CALIB_VERSION = '([^']+)'/, tsMimicry, /^MAIA_CALIB_VERSION = "([^"]+)"/m, pyBrain);
assertMatch('MAIA_MIN_HISTORY_PLIES', /export const MAIA_MIN_HISTORY_PLIES = (\d+)/, tsMimicry, /^MAIA_MIN_HISTORY_PLIES = (\d+)/m, pyBrain, Number, Number);
assertMatch('MAIA_MIN_MULTIPV', /export const MAIA_MIN_MULTIPV = (\d+)/, tsMimicry, /^MAIA_MIN_MULTIPV = (\d+)/m, pyBrain, Number, Number);
assertMatch('MAIA_BASE_TEMP', /export const MAIA_BASE_TEMP = ([\d.]+)/, tsMimicry, /^MAIA_BASE_TEMP = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('MAIA_COMPLEX_TEMP_MIN', /export const MAIA_COMPLEX_TEMP_MIN = ([\d.]+)/, tsMimicry, /^MAIA_COMPLEX_TEMP_MIN = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('MAIA_COMPLEX_TEMP_MAX', /export const MAIA_COMPLEX_TEMP_MAX = ([\d.]+)/, tsMimicry, /^MAIA_COMPLEX_TEMP_MAX = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('MAIA_TOP_P', /export const MAIA_TOP_P = ([\d.]+)/, tsMimicry, /^MAIA_TOP_P = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('WP_CP_SCALE', /export const WP_CP_SCALE = ([\d.]+)/, tsMimicry, /^WP_CP_SCALE = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('WP_NATURAL_MISTAKE_MIN', /export const WP_NATURAL_MISTAKE_MIN = ([\d.]+)/, tsMimicry, /^WP_NATURAL_MISTAKE_MIN = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('WP_NATURAL_MISTAKE_MAX', /export const WP_NATURAL_MISTAKE_MAX = ([\d.]+)/, tsMimicry, /^WP_NATURAL_MISTAKE_MAX = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('WP_HARD_VETO_LOSS', /export const WP_HARD_VETO_LOSS = ([\d.]+)/, tsMimicry, /^WP_HARD_VETO_LOSS = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('WP_HARD_VETO_MAIA_PROB', /export const WP_HARD_VETO_MAIA_PROB = ([\d.]+)/, tsMimicry, /^WP_HARD_VETO_MAIA_PROB = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('WP_NATURAL_MAIA_PROB', /export const WP_NATURAL_MAIA_PROB = ([\d.]+)/, tsMimicry, /^WP_NATURAL_MAIA_PROB = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('HORIZON_BLIND_EVAL_GAP_CP', /export const HORIZON_BLIND_EVAL_GAP_CP = (\d+)/, tsMimicry, /^HORIZON_BLIND_EVAL_GAP_CP = (\d+)/m, pyBrain, Number, Number);
assertMatch('HORIZON_BLIND_MAIA_P1_MAX', /export const HORIZON_BLIND_MAIA_P1_MAX = ([\d.]+)/, tsMimicry, /^HORIZON_BLIND_MAIA_P1_MAX = ([\d.]+)/m, pyBrain, Number, Number);
assertMatch('GAME_FORM_ELO_STD', /export const GAME_FORM_ELO_STD = (\d+)/, tsMimicry, /^GAME_FORM_ELO_STD = (\d+)/m, pyBrain, Number, Number);
assertMatch('GAME_FORM_ELO_MIN', /export const GAME_FORM_ELO_MIN = (-?\d+)/, tsMimicry, /^GAME_FORM_ELO_MIN = (-?\d+)/m, pyBrain, Number, Number);
assertMatch('GAME_FORM_ELO_MAX', /export const GAME_FORM_ELO_MAX = (\d+)/, tsMimicry, /^GAME_FORM_ELO_MAX = (\d+)/m, pyBrain, Number, Number);

const pyCalibOut = execFileSync(pyBinEarly, ['-c', `
import ast, json, math, re
with open("human_logic.py", "r", encoding="utf-8") as f:
    tree = ast.parse(f.read(), filename="human_logic.py")
keep = {
    "_clamp", "_u32", "_imul32", "mulberry32", "box_muller_normal",
    "MAIA_CALIB_VERSION", "MAIA_MIN_HISTORY_PLIES", "MAIA_MIN_MULTIPV",
    "MAIA_BASE_TEMP", "MAIA_COMPLEX_TEMP_MIN", "MAIA_COMPLEX_TEMP_MAX",
    "MAIA_TOP_P", "WP_CP_SCALE", "WP_NATURAL_MISTAKE_MIN", "WP_NATURAL_MISTAKE_MAX",
    "WP_HARD_VETO_LOSS", "WP_HARD_VETO_MAIA_PROB", "WP_NATURAL_MAIA_PROB",
    "HORIZON_BLIND_EVAL_GAP_CP", "HORIZON_BLIND_MAIA_P1_MAX",
    "GAME_FORM_ELO_STD", "GAME_FORM_ELO_MIN", "GAME_FORM_ELO_MAX",
    "_fnv1a_uint32", "cp_to_win_prob", "compute_wp_loss",
    "compute_effective_maia_elo", "_is_valid_uci_move_token", "build_uci_history_position_cmd",
    "create_game_session_profile", "compute_calibrated_maia_temp",
    "evaluate_stockfish_veto_v48", "should_apply_horizon_blindness",
    "select_calibrated_move_v48", "run_human_likeness_benchmark_v48",
}
body = []
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in keep:
        body.append(node)
    elif isinstance(node, ast.Assign):
        if any(isinstance(t, ast.Name) and t.id in keep for t in node.targets):
            body.append(node)
ns = {"math": math, "re": re}
exec(compile(ast.Module(body=body, type_ignores=[]), "human_logic.py", "exec"), ns)
out = {
    "wps": [ns["cp_to_win_prob"](c) for c in (-550, -120, 0, 120, 550)],
    "wpLosses": [ns["compute_wp_loss"](550, 430), ns["compute_wp_loss"](0, -120), ns["compute_wp_loss"](-50, 100)],
    "elos": [ns["compute_effective_maia_elo"](e, 0) for e in (1200, 1600, 1900, 2000, 2200, 2400)],
    "cmds": [
        ns["build_uci_history_position_cmd"]("startpos", ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6"]),
        ns["build_uci_history_position_cmd"]("8/8/4k3/8/8/4K3/4P3/8 w - - 0 1", ["e3d4", "e6d6"]),
    ],
    "profiles": [ns["create_game_session_profile"](f"shiro-g-{i}", 2000) for i in range(1, 6)],
    "temps": [
        ns["compute_calibrated_maia_temp"](2000, 0.50, 180.0, 180.0, "NORMAL_HUMAN", 0.0, 16, 0.0, 0.0),
        ns["compute_calibrated_maia_temp"](2000, 0.85, 180.0, 180.0, "NORMAL_HUMAN", 3.0, 58, 300.0, -120.0),
        ns["compute_calibrated_maia_temp"](2000, 0.78, 18.0, 180.0, "SLOPPY_FATIGUED", 5.0, 40, -50.0, 0.0),
        ns["compute_calibrated_maia_temp"](2000, 0.45, 180.0, 180.0, "SHARP_FOCUS", 0.0, 12, 0.0, 110.0),
    ],
    "vetos": [
        ns["evaluate_stockfish_veto_v48"](0, -120, 0.14, False),
        ns["evaluate_stockfish_veto_v48"](0, -600, 0.01, False),
        ns["evaluate_stockfish_veto_v48"](0, -600, 0.01, True),
        ns["evaluate_stockfish_veto_v48"](550, 430, 0.10, False),
    ],
    "hb": [
        ns["should_apply_horizon_blindness"](180, 0, 0.08, 2000, 0.10),
        ns["should_apply_horizon_blindness"](180, 0, 0.25, 2000, 0.10),
    ],
    "bench": ns["run_human_likeness_benchmark_v48"](20, 2000, 20),
}
print(json.dumps(out))
`], { encoding: 'utf8' });

const _calibTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-calib-'));
let tsCalibOut = '';
try {
  const hmUrl = pathToFileURL(path.resolve('src/engine/humanMimicry.ts')).href;
  const calibScript = `
    import {
      cpToWinProb, computeWpLoss, computeEffectiveMaiaElo,
      buildUciHistoryPositionCmd, createGameSessionProfile,
      computeCalibratedMaiaTemp, evaluateStockfishVetoV48,
      shouldApplyHorizonBlindness, runHumanLikenessBenchmarkV48,
    } from ${JSON.stringify(hmUrl)};
    console.log(JSON.stringify({
      wps: [-550, -120, 0, 120, 550].map(cpToWinProb),
      wpLosses: [computeWpLoss(550, 430), computeWpLoss(0, -120), computeWpLoss(-50, 100)],
      elos: [1200, 1600, 1900, 2000, 2200, 2400].map((e) => computeEffectiveMaiaElo(e, 0)),
      cmds: [
        buildUciHistoryPositionCmd('startpos', ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5', 'a7a6', 'b5a4', 'g8f6']),
        buildUciHistoryPositionCmd('8/8/4k3/8/8/4K3/4P3/8 w - - 0 1', ['e3d4', 'e6d6']),
      ],
      profiles: [1, 2, 3, 4, 5].map((i) => createGameSessionProfile('shiro-g-' + i, 2000)),
      temps: [
        computeCalibratedMaiaTemp({ targetElo: 2000, normalizedEntropy: 0.50, secsLeft: 180, totalSecs: 180, focusDrift: 'NORMAL_HUMAN', tilt: 0, ply: 16, myCp: 0, formEloOffset: 0 }),
        computeCalibratedMaiaTemp({ targetElo: 2000, normalizedEntropy: 0.85, secsLeft: 180, totalSecs: 180, focusDrift: 'NORMAL_HUMAN', tilt: 3, ply: 58, myCp: 300, formEloOffset: -120 }),
        computeCalibratedMaiaTemp({ targetElo: 2000, normalizedEntropy: 0.78, secsLeft: 18, totalSecs: 180, focusDrift: 'SLOPPY_FATIGUED', tilt: 5, ply: 40, myCp: -50, formEloOffset: 0 }),
        computeCalibratedMaiaTemp({ targetElo: 2000, normalizedEntropy: 0.45, secsLeft: 180, totalSecs: 180, focusDrift: 'SHARP_FOCUS', tilt: 0, ply: 12, myCp: 0, formEloOffset: 110 }),
      ],
      vetos: [
        evaluateStockfishVetoV48(0, -120, 0.14, false),
        evaluateStockfishVetoV48(0, -600, 0.01, false),
        evaluateStockfishVetoV48(0, -600, 0.01, true),
        evaluateStockfishVetoV48(550, 430, 0.10, false),
      ],
      hb: [
        shouldApplyHorizonBlindness(180, 0, 0.08, 2000, 0.10),
        shouldApplyHorizonBlindness(180, 0, 0.25, 2000, 0.10),
      ],
      bench: runHumanLikenessBenchmarkV48({ numGames: 20, targetElo: 2000, movesPerGame: 20 }),
    }));
  `;
  const calibPath = path.join(_calibTmpDir, '_calib.mjs');
  fs.writeFileSync(calibPath, calibScript, 'utf8');
  const _tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  tsCalibOut = fs.existsSync(_tsxCli)
    ? execFileSync(process.execPath, [_tsxCli, calibPath], { encoding: 'utf8' })
    : execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['--yes', 'tsx', calibPath], { encoding: 'utf8', shell: process.platform === 'win32' });
} finally {
  fs.rmSync(_calibTmpDir, { recursive: true, force: true });
}
const pyCal = JSON.parse(pyCalibOut);
const tsCal = JSON.parse(tsCalibOut);
let maxCalibErr = 0;
for (let i = 0; i < pyCal.wps.length; i++) maxCalibErr = Math.max(maxCalibErr, Math.abs(pyCal.wps[i] - tsCal.wps[i]));
for (let i = 0; i < pyCal.wpLosses.length; i++) maxCalibErr = Math.max(maxCalibErr, Math.abs(pyCal.wpLosses[i] - tsCal.wpLosses[i]));
for (let i = 0; i < pyCal.elos.length; i++) maxCalibErr = Math.max(maxCalibErr, Math.abs(pyCal.elos[i] - tsCal.elos[i]));
for (let i = 0; i < pyCal.temps.length; i++) maxCalibErr = Math.max(maxCalibErr, Math.abs(pyCal.temps[i] - tsCal.temps[i]));
for (let i = 0; i < pyCal.cmds.length; i++) {
  if (pyCal.cmds[i] !== tsCal.cmds[i]) throw new Error(`[PARITY] UCI history cmd ${i} mismatch: PY=${pyCal.cmds[i]} TS=${tsCal.cmds[i]}`);
}
for (let i = 0; i < pyCal.profiles.length; i++) {
  const a = pyCal.profiles[i], b = tsCal.profiles[i];
  if (a.seed_uint32 !== b.seedUint32 || a.form_elo_offset !== b.formEloOffset || a.focus_drift !== b.focusDrift || a.effective_maia_elo !== b.effectiveMaiaElo) {
    throw new Error(`[PARITY] GameSessionProfile ${i} mismatch: PY=${JSON.stringify(a)} TS=${JSON.stringify(b)}`);
  }
}
for (let i = 0; i < pyCal.vetos.length; i++) {
  const a = pyCal.vetos[i], b = tsCal.vetos[i];
  maxCalibErr = Math.max(maxCalibErr, Math.abs(a.wp_loss - b.wpLoss));
  if (a.decision !== b.decision || a.vetoed !== b.vetoed) throw new Error(`[PARITY] Veto ${i} mismatch: PY=${JSON.stringify(a)} TS=${JSON.stringify(b)}`);
}
for (let i = 0; i < pyCal.hb.length; i++) {
  const a = pyCal.hb[i], b = tsCal.hb[i];
  maxCalibErr = Math.max(maxCalibErr, Math.abs(a.miss_prob - b.missProb));
  if (a.triggered !== b.triggered) throw new Error(`[PARITY] HorizonBlindness ${i} mismatch: PY=${JSON.stringify(a)} TS=${JSON.stringify(b)}`);
}
maxCalibErr = Math.max(
  maxCalibErr,
  Math.abs(pyCal.bench.top1_pct - tsCal.bench.top1Pct),
  Math.abs(pyCal.bench.top2_pct - tsCal.bench.top2Pct),
  Math.abs(pyCal.bench.top3_pct - tsCal.bench.top3Pct),
  Math.abs(pyCal.bench.avg_acpl_pawns - tsCal.bench.avgAcplPawns),
  Math.abs(pyCal.bench.consistency_std - tsCal.bench.consistencyStd),
  Math.abs(pyCal.bench.mean_game_accuracy - tsCal.bench.meanGameAccuracy),
);
for (let i = 0; i < pyCal.bench.game_accuracies.length; i++) {
  maxCalibErr = Math.max(maxCalibErr, Math.abs(pyCal.bench.game_accuracies[i] - tsCal.bench.gameAccuracies[i]));
}
if (maxCalibErr > 0) {
  throw new Error(`[PARITY] Shiro Human Calibration v4.8 mismatch maxErr=${maxCalibErr.toExponential(2)}`);
}
console.log(
  `  OK  Python <-> TS Shiro Human Calibration v4.8 parity (Top1=${tsCal.bench.top1Pct.toFixed(1)}% Top2=${tsCal.bench.top2Pct.toFixed(1)}% ACPL=${tsCal.bench.avgAcplPawns.toFixed(3)} std=${tsCal.bench.consistencyStd.toFixed(2)}, maxErr=${maxCalibErr.toExponential(2)})`
);

// 2.11) FairPlayMonitor (Irwin + Kaladin) constants & live Python <-> TS numerical parity
console.log('Checking FairPlayMonitor (Irwin + Kaladin) constant & live Python <-> TS parity...');
for (const [label, reTs, rePy] of [
  ['FP_MIN_SAMPLES_FOR_VERDICT', /export const MIN_SAMPLES_FOR_VERDICT = (\d+)/, /^MIN_SAMPLES_FOR_VERDICT = (\d+)/m],
  ['FP_FULL_CONFIDENCE_SAMPLES', /export const FULL_CONFIDENCE_SAMPLES = (\d+)/, /^FULL_CONFIDENCE_SAMPLES = (\d+)/m],
  ['FP_MAX_CPL_CLAMP', /export const MAX_CPL_CLAMP = (\d+)/, /^MAX_CPL_CLAMP = (\d+)/m],
  ['FP_IRWIN_BIAS', /export const IRWIN_BIAS = (-?[\d.]+)/, /^IRWIN_BIAS = (-?[\d.]+)/m],
  ['FP_IRWIN_W_TOP1', /export const IRWIN_W_TOP1 = ([\d.]+)/, /^IRWIN_W_TOP1 = ([\d.]+)/m],
  ['FP_IRWIN_W_TOP3', /export const IRWIN_W_TOP3 = ([\d.]+)/, /^IRWIN_W_TOP3 = ([\d.]+)/m],
  ['FP_IRWIN_W_ACPL', /export const IRWIN_W_ACPL = ([\d.]+)/, /^IRWIN_W_ACPL = ([\d.]+)/m],
  ['FP_IRWIN_W_ZERO_LOSS', /export const IRWIN_W_ZERO_LOSS = ([\d.]+)/, /^IRWIN_W_ZERO_LOSS = ([\d.]+)/m],
  ['FP_IRWIN_W_CRITICAL', /export const IRWIN_W_CRITICAL = ([\d.]+)/, /^IRWIN_W_CRITICAL = ([\d.]+)/m],
  ['FP_IRWIN_W_STREAK', /export const IRWIN_W_STREAK = ([\d.]+)/, /^IRWIN_W_STREAK = ([\d.]+)/m],
  ['FP_IRWIN_W_LOW_CLOCK', /export const IRWIN_W_LOW_CLOCK = ([\d.]+)/, /^IRWIN_W_LOW_CLOCK = ([\d.]+)/m],
  ['FP_KALADIN_BIAS', /export const KALADIN_BIAS = (-?[\d.]+)/, /^KALADIN_BIAS = (-?[\d.]+)/m],
  ['FP_KALADIN_W_FLAT', /export const KALADIN_W_FLAT = ([\d.]+)/, /^KALADIN_W_FLAT = ([\d.]+)/m],
  ['FP_KALADIN_W_CADENCE', /export const KALADIN_W_CADENCE = ([\d.]+)/, /^KALADIN_W_CADENCE = ([\d.]+)/m],
  ['FP_KALADIN_W_ENTROPY', /export const KALADIN_W_ENTROPY = ([\d.]+)/, /^KALADIN_W_ENTROPY = ([\d.]+)/m],
  ['FP_KALADIN_W_SHIFT', /export const KALADIN_W_SHIFT = ([\d.]+)/, /^KALADIN_W_SHIFT = ([\d.]+)/m],
  ['FP_FUSION_IRWIN_WEIGHT', /export const FUSION_IRWIN_WEIGHT = ([\d.]+)/, /^FUSION_IRWIN_WEIGHT = ([\d.]+)/m],
  ['FP_FUSION_KALADIN_WEIGHT', /export const FUSION_KALADIN_WEIGHT = ([\d.]+)/, /^FUSION_KALADIN_WEIGHT = ([\d.]+)/m],
  ['FP_FUSION_KALADIN_WEIGHT_MAX', /export const FUSION_KALADIN_WEIGHT_MAX = ([\d.]+)/, /^FUSION_KALADIN_WEIGHT_MAX = ([\d.]+)/m],
  ['FP_KALADIN_GATE_LOW', /export const KALADIN_GATE_LOW = (\d+)/, /^KALADIN_GATE_LOW = (\d+)/m],
  ['FP_KALADIN_GATE_HIGH', /export const KALADIN_GATE_HIGH = (\d+)/, /^KALADIN_GATE_HIGH = (\d+)/m],
  ['FP_SYNERGY_MIN_COMPLEXITY', /export const SYNERGY_MIN_COMPLEXITY = ([\d.]+)/, /^SYNERGY_MIN_COMPLEXITY = ([\d.]+)/m],
  ['FP_SYNERGY_MIN_GAP_CP', /export const SYNERGY_MIN_GAP_CP = (\d+)/, /^SYNERGY_MIN_GAP_CP = (\d+)/m],
  ['FP_SYNERGY_GAP_SCALE_CP', /export const SYNERGY_GAP_SCALE_CP = (\d+)/, /^SYNERGY_GAP_SCALE_CP = (\d+)/m],
  ['FP_SYNERGY_FAST_THRESHOLD_SEC', /export const SYNERGY_FAST_THRESHOLD_SEC = ([\d.]+)/, /^SYNERGY_FAST_THRESHOLD_SEC = ([\d.]+)/m],
  ['FP_SYNERGY_SPEED_RATIO_REF', /export const SYNERGY_SPEED_RATIO_REF = ([\d.]+)/, /^SYNERGY_SPEED_RATIO_REF = ([\d.]+)/m],
  ['FP_SYNERGY_FUSION_WEIGHT', /export const SYNERGY_FUSION_WEIGHT = ([\d.]+)/, /^SYNERGY_FUSION_WEIGHT = ([\d.]+)/m],
  ['FP_SYNERGY_ALERT_THRESHOLD', /export const SYNERGY_ALERT_THRESHOLD = (\d+)/, /^SYNERGY_ALERT_THRESHOLD = (\d+)/m],
  ['FP_RISK_HIGH_THRESHOLD', /export const RISK_HIGH_THRESHOLD = (\d+)/, /^RISK_HIGH_THRESHOLD = (\d+)/m],
  ['FP_RISK_ELEVATED_THRESHOLD', /export const RISK_ELEVATED_THRESHOLD = (\d+)/, /^RISK_ELEVATED_THRESHOLD = (\d+)/m],
  ['FP_RISK_MODERATE_THRESHOLD', /export const RISK_MODERATE_THRESHOLD = (\d+)/, /^RISK_MODERATE_THRESHOLD = (\d+)/m],
]) {
  assertMatch(label, reTs, tsFairPlay, rePy, pyFairPlay, Number, Number);
}

const fpSamplesHuman = [
  { ply: 1, moveNumber: 1, side: 'player', san: 'Nf3', uci: 'g1f3', thinkTimeMs: 1100, clockSecsLeft: 175, phase: 'MIDDLEGAME', legalMoveCount: 18, tension: 0.25, pvRank: 2, cpLoss: 48, epLoss: 0.04, pv1GapCp: 25, isBook: false, isRecapture: true, inCheck: false },
  { ply: 3, moveNumber: 2, side: 'player', san: 'd4', uci: 'd2d4', thinkTimeMs: 7400, clockSecsLeft: 168, phase: 'MIDDLEGAME', legalMoveCount: 34, tension: 0.65, pvRank: 1, cpLoss: 18, epLoss: 0.015, pv1GapCp: 60, isBook: false, isRecapture: false, inCheck: false },
  { ply: 5, moveNumber: 3, side: 'player', san: 'Be2', uci: 'f1e2', thinkTimeMs: 2300, clockSecsLeft: 165, phase: 'MIDDLEGAME', legalMoveCount: 20, tension: 0.30, pvRank: 3, cpLoss: 62, epLoss: 0.052, pv1GapCp: 20, isBook: false, isRecapture: false, inCheck: false },
  { ply: 7, moveNumber: 4, side: 'player', san: 'O-O', uci: 'e1g1', thinkTimeMs: 12200, clockSecsLeft: 153, phase: 'MIDDLEGAME', legalMoveCount: 38, tension: 0.78, pvRank: 2, cpLoss: 35, epLoss: 0.029, pv1GapCp: 85, isBook: false, isRecapture: false, inCheck: false },
  { ply: 9, moveNumber: 5, side: 'player', san: 'c4', uci: 'c2c4', thinkTimeMs: 850, clockSecsLeft: 152, phase: 'MIDDLEGAME', legalMoveCount: 12, tension: 0.20, pvRank: 1, cpLoss: 5, epLoss: 0.004, pv1GapCp: 15, isBook: false, isRecapture: true, inCheck: false },
  { ply: 11, moveNumber: 6, side: 'player', san: 'Nc3', uci: 'b1c3', thinkTimeMs: 5400, clockSecsLeft: 147, phase: 'MIDDLEGAME', legalMoveCount: 31, tension: 0.55, pvRank: 4, cpLoss: 95, epLoss: 0.079, pv1GapCp: 55, isBook: false, isRecapture: false, inCheck: false },
  { ply: 13, moveNumber: 7, side: 'player', san: 'Re1', uci: 'f1e1', thinkTimeMs: 9800, clockSecsLeft: 137, phase: 'MIDDLEGAME', legalMoveCount: 36, tension: 0.72, pvRank: 2, cpLoss: 28, epLoss: 0.023, pv1GapCp: 90, isBook: false, isRecapture: false, inCheck: false },
  { ply: 15, moveNumber: 8, side: 'player', san: 'h3', uci: 'h2h3', thinkTimeMs: 1900, clockSecsLeft: 135, phase: 'MIDDLEGAME', legalMoveCount: 21, tension: 0.32, pvRank: 3, cpLoss: 40, epLoss: 0.033, pv1GapCp: 18, isBook: false, isRecapture: false, inCheck: false },
];
const fpSamplesEngine = Array.from({ length: 12 }, (_, i) => ({
  ply: i * 2 + 2,
  moveNumber: i + 1,
  side: 'bot',
  san: 'Nf6',
  uci: 'g8f6',
  thinkTimeMs: 2400 + (i % 3) * 120,
  clockSecsLeft: 160 - i * 3,
  phase: i < 4 ? 'OPENING' : 'MIDDLEGAME',
  legalMoveCount: i % 2 === 0 ? 14 : 38,
  tension: i % 2 === 0 ? 0.25 : 0.85,
  pvRank: 1,
  cpLoss: i % 5 === 0 ? 4 : 0,
  epLoss: 0.002,
  pv1GapCp: i % 2 === 0 ? 45 : 130,
  isBook: false,
  isRecapture: false,
  inCheck: false,
}));
const fpSamplesAll = [...fpSamplesHuman, ...fpSamplesEngine];
const pyFpOut = execFileSync(pyBinEarly, ['-c', `
import json, fair_play_monitor as fpm
mon = fpm.FairPlayMonitor("parity-fp-1")
for s in json.loads(${JSON.stringify(JSON.stringify(fpSamplesAll))}):
    mon.record_move(s)
full = mon.snapshot()
popped = mon.pop_moves(2)
mon_c = fpm.FairPlayMonitor("parity-fp-cohort")
mon_c.set_cohort_baseline({
    "cohort": "rapid:1800-2099",
    "label": "Rapid 1800-2099",
    "medianAcplCp": 58,
    "madAcplCp": 30,
    "medianTop3ProxyRate": 0.66,
    "madTop3ProxyRate": 0.14,
    "medianZeroLossRate": 0.44,
    "madZeroLossRate": 0.13,
    "medianFlatTiming": 0.26,
    "madFlatTiming": 0.08,
})
for s in json.loads(${JSON.stringify(JSON.stringify(fpSamplesAll))}):
    mon_c.record_move(s)
with_cohort = mon_c.snapshot()
print(json.dumps({"full": full, "popped": popped, "withCohort": with_cohort}))
`], { encoding: 'utf8' });
const _fpTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-fp-'));
let tsFpOut = '';
try {
  const fpUrl = pathToFileURL(path.resolve('src/engine/fairPlayMonitor.ts')).href;
  const fpScript = `
    import { FairPlayMonitor } from ${JSON.stringify(fpUrl)};
    const mon = new FairPlayMonitor('parity-fp-1');
    for (const s of ${JSON.stringify(fpSamplesAll)}) mon.recordMove(s);
    const full = mon.snapshot();
    const popped = mon.popMoves(2);
    const cohortCfg = {
      cohort: 'rapid:1800-2099',
      label: 'Rapid 1800-2099',
      medianAcplCp: 58,
      madAcplCp: 30,
      medianTop3ProxyRate: 0.66,
      madTop3ProxyRate: 0.14,
      medianZeroLossRate: 0.44,
      madZeroLossRate: 0.13,
      medianFlatTiming: 0.26,
      madFlatTiming: 0.08,
    };
    const monC = new FairPlayMonitor('parity-fp-cohort');
    monC.setCohortBaseline(cohortCfg);
    for (const s of ${JSON.stringify(fpSamplesAll)}) monC.recordMove(s);
    const withCohort = monC.snapshot();
    console.log(JSON.stringify({ full, popped, withCohort }));
  `;
  const fpPath = path.join(_fpTmpDir, '_fp.mjs');
  fs.writeFileSync(fpPath, fpScript, 'utf8');
  const _tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  tsFpOut = fs.existsSync(_tsxCli)
    ? execFileSync(process.execPath, [_tsxCli, fpPath], { encoding: 'utf8' })
    : execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['--yes', 'tsx', fpPath], { encoding: 'utf8', shell: process.platform === 'win32' });
} finally {
  fs.rmSync(_fpTmpDir, { recursive: true, force: true });
}
const pyFp = JSON.parse(pyFpOut);
const tsFp = JSON.parse(tsFpOut);
let maxFpErr = 0;
for (const stage of ['full', 'popped', 'withCohort']) {
  for (const side of ['player', 'bot']) {
    const a = pyFp[stage][side];
    const b = tsFp[stage][side];
    if (a.riskLevel !== b.riskLevel || a.totalMoves !== b.totalMoves || a.effectiveSamples !== b.effectiveSamples) {
      throw new Error(`[PARITY] FairPlayMonitor ${stage}.${side} mismatch: PY=${JSON.stringify(a)} TS=${JSON.stringify(b)}`);
    }
    if (stage === 'withCohort') {
      if (!a.cohortAdjusted || !b.cohortAdjusted || a.cohortAdjusted.verdict !== b.cohortAdjusted.verdict) {
        throw new Error(`[PARITY] FairPlayMonitor cohortAdjusted mismatch: PY=${JSON.stringify(a.cohortAdjusted)} TS=${JSON.stringify(b.cohortAdjusted)}`);
      }
      maxFpErr = Math.max(
        maxFpErr,
        Math.abs(a.cohortAdjusted.zAcpl - b.cohortAdjusted.zAcpl),
        Math.abs(a.cohortAdjusted.zTop3 - b.cohortAdjusted.zTop3),
        Math.abs(a.cohortAdjusted.zZeroLoss - b.cohortAdjusted.zZeroLoss),
        Math.abs(a.cohortAdjusted.zFlatTiming - b.cohortAdjusted.zFlatTiming),
        Math.abs(a.cohortAdjusted.unusualness - b.cohortAdjusted.unusualness),
        Math.abs(a.cohortAdjusted.suspicionScore - b.cohortAdjusted.suspicionScore),
      );
    }
    maxFpErr = Math.max(
      maxFpErr,
      Math.abs(a.confidence - b.confidence),
      Math.abs(a.suspicionScore - b.suspicionScore),
      Math.abs(a.humanLikenessScore - b.humanLikenessScore),
      Math.abs(a.irwin.score - b.irwin.score),
      Math.abs(a.irwin.top1Rate - b.irwin.top1Rate),
      Math.abs(a.irwin.acplCp - b.irwin.acplCp),
      Math.abs(a.kaladin.score - b.kaladin.score),
      Math.abs(a.kaladin.timeCv - b.kaladin.timeCv),
      Math.abs(a.kaladin.complexityCorrelation - b.kaladin.complexityCorrelation),
      Math.abs(a.kaladin.flatTimingScore - b.kaladin.flatTimingScore),
      Math.abs(a.kaladin.cadenceClusterRatio - b.kaladin.cadenceClusterRatio),
      Math.abs(a.kaladin.timeEntropy - b.kaladin.timeEntropy),
    );
    const aCodes = a.flags.map((f) => f.code).join(',');
    const bCodes = b.flags.map((f) => f.code).join(',');
    if (aCodes !== bCodes) {
      throw new Error(`[PARITY] FairPlayMonitor ${stage}.${side} flags mismatch: PY=[${aCodes}] TS=[${bCodes}]`);
    }
    if (!a.decisions || !b.decisions || a.decisions.count !== b.decisions.count) {
      throw new Error(`[PARITY] FairPlayMonitor ${stage}.${side} decisions mismatch: PY=${JSON.stringify(a.decisions)} TS=${JSON.stringify(b.decisions)}`);
    }
    maxFpErr = Math.max(
      maxFpErr,
      Math.abs(a.decisions.top1Rate - b.decisions.top1Rate),
      Math.abs(a.decisions.top2Rate - b.decisions.top2Rate),
      Math.abs(a.decisions.top3Rate - b.decisions.top3Rate),
      Math.abs(a.decisions.acplCp - b.decisions.acplCp),
      Math.abs(a.decisions.lichessAccuracy - b.decisions.lichessAccuracy),
    );
  }
}
for (const [label, reTs, rePy] of [
  ['DECISION_MIN_LEGAL_MOVES', /export const DECISION_MIN_LEGAL_MOVES = (\d+)/, /^DECISION_MIN_LEGAL_MOVES = (\d+)/m],
  ['DECISION_MAX_ABS_EVAL_CP', /export const DECISION_MAX_ABS_EVAL_CP = (\d+)/, /^DECISION_MAX_ABS_EVAL_CP = (\d+)/m],
  ['LICHESS_ACC_A', /export const LICHESS_ACC_A = ([\d.]+)/, /^LICHESS_ACC_A = ([\d.]+)/m],
  ['LICHESS_ACC_K', /export const LICHESS_ACC_K = ([\d.]+)/, /^LICHESS_ACC_K = ([\d.]+)/m],
  ['LICHESS_ACC_B', /export const LICHESS_ACC_B = ([\d.]+)/, /^LICHESS_ACC_B = ([\d.]+)/m],
  ['UNUSUALNESS_NORMAL_MAX', /export const UNUSUALNESS_NORMAL_MAX = ([\d.]+)/, /^UNUSUALNESS_NORMAL_MAX = ([\d.]+)/m],
  ['UNUSUALNESS_UNUSUAL_MIN', /export const UNUSUALNESS_UNUSUAL_MIN = ([\d.]+)/, /^UNUSUALNESS_UNUSUAL_MIN = ([\d.]+)/m],
  ['UNUSUALNESS_W_ACPL', /export const UNUSUALNESS_W_ACPL = ([\d.]+)/, /^UNUSUALNESS_W_ACPL = ([\d.]+)/m],
  ['UNUSUALNESS_W_TOP3', /export const UNUSUALNESS_W_TOP3 = ([\d.]+)/, /^UNUSUALNESS_W_TOP3 = ([\d.]+)/m],
  ['UNUSUALNESS_W_ZERO_LOSS', /export const UNUSUALNESS_W_ZERO_LOSS = ([\d.]+)/, /^UNUSUALNESS_W_ZERO_LOSS = ([\d.]+)/m],
  ['UNUSUALNESS_W_FLAT', /export const UNUSUALNESS_W_FLAT = ([\d.]+)/, /^UNUSUALNESS_W_FLAT = ([\d.]+)/m],
]) {
  assertMatch(label, reTs, tsFairPlay, rePy, pyFairPlay, Number, Number);
}
if (maxFpErr > 0) {
  throw new Error(`[PARITY] FairPlayMonitor numerical mismatch maxErr=${maxFpErr.toExponential(2)}`);
}
console.log(
  `  OK  Python <-> TS FairPlayMonitor (Irwin + Kaladin) parity (P=${tsFp.full.player.riskLevel}/${tsFp.full.player.suspicionScore}%, B=${tsFp.full.bot.riskLevel}/${tsFp.full.bot.suspicionScore}%, maxErr=${maxFpErr.toExponential(2)})`
);

// 2.12) Phase 1-3 Unified Snapshot, Irwin x Kaladin Synergy & Closed-Loop Self-Modulation parity
console.log('Checking Unified MoveFeatureSnapshot, Synergy & Self-Modulation parity...');
for (const [label, reTs, rePy] of [
  ['UNIFIED_MOD_MIN_SAMPLES', /export const UNIFIED_MOD_MIN_SAMPLES = (\d+)/, /^UNIFIED_MOD_MIN_SAMPLES = (\d+)/m],
  ['UNIFIED_MOD_SCRAMBLE_SEC', /export const UNIFIED_MOD_SCRAMBLE_SEC = (\d+)/, /^UNIFIED_MOD_SCRAMBLE_SEC = (\d+)/m],
  ['UNIFIED_MOD_TEMP_BUMP_MAX', /export const UNIFIED_MOD_TEMP_BUMP_MAX = ([\d.]+)/, /^UNIFIED_MOD_TEMP_BUMP_MAX = ([\d.]+)/m],
  ['UNIFIED_MOD_MISTAKE_CAP_PAWNS', /export const UNIFIED_MOD_MISTAKE_CAP_PAWNS = ([\d.]+)/, /^UNIFIED_MOD_MISTAKE_CAP_PAWNS = ([\d.]+)/m],
  ['UNIFIED_MOD_DEEP_TANK_BOOST_MAX', /export const UNIFIED_MOD_DEEP_TANK_BOOST_MAX = ([\d.]+)/, /^UNIFIED_MOD_DEEP_TANK_BOOST_MAX = ([\d.]+)/m],
]) {
  assertMatch(label, reTs, tsMimicry, rePy, pyBrain, Number, Number);
}

const synSamples = [
  // Routine honest fast moves -> must NOT trigger synergy
  { ply: 1, moveNumber: 1, side: 'player', san: 'Nxd4', uci: 'f3d4', thinkTimeMs: 420, clockSecsLeft: 170, phase: 'MIDDLEGAME', legalMoveCount: 22, tension: 0.25, pvRank: 1, cpLoss: 0, epLoss: 0, pv1GapCp: 120, isBook: false, isRecapture: true, inCheck: false, hasTimingSnapshot: true },
  { ply: 3, moveNumber: 2, side: 'player', san: 'Nf3', uci: 'g1f3', thinkTimeMs: 650, clockSecsLeft: 169, phase: 'OPENING', legalMoveCount: 16, tension: 0.12, pvRank: 1, cpLoss: 0, epLoss: 0, pv1GapCp: 10, isBook: false, isRecapture: false, inCheck: false, hasTimingSnapshot: true },
  { ply: 5, moveNumber: 3, side: 'player', san: 'Qh7#', uci: 'h5h7', thinkTimeMs: 380, clockSecsLeft: 168, phase: 'MIDDLEGAME', legalMoveCount: 28, tension: 0.9, pvRank: 1, cpLoss: 0, epLoss: 0, pv1GapCp: 999, isBook: false, isRecapture: false, inCheck: true, isMateIn1: true, hasTimingSnapshot: true },
  // Suspicious fast unique Top-1 critical snipes -> MUST spike synergy
  ...Array.from({ length: 6 }, (_, i) => ({
    ply: i * 2 + 2,
    moveNumber: i + 1,
    side: 'bot',
    san: 'Bxf7+',
    uci: 'c4f7',
    thinkTimeMs: 520 + (i % 2) * 80,
    clockSecsLeft: 150 - i * 2,
    phase: 'MIDDLEGAME',
    legalMoveCount: 36,
    tension: 0.88,
    pvRank: 1,
    cpLoss: 0,
    epLoss: 0,
    pv1GapCp: 165,
    isBook: false,
    isRecapture: false,
    inCheck: false,
    hasTimingSnapshot: true,
  })),
];
const modCases = [
  { name: 'warmup', rep: { effectiveSamples: 4, suspicionScore: 90, irwin: { score: 92 }, kaladin: { score: 80, flatTimingScore: 0.9, cadenceClusterRatio: 0.9 }, irwinKaladinSynergyScore: 85 }, elo: 2000, clk: 120, tension: 0.8 },
  { name: 'within_band', rep: { effectiveSamples: 12, suspicionScore: 22, irwin: { score: 28 }, kaladin: { score: 18, flatTimingScore: 0.2, cadenceClusterRatio: 0.25 }, irwinKaladinSynergyScore: 0 }, elo: 2000, clk: 120, tension: 0.5 },
  { name: 'hot_synergy', rep: { effectiveSamples: 14, suspicionScore: 86, irwin: { score: 84 }, kaladin: { score: 72, flatTimingScore: 0.82, cadenceClusterRatio: 0.78 }, irwinKaladinSynergyScore: 76 }, elo: 2000, clk: 120, tension: 0.75 },
  { name: 'scramble', rep: { effectiveSamples: 14, suspicionScore: 95, irwin: { score: 95 }, kaladin: { score: 90, flatTimingScore: 0.95, cadenceClusterRatio: 0.95 }, irwinKaladinSynergyScore: 95 }, elo: 2000, clk: 11, tension: 0.8 },
  { name: 'mate_bypass', rep: { effectiveSamples: 14, suspicionScore: 95, irwin: { score: 95 }, kaladin: { score: 90, flatTimingScore: 0.95, cadenceClusterRatio: 0.95 }, irwinKaladinSynergyScore: 95 }, elo: 2000, clk: 120, isMateIn1: true, tension: 0.8 },
];

const pySynOut = execFileSync(pyBinEarly, ['-c', `
import ast, json, math
import fair_play_monitor as fpm
mon = fpm.FairPlayMonitor("syn-parity")
for s in json.loads(${JSON.stringify(JSON.stringify(synSamples))}):
    mon.record_move(s)
snap = mon.snapshot()
# Load compute_unified_self_modulation cleanly from human_logic.py AST (zero heavy deps)
src = open("human_logic.py", encoding="utf-8").read()
tree = ast.parse(src)
wanted = {"THINK_CLOCK_KALADIN_FLAT_THRESHOLD","THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD","UNIFIED_MOD_MIN_SAMPLES","UNIFIED_MOD_SCRAMBLE_SEC","UNIFIED_MOD_TEMP_BUMP_MAX","UNIFIED_MOD_MISTAKE_CAP_PAWNS","UNIFIED_MOD_DEEP_TANK_BOOST_MAX","_clamp","_round_to_mod","compute_unified_self_modulation"}
body = [n for n in tree.body if (isinstance(n, ast.Assign) and any(getattr(t, "id", "") in wanted for t in n.targets)) or (isinstance(n, ast.FunctionDef) and n.name in wanted)]
ns = {"math": math}
exec(compile(ast.Module(body=body, type_ignores=[]), "human_logic.py", "exec"), ns)
mods = []
for c in json.loads(${JSON.stringify(JSON.stringify(modCases))}):
    mods.append(ns["compute_unified_self_modulation"](c["rep"], c["elo"], c["clk"], is_forced_recapture=bool(c.get("isForcedRecapture")), is_mate_in_1=bool(c.get("isMateIn1")), tension=float(c.get("tension", 0.0))))
print(json.dumps({"snap": snap, "mods": mods}))
`], { encoding: 'utf8' });

const _synTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-syn-'));
let tsSynOut = '';
try {
  const fpUrl = pathToFileURL(path.resolve('src/engine/fairPlayMonitor.ts')).href;
  const hmUrl = pathToFileURL(path.resolve('src/engine/humanMimicry.ts')).href;
  const synScript = `
    import { FairPlayMonitor } from ${JSON.stringify(fpUrl)};
    import { computeUnifiedSelfModulation } from ${JSON.stringify(hmUrl)};
    const mon = new FairPlayMonitor('syn-parity');
    for (const s of ${JSON.stringify(synSamples)}) mon.recordMove(s);
    const snap = mon.snapshot();
    const mods = ${JSON.stringify(modCases)}.map((c) => computeUnifiedSelfModulation(c.rep, c.elo, c.clk, { isForcedRecapture: Boolean(c.isForcedRecapture), isMateIn1: Boolean(c.isMateIn1), tension: c.tension ?? 0 }));
    console.log(JSON.stringify({ snap, mods }));
  `;
  const synPath = path.join(_synTmpDir, '_syn.mjs');
  fs.writeFileSync(synPath, synScript, 'utf8');
  const _tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  tsSynOut = fs.existsSync(_tsxCli)
    ? execFileSync(process.execPath, [_tsxCli, synPath], { encoding: 'utf8' })
    : execFileSync(process.platform === 'win32' ? 'npx.cmd' : 'npx', ['--yes', 'tsx', synPath], { encoding: 'utf8', shell: process.platform === 'win32' });
} finally {
  fs.rmSync(_synTmpDir, { recursive: true, force: true });
}
const pySyn = JSON.parse(pySynOut);
const tsSyn = JSON.parse(tsSynOut);
let maxSynErr = 0;
for (const side of ['player', 'bot']) {
  const a = pySyn.snap[side];
  const b = tsSyn.snap[side];
  if (a.synergyTriggered !== b.synergyTriggered || a.hasSnapshotData !== b.hasSnapshotData || a.synergyHits !== b.synergyHits) {
    throw new Error(`[PARITY] Synergy ${side} bool/hit mismatch: PY=${JSON.stringify(a)} TS=${JSON.stringify(b)}`);
  }
  maxSynErr = Math.max(
    maxSynErr,
    Math.abs(a.irwinKaladinSynergyScore - b.irwinKaladinSynergyScore),
    Math.abs(a.suspicionScore - b.suspicionScore),
    Math.abs(a.humanLikenessScore - b.humanLikenessScore),
  );
}
for (let i = 0; i < modCases.length; i++) {
  const a = pySyn.mods[i];
  const b = tsSyn.mods[i];
  if (a.active !== b.active || a.reason !== b.reason || a.preferPracticalTopK !== b.preferPracticalTopK || a.forceHesitationEmote !== b.forceHesitationEmote) {
    throw new Error(`[PARITY] UnifiedMod case=${modCases[i].name} mismatch: PY=${JSON.stringify(a)} TS=${JSON.stringify(b)}`);
  }
  maxSynErr = Math.max(
    maxSynErr,
    Math.abs(a.moveTempBump - b.moveTempBump),
    Math.abs(a.mistakeToleranceBumpPawns - b.mistakeToleranceBumpPawns),
    Math.abs(a.deepTankBoostMult - b.deepTankBoostMult),
    Math.abs(a.dampingStrength - b.dampingStrength),
    Math.abs(a.irwinExcess - b.irwinExcess),
    Math.abs(a.kaladinPressure - b.kaladinPressure),
    Math.abs(a.synergyPressure - b.synergyPressure),
  );
}
if (maxSynErr > 0 || tsFp.full.bot.irwinKaladinSynergyScore !== 0 || tsSyn.snap.player.irwinKaladinSynergyScore !== 0 || tsSyn.snap.bot.irwinKaladinSynergyScore < 40) {
  throw new Error(`[PARITY] Synergy/Modulation failed: maxSynErr=${maxSynErr} legacySyn=${tsFp.full.bot.irwinKaladinSynergyScore} pSyn=${tsSyn.snap.player.irwinKaladinSynergyScore} bSyn=${tsSyn.snap.bot.irwinKaladinSynergyScore}`);
}
console.log(
  `  OK  Python <-> TS Unified Snapshot, Synergy & Self-Modulation parity (P=${tsSyn.snap.player.irwinKaladinSynergyScore}, B=${tsSyn.snap.bot.irwinKaladinSynergyScore}, legacy=0, maxErr=${maxSynErr.toExponential(2)})`
);

// 3) Verify every generated .py file from pythonSuiteGenerator.ts passes ast.parse
console.log('Checking generated Python suite AST validity...');
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-parity-'));
try {
  const genUrl = pathToFileURL(path.resolve('src/engine/pythonSuiteGenerator.ts')).href;
  const dumpScript = `
    import { PYTHON_SUITE_META, buildPythonSuiteFromSources } from ${JSON.stringify(genUrl)};
    import fs from 'node:fs';
    import path from 'node:path';
    const sources = Object.fromEntries(
      PYTHON_SUITE_META.map((m) => [m.filename, fs.readFileSync(path.resolve(process.cwd(), m.filename), 'utf8')])
    );
    const files = buildPythonSuiteFromSources(sources, {});
    const out = ${JSON.stringify(tmpDir)};
    const names = [];
    for (const f of files) {
      if (f.filename.endsWith('.py')) {
        fs.writeFileSync(path.join(out, f.filename), f.code, 'utf8');
        names.push(f.filename);
      }
    }
    console.log(JSON.stringify(names));
  `;
  const dumpPath = path.join(tmpDir, '_dump.mjs');
  fs.writeFileSync(dumpPath, dumpScript, 'utf8');
  const isWin = process.platform === 'win32';
  const tsxCli = path.join('node_modules', 'tsx', 'dist', 'cli.mjs');
  const out = fs.existsSync(tsxCli)
    ? execFileSync(process.execPath, [tsxCli, dumpPath], { encoding: 'utf8' }).trim()
    : execFileSync(isWin ? 'npx.cmd' : 'npx', ['--yes', 'tsx', dumpPath], { encoding: 'utf8', shell: isWin }).trim();
  const pyFiles = JSON.parse(out.split('\n').pop());
  if (!Array.isArray(pyFiles) || pyFiles.length === 0) {
    throw new Error('[PARITY] No generated .py files returned by generateUpgradedPythonSuite');
  }
  const pyBin = isWin ? 'python' : 'python3';
  for (const name of pyFiles) {
    const fullPath = path.join(tmpDir, name);
    execFileSync(pyBin, ['-c', `import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read(), filename=sys.argv[1])`, fullPath]);
    console.log(`  OK  ast.parse generated ${name}`);
  }
  // Confirm generated human_logic.py & local_upgrade_bridge.py carry v4.2 markers
  const genHl = fs.readFileSync(path.join(tmpDir, 'human_logic.py'), 'utf8');
  const genLb = fs.readFileSync(path.join(tmpDir, 'local_upgrade_bridge.py'), 'utf8');
  if (
    !genHl.includes('muscle_memory_snap') ||
    !genHl.includes('compute_opponent_exploit_bias') ||
    !genHl.includes('select_shiro_flavor_move') ||
    !genHl.includes('compute_shiro_tempo_override')
  ) {
    throw new Error('[PARITY] Generated human_logic.py is out of sync!');
  }
  if (!genLb.includes('muscle_memory_snap')) {
    throw new Error('[PARITY] Generated local_upgrade_bridge.py is out of sync!');
  }
} finally {
  fs.rmSync(tmpDir, { recursive: true, force: true });
}

console.log('ALL PARITY CHECKS PASSED.');
