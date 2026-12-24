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
const pyBrain = fs.readFileSync('human_logic.py', 'utf8');
const pyNim = fs.readFileSync('shiro_nim_client.py', 'utf8');
const pyBridge = fs.readFileSync('local_upgrade_bridge.py', 'utf8');
const pyMain = fs.readFileSync('chess_assistant.py', 'utf8');
const pyNeural = fs.readFileSync('shiro_neural_core.py', 'utf8');
const pyFacets = fs.readFileSync('shiro_facets_plan.py', 'utf8');
const pyLichess = fs.readFileSync('shiro_lichess_gate.py', 'utf8');
const pyAvatar = fs.readFileSync('shiro_avatar_director.py', 'utf8');
const pyComm = fs.readFileSync('shiro_commentary_director.py', 'utf8');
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
  ['build.bat', buildBat, ['qwebp.dll', 'shiro_avatar_director', 'public\\assets\\shiro_clips']],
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
print(json.dumps({"clips": list(sad.ALL_AVATAR_CLIP_FILENAMES), "snaps": snaps, "blinks": blinks}))
`], { encoding: 'utf8' });
const _avTmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'phantom-av-'));
let tsAvOut;
try {
  const avUrl = pathToFileURL(path.resolve('src/engine/shiroAvatarDirector.ts')).href;
  const avScriptPath = path.join(_avTmpDir, '_av.mjs');
  fs.writeFileSync(avScriptPath, `
import { ALL_AVATAR_CLIP_FILENAMES, computeBlinkIntervalMs, ShiroAvatarDirector } from ${JSON.stringify(avUrl)};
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
console.log(JSON.stringify({ clips: [...ALL_AVATAR_CLIP_FILENAMES], snaps, blinks }));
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
console.log(`  OK  Python <-> TS ShiroAvatarDirector parity (14 clips, maxErr=${maxAvErr.toExponential(2)})`);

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
