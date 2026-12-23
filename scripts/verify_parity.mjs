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
const pyBrain = fs.readFileSync('human_logic.py', 'utf8');
const pyNim = fs.readFileSync('shiro_nim_client.py', 'utf8');
const pyBridge = fs.readFileSync('local_upgrade_bridge.py', 'utf8');
const pyMain = fs.readFileSync('chess_assistant.py', 'utf8');
const pyNeural = fs.readFileSync('shiro_neural_core.py', 'utf8');
const pyFacets = fs.readFileSync('shiro_facets_plan.py', 'utf8');
const pyLichess = fs.readFileSync('shiro_lichess_gate.py', 'utf8');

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

// 2) Verify Unified Cognitive Loop & Guardrail markers
for (const [label, src, markers] of [
  ['shiro_nim_client.py', pyNim, ['_NimKeepAliveClient', 'enable_thinking', 'reasoning_effort', 'milestone_tag', 'estimate_payload_tokens', 'SHIRO_SYSTEM_PROMPT_EN', 'OFFLINE_FALLBACK_EN', 'if_line', 'bond_memory_line']],
  ['human_logic.py', pyBrain, ['compute_opponent_exploit_bias', 'update_adaptive_gambit_weight', 'build_milestone_tag', 'classify_muscle_memory', 'muscle_memory_snap', 'select_shiro_flavor_move', 'compute_shiro_tempo_override', 'ShiroNeuralCore', 'neural_tag_vi']],
  ['local_upgrade_bridge.py', pyBridge, ['muscle_memory_snap', 'memory_double_take', 'DEFAULT_AUTO_PLAY_ON_BOOT', 'cursor_tremor_mult']],
  ['shiro_neural_core.py', pyNeural, ['step_liquid_ode', 'step_lif_spiking', 'apply_oja_plasticity', 'apply_sleep_consolidation', 'neural_tag_en']],
  ['shiro_facets_plan.py', pyFacets, ['FacetController', 'build_greedy_short_plan', 'evaluate_plan_continuity', 'sanitize_facet_text', 'translate_if_line_en', 'COLD_PRODIGY', 'OPPORTUNITY_OVERRIDE', 'ensure_relational_schema_v4', 'format_bond_memory_block']],
  ['shiro_lichess_gate.py', pyLichess, ['ShiroLichessGate', 'ShiroLichessHomemade', 'LichessChatRateLimiter', 'sanitize_lichess_chat', 'upgrade_bot_account', 'run_uci_loop', 'LICHESS_BOT_TOKEN', 'ShiroBot/1.0', 'mirror_callback', 'filter_online_bots', 'matchmaker_tick']],
  ['chess_assistant.py', pyMain, ['SCHEMA_VERSION = 4', 'PRAGMA journal_mode=WAL', 'PRAGMA user_version', 'opponent_weakness_profile', 'gambit_branch_stats', 'milestone_tag', 'neural_state', 'consolidate_sleep_memory', 'btn_chat_lang_tab', 'chat_language', 'voice_enabled', 'lbl_shiro_facet', 'move_history_uci', 'active_plan', 'btn_lichess_gate_tab', 'btn_open_lichess', 'lichess_gate_enabled', 'on_toggle_lichess_gate', 'update_lichess_spectator', 'detect_king_resign_or_flag_ex', 'detect_game_over_overlay', 'player_relationships', 'episodic_memories']],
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
