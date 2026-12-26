import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Chess, Color, PieceSymbol, Square } from 'chess.js';
import {
  analyzePosition,
  classifyMove,
  MoveClassification,
  PIECE_VALUES,
  PositionAnalysis,
  shouldCaptureWeaknessPuzzle,
  TacticalMotifClassifier,
  WEAKNESS_MOTIF_LABELS_V5_VI,
} from './engine/chessCore';
import {
  buildHumanTypingPlan,
  ChatLanguage,
  generateQuickTaunt,
  HumiliationLevel,
  HumiliationTaunt,
} from './engine/humiliationEngine';
import {
  computeHumanThinkClockV46,
  computeUnifiedSelfModulation,
  EARLY_PRECISION_SHIELD_MAX_MOVE,
  HumanMimicrySession,
  PERSONA_ARCHETYPES,
  SafePremoveResult,
  selectSafePremove,
} from './engine/humanMimicry';
import { BulletPredictionEngine, BulletTelemetrySnapshot } from './engine/bulletPredictor';
import {
  applyPlayerReaction,
  BrainSoulPersistedState,
  buildMilestoneTag,
  classifyMuscleMemory,
  clearBrainSoulState,
  ebbinghausRetention,
  finalizeGameBrainSoul,
  formatMotifLabelVi,
  getCuteMoodDisplay,
  inferGambitBranchKey,
  loadBrainSoulState,
  normalizeFenKey,
  PlayerReactionAction,
  saveBrainSoulState,
  WeaknessMotif,
} from './engine/brainSoulArm';
import {
  buildOfflineShiroReply,
  classifyFadingMemory,
  computePostStreamWaitMs,
  computeTalkSyncPlan,
  DEFAULT_VOICE_ENABLED,
  describeMoveNaturalEn,
  describeMoveNaturalVi,
  detectSweetTrap,
  estimateHumanNaturalProb,
  extractCaissaLiteFact,
  extractHesitateMarker,
  extractKingZoneChunk,
  normalizeShiroChatLang,
  SHIRO_ASYNC_TALK_TIMEOUT_MS,
  ShiroClientQuotaGuard,
  ShiroCognitiveMeta,
  ShiroHistoryTurn,
  shouldInvokeShiroLlm,
  streamShiroThought,
  SweetTrapDetection,
} from './engine/shiroTalkEngine';
import {
  computeShiroTempoOverride,
  detectShiroIntentFromChat,
  inferNaturalShiroFlavor,
  ShiroChatTempoIntent,
  ShiroIntentFlavor,
} from './engine/shiroAgency';
import {
  buildSensoryVector,
  loadNeuralCore,
  NeuralReadout,
  resetStoredNeuralCore,
  saveNeuralCore,
} from './engine/shiroNeuralCore';
import {
  ActivePlan,
  buildGreedyShortPlan,
  evaluatePlanContinuity,
  FacetController,
  FacetState,
  PlanStatus,
  sanitizeFacetText,
  translateIfLineEn,
} from './engine/shiroFacetsPlan';
import {
  applyBondInteractionToStore,
  clearRelationalMemory,
  formatGambitLoreBlock,
  getOrCreateRelationship,
  gradeWeaknessPuzzle,
  listDueWeaknessPuzzles,
  loadRelationalMemory,
  loadWeaknessPuzzleStore,
  markMemoryRecalledInStore,
  recordGameBondAndEpisode,
  recordWeaknessPuzzle,
  RelationalMemoryStore,
  saveRelationalMemory,
  saveWeaknessPuzzleStore,
  selectRecallableMemory,
  WeaknessPuzzleRecord,
  WeaknessPuzzleStore,
} from './engine/shiroRelationalMemory';
import { autoInjectKatanaTags, decorateOfflineDialogue } from './engine/shiroDialogueTags';
import {
  buildInstantCoachReaction,
  buildPostGameMiniReview,
  detectPlayerMoveTriggers,
  PostGameReviewData,
  ShiroCoachReaction,
  ShiroReactionCooldown,
} from './engine/shiroCoachReactor';
import { CommandHubDock, HubTab } from './components/tabs/CommandHubDock';
import { CloudHealthSnapshot, GateApiPanel, LlmProviderMode } from './components/tabs/GateApiPanel';
import { BrainSuitePanel } from './components/tabs/BrainSuitePanel';
import { BoardArrow, BoardCircle, ChessBoardView, QueuedPremoveItem } from './components/board/ChessBoardView';
import {
  buildMultiPlyIntentSequence,
  reconcileBoardArrows,
  resolveThreatMoveUci,
  shouldAutoSketchArrows,
  shouldSketchStreamerIntent,
  type IntentSequenceArrow,
  type StreamerEmotion,
} from './engine/shiroIntentArrows';
import { resolveDynamicAvatarState } from './engine/shiroAvatarDirector';
import {
  buildFairPlaySampleFromAnalysis,
  FairPlayMonitor,
  type MatchFairPlaySnapshot,
} from './engine/fairPlayMonitor';
import { StreamerCursorOverlay } from './components/board/StreamerCursorOverlay';
import { pickIdleChatterLine } from './engine/shiroTauntBanks';
import {
  LOCAL_LLM_HARD_TIMEOUT_MS,
  RECENT_LINES_BUFFER_SIZE,
  SHIRO_IDLE_CHATTER_MAX_MS,
  SHIRO_IDLE_CHATTER_MIN_MS,
} from './engine/shiroTalkEngine';
import { ShiroCoachBubble } from './components/board/ShiroCoachBubble';
import { GameSidebar } from './components/board/GameSidebar';
import { loadSavedCustomPortrait, saveCustomPortrait } from './components/board/ShiroLayeredAvatar';
import { ChatEntry, MoveRecord } from './components/board/HumiliationPanel';
import {
  AutoClickVisualState,
  ChatBoxLockStatus,
  GlassOverlayWorkspace,
  LiveTypingState,
  OverlayPreset,
} from './components/tabs/GlassOverlayWorkspace';
import { LocalExportModal } from './components/modals/LocalExportModal';
import { SettingsDrawer } from './components/modals/SettingsDrawer';
import { GameOverModal, PauseModal } from './components/modals/GameModals';
import {
  AdaptiveMemoryData,
  buildEmoteCursorScript,
  buildStreamerCursorScript,
  clearAdaptiveMemory,
  estimateFittsDurationMs,
  extractMentionedSquaresFromText,
  generateBallisticInertiaPath,
  generateReleaseGlidePath,
  generateWindMousePath,
  loadAdaptiveMemory,
  saveAdaptiveGame,
  selectStreamerMouseEmote,
  squareToBoardXY,
  type StreamerCursorFrame,
  type StreamerCursorScript,
} from './engine/sigmaDriftCursor';
import { soundFx } from './utils/soundFx';
import { Eye, RotateCcw } from 'lucide-react';

type GameState = 'playing' | 'paused' | 'gameover';

const INITIAL_CLOCK_SECS = 180; // 3+2 Blitz (chuẩn)
// Realistic blunder scenario: White just played Qd5?? hanging the Queen on d5 to Black's Qxd5
const BLUNDER_DEMO_FEN = 'r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR b KQkq - 0 4';

function formatClock(secs: number): string {
  const s = Math.max(0, Math.floor(secs));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

function computeMaterialBalance(fen: string): { whiteAdv: number; blackAdv: number } {
  const chess = new Chess(fen);
  const board = chess.board();
  let w = 0;
  let b = 0;
  const map: Record<PieceSymbol, number> = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
  for (const row of board) {
    for (const cell of row) {
      if (!cell) continue;
      if (cell.color === 'w') w += map[cell.type];
      else b += map[cell.type];
    }
  }
  return {
    whiteAdv: Math.max(0, w - b),
    blackAdv: Math.max(0, b - w),
  };
}

function estimateCandidateHumanProbs(candidates: { myEval: number }[]): number[] {
  if (!candidates.length) return [0.5];
  const slice = candidates.slice(0, 5);
  const maxEval = Math.max(...slice.map((c) => c.myEval));
  // Softmax temperature ~0.75 pawns: big eval gaps -> high top1Prob, close choices -> lower prob & higher entropy
  const exps = slice.map((c) => Math.exp((c.myEval - maxEval) / 0.75));
  const sum = exps.reduce((a, b) => a + b, 0) || 1;
  return exps.map((v) => Math.max(0.01, Math.min(0.99, v / sum)));
}

export default function App() {
  const [gameState, setGameState] = useState<GameState>('playing');
  const [activeTab, setActiveTab] = useState<HubTab>(() => {
    if (typeof window === 'undefined') return 'board';
    const mp = new URLSearchParams(window.location.search).get('mode');
    if (mp === 'overlay') return 'overlay';
    if (mp === 'gate') return 'gate';
    if (mp === 'brain') return 'brain';
    return 'board';
  });
  const [dockCollapsed, setDockCollapsed] = useState<boolean>(false);
  const [lichessGateEnabled, setLichessGateEnabled] = useState<boolean>(false);
  const lichessGateEnabledRef = useRef<boolean>(false);
  const [lichessAutoMatch, setLichessAutoMatch] = useState<boolean>(false);
  const [lichessTc, setLichessTc] = useState<'3+2' | '5+3'>('3+2');
  const [gateLogs, setGateLogs] = useState<string[]>([
    '[GATE] Sẵn sàng điều khiển trạng thái cổng Lichess Bot (OFF · Auto-Click độc lập).',
  ]);
  const [cloudStatus, setCloudStatus] = useState<CloudHealthSnapshot>({
    configured: false,
    totalNodes: 3,
    healthyNodes: 0,
    cooldownCount: 0,
    timeoutMs: 3500,
    ttftTimeoutMs: 2200,
    checkedAt: null,
  });
  const [isCheckingCloud, setIsCheckingCloud] = useState<boolean>(false);
  const [overlayPreset, setOverlayPreset] = useState<OverlayPreset>('HUMILIATE');
  const [timeControlMins, setTimeControlMins] = useState<number>(3);
  const [settingsOpen, setSettingsOpen] = useState<boolean>(false);
  const [customPortraitUrl, setCustomPortraitUrl] = useState<string | null>(() => loadSavedCustomPortrait());
  const [autoClickEnabled, setAutoClickEnabled] = useState<boolean>(false);
  const [autoChatEnabled, setAutoChatEnabled] = useState<boolean>(true);
  const [chatLang, setChatLang] = useState<ChatLanguage>('en');
  const [chatBoxStatus, setChatBoxStatus] = useState<ChatBoxLockStatus>('idle');
  const [chatBoxMethod, setChatBoxMethod] = useState<string>('UIA/DOM');
  const [liveTypingState, setLiveTypingState] = useState<LiveTypingState | null>(null);
  const [autoClickVisual, setAutoClickVisual] = useState<AutoClickVisualState>({
    active: false,
    cursor: null,
    trail: [],
    clickingAt: null,
    statusText: '',
  });
  const [overlayLogs, setOverlayLogs] = useState<string[]>([
    '[SYSTEM] Shiro Command Hub sẵn sàng (Khóa An Toàn 4 Lớp · Auto OFF mặc định).',
  ]);
  const [adaptiveMemory, setAdaptiveMemory] = useState<AdaptiveMemoryData>(() => loadAdaptiveMemory());
  const [brainSoulState, setBrainSoulState] = useState<BrainSoulPersistedState>(() => loadBrainSoulState());
  const [relationalStore, setRelationalStore] = useState<RelationalMemoryStore>(() => loadRelationalMemory());
  const relationalStoreRef = useRef<RelationalMemoryStore>(relationalStore);
  relationalStoreRef.current = relationalStore;
  const [weaknessStore, setWeaknessStore] = useState<WeaknessPuzzleStore>(() => loadWeaknessPuzzleStore());
  const weaknessStoreRef = useRef<WeaknessPuzzleStore>(weaknessStore);
  weaknessStoreRef.current = weaknessStore;
  const [activeGrudgePuzzle, setActiveGrudgePuzzle] = useState<WeaknessPuzzleRecord | null>(null);
  const [grudgeHintVisible, setGrudgeHintVisible] = useState<boolean>(false);
  const [grudgeStatusNote, setGrudgeStatusNote] = useState<string>('');
  const grudgeHintTimerRef = useRef<number | null>(null);
  const grudgeSolveTimerRef = useRef<number | null>(null);
  const activeStreamAbortRef = useRef<AbortController | null>(null);
  const botWatchdogTimerRef = useRef<number | null>(null);
  const clockLastTickRef = useRef<number>(0);
  const botTurnStartMsRef = useRef<number>(Date.now());
  const fairPlayMonitorRef = useRef<FairPlayMonitor>(new FairPlayMonitor('match-0'));
  const [fairPlaySnapshot, setFairPlaySnapshot] = useState<MatchFairPlaySnapshot>(() =>
    fairPlayMonitorRef.current.snapshot()
  );
  const [gameOutcome, setGameOutcome] = useState<'playing' | 'shiro_win' | 'shiro_loss' | 'draw'>('playing');
  const recalledMemoryIdsRef = useRef<Set<string>>(new Set());
  const maxEvalSwingRef = useRef<number>(0);
  const hadPromotionWinRef = useRef<boolean>(false);
  const [safetyAlert, setSafetyAlert] = useState<string>('');
  const [aiChatEnabled, setAiChatEnabled] = useState<boolean>(true);
  // Non-destructive: voice/TTS hooks stay intact if added, defaulted OFF (text-chat only)
  const [voiceEnabled] = useState<boolean>(DEFAULT_VOICE_ENABLED);
  void voiceEnabled;
  const [shiroAgencyEnabled, setShiroAgencyEnabled] = useState<boolean>(true);
  const [lastAgencyNote, setLastAgencyNote] = useState<string>('');
  const neuralCoreRef = useRef(loadNeuralCore());
  const [neuralReadout, setNeuralReadout] = useState<NeuralReadout>(() => neuralCoreRef.current.getReadout());
  const facetControllerRef = useRef<FacetController>(new FacetController('TRICKSTER'));
  const [facetState, setFacetState] = useState<FacetState>(() => facetControllerRef.current.snapshot());
  const activePlanRef = useRef<ActivePlan | null>(null);
  const coachCooldownRef = useRef<ShiroReactionCooldown>(new ShiroReactionCooldown());
  const prevWasEndgameRef = useRef<boolean>(false);
  const marathon50SeenRef = useRef<boolean>(false);
  const lastPlayerTriggerTagRef = useRef<string>('');
  const [coachReaction, setCoachReaction] = useState<ShiroCoachReaction | null>(null);
  const [neuralSleepNote, setNeuralSleepNote] = useState<string>('');
  const neuralLastStepTsRef = useRef<number>(Date.now() / 1000);
  const neuralRewardPulseRef = useRef<number>(0);
  const neuralProvokePulseRef = useRef<number>(0);
  const [cloudShiroConfigured, setCloudShiroConfigured] = useState<boolean>(false);
  const [llmProvider, setLlmProvider] = useState<LlmProviderMode>('local');
  const llmProviderRef = useRef<LlmProviderMode>('local');
  llmProviderRef.current = llmProvider;
  const [pingSummary, setPingSummary] = useState<{ activeRoute: 'local' | 'offline'; latencyMs: number } | null>(null);
  const [sfxBlip, setSfxBlip] = useState<boolean>(false);
  const [sketchArrowsEnabled, setSketchArrowsEnabled] = useState<boolean>(true);
  const sketchArrowsEnabledRef = useRef<boolean>(sketchArrowsEnabled);
  sketchArrowsEnabledRef.current = sketchArrowsEnabled;
  const arrowsWereActiveRef = useRef<boolean>(true);
  const [streamerCursorAnim, setStreamerCursorAnim] = useState<{
    frame: StreamerCursorFrame | null;
    trail: Array<{ x: number; y: number }>;
    revealedArrows: number;
    activeArrowIdx: number;
    arrowProgress: number;
    revealedCircles: number;
    activeCircleIdx: number;
    circleProgress: number;
    emotion: StreamerEmotion;
  }>({
    frame: null,
    trail: [],
    revealedArrows: 0,
    activeArrowIdx: -1,
    arrowProgress: 0,
    revealedCircles: 0,
    activeCircleIdx: -1,
    circleProgress: 0,
    emotion: 'playful',
  });
  const streamerCursorPosRef = useRef<{ x: number; y: number }>({ x: 400, y: 400 });
  const streamerRafRef = useRef<number | null>(null);
  const streamerFadeTimerRef = useRef<number | null>(null);
  const streamerSketchEndTsRef = useRef<number>(0);
  const streamerSketchPostponedRef = useRef<boolean>(false);
  const prevEvalSnapshotRef = useRef<{ fen: string; evalWhite: number }>({ fen: '', evalWhite: 0 });
  const lastArrowSigRef = useRef<string>('');
  const latestArrowTagRef = useRef<string>('');
  const lastIdleChatterTsRef = useRef<number>(0);
  const isShiroTypingRef = useRef<boolean>(false);
  const interruptStreakRef = useRef<number>(0);
  const wasInterruptedRef = useRef<boolean>(false);
  const [interruptSignal, setInterruptSignal] = useState<number>(0);
  const [streamingThought, setStreamingThought] = useState<string | null>(null);
  const aiChatEnabledRef = useRef<boolean>(true);
  const shiroAgencyEnabledRef = useRef<boolean>(true);
  const chatIntentRef = useRef<{
    flavor: ShiroIntentFlavor;
    tempoIntent: ShiroChatTempoIntent;
    ttl: number;
    fromChat: boolean;
  }>({ flavor: 'NONE', tempoIntent: 'NONE', ttl: 0, fromChat: false });
  const cloudShiroConfiguredRef = useRef<boolean>(false);
  const shiroQuotaRef = useRef<ShiroClientQuotaGuard>(new ShiroClientQuotaGuard());
  const quietMovesSinceTalkRef = useRef<number>(0);
  const lastShiroEvalRef = useRef<number | null>(null);
  const lastShiroFacetRef = useRef<string>('TRICKSTER');
  const shiroGameSeqRef = useRef<number>(0);
  const pendingUserChatRef = useRef<string>('');
  const brainSoulRef = useRef<BrainSoulPersistedState>(brainSoulState);
  useEffect(() => {
    brainSoulRef.current = brainSoulState;
  }, [brainSoulState]);
  useEffect(() => {
    aiChatEnabledRef.current = aiChatEnabled;
  }, [aiChatEnabled]);
  useEffect(() => {
    shiroAgencyEnabledRef.current = shiroAgencyEnabled;
  }, [shiroAgencyEnabled]);
  useEffect(() => {
    cloudShiroConfiguredRef.current = cloudShiroConfigured;
  }, [cloudShiroConfigured]);
  useEffect(() => {
    lichessGateEnabledRef.current = lichessGateEnabled;
  }, [lichessGateEnabled]);

  const appendGateLog = useCallback((line: string) => {
    const stamp = new Date().toLocaleTimeString('vi-VN', { hour12: false });
    setGateLogs((prev) => [...prev.slice(-119), `[${stamp}] ${line}`]);
  }, []);

  const refreshCloudStatus = useCallback(async () => {
    setIsCheckingCloud(true);
    try {
      const r = await fetch('/api/shiro-status');
      if (!r.ok) return;
      const data = (await r.json()) as {
        configured?: boolean;
        localReady?: boolean;
        timeoutMs?: number;
        ttftTimeoutMs?: number;
      };
      const ready = Boolean(data.localReady ?? data.configured);
      setCloudShiroConfigured(ready);
      setCloudStatus({
        configured: ready,
        totalNodes: 1,
        healthyNodes: ready ? 1 : 0,
        cooldownCount: 0,
        timeoutMs: typeof data.timeoutMs === 'number' ? data.timeoutMs : 3500,
        ttftTimeoutMs: typeof data.ttftTimeoutMs === 'number' ? data.ttftTimeoutMs : 2200,
        checkedAt: new Date().toLocaleTimeString('vi-VN', { hour12: false }),
      });
    } catch {
      // Silent fallback to offline mode
    } finally {
      setIsCheckingCloud(false);
    }
  }, []);

  const handleTestPing = useCallback(async () => {
    setIsCheckingCloud(true);
    try {
      const r = await fetch('/api/shiro-ping', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ llmProvider: llmProviderRef.current }),
      });
      if (r.ok) {
        const data = (await r.json()) as {
          activeRoute?: 'local' | 'offline';
          localReady?: boolean;
          latencyMs?: number;
        };
        const route: 'local' | 'offline' = data.activeRoute === 'local' ? 'local' : 'offline';
        setPingSummary({ activeRoute: route, latencyMs: Math.round(data.latencyMs || 0) });
        setCloudShiroConfigured(Boolean(data.localReady));
        setCloudStatus((prev) => ({
          ...prev,
          configured: Boolean(data.localReady),
          totalNodes: 1,
          healthyNodes: data.localReady ? 1 : 0,
          cooldownCount: 0,
          checkedAt: new Date().toLocaleTimeString('vi-VN', { hour12: false }),
        }));
      }
    } catch {
      setPingSummary({ activeRoute: 'offline', latencyMs: 0 });
    } finally {
      setIsCheckingCloud(false);
    }
  }, []);

  const handleShiroInterrupt = useCallback(() => {
    interruptStreakRef.current += 1;
    wasInterruptedRef.current = true;
    setInterruptSignal((n) => n + 1);
    const upd = applyBondInteractionToStore(relationalStoreRef.current, 'interrupt');
    relationalStoreRef.current = upd;
    saveRelationalMemory(upd);
    setRelationalStore(upd);
    if (interruptStreakRef.current >= 3) {
      interruptStreakRef.current = 0;
      setBrainSoulState((prev) => {
        const nextSoul = { ...prev.soul, tilt: Math.min(10, prev.soul.tilt + 0.8) };
        const nextState = { ...prev, soul: nextSoul };
        brainSoulRef.current = nextState;
        return nextState;
      });
    }
    const curLang = normalizeShiroChatLang(chatLang);
    const glareLine = decorateOfflineDialogue(
      curLang === 'en'
        ? "Don't cut me off mid-sentence! Fine, let's see your move."
        : 'Đừng cắt lời em giữa chừng chứ! Được thôi, để xem anh đi gì.',
      facetControllerRef.current.snapshot().facet,
      'interrupt'
    );
    setCoachReaction((prev) => ({
      trigger: null,
      avatarMood: 'yandere',
      badgeSym: prev?.badgeSym ?? '',
      badgeLabel: prev?.badgeLabel ?? '',
      badgeColor: prev?.badgeColor ?? '#FB7185',
      bubbleText: glareLine,
      promptTag: 'interrupt',
      shouldCallLlm: false,
      throttled: false,
      isHighImpact: true,
      moveNumber: prev?.moveNumber ?? 0,
      timestampMs: Date.now(),
    }));
  }, [chatLang]);

  useEffect(() => {
    void refreshCloudStatus();
  }, [refreshCloudStatus]);

  // [NEURAL v4.4] Offline Sleep Consolidation (>= 6h rest): cool Cortisol/Adrenaline, reset LIF, fortify top-2 traps
  useEffect(() => {
    const core = neuralCoreRef.current;
    const saved = core.toJSON();
    const lastPlayed = saved.lastStepTs || 0;
    const res = core.applySleepConsolidation(lastPlayed, Date.now() / 1000);
    if (res.consolidated) {
      saveNeuralCore(core);
      setNeuralReadout(core.getReadout());
      const curBs = brainSoulRef.current;
      if (curBs.mistakes.length > 0) {
        const sortedIdx = curBs.mistakes
          .map((m, idx) => ({ idx, epLoss: m.epLoss }))
          .sort((a, b) => b.epLoss - a.epLoss)
          .slice(0, 2)
          .map((x) => x.idx);
        const nextMistakes = curBs.mistakes.map((m, idx) =>
          sortedIdx.includes(idx) ? { ...m, stability: Math.min(48, Number((m.stability * 1.25 + 1.5).toFixed(2))) } : m
        );
        const nextBs = { ...curBs, mistakes: nextMistakes };
        brainSoulRef.current = nextBs;
        saveBrainSoulState(nextBs);
        setBrainSoulState(nextBs);
      }
      const note = `Ngủ ${res.hoursSlept.toFixed(1)}h · đã hạ Cortisol/Adrenaline & gia cố ${Math.min(2, curBs.mistakes.length)} bẫy`;
      setNeuralSleepNote(note);
      appendOverlayLog(`[NEURAL-SLEEP] ${note}`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const [selectedArchetype, setSelectedArchetype] = useState<string>('berserker');
  const [humiliationLevel, setHumiliationLevel] = useState<HumiliationLevel>('humiliate');
  const [botElo, setBotElo] = useState<number>(2150);
  const [playerColor, setPlayerColor] = useState<Color>('w');
  const [orientation, setOrientation] = useState<Color>('w');

  const chessRef = useRef<Chess>(new Chess());
  const mimicryRef = useRef<HumanMimicrySession>(new HumanMimicrySession('berserker', 2150));
  const assistantMimicryRef = useRef<HumanMimicrySession>(new HumanMimicrySession('berserker', 2300));
  const botBulletRef = useRef<BulletPredictionEngine>(new BulletPredictionEngine());
  const assistantBulletRef = useRef<BulletPredictionEngine>(new BulletPredictionEngine());
  const lastOppMoveUciRef = useRef<string | null>(null);
  const timersRef = useRef<number[]>([]);
  const rafRef = useRef<number | null>(null);
  const lastCursorPosRef = useRef<{ x: number; y: number }>({ x: 400, y: 400 });
  const lastCursorVelRef = useRef<{ vx: number; vy: number; ts: number }>({ vx: 0, vy: 0, ts: 0 });
  const autoClickBusyRef = useRef<boolean>(false);
  const autoClickEnabledRef = useRef<boolean>(autoClickEnabled);
  const turnTokenRef = useRef<number>(0);
  const playerTurnStartRef = useRef<number>(Date.now());

  // Refs for reading fresh state inside async timeouts
  const gameStateRef = useRef<GameState>(gameState);
  const humiliationLevelRef = useRef<HumiliationLevel>(humiliationLevel);
  const overlayPresetRef = useRef<OverlayPreset>(overlayPreset);
  const autoChatEnabledRef = useRef<boolean>(autoChatEnabled);
  const chatLangRef = useRef<ChatLanguage>(chatLang);
  const playerColorRef = useRef<Color>(playerColor);
  const orientationRef = useRef<Color>(orientation);
  const botSecsRef = useRef<number>(INITIAL_CLOCK_SECS);
  const playerSecsRef = useRef<number>(INITIAL_CLOCK_SECS);
  const timeControlMinsRef = useRef<number>(timeControlMins);
  const analysisRef = useRef<PositionAnalysis | null>(null);
  const pendingBotClassificationRef = useRef<MoveClassification | null>(null);
  const moveHistoryRef = useRef<MoveRecord[]>([]);

  const [fen, setFen] = useState<string>(chessRef.current.fen());
  const [lastMove, setLastMove] = useState<{ from: Square; to: Square } | null>(null);
  const [lastMoveBadge, setLastMoveBadge] = useState<{ square: Square; classification: MoveClassification } | null>(null);
  const [analysis, setAnalysis] = useState<PositionAnalysis | null>(null);
  const [moveHistory, setMoveHistory] = useState<MoveRecord[]>([]);
  const [chatMessages, setChatMessages] = useState<ChatEntry[]>([]);
  const chatMessagesRef = useRef<ChatEntry[]>([]);
  useEffect(() => {
    chatMessagesRef.current = chatMessages;
  }, [chatMessages]);
  const [crueltyMeter, setCrueltyMeter] = useState<number>(24);
  const [isBotThinking, setIsBotThinking] = useState<boolean>(false);
  const [isBotTypingChat, setIsBotTypingChat] = useState<boolean>(false);
  const [queuedPremove, setQueuedPremove] = useState<SafePremoveResult | null>(null);
  const queuedPremoveRef = useRef<SafePremoveResult | null>(null);
  const [userPremoveQueue, setUserPremoveQueue] = useState<QueuedPremoveItem[]>([]);
  const userPremoveQueueRef = useRef<QueuedPremoveItem[]>([]);
  const [shiroTextSource, setShiroTextSource] = useState<string | null>(null);
  const recentShiroLinesRef = useRef<string[]>(
    (() => {
      try {
        const raw = window.localStorage.getItem('shiro_recent_lines_v1');
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed.slice(0, RECENT_LINES_BUFFER_SIZE) : [];
      } catch {
        return [];
      }
    })()
  );
  const [isSketchAnimating, setIsSketchAnimating] = useState<boolean>(false);
  const shiroRotationRef = useRef<number>(1);
  const pushRecentShiroLine = useCallback((line: string) => {
    const clean = String(line || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    if (!clean) return;
    const prev = recentShiroLinesRef.current;
    const next = [clean, ...prev.filter((x) => x !== clean)].slice(0, RECENT_LINES_BUFFER_SIZE);
    recentShiroLinesRef.current = next;
    try {
      window.localStorage.setItem('shiro_recent_lines_v1', JSON.stringify(next));
    } catch {
      // Ignore quota errors
    }
  }, []);
  const handleQueuePremove = useCallback((from: Square, to: Square, promotion?: PieceSymbol) => {
    setUserPremoveQueue((prev) => {
      if (prev.length >= 3) return prev;
      if (prev.some((pm) => pm.from === from && pm.to === to)) return prev;
      const next = [...prev, { from, to, promotion }];
      userPremoveQueueRef.current = next;
      return next;
    });
  }, []);
  const handleClearPremoves = useCallback(() => {
    setUserPremoveQueue([]);
    userPremoveQueueRef.current = [];
  }, []);
  const [bulletTelemetry, setBulletTelemetry] = useState<BulletTelemetrySnapshot | null>(null);
  const [thinkingLabel, setThinkingLabel] = useState<string>('Sẵn sàng đối đầu');
  const [activeOpeningLine, setActiveOpeningLine] = useState<string | null>(null);
  const [lastDecisionMeta, setLastDecisionMeta] = useState<{
    pacingTagVi: string;
    delayFactors: string[];
    isBlunderDoubleTake: boolean;
    isPredatorMode: boolean;
    isManicMode?: boolean;
    isEarlyShieldActive?: boolean;
    isTacticalShieldActive?: boolean;
    tacticalShieldSource?: '!!' | '!' | null;
    tacticalShieldMovesRemaining?: number;
    disrespectLabel: string | null;
    openingLineVi?: string | null;
  } | null>(null);

  const [playerSecs, setPlayerSecs] = useState<number>(INITIAL_CLOCK_SECS);
  const [botSecs, setBotSecs] = useState<number>(INITIAL_CLOCK_SECS);
  const [showHints, setShowHints] = useState<boolean>(true);
  const [muted, setMuted] = useState<boolean>(false);
  const [localExportOpen, setLocalExportOpen] = useState<boolean>(false);
  const [gameOverInfo, setGameOverInfo] = useState<{ titleVi: string; subtitleVi: string }>({
    titleVi: 'Kết thúc ván đấu',
    subtitleVi: '',
  });
  const [sessionTick, setSessionTick] = useState<number>(0);

  const appendOverlayLog = useCallback((line: string) => {
    const now = new Date();
    const ts = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}:${String(now.getSeconds()).padStart(2, '0')}`;
    setOverlayLogs((prev) => [...prev.slice(-140), `[${ts}] ${line}`]);
  }, []);

  // Keep refs synchronized
  useEffect(() => {
    gameStateRef.current = gameState;
    document.body.dataset.state = gameState;
  }, [gameState]);

  useEffect(() => {
    humiliationLevelRef.current = humiliationLevel;
  }, [humiliationLevel]);

  useEffect(() => {
    overlayPresetRef.current = overlayPreset;
  }, [overlayPreset]);

  useEffect(() => {
    autoChatEnabledRef.current = autoChatEnabled;
  }, [autoChatEnabled]);

  useEffect(() => {
    chatLangRef.current = chatLang;
  }, [chatLang]);

  useEffect(() => {
    playerColorRef.current = playerColor;
  }, [playerColor]);

  useEffect(() => {
    orientationRef.current = orientation;
  }, [orientation]);

  useEffect(() => {
    botSecsRef.current = botSecs;
  }, [botSecs]);

  useEffect(() => {
    playerSecsRef.current = playerSecs;
  }, [playerSecs]);

  useEffect(() => {
    timeControlMinsRef.current = timeControlMins;
  }, [timeControlMins]);

  useEffect(() => {
    analysisRef.current = analysis;
  }, [analysis]);

  useEffect(() => {
    moveHistoryRef.current = moveHistory;
  }, [moveHistory]);

  useEffect(() => {
    queuedPremoveRef.current = queuedPremove;
  }, [queuedPremove]);

  useEffect(() => {
    autoClickEnabledRef.current = autoClickEnabled;
  }, [autoClickEnabled]);

  const refreshBulletTelemetry = useCallback(() => {
    if (timeControlMinsRef.current > 1) {
      setBulletTelemetry(null);
      return;
    }
    const useAssistant = autoClickEnabledRef.current && assistantBulletRef.current.getBatch() !== null;
    const engine = useAssistant ? assistantBulletRef.current : botBulletRef.current;
    setBulletTelemetry(engine.getTelemetry(true));
  }, []);

  const cancelAutoClickAnim = useCallback(() => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    autoClickBusyRef.current = false;
    setAutoClickVisual({
      active: false,
      cursor: null,
      trail: [],
      clickingAt: null,
      statusText: '',
    });
  }, []);

  const clearPendingTimers = useCallback(() => {
    for (const id of timersRef.current) {
      window.clearTimeout(id);
    }
    timersRef.current = [];
    if (grudgeHintTimerRef.current !== null) {
      window.clearTimeout(grudgeHintTimerRef.current);
      grudgeHintTimerRef.current = null;
    }
    if (grudgeSolveTimerRef.current !== null) {
      window.clearTimeout(grudgeSolveTimerRef.current);
      grudgeSolveTimerRef.current = null;
    }
    if (botWatchdogTimerRef.current !== null) {
      window.clearTimeout(botWatchdogTimerRef.current);
      botWatchdogTimerRef.current = null;
    }
    if (activeStreamAbortRef.current) {
      activeStreamAbortRef.current.abort('game_reset_or_cancel');
      activeStreamAbortRef.current = null;
    }
    if (streamerRafRef.current !== null) {
      window.cancelAnimationFrame(streamerRafRef.current);
      streamerRafRef.current = null;
    }
    if (streamerFadeTimerRef.current !== null) {
      window.clearTimeout(streamerFadeTimerRef.current);
      streamerFadeTimerRef.current = null;
    }
    setStreamingThought(null);
    isShiroTypingRef.current = false;
    cancelAutoClickAnim();
  }, [cancelAutoClickAnim]);

  const scheduleTimer = useCallback((fn: () => void, ms: number) => {
    const id = window.setTimeout(() => {
      timersRef.current = timersRef.current.filter((t) => t !== id);
      fn();
    }, ms);
    timersRef.current.push(id);
    return id;
  }, []);

  const playOverlayCursorScript = useCallback((script: StreamerCursorScript, fadeMs = 360) => {
    if (!script.frames.length) return;
    if (streamerRafRef.current !== null) {
      window.cancelAnimationFrame(streamerRafRef.current);
      streamerRafRef.current = null;
    }
    if (streamerFadeTimerRef.current !== null) {
      window.clearTimeout(streamerFadeTimerRef.current);
      streamerFadeTimerRef.current = null;
    }
    const tStart = performance.now();
    let fIdx = 0;
    const trailBuf: Array<{ x: number; y: number }> = [];
    const step = (now: number) => {
      const elapsed = Math.max(0, now - tStart);
      while (fIdx < script.frames.length - 1 && script.frames[fIdx].tMs < elapsed) {
        fIdx++;
      }
      const fr = script.frames[fIdx];
      if (!fr) return;
      streamerCursorPosRef.current = { x: fr.x, y: fr.y };
      trailBuf.push({ x: fr.x, y: fr.y });
      if (trailBuf.length > 12) trailBuf.shift();
      setStreamerCursorAnim({
        frame: fr,
        trail: [...trailBuf],
        revealedArrows: fr.revealedArrows,
        activeArrowIdx: fr.activeArrowIdx,
        arrowProgress: fr.arrowProgress,
        revealedCircles: fr.revealedCircles,
        activeCircleIdx: fr.activeCircleIdx,
        circleProgress: fr.circleProgress,
        emotion: script.emotion,
      });
      if (elapsed < script.totalDurationMs) {
        streamerRafRef.current = window.requestAnimationFrame(step);
      } else {
        streamerRafRef.current = null;
        streamerFadeTimerRef.current = window.setTimeout(() => {
          setStreamerCursorAnim((prev) => ({ ...prev, frame: null, trail: [] }));
        }, fadeMs);
      }
    };
    streamerRafRef.current = window.requestAnimationFrame(step);
  }, []);

  const playShowAndTellFromText = useCallback(
    (text: string) => {
      if (!sketchArrowsEnabledRef.current || gameStateRef.current !== 'playing') return;
      if (streamerSketchEndTsRef.current > performance.now() + 80) return;
      const mentioned = extractMentionedSquaresFromText(text, 1);
      if (!mentioned.length) return;
      const target = squareToBoardXY(mentioned[0], orientationRef.current === 'b');
      const start = streamerCursorPosRef.current;
      const seg = generateWindMousePath(start.x, start.y, target.x, target.y, Math.random, {
        timeScramble: botSecsRef.current < 15,
      });
      const dt = Math.max(10, seg.durationMs / Math.max(1, seg.points.length - 1));
      let tMs = 0;
      const frames: StreamerCursorFrame[] = seg.points.slice(1).map((pt) => {
        tMs += Math.round(dt);
        return {
          x: pt.x,
          y: pt.y,
          tMs,
          gesture: 'move',
          pressing: false,
          clicking: false,
          tiltDeg: 0,
          activeArrowIdx: -1,
          arrowProgress: 0,
          revealedArrows: 0,
          activeCircleIdx: -1,
          circleProgress: 0,
          revealedCircles: 0,
          pulseIntensity: 0.85,
        };
      });
      tMs += 60;
      frames.push({
        x: target.x,
        y: target.y,
        tMs,
        gesture: 'doubleTake',
        pressing: true,
        clicking: true,
        tiltDeg: 0,
        activeArrowIdx: -1,
        arrowProgress: 0,
        revealedArrows: 0,
        activeCircleIdx: -1,
        circleProgress: 0,
        revealedCircles: 0,
        pulseIntensity: 1,
      });
      tMs += 260;
      frames.push({
        x: target.x,
        y: target.y,
        tMs,
        gesture: 'point',
        pressing: false,
        clicking: false,
        tiltDeg: 0,
        activeArrowIdx: -1,
        arrowProgress: 0,
        revealedArrows: 0,
        activeCircleIdx: -1,
        circleProgress: 0,
        revealedCircles: 0,
        pulseIntensity: 0.7,
      });
      playOverlayCursorScript({ frames, totalDurationMs: tMs, emotion: 'playful' }, 380);
    },
    [playOverlayCursorScript]
  );

  const handleLocateChatBox = useCallback(() => {
    setChatBoxStatus('scanning');
    appendOverlayLog('[CHAT] Bắt đầu tự tìm ô chat 4 tầng: HWND trình duyệt -> UIA Edit/Document -> Tab Chat -> OpenCV...');
    scheduleTimer(() => {
      setChatBoxStatus('locked');
      setChatBoxMethod('UIA/DOM');
      appendOverlayLog('[CHAT] Đã khóa chính xác ô nhập tin nhắn (UIA/DOM · tương thích Chess.com & Lichess).');
    }, 320);
  }, [appendOverlayLog, scheduleTimer]);

  const animateAndSendTaunt = useCallback(
    (taunt: HumiliationTaunt, moveNum: number, token: number) => {
      if (!autoChatEnabledRef.current) return;
      // Auto-lock chat box on first taunt if user hasn't scanned yet
      setChatBoxStatus((prev) => (prev === 'idle' ? 'locked' : prev));
      setChatBoxMethod('UIA/DOM');
      setIsBotTypingChat(true);

      const plan = buildHumanTypingPlan(taunt.text, taunt.wpm);
      // Natural human beat after moving piece before reaching for chat box (680-1250ms)
      let accMs = 680 + Math.round(Math.random() * 570);

      for (const step of plan) {
        const stepDelay = Math.max(18, Math.round(step.delayMs * 0.45));
        accMs += stepDelay;
        scheduleTimer(() => {
          if (turnTokenRef.current !== token) return;
          setLiveTypingState({
            text: step.textSoFar,
            isTypo: step.isTypo,
            wpm: taunt.wpm,
          });
        }, accMs);
      }

      scheduleTimer(() => {
        if (turnTokenRef.current !== token) return;
        setLiveTypingState(null);
        setIsBotTypingChat(false);
        setChatMessages((prev) => [
          ...prev,
          {
            id: `${taunt.id}-${Date.now()}`,
            sender: 'bot',
            text: taunt.text,
            moveNum,
            severity: taunt.severity,
          },
        ]);
        appendOverlayLog(`[CHAT] Đã gõ (${taunt.wpm} WPM · UIA/DOM): "${taunt.text}"`);
        soundFx.playTauntPing();

        // Optional realistic 2-part burst followup message
        if (taunt.followupText) {
          const fuText = taunt.followupText;
          const fuDelay = Math.min(1100, Math.max(550, Math.round((taunt.followupDelayMs || 900) * 0.7)));
          scheduleTimer(() => {
            if (turnTokenRef.current !== token || !autoChatEnabledRef.current) return;
            setLiveTypingState({ text: fuText, isTypo: false, wpm: taunt.wpm + 6 });
            scheduleTimer(() => {
              if (turnTokenRef.current !== token) return;
              setLiveTypingState(null);
              setChatMessages((prev) => [
                ...prev,
                {
                  id: `${taunt.id}-fu-${Date.now()}`,
                  sender: 'bot',
                  text: fuText,
                  moveNum,
                  severity: 'smirk',
                },
              ]);
              appendOverlayLog(`[CHAT] Burst nối tiếp: "${fuText}"`);
              soundFx.playTauntPing();
            }, 340);
          }, fuDelay);
        }
      }, accMs + 140);
    },
    [appendOverlayLog, scheduleTimer]
  );

  const handleQuickTaunt = useCallback(() => {
    const token = turnTokenRef.current;
    const mv = chessRef.current.moveNumber();
    const taunt = generateQuickTaunt(humiliationLevelRef.current, chatLangRef.current);
    setAutoChatEnabled(true);
    autoChatEnabledRef.current = true;
    animateAndSendTaunt(taunt, mv, token);
  }, [animateAndSendTaunt]);

  const checkTerminalState = useCallback(
    (chess: Chess, pColor: Color): boolean => {
      if (!chess.isGameOver()) return false;

      let titleVi = 'Ván đấu hòa';
      let subtitleVi = 'Hai bên chia điểm.';
      let playerWon = false;

      if (chess.isCheckmate()) {
        const loser = chess.turn();
        playerWon = loser !== pColor;
        titleVi = playerWon ? 'Chiến thắng tuyệt đối' : 'Bị chiếu hết không lối thoát';
        subtitleVi = playerWon
          ? `Bạn đã hạ gục ${mimicryRef.current.persona.name} bằng đòn chiếu hết.`
          : `${mimicryRef.current.persona.name} đã kết liễu bạn hoàn toàn. Thử phục thù ván mới!`;
      } else if (chess.isStalemate()) {
        titleVi = 'Hòa Pat (Stalemate)';
        subtitleVi = 'Bên đến lượt không còn nước đi hợp lệ nhưng không bị chiếu.';
      } else if (chess.isThreefoldRepetition()) {
        titleVi = 'Hòa lặp lại 3 lần';
        subtitleVi = 'Thế cờ lặp lại 3 lần liên tiếp.';
      } else if (chess.isInsufficientMaterial()) {
        titleVi = 'Hòa không đủ lực lượng';
        subtitleVi = 'Cả hai bên không còn đủ quân để chiếu hết.';
      } else if (chess.isDraw()) {
        titleVi = 'Ván đấu hòa';
        subtitleVi = 'Hòa theo luật 50 nước hoặc thế cờ bất biến.';
      }

      soundFx.playGameOver(playerWon);
      const outcomeForAvatar: 'shiro_win' | 'shiro_loss' | 'draw' = chess.isCheckmate()
        ? playerWon
          ? 'shiro_loss'
          : 'shiro_win'
        : 'draw';
      clearPendingTimers();
      turnTokenRef.current += 1;
      setGameOutcome(outcomeForAvatar);
      setGameOverInfo({ titleVi, subtitleVi });
      setIsBotThinking(false);
      setIsBotTypingChat(false);
      setGameState('gameover');

      // Record match summary into AdaptiveMemory (memory.db equivalent)
      const hist = moveHistoryRef.current;
      const pMoves = hist.filter((m) => m.color === pColor);
      const bMoves = hist.filter((m) => m.color !== pColor);
      const myAcc = pMoves.length > 0 ? pMoves.reduce((s, m) => s + m.classification.accuracy, 0) / pMoves.length : 95;
      const oppAcc = bMoves.length > 0 ? bMoves.reduce((s, m) => s + m.classification.accuracy, 0) / bMoves.length : 92;
      const resStr = chess.isCheckmate()
        ? chess.turn() === 'w'
          ? '0-1'
          : '1-0'
        : '1/2-1/2';
      const updatedMem = saveAdaptiveGame(
        {
          ts: Date.now(),
          side: pColor === 'w' ? 'WHITE' : 'BLACK',
          result: resStr,
          movesCnt: Math.ceil(hist.length / 2),
          myAcc,
          oppAcc,
          note: `(${overlayPresetRef.current})`,
        },
        pMoves.slice(0, 5).map((m) => ({ uci: m.uci, evalMy: 0.25 }))
      );
      setAdaptiveMemory(updatedMem);
      // [BRAIN & SOUL v4.1] Ghi nhận 1–2 lỗi đắt nhất + quán tính tâm lý liên ván
      const outcome: 'win' | 'draw' | 'loss' = resStr === '1/2-1/2' ? 'draw' : playerWon ? 'loss' : 'win';
      const worstCandidates = bMoves
        .filter((m) => m.classification.accuracy < 82)
        .map((m) => ({
          fenKey: normalizeFenKey(chess.fen()),
          phase: (m.moveNumber <= 10 ? 'opening' : m.moveNumber <= 28 ? 'middlegame' : 'endgame') as 'opening' | 'middlegame' | 'endgame',
          badMove: m.uci,
          humanFixMove: m.uci,
          motifTag: m.classification.accuracy < 55 ? 'piece_hang' : 'tactical_blunder',
          epLoss: Number(Math.max(0.08, (100 - m.classification.accuracy) / 260).toFixed(3)),
        }));
      const oppWeakEvents: Array<{ motif: WeaknessMotif; openingKey?: string }> = [];
      for (const pm of pMoves) {
        if (pm.classification.accuracy < 68 || pm.classification.sym === '??' || pm.classification.sym === '?') {
          const joined = (pm.motifs || []).join(' ').toLowerCase();
          let wMotif: WeaknessMotif = 'king_safety';
          if (joined.includes('bắt đôi') || joined.includes('fork')) wMotif = 'fork';
          else if (joined.includes('ghim') || joined.includes('pin')) wMotif = 'pin';
          else if (joined.includes('hàng ngang') || joined.includes('back')) wMotif = 'back_rank';
          else if (playerSecsRef.current < 20) wMotif = 'time_trouble_blunder';
          oppWeakEvents.push({ motif: wMotif, openingKey: inferGambitBranchKey(activeOpeningLine) || undefined });
        }
      }
      const nextBS = finalizeGameBrainSoul(brainSoulRef.current, outcome, oppAcc, worstCandidates, {
        gambitKey: inferGambitBranchKey(activeOpeningLine),
        heavyLoss: outcome === 'loss' && myAcc >= 80 && oppAcc < 78,
        opponentWeaknessEvents: oppWeakEvents.slice(0, 3),
      });
      brainSoulRef.current = nextBS;
      saveBrainSoulState(nextBS);
      setBrainSoulState(nextBS);
      const rMod = outcome === 'win' ? 1.0 : outcome === 'loss' ? -0.7 : 0.2;
      neuralCoreRef.current.applyOjaPlasticity(rMod);
      saveNeuralCore(neuralCoreRef.current);
      setNeuralReadout(neuralCoreRef.current.getReadout());
      // [BOND & MEMORY v4] Update long-term player relationship & record 1 zero-LLM episodic memory
      const firstBlunder = pMoves.find((m) => m.classification.sym === '??' || m.classification.sym === '?');
      const blPhase: 'opening' | 'middlegame' | 'endgame' | '' = firstBlunder
        ? firstBlunder.moveNumber <= 10
          ? 'opening'
          : firstBlunder.moveNumber <= 28
            ? 'middlegame'
            : 'endgame'
        : '';
      const relOutcome: 'player_win' | 'player_loss' | 'draw' =
        resStr === '1/2-1/2' ? 'draw' : playerWon ? 'player_win' : 'player_loss';
      const relUpdated = recordGameBondAndEpisode(relationalStoreRef.current, {
        outcome: relOutcome,
        openingTag: activeOpeningLine || '',
        gambitPlayed: Boolean(activeOpeningLine?.toLowerCase().includes('gambit')),
        blunderPhase: blPhase,
        brilliantCount: pMoves.filter((m) => m.classification.sym === '!!' || m.classification.sym === '!').length,
        blunderCount: pMoves.filter((m) => m.classification.sym === '??').length,
        maxEvalSwing: maxEvalSwingRef.current,
        promotionWin: hadPromotionWinRef.current,
      });
      relationalStoreRef.current = relUpdated.nextStore;
      saveRelationalMemory(relUpdated.nextStore);
      setRelationalStore(relUpdated.nextStore);
      appendOverlayLog(
        `[MEMORY] Đã ghi nhận ván đấu (${resStr} · Acc ${Math.round(myAcc)}%) · Cay cú ${nextBS.soul.tilt.toFixed(1)} · Mệt mỏi ${nextBS.soul.fatigue.toFixed(1)} · Bond ${relUpdated.relationship.affinity >= 0 ? '+' : ''}${relUpdated.relationship.affinity}/${relUpdated.relationship.respect}.`
      );
      return true;
    },
    [activeOpeningLine, appendOverlayLog]
  );

  const runAsyncAnalysis = useCallback(
    (targetFen: string, token: number) => {
      scheduleTimer(() => {
        if (turnTokenRef.current !== token) return;
        try {
          const posAnalysis = analyzePosition(targetFen, 2, 5, 380);
          if (turnTokenRef.current !== token) return;
          setAnalysis(posAnalysis);
        } catch {
          // Non-fatal: keep UI responsive even if analysis throws on malformed edge state
        }
      }, 35);
    },
    [scheduleTimer]
  );

  const triggerBotTurn = useCallback(
    (
      oppLastClassification: MoveClassification | null,
      token: number,
      oppThinkSec?: number,
      oppPlayedUci?: string,
      oppSweetTrap?: SweetTrapDetection | null
    ) => {
      const chess = chessRef.current;
      const pColor = playerColorRef.current;
      if (chess.isGameOver() || chess.turn() === pColor) {
        setIsBotThinking(false);
        return;
      }

      if (botWatchdogTimerRef.current !== null) {
        window.clearTimeout(botWatchdogTimerRef.current);
        botWatchdogTimerRef.current = null;
      }
      botTurnStartMsRef.current = Date.now();
      pendingBotClassificationRef.current = oppLastClassification;
      setIsBotThinking(true);
      const isBullet1m = timeControlMinsRef.current <= 1;
      setThinkingLabel(isBullet1m ? 'Bullet 1p · Kiểm tra chuỗi dự đoán...' : 'Đang đọc thế cờ...');

      // Safety watchdog: guarantees Shiro NEVER hangs permanently even if worker/stream stalls
      const armBotWatchdog = (maxWaitMs: number) => {
        if (botWatchdogTimerRef.current !== null) {
          window.clearTimeout(botWatchdogTimerRef.current);
        }
        botWatchdogTimerRef.current = window.setTimeout(() => {
          botWatchdogTimerRef.current = null;
          if (turnTokenRef.current !== token || gameStateRef.current !== 'playing') return;
          const live = chessRef.current;
          if (live.isGameOver() || live.turn() === playerColorRef.current) {
            setIsBotThinking(false);
            return;
          }
          const legal = live.moves({ verbose: true });
          if (legal.length === 0) {
            setIsBotThinking(false);
            checkTerminalState(live, playerColorRef.current);
            return;
          }
          try {
            const fb = legal[0];
            const applied = live.move({ from: fb.from, to: fb.to, promotion: fb.promotion || 'q' });
            if (!applied) {
              setIsBotThinking(false);
              return;
            }
            lastOppMoveUciRef.current = `${applied.from}${applied.to}${applied.promotion || ''}`;
            const fbFen = live.fen();
            setFen(fbFen);
            setLastMove({ from: applied.from, to: applied.to });
            setIsBotThinking(false);
            setStreamingThought(null);
            playerTurnStartRef.current = Date.now();
            appendOverlayLog(`[WATCHDOG] Đã kích hoạt nước dự phòng an toàn ${applied.san} để tránh treo Shiro.`);
            if (!checkTerminalState(live, playerColorRef.current)) {
              runAsyncAnalysis(fbFen, token);
            }
          } catch {
            setIsBotThinking(false);
          }
        }, Math.max(9000, maxWaitMs));
      };
      armBotWatchdog(10000);

      scheduleTimer(() => {
        if (turnTokenRef.current !== token) return;
        if (gameStateRef.current !== 'playing') {
          setIsBotThinking(false);
          return;
        }

        const currentFen = chessRef.current.fen();
        let simChess: Chess;
        try {
          simChess = new Chess(currentFen);
        } catch {
          setIsBotThinking(false);
          return;
        }
        const botColorNow = simChess.turn();

        // Bullet 1p Predictive Multi-Premove (4-5 move chain with miss-replanning & anti-bot self-balancing)
        let bulletMissDelayMs: number | null = null;
        let bulletNeedsReplanReason: 'INITIAL_BATCH' | 'REPLAN_ON_MISS' = 'INITIAL_BATCH';

        if (isBullet1m && oppPlayedUci) {
          const bRes = botBulletRef.current.resolveOpponentMove({
            fenAfterOppMove: currentFen,
            oppPlayedUci,
            mySide: botColorNow,
            secsLeft: botSecsRef.current,
            fastDemoScale: 0.65,
          });
          refreshBulletTelemetry();

          if (bRes.status === 'HIT' && bRes.from && bRes.to) {
            setThinkingLabel(
              bRes.balanceAdjusted ? 'Bullet 1p · Tự cân bằng nhịp mắt' : 'Bullet 1p · Đi trước khớp dự đoán'
            );
            scheduleTimer(() => {
              if (turnTokenRef.current !== token || gameStateRef.current !== 'playing') {
                setIsBotThinking(false);
                return;
              }
              const liveChess = chessRef.current;
              const mvNumBefore = liveChess.moveNumber();
              let applied;
              try {
                applied = liveChess.move({
                  from: bRes.from as Square,
                  to: bRes.to as Square,
                  promotion: bRes.promotion || 'q',
                });
              } catch {
                setIsBotThinking(false);
                return;
              }
              if (!applied) {
                setIsBotThinking(false);
                return;
              }
              if (botWatchdogTimerRef.current !== null) {
                window.clearTimeout(botWatchdogTimerRef.current);
                botWatchdogTimerRef.current = null;
              }
              lastOppMoveUciRef.current = `${applied.from}${applied.to}${applied.promotion || ''}`;

              if (liveChess.inCheck()) soundFx.playCheck();
              else if (applied.captured) soundFx.playCapture();
              else soundFx.playMove();

              const hitClass: MoveClassification = {
                sym: bRes.safetyTag === 'BOOK_THEORY' ? '📖' : '★',
                labelVi: bRes.balanceAdjusted ? 'Đi trước (Cân bằng)' : 'Đi trước Bullet 1p',
                color: '#A855F7',
                accuracy: 96,
                epLoss: 0.01,
                cpLoss: 0.05,
              };

              const newFen = liveChess.fen();
              setFen(newFen);
              setLastMove({ from: applied.from, to: applied.to });
              setLastMoveBadge({ square: applied.to, classification: hitClass });
              setIsBotThinking(false);
              setLastDecisionMeta({
                pacingTagVi: bRes.balanceAdjusted ? 'Bullet 1p · Cân bằng chống lộ bot' : 'Bullet 1p · Khớp dự đoán',
                delayFactors: bRes.balanceAdjusted
                  ? ['Bullet1p', 'AntiBotBalance']
                  : ['Bullet1p', 'PremoveHit'],
                isBlunderDoubleTake: false,
                isPredatorMode: false,
                isManicMode: true,
                isEarlyShieldActive: mvNumBefore <= EARLY_PRECISION_SHIELD_MAX_MOVE,
                disrespectLabel: null,
                openingLineVi: null,
              });
              playerTurnStartRef.current = Date.now();
              setMoveHistory((prev) => [
                ...prev,
                {
                  ply: prev.length + 1,
                  moveNumber: mvNumBefore,
                  color: botColorNow,
                  san: applied.san,
                  uci: `${applied.from}${applied.to}${applied.promotion || ''}`,
                  classification: hitClass,
                  thinkSec: Number((bRes.execDelayMs / 1000).toFixed(2)),
                },
              ]);

              appendOverlayLog(
                `[BULLET-1P] ${bRes.logTagVi} → Đối thủ đi ${applied.san} (${bRes.execDelayMs}ms${bRes.balanceAdjusted ? ' · Nhịp kiểm tra mắt' : ''}).`
              );

              if (!liveChess.isGameOver() && bRes.remainingInBatch === 0) {
                const nextBatch = botBulletRef.current.planBatch({
                  fen: newFen,
                  mySide: botColorNow,
                  reason: 'BATCH_COMPLETED',
                });
                if (nextBatch) {
                  appendOverlayLog(
                    `[BULLET-1P] Hết chuỗi cũ → Lập loạt dự đoán mới ${nextBatch.steps.length} nước (#${nextBatch.batchId}).`
                  );
                }
              }
              refreshBulletTelemetry();
              setSessionTick((t) => t + 1);
              pendingBotClassificationRef.current = null;

              if (!checkTerminalState(liveChess, pColor)) {
                runAsyncAnalysis(newFen, token);
              }
            }, bRes.execDelayMs);
            return;
          }

          if (bRes.status === 'MISS' || bRes.status === 'UNSAFE_CANCEL') {
            bulletMissDelayMs = bRes.execDelayMs;
            bulletNeedsReplanReason = 'REPLAN_ON_MISS';
            appendOverlayLog(
              `[BULLET-1P] ${bRes.logTagVi} → Hủy dự đoán cũ & đánh chuẩn theo thế cờ thực (${bRes.execDelayMs}ms).`
            );
          }
        }

        const engineStartMs = performance.now();
        let posAnalysis: PositionAnalysis;
        try {
          posAnalysis = analyzePosition(currentFen, 2, 5, 420);
        } catch {
          setIsBotThinking(false);
          return;
        }
        if (turnTokenRef.current !== token) return;
        setAnalysis(posAnalysis);

        const curBs = brainSoulRef.current;
        const opFenKey = normalizeFenKey(currentFen);
        const opMistake = curBs.mistakes.find(
          (m) =>
            m.fenKey === opFenKey &&
            m.phase === 'opening' &&
            ebbinghausRetention(Math.max(0, curBs.currentGameId - m.lastSeenGameId), m.stability) >= 0.35
        );
        const activeChatIntent = chatIntentRef.current.ttl > 0 ? chatIntentRef.current : null;
        const activeShiroFlavor = activeChatIntent && activeChatIntent.flavor !== 'NONE'
          ? activeChatIntent.flavor
          : inferNaturalShiroFlavor({
              tilt: curBs.soul.tilt,
              confidence: curBs.soul.confidence,
              fatigue: curBs.soul.fatigue,
              hasSweetTrap: Boolean(oppSweetTrap && oppSweetTrap.isSweetTrap),
            });
        const activeTempoIntent: ShiroChatTempoIntent = activeChatIntent ? activeChatIntent.tempoIntent : 'NONE';
        const activeFlavorFromChat = Boolean(activeChatIntent && activeChatIntent.flavor !== 'NONE' && activeChatIntent.fromChat);
        if (chatIntentRef.current.ttl > 0) {
          chatIntentRef.current = {
            ...chatIntentRef.current,
            ttl: chatIntentRef.current.ttl - 1,
          };
          if (chatIntentRef.current.ttl <= 0) {
            chatIntentRef.current = { flavor: 'NONE', tempoIntent: 'NONE', ttl: 0, fromChat: false };
          }
        }

        // [NEURAL v4.4] Step 24-neuron Hybrid Liquid-Spiking Micro-Circuit with real dt
        const nowSec = Date.now() / 1000;
        const dtTurn = Math.max(0.1, Math.min(60, nowSec - neuralLastStepTsRef.current));
        neuralLastStepTsRef.current = nowSec;
        const botTopEval = posAnalysis.candidates[0]?.myEval ?? 0;
        const earlyMemHit = opMistake
          ? ebbinghausRetention(Math.max(0, curBs.currentGameId - opMistake.lastSeenGameId), opMistake.stability)
          : 0;
        const nReadout = neuralCoreRef.current.step(
          buildSensoryVector({
            deltaEval: botTopEval,
            secsLeft: botSecsRef.current,
            memoryHitRetention: earlyMemHit,
            sweetTrapScore: oppSweetTrap && oppSweetTrap.isSweetTrap ? 1.0 : 0.0,
            rewardPulse: neuralRewardPulseRef.current,
            provokePulse: neuralProvokePulseRef.current,
            oppTempoScore: oppThinkSec !== undefined ? Math.max(0, Math.min(1, 1.0 - oppThinkSec / 12.0)) : 0.5,
          }),
          dtTurn,
          true,
          nowSec
        );
        neuralRewardPulseRef.current = 0;
        neuralProvokePulseRef.current = 0;
        saveNeuralCore(neuralCoreRef.current);
        setNeuralReadout(nReadout);

        // [FACETS & SHORT-HORIZON PLAN] Evaluate continuity on opponent move before locking next decision
        const fullMoveHistUci = chessRef.current
          .history({ verbose: true })
          .map((mv) => `${mv.from}${mv.to}${mv.promotion || ''}`);
        const oppMoveForPlan = lastOppMoveUciRef.current || fullMoveHistUci[fullMoveHistUci.length - 1] || '';
        const prevPlan = activePlanRef.current;
        const followupUciPrev = prevPlan?.followupBotUci || '';
        const followupLegalPrev = Boolean(
          followupUciPrev &&
            simChess
              .moves({ verbose: true })
              .some((mv) => `${mv.from}${mv.to}${mv.promotion || ''}` === followupUciPrev)
        );
        const oppEvalJumpNow = oppSweetTrap ? oppSweetTrap.evalDrop : oppLastClassification?.sym === '??' ? 2.2 : 0;
        const planCont = evaluatePlanContinuity({
          plan: prevPlan,
          oppMoveUci: oppMoveForPlan,
          isFollowupLegal: followupLegalPrev,
          followupEval: botTopEval,
          oppEvalJump: oppEvalJumpNow,
          oppHungMajor: oppLastClassification?.sym === '??' && botTopEval >= 2.2,
        });
        if (!planCont.keepPlan) {
          activePlanRef.current = null;
        }
        const pieceCountNow = simChess
          .board()
          .flat()
          .filter((cell) => cell && cell.type !== 'p' && cell.type !== 'k').length;
        const curBondRel = getOrCreateRelationship(relationalStoreRef.current);
        const nextFacet = facetControllerRef.current.update({
          dopamine: nReadout.dopamine,
          cortisol: nReadout.cortisol,
          adrenaline: nReadout.adrenaline,
          yandereSpike: nReadout.yandereSpike,
          yandereRefractory: nReadout.yandereRefractory,
          hour: new Date().getHours(),
          planStatus: planCont.status,
          isEndgame: pieceCountNow <= 6,
          evalAbs: Math.abs(botTopEval),
          affinity: curBondRel.affinity,
          respect: curBondRel.respect,
        });
        setFacetState(nextFacet);
        const effectiveTilt =
          nextFacet.facet === 'YANDERE_BERSERK' ? Math.max(curBs.soul.tilt, 8.2) : curBs.soul.tilt;

        const botFpReportPre = fairPlayMonitorRef.current.snapshot().bot;
        const botLastMovePre = simChess.history({ verbose: true }).slice(-1)[0];
        const botUnifiedMod = computeUnifiedSelfModulation(
          botFpReportPre,
          mimicryRef.current.persona.elo,
          botSecsRef.current > 0 ? botSecsRef.current : 180,
          {
            isForcedRecapture: Boolean(botLastMovePre?.captured && posAnalysis.candidates[0]?.move.captured && posAnalysis.candidates[0]?.move.to === botLastMovePre.to),
            isMateIn1: Boolean(posAnalysis.candidates[0]?.myMate === 1),
            tension: posAnalysis.tension,
          }
        );

        const decision = mimicryRef.current.chooseMove({
          chess: simChess,
          analysis: posAnalysis,
          intensity: humiliationLevelRef.current,
          oppLastClassification,
          secsLeft: botSecsRef.current > 0 ? botSecsRef.current : 180,
          totalSecs: timeControlMinsRef.current > 0 ? timeControlMinsRef.current * 60 : 180,
          oppThinkSec,
          chatLang: chatLangRef.current,
          fastDemoScale: 1.0,
          tilt: effectiveTilt,
          saltyPivot: {
            lossStreak: Math.max(0, -curBs.soul.winStreak),
            hasOpeningMemoryPenalty: Boolean(opMistake),
            penalizedUci: opMistake?.badMove,
            fatigue: curBs.soul.fatigue,
          },
          opponentWeaknessProfile: curBs.opponentWeaknesses,
          gambitWeights: curBs.gambitWeights,
          currentGameId: curBs.currentGameId,
          shiroAgencyEnabled: shiroAgencyEnabledRef.current,
          shiroFlavor: activeShiroFlavor,
          shiroFlavorFromChat: activeFlavorFromChat,
          neuralYandereSpike: nReadout.yandereSpike,
          neuralYandereRefractory: nReadout.yandereRefractory,
          unifiedModulation: botUnifiedMod,
        });

        if (!decision) {
          setIsBotThinking(false);
          checkTerminalState(chessRef.current, pColor);
          return;
        }

        if (decision.isSaltyPivot && decision.saltyPivotBark) {
          const pBark = decision.saltyPivotBark;
          appendOverlayLog(`[SOUL] Đổi vị khai cuộc (rén nhẹ): "${pBark}"`);
          setChatMessages((prev) => [
            ...prev,
            {
              id: `pivot-${Date.now()}`,
              sender: 'bot',
              text: pBark,
              moveNum: simChess.moveNumber(),
              severity: 'smirk',
            },
          ]);
        }

        const isUntimedBotClock = !Number.isFinite(botSecsRef.current) || timeControlMinsRef.current <= 0;
        const botRemainingMs = isUntimedBotClock ? 180000 : Math.max(0, Math.round(botSecsRef.current * 1000));
        const botIncrementMs = isUntimedBotClock || timeControlMinsRef.current === 3 ? 2000 : 0;
        const botLastMove = simChess.history({ verbose: true }).slice(-1)[0];
        const botProbs = estimateCandidateHumanProbs(posAnalysis.candidates);
        const clkV46Bot = computeHumanThinkClockV46({
          fen: currentFen,
          ply: simChess.history().length,
          remainingMs: botRemainingMs,
          incrementMs: botIncrementMs,
          untimed: isUntimedBotClock,
          legalMoveCount: simChess.moves().length,
          inGambitBook: Boolean(decision.openingLineVi),
          isObviousRecapture: Boolean(
            botLastMove?.captured && decision.candidate.move.captured && decision.candidate.move.to === botLastMove.to
          ),
          top1Prob: botProbs[0] ?? 0.5,
          maiaProbsTop5: botProbs,
          multiPvEvalsCp: posAnalysis.candidates.slice(0, 5).map((c) => Math.round(c.myEval * 100)),
          evalGapCp:
            posAnalysis.candidates.length >= 2
              ? Math.abs((posAnalysis.candidates[0].myEval - posAnalysis.candidates[1].myEval) * 100)
              : 999,
          phase: (posAnalysis.phase?.toLowerCase() as 'opening' | 'middlegame' | 'endgame') || 'middlegame',
          facet: nextFacet.facet,
          tilt: effectiveTilt,
          fatigue: curBs.soul.fatigue,
          isQuietPosition: !decision.candidate.move.captured && !decision.candidate.san.includes('+'),
          kaladinFlatTimingScore: botUnifiedMod.kaladinFlatInput,
          kaladinCadenceClusterRatio: botUnifiedMod.kaladinClusterInput,
          deepTankBoostMult: botUnifiedMod.deepTankBoostMult,
        });
        const elapsedEngineMs = Math.max(0, Math.round(performance.now() - engineStartMs));
        const targetThinkMs = isBullet1m
          ? bulletMissDelayMs !== null
            ? Math.max(bulletMissDelayMs, Math.min(clkV46Bot.thinkTimeMs, 1100))
            : Math.min(clkV46Bot.thinkTimeMs, 950)
          : clkV46Bot.thinkTimeMs;
        const waitMs = Math.max(0, targetThinkMs - elapsedEngineMs);

        setThinkingLabel(
          isBullet1m && bulletMissDelayMs !== null
            ? 'Bullet 1p · Lệch dự đoán, tính lại'
            : clkV46Bot.mode === 'CRITICAL_DEEP_TANK'
              ? 'Đang suy nghĩ sâu...'
              : clkV46Bot.mode === 'TIME_SCRAMBLE'
                ? 'Chạy giờ!'
                : 'Đang nghĩ...'
        );
        setSessionTick((t) => t + 1);

        // Talk-Then-Move: Step 1 locked `decision` above; Step 2 streams Shiro's thought (max 3.5s); Step 3 executes move
        const commitBotMove = () => {
          if (turnTokenRef.current !== token) return;
          if (gameStateRef.current !== 'playing') {
            setIsBotThinking(false);
            return;
          }
          // Let Shiro finish her active multi-ply streamer sketch before snapping her move (only with >=60s left)
          if (
            botSecsRef.current >= 60 &&
            arrowsWereActiveRef.current &&
            !streamerSketchPostponedRef.current &&
            streamerSketchEndTsRef.current > performance.now() + 120
          ) {
            streamerSketchPostponedRef.current = true;
            const remMs = Math.min(3800, Math.round(streamerSketchEndTsRef.current - performance.now()));
            scheduleTimer(commitBotMove, remMs);
            return;
          }

          const liveChess = chessRef.current;
          const legalBefore = liveChess.moves().length;
          const mvNumBefore = liveChess.moveNumber();
          const botColor = liveChess.turn();
          const lastHistMv = liveChess.history({ verbose: true }).slice(-1)[0];

          let applied;
          try {
            applied = liveChess.move({
              from: decision.candidate.move.from,
              to: decision.candidate.move.to,
              promotion: decision.candidate.move.promotion,
            });
          } catch {
            // Fallback to first legal move so Shiro never locks up
            const legalFb = liveChess.moves({ verbose: true });
            if (legalFb.length === 0) {
              setIsBotThinking(false);
              checkTerminalState(liveChess, pColor);
              return;
            }
            applied = liveChess.move(legalFb[0]);
          }

          if (!applied) {
            setIsBotThinking(false);
            return;
          }
          if (botWatchdogTimerRef.current !== null) {
            window.clearTimeout(botWatchdogTimerRef.current);
            botWatchdogTimerRef.current = null;
          }
          lastOppMoveUciRef.current = `${applied.from}${applied.to}${applied.promotion || ''}`;

          // Sound feedback
          if (liveChess.inCheck()) {
            soundFx.playCheck();
          } else if (applied.captured) {
            soundFx.playCapture();
          } else {
            soundFx.playMove();
          }

          // Classify bot's move against pre-move candidates
          const bestC = posAnalysis.candidates[0];
          const secondC = posAnalysis.candidates[1] || bestC;
          const botClass = classifyMove({
            playedUci: decision.candidate.uci,
            bestEvalMy: bestC.myEval,
            bestMateMy: bestC.myMate,
            secondEvalMy: secondC.myEval,
            afterEvalMy: decision.candidate.myEval,
            afterMateMy: decision.candidate.myMate,
            bestUci: bestC.uci,
            legalCount: legalBefore,
            isBook: decision.isBookMove,
            isSacrifice: decision.candidate.motifs.some((m) => m.type === 'SACRIFICE'),
          });

          const newFen = liveChess.fen();
          setFen(newFen);
          setLastMove({ from: applied.from, to: applied.to });
          setLastMoveBadge({ square: applied.to, classification: botClass });
          setIsBotThinking(false);
          if (sketchArrowsEnabledRef.current && (botClass.sym === '!!' || liveChess.isCheckmate())) {
            const celScript = buildEmoteCursorScript({
              emoteId: 'brilliant_showman',
              orientation: orientationRef.current,
              primarySquare: applied.to,
              startPos: streamerCursorPosRef.current,
            });
            playOverlayCursorScript(celScript, 420);
          }
          setLastDecisionMeta({
            pacingTagVi: decision.pacingTagVi,
            delayFactors: isBullet1m
              ? [...decision.delayFactors, bulletMissDelayMs !== null ? 'BulletReplan' : 'Bullet1p']
              : decision.delayFactors,
            isBlunderDoubleTake: decision.isBlunderDoubleTake,
            isPredatorMode: decision.isPredatorMode,
            isManicMode: decision.isManicMode,
            isEarlyShieldActive: decision.isEarlyShieldActive,
            isTacticalShieldActive: decision.isTacticalShieldActive,
            tacticalShieldSource: decision.tacticalShieldSource,
            tacticalShieldMovesRemaining: decision.tacticalShieldMovesRemaining,
            disrespectLabel: decision.disrespectLabel,
            openingLineVi: decision.openingLineVi,
          });
          if (decision.openingLineVi) {
            setActiveOpeningLine(decision.openingLineVi);
          }
          playerTurnStartRef.current = Date.now();

          const recordedSec = mimicryRef.current.thinkHistorySec[mimicryRef.current.thinkHistorySec.length - 1];
          const botThinkMs = Math.max(80, Date.now() - botTurnStartMsRef.current);
          const botFpSnap = fairPlayMonitorRef.current.recordMove(
            buildFairPlaySampleFromAnalysis({
              ply: liveChess.history().length,
              moveNumber: mvNumBefore,
              side: 'bot',
              san: applied.san,
              uci: decision.candidate.uci,
              thinkTimeMs: botThinkMs,
              clockSecsLeft: botSecsRef.current,
              phase: posAnalysis.phase,
              legalMoveCount: legalBefore,
              tension: posAnalysis.tension,
              inCheck: simChess.inCheck(),
              isBook: decision.isBookMove,
              isRecapture: Boolean(lastHistMv?.captured && applied.captured && applied.to === lastHistMv.to),
              candidates: posAnalysis.candidates,
              cpLossPawns: botClass.cpLoss,
              epLoss: botClass.epLoss,
            })
          );
          setFairPlaySnapshot(botFpSnap);
          setMoveHistory((prev) => [
            ...prev,
            {
              ply: prev.length + 1,
              moveNumber: mvNumBefore,
              color: botColor,
              san: applied.san,
              uci: decision.candidate.uci,
              classification: botClass,
              thinkSec: recordedSec,
              motifs: decision.candidate.motifs.map((m) => m.labelVi),
              disrespectLabel: decision.disrespectLabel,
            },
          ]);

          // Update cruelty meter dynamically
          setCrueltyMeter((prev) => {
            let delta = 0;
            if (decision.isPredatorMode) delta += 16;
            if (decision.disrespectLabel) delta += 12;
            if (decision.candidate.motifs.some((m) => ['FORK', 'PIN', 'DISCOVERED_CHECK', 'KING_HUNT', 'UNDERPROMOTION'].includes(m.type))) {
              delta += 10;
            }
            if (decision.candidate.myEval >= 3) delta += 6;
            if (delta === 0) delta = -2;
            return Math.max(8, Math.min(100, prev + delta));
          });

          // Emit tactical punishment log if Predator Mode triggered
          if (decision.isPredatorMode && decision.candidate.motifs.length > 0) {
            const motifText = decision.candidate.motifs.map((m) => m.labelVi).join(' · ');
            const extraLabel =
              decision.disrespectLabel && !motifText.includes(decision.disrespectLabel)
                ? ` (${decision.disrespectLabel})`
                : '';
            setChatMessages((prev) => [
              ...prev,
              {
                id: `sys-${Date.now()}-${Math.random()}`,
                sender: 'system',
                text: `${decision.isBlunderDoubleTake ? 'Blunder Double-Take kích hoạt · ' : ''}Trừng phạt bằng ${applied.san}: ${motifText}${extraLabel}.`,
                moveNum: mvNumBefore,
                severity: 'info',
              },
            ]);
          }

          // Human typing animation (WPM + typo/backspace) into chat box
          if (decision.taunt) {
            animateAndSendTaunt(decision.taunt, mvNumBefore, token);
          }

          const factorTxt = decision.delayFactors.length > 0 ? ` [${decision.delayFactors.join('+')}]` : '';
          const bookTxt = decision.openingLineVi ? ` [BOOK: ${decision.openingLineVi}]` : '';
          const shieldTxt = decision.isEarlyShieldActive && !decision.isBookMove ? ' [SHIELD ≤20]' : '';
          const tactShieldTxt = decision.isTacticalShieldActive && decision.tacticalShieldSource
            ? ` [KHIÊN ${decision.tacticalShieldSource} · ${decision.tacticalShieldMovesRemaining}n]`
            : '';
          const trigTxt = decision.triggeredShieldSym
            ? ` [KÍCH HOẠT KHIÊN ${decision.triggeredShieldSym}: ${decision.triggeredShieldSym === '!!' ? 5 : 3} NƯỚC]`
            : '';
          const modeTxt = decision.isPredatorMode ? ' [SĂN MỒI]' : decision.isManicMode ? ' [ĐIÊN CUỒNG]' : '';
          appendOverlayLog(
            `[ENGINE] Đối thủ đi ${applied.san} (${botClass.sym} · ${decision.pacingTagVi})${factorTxt}${bookTxt}${shieldTxt}${tactShieldTxt}${trigTxt}${modeTxt}`
          );

          // In Bullet 1p, immediately pre-plan a fresh 4-5 move prediction batch after bot's move!
          if (isBullet1m && !liveChess.isGameOver()) {
            const newBatch = botBulletRef.current.planBatch({
              fen: newFen,
              mySide: botColor,
              reason: bulletNeedsReplanReason,
            });
            if (newBatch) {
              const preview = newBatch.steps.map((s) => `${s.expectedOppSan}→${s.myPremoveSan}`).join(' · ');
              appendOverlayLog(
                `[BULLET-1P] Đã dự đoán trước ${newBatch.steps.length} nước (#${newBatch.batchId}): ${preview}`
              );
            }
            refreshBulletTelemetry();
          }

          setSessionTick((t) => t + 1);
          pendingBotClassificationRef.current = null;

          if (!checkTerminalState(liveChess, pColor)) {
            runAsyncAnalysis(newFen, token);
          }
        };

        const pendingMsg = pendingUserChatRef.current;
        if (pendingMsg) pendingUserChatRef.current = '';

        // [COGNITIVE STREAMER] 1) Human Trap Detector (SWEET_TRAP)
        const activeSweetTrap = oppSweetTrap && oppSweetTrap.isSweetTrap ? oppSweetTrap : null;

        // [COGNITIVE STREAMER] 2) Ebbinghaus Fading Memory + CHREST 3x3 King-Zone Chunk
        const bsNow = brainSoulRef.current;
        const botKingChunk = extractKingZoneChunk(currentFen, botColorNow);
        const exactMem = bsNow.mistakes.find((m) => m.fenKey === opFenKey);
        const kingChunkMem =
          !exactMem && botKingChunk && botKingChunk.dangerScore >= 4.2
            ? bsNow.mistakes.find((m) => m.motifTag === 'king_safety' || m.motifTag === 'back_rank')
            : undefined;
        const matchedMem = exactMem || kingChunkMem;
        const memRet = matchedMem
          ? ebbinghausRetention(Math.max(0, bsNow.currentGameId - matchedMem.lastSeenGameId), matchedMem.stability)
          : 0;
        const memoryCue = classifyFadingMemory(memRet, {
          motifLabel: matchedMem ? formatMotifLabelVi(matchedMem.motifTag) : '',
          isKingZoneChunk: Boolean(!exactMem && kingChunkMem),
        });

        // [LINK 4] Muscle Memory cursor profile from Ebbinghaus stability + hitCount
        const mmProfile = matchedMem
          ? classifyMuscleMemory(matchedMem.hitCount, matchedMem.stability, memRet)
          : classifyMuscleMemory(0, 0, 0);

        // [LINK 3] Ultra-short Milestone Tag (~8-12 tokens)
        let milestoneTag = decision.milestoneTag || '';
        if (!milestoneTag && matchedMem && mmProfile.tier === 'MASTERED') {
          milestoneTag = buildMilestoneTag({ kind: 'MUSCLE_MEMORY_SNAP' });
        } else if (!milestoneTag && matchedMem && memoryCue.tier === 'CLEAR_MEMORY') {
          milestoneTag = buildMilestoneTag({ kind: 'DODGED_OLD_TRAP', isFirstDodge: matchedMem.hitCount <= 1 });
        }

        // [COGNITIVE STREAMER] 3) Caïssa-Lite Fact Grounding + 3-ply Greedy Short-Horizon Plan If-Line
        const shiroLangNow = normalizeShiroChatLang(chatLangRef.current);
        const boardFact = extractCaissaLiteFact(currentFen, decision.candidate.move, shiroLangNow);
        const shortPlan = buildGreedyShortPlan({
          fen: currentFen,
          firstMove: decision.candidate.move,
          maxPly: 3,
          currentEval: decision.candidate.myEval,
          moveHistoryUci: fullMoveHistUci,
        });
        activePlanRef.current = shortPlan;
        const ifLineEn = translateIfLineEn(boardFact?.line || '', shortPlan);
        const planStatusNow: PlanStatus = planCont.status;
        const cognitiveMetaBase: ShiroCognitiveMeta = {
          eventFlag: activeSweetTrap?.eventFlag || '',
          sweetTrapBadge: activeSweetTrap?.badgeVi || '',
          memoryTier: memoryCue.tier,
          memoryRetention: memoryCue.retention,
          memoryBadge: memoryCue.badgeVi || '',
          milestoneTag: milestoneTag || undefined,
          boardFactLine: boardFact?.line || '',
          neuralTagVi: nReadout.neuralTagVi || undefined,
          facetLabel: nextFacet.badgeLabel,
          planStatus: planStatusNow,
          ifLineEn: ifLineEn || undefined,
          hasHesitate: memoryCue.requiresHesitateMarker,
        };

        // Muscle Memory timing: MASTERED is slightly brisker without crushing middlegame pacing; LEARNING pauses
        const isSnapOrScramble = clkV46Bot.mode === 'SNAP_MOVE' || clkV46Bot.mode === 'TIME_SCRAMBLE';
        const baseEffectiveWaitMs =
          mmProfile.tier === 'MASTERED' && !isSnapOrScramble
            ? Math.max(Math.min(waitMs, 1800), Math.round(waitMs * 0.78))
            : waitMs + memoryCue.extraPauseMs;

        // [BOUNDED TEMPO OVERRIDE] Modulate thinking rhythm within strict safety locks (0 LLM tokens)
        const tempoRes = shiroAgencyEnabledRef.current
          ? computeShiroTempoOverride({
              baseDelaySec: baseEffectiveWaitMs / 1000,
              secsLeft: botSecsRef.current,
              isBullet: isBullet1m,
              tilt: bsNow.soul.tilt,
              confidence: bsNow.soul.confidence,
              isSweetTrap: Boolean(activeSweetTrap),
              hasHesitate: memoryCue.requiresHesitateMarker,
              chatTempoIntent: activeTempoIntent,
              cursorStyle: mmProfile.tier === 'MASTERED' ? 'snappy' : undefined,
            })
          : {
              mode: 'NORMAL' as const,
              multiplier: 1,
              adjustedDelaySec: baseEffectiveWaitMs / 1000,
              blockedByClock: false,
              labelVi: '',
            };
        // Never allow agency's 4.5s dramatic-pause cap to shorten an already-planned deep tank
        const preservedDelaySec =
          tempoRes.multiplier >= 1.0
            ? Math.max(baseEffectiveWaitMs / 1000, tempoRes.adjustedDelaySec)
            : tempoRes.adjustedDelaySec;
        const refractoryMult = nReadout.yandereRefractory ? 1.22 : 1.0;
        const planExtraMs = Math.round(planCont.extraPauseSec * 1000);
        const effectiveWaitMs = Math.max(
          isSnapOrScramble ? 180 : 900,
          Math.round(preservedDelaySec * refractoryMult * nextFacet.tempoMult * planCont.tempoMult * 1000) + planExtraMs
        );
        cognitiveMetaBase.flavorLabelVi = decision.flavorLabelVi || undefined;
        cognitiveMetaBase.tempoLabelVi = tempoRes.labelVi || undefined;

        if (decision.flavorLabelVi || tempoRes.labelVi) {
          const agencyParts = [
            decision.flavorLabelVi ? `${decision.flavorLabelVi}${decision.flavorReasonVi ? ` (${decision.flavorReasonVi})` : ''}` : '',
            tempoRes.labelVi ? `${tempoRes.labelVi} (${tempoRes.multiplier.toFixed(2)}x)` : '',
          ].filter(Boolean);
          const agencyLine = agencyParts.join(' · ');
          setLastAgencyNote(agencyLine);
          appendOverlayLog(`[AGENCY] ${agencyLine}`);
        } else if (tempoRes.blockedByClock && shiroAgencyEnabledRef.current) {
          appendOverlayLog('[AGENCY] Khóa an toàn đồng hồ thấp → giữ nguyên nhịp chuẩn.');
        }

        if (activeSweetTrap) {
          appendOverlayLog(`[COGNITIVE] ${activeSweetTrap.badgeVi} · Cờ hiệu SWEET_TRAP`);
        }
        if (milestoneTag) {
          appendOverlayLog(`[MILESTONE] ${milestoneTag}`);
        }
        if (memoryCue.tier !== 'NONE') {
          appendOverlayLog(
            `[CHREST-MEM] ${memoryCue.tier} (${Math.round(memoryCue.retention * 100)}%) · ${mmProfile.tier}${memoryCue.isKingZoneChunk ? ' · Cụm Vua 3x3' : ''}${memoryCue.extraPauseMs > 0 && mmProfile.tier !== 'MASTERED' ? ` · +${memoryCue.extraPauseMs}ms [HESITATE]` : ''}`
          );
        }

        const isGambitSacNow = decision.candidate.motifs.some((m) => m.type === 'SACRIFICE');
        const isBigCaptureNow = Boolean(
          decision.candidate.move.captured && decision.candidate.move.captured !== 'p'
        );
        const givesCheckNow = decision.candidate.san.includes('+') || decision.candidate.san.includes('#');
        const evalNow = decision.candidate.evalWhite;
        const evalSwingNow = lastShiroEvalRef.current !== null ? evalNow - lastShiroEvalRef.current : 0;
        const facetSwitchedNow = nextFacet.facet !== lastShiroFacetRef.current;
        const isFirstMoveNow = simChess.history().length <= 1;
        const isPeakTurn = Boolean(
          activeSweetTrap ||
          memoryCue.tier !== 'NONE' ||
          decision.isBlunderDoubleTake ||
          decision.isPredatorMode ||
          decision.isSaltyPivot ||
          decision.taunt ||
          decision.candidate.motifs.length > 0
        );
        const invokeCheck = shouldInvokeShiroLlm({
          aiChatEnabled: aiChatEnabledRef.current,
          cloudConfigured: cloudShiroConfiguredRef.current,
          secsLeft: botSecsRef.current,
          plannedDelayMs: effectiveWaitMs,
          isRecaptureOrPremove: decision.isFastReflex,
          isUserChat: Boolean(pendingMsg),
          isPeakEvent: isPeakTurn,
          moveBadge: oppLastClassification?.sym || '',
          isGambitSac: isGambitSacNow,
          isBigCapture: isBigCaptureNow,
          givesCheck: givesCheckNow,
          evalSwing: evalSwingNow,
          facetSwitched: facetSwitchedNow,
          yandereSpike: nReadout.yandereSpike,
          quietMovesSinceLastTalk: quietMovesSinceTalkRef.current,
          quotaGuard: shiroQuotaRef.current,
        });
        lastShiroEvalRef.current = evalNow;
        lastShiroFacetRef.current = nextFacet.facet;

        const mvDesc = (shiroLangNow === 'en' ? describeMoveNaturalEn : describeMoveNaturalVi)({
          san: decision.candidate.san,
          uci: decision.candidate.uci,
          isCapture: Boolean(decision.candidate.move.captured),
          isCheck: givesCheckNow,
          isCastling: decision.candidate.san === 'O-O' || decision.candidate.san === 'O-O-O',
          isGambitSac: isGambitSacNow,
          openingLabel: decision.openingLineVi,
        });
        const evalTextNow = `${evalNow >= 0 ? '+' : ''}${evalNow.toFixed(2)}`;
        if (Math.abs(evalSwingNow) > maxEvalSwingRef.current) {
          maxEvalSwingRef.current = Math.abs(evalSwingNow);
        }
        const curBondRelForTalk = getOrCreateRelationship(relationalStoreRef.current);
        const activeGameKey = `web-g-${shiroGameSeqRef.current}`;
        const pickedMem = selectRecallableMemory(relationalStoreRef.current.memories, {
          opponentId: curBondRelForTalk.opponentId,
          openingTag: decision.openingLineVi || activeOpeningLine || '',
          recalledIdsInGame: recalledMemoryIdsRef.current,
          currentGameKey: activeGameKey,
        });
        const bondMemoryLineNow = formatGambitLoreBlock(
          curBondRelForTalk,
          decision.openingLineVi || activeOpeningLine || '',
          pickedMem
        );
        if (pickedMem) {
          recalledMemoryIdsRef.current.add(pickedMem.id);
          const markedStore = markMemoryRecalledInStore(relationalStoreRef.current, pickedMem.id, activeGameKey);
          relationalStoreRef.current = markedStore;
          saveRelationalMemory(markedStore);
          setRelationalStore(markedStore);
        }
        const interruptedThisTurn = wasInterruptedRef.current;
        wasInterruptedRef.current = false;
        const rawFallbackCog =
          !nReadout.yandereRefractory && (activeSweetTrap || memoryCue.tier !== 'NONE' || milestoneTag || nReadout.yandereSpike || interruptedThisTurn)
            ? buildOfflineShiroReply({
                userMessage: pendingMsg,
                tilt: bsNow.soul.tilt,
                confidence: bsNow.soul.confidence,
                fatigue: bsNow.soul.fatigue,
                isMoveContext: true,
                isGambitSac: isGambitSacNow,
                eventFlag: activeSweetTrap?.eventFlag || '',
                memoryTier: memoryCue.tier,
                memoryMotifLabel: memoryCue.motifLabel,
                milestoneTag,
                neuralTagVi: nReadout.neuralTagVi || undefined,
                neuralTagEn: nReadout.neuralTagEn || undefined,
                boardFact: boardFact?.line,
                ifLine: ifLineEn || undefined,
                gambitName: decision.openingLineVi || undefined,
                evalText: evalTextNow,
                evalSwing: evalSwingNow,
                moveDesc: mvDesc,
                facet: nextFacet.facet,
                planStatus: planStatusNow,
                bondMemoryLine: bondMemoryLineNow,
                chatLanguage: shiroLangNow,
              })
            : '';
        const fallbackCognitiveReply = rawFallbackCog
          ? decorateOfflineDialogue(
              rawFallbackCog,
              nextFacet.facet,
              interruptedThisTurn
                ? 'interrupt'
                : activeSweetTrap
                  ? 'sweet_trap'
                  : nReadout.yandereSpike
                    ? 'blunder'
                    : 'quiet'
            )
          : '';

        if (invokeCheck.ok) {
          quietMovesSinceTalkRef.current = 0;
          const mvStartMs = Date.now();
          const syncPlan = computeTalkSyncPlan({
            secsLeft: botSecsRef.current,
            isFirstMove: isFirstMoveNow,
          });
          const gameSeq = shiroGameSeqRef.current;
          const startPly = simChess.history().length;
          let moveCommitted = false;
          let budgetTimerId: number | null = null;
          if (activeStreamAbortRef.current) {
            activeStreamAbortRef.current.abort('superseded_stream');
          }
          const streamCtrl = new AbortController();
          activeStreamAbortRef.current = streamCtrl;

          const safeCommitBotMove = () => {
            if (moveCommitted) return;
            moveCommitted = true;
            if (budgetTimerId !== null) {
              window.clearTimeout(budgetTimerId);
              timersRef.current = timersRef.current.filter((t) => t !== budgetTimerId);
              budgetTimerId = null;
            }
            if (turnTokenRef.current !== token) return;
            commitBotMove();
          };
          const isTurnStillRelevant = () =>
            turnTokenRef.current === token &&
            shiroGameSeqRef.current === gameSeq &&
            gameStateRef.current === 'playing' &&
            chessRef.current.history().length - startPly <= 2;

          const moodInfo = getCuteMoodDisplay(bsNow.soul, {
            isGambitHunt: Boolean(decision.isManicMode || decision.openingLineVi?.toLowerCase().includes('gambit')),
            isAfterBlunder: Boolean(decision.isBlunderDoubleTake),
          });
          const fallbackTxt =
            fallbackCognitiveReply ||
            (shiroLangNow === 'vi' ? decision.taunt?.text : '') ||
            buildOfflineShiroReply({
              userMessage: pendingMsg,
              tilt: bsNow.soul.tilt,
              confidence: bsNow.soul.confidence,
              fatigue: bsNow.soul.fatigue,
              isMoveContext: true,
              isGambitSac: isGambitSacNow,
              boardFact: boardFact?.line,
              ifLine: ifLineEn || undefined,
              gambitName: decision.openingLineVi || undefined,
              evalText: evalTextNow,
              evalSwing: evalSwingNow,
              moveDesc: mvDesc,
              facet: nextFacet.facet,
              planStatus: planStatusNow,
              bondMemoryLine: bondMemoryLineNow,
              chatLanguage: shiroLangNow,
            });
          shiroQuotaRef.current.record();
          setThinkingLabel(
            shiroLangNow === 'en'
              ? memoryCue.tier === 'FADING_MEMORY'
                ? 'Shiro is recalling an old trap...'
                : 'Shiro is muttering her thoughts...'
              : memoryCue.tier === 'FADING_MEMORY'
                ? 'Shiro đang khựng nhớ lại bẫy cũ...'
                : 'Shiro đang lẩm bẩm suy nghĩ...'
          );
          setStreamingThought('');
          const recentHistory: ShiroHistoryTurn[] = chatMessagesRef.current
            .filter((m) => m.sender === 'user' || m.sender === 'bot')
            .slice(-6)
            .map((m) => ({
              role: m.sender === 'user' ? 'user' : 'assistant',
              content: m.text.slice(0, 180),
            }));

          if (syncPlan.moveFirstImmediate) {
            // Dong ho < 60s hoac nuoc dau tien: cho du target thinkTimeMs tru elapsed, KHONG huy Cloud stream
            scheduleTimer(safeCommitBotMove, effectiveWaitMs);
          } else {
            // Dong ho >= 60s: cho du target thinkTimeMs, duoc track trong timersRef de reset/undo huy sạch
            budgetTimerId = scheduleTimer(safeCommitBotMove, Math.max(syncPlan.waitBudgetMs, effectiveWaitMs));
          }
          armBotWatchdog(Math.max(effectiveWaitMs, syncPlan.waitBudgetMs) + 4500);

          void streamShiroThought({
            context: {
              moodLabel: moodInfo.labelVi,
              tilt: bsNow.soul.tilt,
              confidence: bsNow.soul.confidence,
              fatigue: bsNow.soul.fatigue,
              evalText: evalTextNow,
              eventFlag: activeSweetTrap?.eventFlag || '',
              maiaTrapProb: activeSweetTrap?.maiaProb,
              evalDrop: activeSweetTrap?.evalDrop,
              memoryTier: memoryCue.tier,
              memoryRetention: memoryCue.retention,
              memoryMotifLabel: memoryCue.motifLabel,
              milestoneTag: milestoneTag || undefined,
              neuralTagVi: nReadout.neuralTagVi || undefined,
              neuralTagEn: nReadout.neuralTagEn || undefined,
              kingZoneSummary: shiroLangNow === 'en' ? botKingChunk?.summaryEn : botKingChunk?.summaryVi,
              boardFact: boardFact?.line,
              eventDesc:
                shiroLangNow === 'en'
                  ? activeSweetTrap
                    ? 'Player walked into a natural-looking trap (SWEET_TRAP)'
                    : decision.isBlunderDoubleTake
                      ? 'Player blundered badly'
                      : decision.isSaltyPivot
                        ? 'Switching opening flavor because player memorized the old line'
                        : decision.openingLineVi
                          ? `Playing pet line ${decision.openingLineVi}`
                          : 'Hunting the king'
                  : activeSweetTrap
                    ? 'Anh dính bẫy tâm lý người thật (SWEET_TRAP)'
                    : decision.isBlunderDoubleTake
                      ? 'Anh vừa đi hớ cực đau'
                      : decision.isSaltyPivot
                        ? 'Em đổi vị khai cuộc vì bài cũ bị thuộc'
                        : decision.openingLineVi
                          ? `Đang chơi bài tủ ${decision.openingLineVi}`
                          : 'Đang săn Vua',
              decidedMoveDesc: mvDesc,
              facet: nextFacet.facet,
              planStatus: planStatusNow,
              playerTriggerTag: lastPlayerTriggerTagRef.current || undefined,
              ifLine: ifLineEn || undefined,
              bondMemoryLine: bondMemoryLineNow,
              userMessage: pendingMsg || undefined,
              recentHistory,
              chatLanguage: shiroLangNow,
            },
            offlineFallbackText: fallbackTxt,
            timeoutMs: syncPlan.asyncTimeoutMs,
            externalSignal: streamCtrl.signal,
            onDelta: (_delta, fullSoFar) => {
              if (isTurnStillRelevant()) {
                setStreamingThought(fullSoFar);
              }
            },
          }).then((res) => {
            if (activeStreamAbortRef.current === streamCtrl) {
              activeStreamAbortRef.current = null;
            }
            if (isTurnStillRelevant()) {
              setStreamingThought(null);
              if (res.text) {
                setChatMessages((prev) => [
                  ...prev,
                  {
                    id: `shiro-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
                    sender: 'bot',
                    senderLabel: 'Kurogane Shiro',
                    text: res.text,
                    moveNum: simChess.moveNumber(),
                    severity: res.usedLlm || activeSweetTrap ? 'smirk' : 'info',
                    cognitive: {
                      ...cognitiveMetaBase,
                      hasHesitate: Boolean(res.hasHesitate || memoryCue.requiresHesitateMarker),
                    },
                  },
                ]);
                appendOverlayLog(
                  res.usedLlm
                    ? `[AI-CHAT] Cloud (${res.elapsedMs}ms): "${res.text}"`
                    : `[AI-CHAT] Fallback Offline (${res.fallbackReason}): "${res.text}"`
                );
              }
            }
            if (!moveCommitted && turnTokenRef.current === token) {
              if (budgetTimerId !== null) {
                window.clearTimeout(budgetTimerId);
                timersRef.current = timersRef.current.filter((t) => t !== budgetTimerId);
                budgetTimerId = null;
              }
              const remainingNaturalMs = computePostStreamWaitMs(effectiveWaitMs, Date.now() - mvStartMs);
              if (remainingNaturalMs > 0) {
                scheduleTimer(safeCommitBotMove, remainingNaturalMs);
              } else {
                safeCommitBotMove();
              }
            }
          });
        } else {
          quietMovesSinceTalkRef.current += 1;
          if (fallbackCognitiveReply) {
            const parsedOff = extractHesitateMarker(fallbackCognitiveReply);
            setChatMessages((prev) => [
              ...prev,
              {
                id: `shiro-cog-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
                sender: 'bot',
                senderLabel: 'Kurogane Shiro',
                text: parsedOff.cleanText,
                moveNum: simChess.moveNumber(),
                severity: activeSweetTrap ? 'bite' : 'smirk',
                cognitive: {
                  ...cognitiveMetaBase,
                  hasHesitate: Boolean(parsedOff.hasHesitate || memoryCue.requiresHesitateMarker),
                },
              },
            ]);
            appendOverlayLog(`[COGNITIVE] Offline Shiro: "${parsedOff.cleanText}"`);
          }
          // Wait human-like cognitive duration (including Blunder Double-Take disbelief pause & fading memory hesitate pause)
          armBotWatchdog(effectiveWaitMs + 4500);
          scheduleTimer(commitBotMove, effectiveWaitMs);
        }
      }, 40);
    },
    [animateAndSendTaunt, appendOverlayLog, checkTerminalState, refreshBulletTelemetry, runAsyncAnalysis, scheduleTimer]
  );

  const startNewGame = useCallback(
    (overrides?: { archetype?: string; elo?: number; color?: Color }) => {
      clearPendingTimers();
      turnTokenRef.current += 1;
      const token = turnTokenRef.current;

      const arch = overrides?.archetype ?? selectedArchetype;
      const elo = overrides?.elo ?? botElo;
      const pColor = overrides?.color ?? playerColor;
      shiroGameSeqRef.current += 1;
      const matchId = `match-${shiroGameSeqRef.current}-${Date.now()}`;

      mimicryRef.current.reset(arch, elo, humiliationLevelRef.current, matchId);
      assistantMimicryRef.current.reset(arch, elo, humiliationLevelRef.current, `${matchId}-assist`);
      setFairPlaySnapshot(fairPlayMonitorRef.current.reset(matchId));
      botBulletRef.current.reset();
      assistantBulletRef.current.reset();
      lastOppMoveUciRef.current = null;
      activePlanRef.current = null;
      coachCooldownRef.current.reset();
      prevWasEndgameRef.current = false;
      marathon50SeenRef.current = false;
      lastPlayerTriggerTagRef.current = '';
      quietMovesSinceTalkRef.current = 0;
      lastShiroEvalRef.current = null;
      lastShiroFacetRef.current = 'TRICKSTER';
      recalledMemoryIdsRef.current = new Set();
      maxEvalSwingRef.current = 0;
      hadPromotionWinRef.current = false;
      prevEvalSnapshotRef.current = { fen: '', evalWhite: 0 };
      lastArrowSigRef.current = '';
      latestArrowTagRef.current = '';
      arrowsWereActiveRef.current = true;
      streamerSketchEndTsRef.current = 0;
      streamerSketchPostponedRef.current = false;
      chatIntentRef.current = { flavor: 'NONE', tempoIntent: 'NONE', ttl: 0, fromChat: false };
      pendingUserChatRef.current = '';
      wasInterruptedRef.current = false;
      interruptStreakRef.current = 0;
      lastIdleChatterTsRef.current = 0;
      setActiveGrudgePuzzle(null);
      setGrudgeHintVisible(false);
      setGrudgeStatusNote('');
      setCoachReaction(null);
      setGameOutcome('playing');
      setStreamerCursorAnim({
        frame: null,
        trail: [],
        revealedArrows: 0,
        activeArrowIdx: -1,
        arrowProgress: 0,
        revealedCircles: 0,
        activeCircleIdx: -1,
        circleProgress: 0,
        emotion: 'playful',
      });
      const fresh = new Chess();
      chessRef.current = fresh;
      const startFen = fresh.fen();

      setFen(startFen);
      setOrientation(pColor);
      orientationRef.current = pColor;
      playerColorRef.current = pColor;
      setLastMove(null);
      setLastMoveBadge(null);
      setAnalysis(null);
      analysisRef.current = null;
      setMoveHistory([]);
      moveHistoryRef.current = [];
      setChatMessages([]);
      setCrueltyMeter(22);
      setIsBotThinking(false);
      setIsBotTypingChat(false);
      setQueuedPremove(null);
      queuedPremoveRef.current = null;
      setUserPremoveQueue([]);
      userPremoveQueueRef.current = [];
      setShiroTextSource(null);
      setIsSketchAnimating(false);
      setLiveTypingState(null);
      setThinkingLabel('Sẵn sàng đối đầu');
      setActiveOpeningLine(null);
      setLastDecisionMeta(null);
      playerTurnStartRef.current = Date.now();
      clockLastTickRef.current = performance.now();
      const startClockSecs = timeControlMinsRef.current * 60;
      playerSecsRef.current = startClockSecs;
      botSecsRef.current = startClockSecs;
      setPlayerSecs(startClockSecs);
      setBotSecs(startClockSecs);
      pendingBotClassificationRef.current = null;
      setSessionTick((t) => t + 1);
      setGameState('playing');
      gameStateRef.current = 'playing';
      appendOverlayLog(
        `[SYSTEM] Đồng bộ bàn cờ mới · Bạn cầm ${pColor === 'w' ? 'Trắng' : 'Đen'} · Preset ${overlayPresetRef.current} · ${timeControlMinsRef.current}p${timeControlMinsRef.current <= 1 ? ' (Bullet Dự đoán chuẩn 1 nước + Cân bằng chống lộ bot)' : ''}.`
      );

      if (timeControlMinsRef.current <= 1) {
        if (pColor === 'w') {
          // Bot is Black: pre-plan 4-5 moves from starting position so move 1 can already respond!
          botBulletRef.current.planBatch({ fen: startFen, mySide: 'b', reason: 'INITIAL_BATCH' });
        }
        refreshBulletTelemetry();
      } else {
        setBulletTelemetry(null);
      }

      if (pColor === 'b') {
        // Bot plays White immediately
        scheduleTimer(() => {
          triggerBotTurn(null, token);
        }, 80);
      } else {
        runAsyncAnalysis(startFen, token);
      }
    },
    [appendOverlayLog, botElo, clearPendingTimers, playerColor, refreshBulletTelemetry, runAsyncAnalysis, scheduleTimer, selectedArchetype, triggerBotTurn]
  );

  // Instant Blunder Punishment Showcase Scenario
  const loadBlunderDemo = useCallback(() => {
    clearPendingTimers();
    turnTokenRef.current += 1;
    const token = turnTokenRef.current;

    const demoChess = new Chess(BLUNDER_DEMO_FEN);
    chessRef.current = demoChess;
    setPlayerColor('w');
    playerColorRef.current = 'w';
    setOrientation('w');
    setFen(BLUNDER_DEMO_FEN);
    setLastMove({ from: 'd1', to: 'd5' });

    const blunderClass: MoveClassification = {
      sym: '??',
      labelVi: 'Ngớ ngẩn (Treo Hậu)',
      color: '#EF4444',
      accuracy: 8,
      epLoss: 0.48,
      cpLoss: 8.5,
    };

    setLastMoveBadge({ square: 'd5', classification: blunderClass });
    setMoveHistory([
      {
        ply: 1,
        moveNumber: 4,
        color: 'w',
        san: 'Qd5',
        uci: 'd1d5',
        classification: blunderClass,
      },
    ]);
    setChatMessages([
      {
        id: `demo-sys-${Date.now()}`,
        sender: 'system',
        text: 'Tình huống thử nghiệm: Trắng vừa đi Qd5?? treo thẳng Hậu không quân bảo vệ. Quan sát Blunder Double-Take & đòn Sỉ nhục từ đối thủ!',
        moveNum: 4,
        severity: 'info',
      },
    ]);
    setCrueltyMeter(68);
    setIsBotTypingChat(false);
    setLiveTypingState(null);
    setGameState('playing');
    soundFx.playBlunderSting();

    const demoSweetTrap = detectSweetTrap(0.31, 8.5);
    coachCooldownRef.current.reset();
    lastPlayerTriggerTagRef.current = 'player_??';
    setCoachReaction(
      buildInstantCoachReaction({
        trigger: 'player_blunder',
        classification: blunderClass,
        facet: facetControllerRef.current.snapshot().facet,
        lang: normalizeShiroChatLang(chatLangRef.current),
        cooldown: coachCooldownRef.current,
        moveNumber: 4,
        promptTag: 'player_??',
      })
    );
    scheduleTimer(() => {
      triggerBotTurn(blunderClass, token, 8.6, 'd1d5', demoSweetTrap);
    }, 80);
  }, [clearPendingTimers, scheduleTimer, triggerBotTurn]);

  const handlePlayerMove = useCallback(
    (from: Square, to: Square, promotion?: PieceSymbol) => {
      if (activeGrudgePuzzle) {
        const puzChess = new Chess(activeGrudgePuzzle.fenBefore);
        let tried;
        try {
          tried = puzChess.move({ from, to, promotion: promotion || 'q' });
        } catch {
          return;
        }
        if (!tried) return;
        const triedUci = `${tried.from}${tried.to}${tried.promotion || ''}`.toLowerCase();
        const bestUci = (activeGrudgePuzzle.bestSolutionPv.split(/\s+/)[0] || '').toLowerCase();
        const isSolved = Boolean(bestUci && triedUci === bestUci);
        const langNow = normalizeShiroChatLang(chatLangRef.current);
        const graded = gradeWeaknessPuzzle(weaknessStoreRef.current, activeGrudgePuzzle.id, isSolved, { lang: langNow });
        weaknessStoreRef.current = graded.nextStore;
        saveWeaknessPuzzleStore(graded.nextStore);
        setWeaknessStore(graded.nextStore);
        if (grudgeHintTimerRef.current !== null) {
          window.clearTimeout(grudgeHintTimerRef.current);
          grudgeHintTimerRef.current = null;
        }
        if (isSolved) {
          soundFx.playMove();
          const curRel = getOrCreateRelationship(relationalStoreRef.current);
          const nextRelStore: RelationalMemoryStore = {
            ...relationalStoreRef.current,
            relationships: {
              ...relationalStoreRef.current.relationships,
              [curRel.opponentId]: {
                ...curRel,
                respect: Math.min(100, curRel.respect + graded.respectDelta),
                affinity: Math.min(100, curRel.affinity + graded.affinityDelta),
                updatedAt: Date.now(),
              },
            },
          };
          relationalStoreRef.current = nextRelStore;
          saveRelationalMemory(nextRelStore);
          setRelationalStore(nextRelStore);
          const okMsg =
            langNow === 'vi'
              ? `[wave]Chuẩn quá rồi.[/wave] Đã sửa xong lỗi ${WEAKNESS_MOTIF_LABELS_V5_VI[activeGrudgePuzzle.motifTag]} (Stage ${graded.updated?.ebbinghausStage ?? 1}).`
              : `[wave]Clean revenge.[/wave] Solved ${activeGrudgePuzzle.motifTag} (Stage ${graded.updated?.ebbinghausStage ?? 1}).`;
          setGrudgeStatusNote(`Đã giải đúng! Ebbinghaus Stage ${graded.updated?.ebbinghausStage ?? 1}`);
          setCoachReaction({
            trigger: 'player_brilliant',
            avatarMood: 'impressed',
            badgeSym: '!!',
            badgeLabel: 'Phục thù thành công',
            badgeColor: '#06B6D4',
            bubbleText: okMsg,
            promptTag: 'grudge_solved',
            shouldCallLlm: false,
            throttled: false,
            isHighImpact: true,
            moveNumber: 0,
            timestampMs: Date.now(),
          });
          setGrudgeHintVisible(false);
          setFen(puzChess.fen());
          setLastMove({ from: tried.from, to: tried.to });
          if (grudgeSolveTimerRef.current !== null) {
            window.clearTimeout(grudgeSolveTimerRef.current);
          }
          grudgeSolveTimerRef.current = window.setTimeout(() => {
            grudgeSolveTimerRef.current = null;
            setActiveGrudgePuzzle(null);
            setGrudgeStatusNote('');
            setGameState('playing');
          }, 950);
        } else {
          soundFx.playBlunderSting();
          setGrudgeStatusNote('Chưa đúng — thử lại nhé (Gợi ý mũi tên sau 10s)');
          setCoachReaction({
            trigger: 'player_blunder',
            avatarMood: 'smug',
            badgeSym: '??',
            badgeLabel: 'Sai lại bài cũ',
            badgeColor: '#EF4444',
            bubbleText: graded.roast,
            promptTag: 'grudge_failed',
            shouldCallLlm: false,
            throttled: false,
            isHighImpact: true,
            moveNumber: 0,
            timestampMs: Date.now(),
          });
          grudgeHintTimerRef.current = window.setTimeout(() => {
            setGrudgeHintVisible(true);
          }, 10000);
        }
        return;
      }

      if (gameStateRef.current !== 'playing' || isBotThinking) return;
      const chess = chessRef.current;
      const pColor = playerColorRef.current;
      if (chess.turn() !== pColor) return;

      const fenBeforeMove = chess.fen();
      const preAnalysis = analysisRef.current && analysisRef.current.fen === fenBeforeMove ? analysisRef.current : null;
      const prevHistMv = chess.history({ verbose: true }).slice(-1)[0];
      const wasInCheckBefore = chess.inCheck();
      const legalBefore = chess.moves().length;
      const mvNumBefore = chess.moveNumber();
      const preBest = preAnalysis?.candidates[0] ?? null;
      const preSecond = preAnalysis?.candidates[1] ?? null;

      let applied;
      try {
        applied = chess.move({ from, to, promotion: promotion || 'q' });
      } catch {
        return;
      }
      if (!applied) return;

      const playedUci = `${applied.from}${applied.to}${applied.promotion || ''}`;
      const newFen = chess.fen();

      // Classify player's move
      let playerClass: MoveClassification;
      const matchedCand = preAnalysis?.candidates.find((c) => c.uci === playedUci) || null;
      if (preBest && matchedCand) {
        playerClass = classifyMove({
          playedUci,
          bestEvalMy: preBest.myEval,
          bestMateMy: preBest.myMate,
          secondEvalMy: preSecond ? preSecond.myEval : preBest.myEval,
          afterEvalMy: matchedCand.myEval,
          afterMateMy: matchedCand.myMate,
          bestUci: preBest.uci,
          legalCount: legalBefore,
          isSacrifice: matchedCand.motifs.some((m) => m.type === 'SACRIFICE'),
        });
      } else {
        // Compute quick 2-ply post-move eval if player chose a move outside top-5 MultiPV (often a blunder!)
        const postEval = analyzePosition(newFen, 2, 2);
        const playerSign = pColor === 'w' ? 1 : -1;
        const afterMyEval = postEval.evalWhite * playerSign;
        const afterMyMate = postEval.mate !== null ? postEval.mate * playerSign : null;
        const bestMyEval = preBest ? preBest.myEval : 0.2;
        const bestMyMate = preBest ? preBest.myMate : null;
        const secondMyEval = preSecond ? preSecond.myEval : bestMyEval - 0.15;

        playerClass = classifyMove({
          playedUci,
          bestEvalMy: bestMyEval,
          bestMateMy: bestMyMate,
          secondEvalMy: secondMyEval,
          afterEvalMy: afterMyEval,
          afterMateMy: afterMyMate,
          bestUci: preBest ? preBest.uci : playedUci,
          legalCount: legalBefore,
        });
      }

      // Play sound (blunder sting if blunder/mistake!)
      if (playerClass.sym === '??' || playerClass.sym === '?') {
        soundFx.playBlunderSting();
      } else if (chess.inCheck()) {
        soundFx.playCheck();
      } else if (applied.captured) {
        soundFx.playCapture();
      } else {
        soundFx.playMove();
      }

      setFen(newFen);
      setLastMove({ from: applied.from, to: applied.to });
      setLastMoveBadge({ square: applied.to, classification: playerClass });
      setMoveHistory((prev) => [
        ...prev,
        {
          ply: prev.length + 1,
          moveNumber: mvNumBefore,
          color: pColor,
          san: applied.san,
          uci: playedUci,
          classification: playerClass,
        },
      ]);

      if (playerClass.sym === '??' || playerClass.sym === '?' || playerClass.sym === '✖') {
        setCrueltyMeter((prev) => Math.min(100, prev + (playerClass.sym === '??' ? 22 : 12)));
        const evalBeforeCp = Math.round((preBest?.myEval ?? 0) * 100);
        const evalDropCp = Math.round((playerClass.cpLoss ?? 0) * 100);
        if (preBest && shouldCaptureWeaknessPuzzle(evalBeforeCp, evalDropCp)) {
          try {
            const motifTag = TacticalMotifClassifier.classify(new Chess(fenBeforeMove), applied, evalDropCp, {
              playerClockMs: playerSecsRef.current * 1000,
            });
            const pRec = recordWeaknessPuzzle(weaknessStoreRef.current, {
              fenBefore: fenBeforeMove,
              playerBlunderUci: playedUci,
              bestSolutionPv: preBest.pv.length > 0 ? preBest.pv.join(' ') : preBest.uci,
              motifTag,
              phase: preAnalysis?.phase?.toLowerCase() ?? 'middlegame',
              evalDropCp,
            });
            weaknessStoreRef.current = pRec.nextStore;
            saveWeaknessPuzzleStore(pRec.nextStore);
            setWeaknessStore(pRec.nextStore);
          } catch {
            // Keep game flow uninterrupted if puzzle capture fails
          }
        }
      }
      if (applied.promotion) {
        hadPromotionWinRef.current = true;
      }
      if (isShiroTypingRef.current) {
        handleShiroInterrupt();
      }
      if (playerClass.sym === '!!' || playerClass.sym === '!' || playerClass.sym === '??') {
        const bondEv = playerClass.sym === '!!' ? 'brilliant_move' : playerClass.sym === '!' ? 'great_move' : 'blunder';
        const updRel = applyBondInteractionToStore(relationalStoreRef.current, bondEv);
        relationalStoreRef.current = updRel;
        saveRelationalMemory(updRel);
        setRelationalStore(updRel);
      }

      // [CHESS.COM TRIGGER HOOKS] Tier-1 instant reaction (<0.1s, 0 LLM tokens)
      const trigInfo = detectPlayerMoveTriggers({
        move: {
          flags: applied.flags,
          san: applied.san,
          promotion: applied.promotion,
          isCheckAfter: chess.inCheck(),
        },
        fenAfter: newFen,
        legalCountBefore: legalBefore,
        classification: playerClass,
        moveNumber: mvNumBefore,
        prevWasEndgame: prevWasEndgameRef.current,
        alreadyCelebratedMarathon50: marathon50SeenRef.current,
      });
      prevWasEndgameRef.current = trigInfo.isEndgameNow;
      if (trigInfo.isMarathon50Now) marathon50SeenRef.current = true;
      lastPlayerTriggerTagRef.current = trigInfo.promptTag;
      const instantReaction = buildInstantCoachReaction({
        trigger: trigInfo.primary,
        classification: playerClass,
        facet: facetControllerRef.current.snapshot().facet,
        lang: normalizeShiroChatLang(chatLangRef.current),
        cooldown: coachCooldownRef.current,
        moveNumber: mvNumBefore,
        promptTag: trigInfo.promptTag,
      });
      setCoachReaction((prev) => ({
        ...instantReaction,
        // Keep previous speech text visible when cooldown throttles chatter, while ALWAYS updating badge & avatar mood
        bubbleText: instantReaction.bubbleText || prev?.bubbleText || '',
      }));

      if (checkTerminalState(chess, pColor)) return;

      // In Bullet 1p with Auto-Click ON, pre-plan a 4-5 move batch for player side immediately!
      if (timeControlMinsRef.current <= 1 && autoClickEnabledRef.current) {
        if (!assistantBulletRef.current.getNextQueuedStep()) {
          const aBatch = assistantBulletRef.current.planBatch({
            fen: newFen,
            mySide: pColor,
            reason: assistantBulletRef.current.getBatch() ? 'BATCH_COMPLETED' : 'INITIAL_BATCH',
          });
          if (aBatch) {
            const firstStep = aBatch.steps[0];
            setQueuedPremove({
              from: firstStep.myFrom,
              to: firstStep.myTo,
              uci: firstStep.myPremoveUci,
              reason: firstStep.safetyTag === 'RECAPTURE_ZERO_RISK' ? 'RecaptureAutoCancel' : 'UltraLowClockSafe',
            });
            appendOverlayLog(
              `[BULLET-1P AUTO] Lập chuỗi đi trước ${aBatch.steps.length} nước (#${aBatch.batchId}): ${aBatch.steps.map((s) => `${s.expectedOppSan}→${s.myPremoveSan}`).join(' · ')}`
            );
          }
        } else {
          const nextSt = assistantBulletRef.current.getNextQueuedStep();
          if (nextSt) {
            setQueuedPremove({
              from: nextSt.myFrom,
              to: nextSt.myTo,
              uci: nextSt.myPremoveUci,
              reason: nextSt.safetyTag === 'RECAPTURE_ZERO_RISK' ? 'RecaptureAutoCancel' : 'UltraLowClockSafe',
            });
          }
        }
        refreshBulletTelemetry();
      }

      const oppHumanProb = preAnalysis?.candidates
        ? estimateHumanNaturalProb(preAnalysis.candidates, playedUci)
        : 0.1;
      const oppSweetTrap = detectSweetTrap(oppHumanProb, playerClass.cpLoss);

      const oppThinkSec = Math.max(0.25, (Date.now() - playerTurnStartRef.current) / 1000);
      const pFpSnap = fairPlayMonitorRef.current.recordMove(
        buildFairPlaySampleFromAnalysis({
          ply: chess.history().length,
          moveNumber: mvNumBefore,
          side: 'player',
          san: applied.san,
          uci: playedUci,
          thinkTimeMs: oppThinkSec * 1000,
          clockSecsLeft: playerSecsRef.current,
          phase: preAnalysis?.phase ?? (mvNumBefore <= 10 ? 'OPENING' : mvNumBefore >= 28 ? 'ENDGAME' : 'MIDDLEGAME'),
          legalMoveCount: legalBefore,
          tension: preAnalysis?.tension ?? (wasInCheckBefore ? 0.8 : 0.3),
          inCheck: wasInCheckBefore,
          isBook: playerClass.sym === '📖',
          isRecapture: Boolean(prevHistMv?.captured && applied.captured && applied.to === prevHistMv.to),
          candidates: preAnalysis?.candidates ?? [],
          cpLossPawns: playerClass.cpLoss,
          epLoss: playerClass.epLoss,
        })
      );
      setFairPlaySnapshot(pFpSnap);
      const token = turnTokenRef.current;
      triggerBotTurn(playerClass, token, oppThinkSec, playedUci, oppSweetTrap);
    },
    [appendOverlayLog, checkTerminalState, isBotThinking, refreshBulletTelemetry, triggerBotTurn]
  );

  const handleUndo = useCallback(() => {
    if (gameState !== 'playing') return;
    clearPendingTimers();
    turnTokenRef.current += 1;
    const token = turnTokenRef.current;

    const chess = chessRef.current;
    const pColor = playerColorRef.current;
    let undone = 0;

    // Undo until it's player's turn again (max 2 plies)
    if (chess.history().length > 0) {
      chess.undo();
      undone++;
    }
    if (chess.turn() !== pColor && chess.history().length > 0) {
      chess.undo();
      undone++;
    }

    if (undone === 0) return;

    const newFen = chess.fen();
    botBulletRef.current.reset();
    assistantBulletRef.current.reset();
    lastOppMoveUciRef.current = null;
    if (timeControlMinsRef.current <= 1) {
      if (chess.turn() === pColor) {
        botBulletRef.current.planBatch({ fen: newFen, mySide: pColor === 'w' ? 'b' : 'w', reason: 'SAFETY_REFRESH' });
      }
      refreshBulletTelemetry();
    }
    setFen(newFen);
    setIsBotThinking(false);
    setIsBotTypingChat(false);
    setLastMove(null);
    setLastMoveBadge(null);
    setThinkingLabel('Đã đi lại nước');
    setGameOutcome('playing');
    setFairPlaySnapshot(fairPlayMonitorRef.current.popMoves(undone));
    setMoveHistory((prev) => prev.slice(0, Math.max(0, prev.length - undone)));

    if (chess.turn() !== pColor) {
      triggerBotTurn(null, token);
    } else {
      runAsyncAnalysis(newFen, token);
    }
  }, [clearPendingTimers, gameState, refreshBulletTelemetry, runAsyncAnalysis, triggerBotTurn]);

  const handleResign = useCallback(() => {
    if (gameState !== 'playing') return;
    clearPendingTimers();
    turnTokenRef.current += 1;
    setIsBotThinking(false);
    setIsBotTypingChat(false);
    setGameOutcome('shiro_win');
    soundFx.playGameOver(false);
    setGameOverInfo({
      titleVi: 'Bạn đã đầu hàng',
      subtitleVi: `${mimicryRef.current.persona.name} mỉm cười ghi nhận chiến thắng. Hãy phục thù ván mới!`,
    });
    setGameState('gameover');
  }, [clearPendingTimers, gameState]);

  const handleResume = useCallback(() => {
    setGameState('playing');
    const chess = chessRef.current;
    if (!chess.isGameOver() && chess.turn() !== playerColorRef.current && !isBotThinking) {
      triggerBotTurn(pendingBotClassificationRef.current, turnTokenRef.current);
    }
  }, [isBotThinking, triggerBotTurn]);

  const handleToggleMute = useCallback(() => {
    setMuted((prev) => {
      const next = !prev;
      soundFx.muted = next;
      return next;
    });
  }, []);

  // Smart Low-Clock Premove Queueing (<= 10s while opponent is thinking & Auto-Click is ON)
  useEffect(() => {
    if (!autoClickEnabled || gameState !== 'playing' || !isBotThinking || playerSecs > 10 || localExportOpen) {
      return;
    }
    const chess = chessRef.current;
    if (chess.isGameOver() || chess.turn() === playerColor) return;
    if (queuedPremoveRef.current) return;

    const currentFen = chess.fen();
    const oppAnalysis =
      analysisRef.current && analysisRef.current.fen === currentFen
        ? analysisRef.current
        : analyzePosition(currentFen, 1, 2);
    const predOpp = oppAnalysis.candidates[0];
    if (!predOpp) return;

    const simAfterOpp = new Chess(currentFen);
    try {
      simAfterOpp.move({
        from: predOpp.move.from,
        to: predOpp.move.to,
        promotion: predOpp.move.promotion,
      });
    } catch {
      return;
    }
    if (simAfterOpp.isGameOver()) return;

    const replyAnalysis = analyzePosition(simAfterOpp.fen(), 1, 2);
    const bestReply = replyAnalysis.candidates[0];
    if (!bestReply) return;

    const safePm = selectSafePremove(currentFen, predOpp.uci, bestReply.uci, playerSecs);
    if (safePm) {
      setQueuedPremove(safePm);
      appendOverlayLog(
        `[PREMOVE] Cạn giờ (${playerSecs.toFixed(1)}s) -> Đặt sẵn premove an toàn ${safePm.uci} (${safePm.reason}).`
      );
    }
  }, [appendOverlayLog, autoClickEnabled, fen, gameState, isBotThinking, localExportOpen, playerColor, playerSecs]);

  // Live SigmaDrift / WindMouse Auto-Click Executor (Runs automatically on player's turn when Auto is ON!)
  useEffect(() => {
    if (!autoClickEnabled || gameState !== 'playing' || isBotThinking || localExportOpen) {
      return;
    }
    const chess = chessRef.current;
    if (chess.isGameOver() || chess.turn() !== playerColor) return;
    if (autoClickBusyRef.current) return;

    // Bullet 1p Predictive Multi-Premove Executor (Auto ON + 1p mode)
    let bulletMissSurpriseMs: number | null = null;
    if (timeControlMinsRef.current <= 1 && lastOppMoveUciRef.current) {
      const aRes = assistantBulletRef.current.resolveOpponentMove({
        fenAfterOppMove: chess.fen(),
        oppPlayedUci: lastOppMoveUciRef.current,
        mySide: playerColor,
        secsLeft: playerSecsRef.current,
        fastDemoScale: 0.45,
      });
      refreshBulletTelemetry();

      if (aRes.status === 'HIT' && aRes.from && aRes.to) {
        setQueuedPremove(null);
        queuedPremoveRef.current = null;
        autoClickBusyRef.current = true;
        const tokenPm = turnTokenRef.current;
        appendOverlayLog(
          `[BULLET-1P AUTO] ${aRes.logTagVi} → Kích hoạt đi trước ${aRes.premoveSan} (${aRes.execDelayMs}ms${aRes.balanceAdjusted ? ' · Cân bằng chống lộ bot' : ''}).`
        );
        scheduleTimer(() => {
          autoClickBusyRef.current = false;
          if (turnTokenRef.current !== tokenPm || gameStateRef.current !== 'playing') return;
          handlePlayerMove(aRes.from as Square, aRes.to as Square, aRes.promotion);
        }, aRes.execDelayMs);
        return;
      }

      if (aRes.status === 'MISS' || aRes.status === 'UNSAFE_CANCEL') {
        setQueuedPremove(null);
        queuedPremoveRef.current = null;
        bulletMissSurpriseMs = aRes.execDelayMs;
        appendOverlayLog(
          `[BULLET-1P AUTO] ${aRes.logTagVi} → Hủy dự đoán cũ & tính chuẩn 1 nước mới!`
        );
      }
    }

    // Instant User Multi-Premove Queue Snap (supports 2-3 chained premoves)
    if (userPremoveQueueRef.current.length > 0) {
      const [head, ...rest] = userPremoveQueueRef.current;
      userPremoveQueueRef.current = rest;
      setUserPremoveQueue(rest);
      const legalMatch = chess
        .moves({ verbose: true })
        .find((m) => m.from === head.from && m.to === head.to && (!head.promotion || m.promotion === head.promotion));
      if (legalMatch) {
        autoClickBusyRef.current = true;
        const tokenUpm = turnTokenRef.current;
        appendOverlayLog(`[PREMOVE] Thực thi premove hàng đợi: ${legalMatch.san} (còn ${rest.length}).`);
        scheduleTimer(() => {
          autoClickBusyRef.current = false;
          if (turnTokenRef.current !== tokenUpm || gameStateRef.current !== 'playing') return;
          handlePlayerMove(legalMatch.from, legalMatch.to, head.promotion ?? (legalMatch.promotion as PieceSymbol | undefined));
        }, 40);
        return;
      } else {
        userPremoveQueueRef.current = [];
        setUserPremoveQueue([]);
        appendOverlayLog(`[PREMOVE] Premove ${head.from}${head.to} không còn hợp lệ -> Xóa hàng đợi an toàn.`);
      }
    }

    // Instant Premove Snap: if a safe low-clock premove was queued and is legal now, fire immediately (~45ms)!
    const pm = queuedPremoveRef.current;
    if (pm) {
      setQueuedPremove(null);
      queuedPremoveRef.current = null;
      const isLegalNow = chess.moves({ verbose: true }).some((m) => m.from === pm.from && m.to === pm.to);
      if (isLegalNow) {
        autoClickBusyRef.current = true;
        const tokenPm = turnTokenRef.current;
        appendOverlayLog(`[PREMOVE] Khớp dự đoán -> Kích hoạt tức thì ${pm.uci} (0.0s trễ đồng hồ).`);
        scheduleTimer(() => {
          autoClickBusyRef.current = false;
          if (turnTokenRef.current !== tokenPm || gameStateRef.current !== 'playing') return;
          handlePlayerMove(pm.from as Square, pm.to as Square);
        }, 45);
        return;
      } else {
        appendOverlayLog(`[PREMOVE] Đối thủ đi biến khác -> Tự hủy premove ${pm.uci} an toàn.`);
      }
    }

    autoClickBusyRef.current = true;
    const token = turnTokenRef.current;
    const currentFen = chess.fen();

    scheduleTimer(() => {
      if (turnTokenRef.current !== token || gameStateRef.current !== 'playing') {
        autoClickBusyRef.current = false;
        return;
      }

      const autoEngineStartMs = performance.now();
      const posAnalysis =
        analysisRef.current && analysisRef.current.fen === currentFen
          ? analysisRef.current
          : analyzePosition(currentFen, 2, 5);

      if (posAnalysis.candidates.length === 0) {
        autoClickBusyRef.current = false;
        return;
      }

      const preset = overlayPresetRef.current;
      let pickedMove = posAnalysis.candidates[0];
      let thinkDelayMs = bulletMissSurpriseMs !== null ? bulletMissSurpriseMs : timeControlMinsRef.current <= 1 ? 650 : 1400;
      let mouseUrgency = timeControlMinsRef.current <= 1 ? 1.55 : 1.32;
      let isFastReflex = false;
      let pacingTag = bulletMissSurpriseMs !== null ? 'Bullet 1p · Tính lại chuỗi' : 'Nhịp tự nhiên';

      if (preset !== 'BOT') {
        const isUntimedAuto = !Number.isFinite(playerSecsRef.current) || timeControlMinsRef.current <= 0;
        const autoRemMs = isUntimedAuto ? 180000 : Math.max(0, Math.round(playerSecsRef.current * 1000));
        const autoIncMs = isUntimedAuto || timeControlMinsRef.current === 3 ? 2000 : 0;
        const dec = assistantMimicryRef.current.chooseMove({
          chess: new Chess(currentFen),
          analysis: posAnalysis,
          intensity: preset === 'HUMILIATE' ? humiliationLevelRef.current : 'subtle',
          oppLastClassification: null,
          secsLeft: isUntimedAuto ? 180 : playerSecsRef.current,
          totalSecs: isUntimedAuto ? 180 : timeControlMinsRef.current * 60,
          fastDemoScale: 1.0,
        });
        if (dec) {
          pickedMove = dec.candidate;
          const autoBoard = new Chess(currentFen);
          const autoLastMv = chessRef.current.history({ verbose: true }).slice(-1)[0];
          const autoProbs = estimateCandidateHumanProbs(posAnalysis.candidates);
          const autoKaladin = fairPlayMonitorRef.current.snapshot().player.kaladin;
          const clkV46 = computeHumanThinkClockV46({
            fen: currentFen,
            ply: chessRef.current.history().length,
            remainingMs: autoRemMs,
            incrementMs: autoIncMs,
            untimed: isUntimedAuto,
            legalMoveCount: autoBoard.moves().length,
            inGambitBook: Boolean(dec.openingLineVi),
            isObviousRecapture: Boolean(
              autoLastMv?.captured && pickedMove.move.captured && pickedMove.move.to === autoLastMv.to
            ),
            top1Prob: autoProbs[0] ?? 0.5,
            maiaProbsTop5: autoProbs,
            multiPvEvalsCp: posAnalysis.candidates.slice(0, 5).map((c) => Math.round(c.myEval * 100)),
            phase: (posAnalysis.phase?.toLowerCase() as 'opening' | 'middlegame' | 'endgame') || 'middlegame',
            facet: facetControllerRef.current.snapshot().facet,
            tilt: brainSoulRef.current.soul.tilt,
            fatigue: brainSoulRef.current.soul.fatigue,
            evalGapCp:
              posAnalysis.candidates.length >= 2
                ? Math.abs((posAnalysis.candidates[0].myEval - posAnalysis.candidates[1].myEval) * 100)
                : 999,
            isQuietPosition: !pickedMove.move.captured && !pickedMove.san.includes('+'),
            kaladinFlatTimingScore: autoKaladin.flatTimingScore,
            kaladinCadenceClusterRatio: autoKaladin.cadenceClusterRatio,
          });
          const autoElapsedMs = Math.max(0, Math.round(performance.now() - autoEngineStartMs));
          const autoTargetMs =
            bulletMissSurpriseMs !== null
              ? Math.max(bulletMissSurpriseMs, Math.min(clkV46.thinkTimeMs, 1100))
              : timeControlMinsRef.current <= 1
                ? Math.min(clkV46.thinkTimeMs, 950)
                : clkV46.thinkTimeMs;
          thinkDelayMs = Math.max(0, autoTargetMs - autoElapsedMs);
          mouseUrgency = timeControlMinsRef.current <= 1 ? Math.max(1.45, dec.mouseUrgency) : dec.mouseUrgency;
          isFastReflex = clkV46.mode === 'SNAP_MOVE';
          pacingTag =
            bulletMissSurpriseMs !== null
              ? 'Bullet 1p · Lệch chuỗi, tính lại'
              : clkV46.timeScramble
                ? `Time-Scramble (-${Math.round(clkV46.accuracyPenaltyPct)}% acc)`
                : dec.pacingTagVi;
          if (dec.openingLineVi) {
            setActiveOpeningLine(dec.openingLineVi);
          }
        }
      }

      const fromSq = pickedMove.move.from;
      const toSq = pickedMove.move.to;
      const promo = pickedMove.move.promotion as PieceSymbol | undefined;

      // Motor-Budget Subtraction: estimate upcoming Fitts mouse transit and subtract from cognitive wait so they NEVER stack!
      const flipped = orientationRef.current === 'b';
      const fromXY = squareToBoardXY(fromSq, flipped, isFastReflex ? 0.1 : 0.13);
      const toXY = squareToBoardXY(toSq, flipped, isFastReflex ? 0.1 : 0.13);
      const dist1 = Math.hypot(fromXY.x - lastCursorPosRef.current.x, fromXY.y - lastCursorPosRef.current.y);
      const dist2 = Math.hypot(toXY.x - fromXY.x, toXY.y - fromXY.y);
      const estSeg1Ms = estimateFittsDurationMs(dist1, mouseUrgency, false);
      const estSeg2Ms = estimateFittsDurationMs(dist2, mouseUrgency, true);
      const clickPauseMs = Math.round(Math.max(24, 48 / mouseUrgency ** 0.35));
      const releasePauseMs = Math.round(Math.max(22, 42 / mouseUrgency ** 0.35));
      const estMotorMs = estSeg1Ms + clickPauseMs + estSeg2Ms + releasePauseMs;
      const cognitiveWaitMs = Math.max(isFastReflex ? 65 : 150, Math.round(thinkDelayMs - estMotorMs * 0.82));

      setAutoClickVisual({
        active: true,
        cursor: lastCursorPosRef.current,
        trail: [],
        clickingAt: null,
        statusText: `${isFastReflex ? 'Fast-Path' : 'Auto'} (${preset}) · ${pickedMove.san} (${pacingTag})`,
      });
      appendOverlayLog(
        `[AUTOCLICK] ${pickedMove.san} (${fromSq}→${toSq}) · ${pacingTag} · Quán tính ${estMotorMs}ms (chờ ${cognitiveWaitMs}ms, không cộng dồn).`
      );

      scheduleTimer(() => {
        if (turnTokenRef.current !== token || gameStateRef.current !== 'playing') {
          cancelAutoClickAnim();
          return;
        }

        const nowPerf = performance.now();
        const ageSec = (nowPerf - lastCursorVelRef.current.ts) / 1000;
        const carryDecay = ageSec >= 0 && ageSec < 0.5 ? Math.exp(-ageSec / 0.18) : 0;

        const seg1 = generateBallisticInertiaPath(
          lastCursorPosRef.current.x,
          lastCursorPosRef.current.y,
          fromXY.x,
          fromXY.y,
          Math.random,
          {
            initialVx: lastCursorVelRef.current.vx * carryDecay,
            initialVy: lastCursorVelRef.current.vy * carryDecay,
            urgency: mouseUrgency,
            isDrag: false,
            allowOvershoot: dist1 >= 170,
            durationMs: estSeg1Ms,
          }
        );

        // Carry residual momentum into segment 2 (from -> to)
        const seg2 = generateBallisticInertiaPath(
          fromXY.x,
          fromXY.y,
          toXY.x,
          toXY.y,
          Math.random,
          {
            initialVx: seg1.endVx * 0.52,
            initialVy: seg1.endVy * 0.52,
            urgency: mouseUrgency,
            isDrag: true,
            allowOvershoot: dist2 >= 165,
            durationMs: estSeg2Ms,
          }
        );

        const glidePath = generateReleaseGlidePath(toXY.x, toXY.y, toXY.x - fromXY.x, toXY.y - fromXY.y, dist2);
        const glideMs = glidePath.length > 1 ? 38 : 0;

        const path1 = seg1.points;
        const path2 = seg2.points;
        const seg1Ms = seg1.durationMs;
        const seg2Ms = seg2.durationMs;
        const totalMs = seg1Ms + clickPauseMs + seg2Ms + releasePauseMs + glideMs;
        const tStart = performance.now();

        const step = (now: number) => {
          if (turnTokenRef.current !== token || gameStateRef.current !== 'playing') {
            cancelAutoClickAnim();
            return;
          }
          const elapsed = Math.max(0, now - tStart);

          if (elapsed < seg1Ms) {
            const p = Math.max(0, Math.min(1, elapsed / seg1Ms));
            const idx = Math.max(0, Math.min(path1.length - 1, Math.floor(p * path1.length)));
            const cur = path1[idx] || fromXY;
            lastCursorPosRef.current = { x: cur.x, y: cur.y };
            setAutoClickVisual({
              active: true,
              cursor: { x: cur.x, y: cur.y },
              trail: path1.slice(0, idx + 1),
              clickingAt: null,
              statusText: `Quán tính Fitts trỏ ${fromSq} (${seg1Ms}ms)...`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else if (elapsed < seg1Ms + clickPauseMs) {
            lastCursorPosRef.current = fromXY;
            setAutoClickVisual({
              active: true,
              cursor: fromXY,
              trail: path1,
              clickingAt: fromXY,
              statusText: `Bắt quân tại ${fromSq}...`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else if (elapsed < seg1Ms + clickPauseMs + seg2Ms) {
            const p = Math.max(0, Math.min(1, (elapsed - seg1Ms - clickPauseMs) / seg2Ms));
            const idx = Math.max(0, Math.min(path2.length - 1, Math.floor(p * path2.length)));
            const cur = path2[idx] || toXY;
            lastCursorPosRef.current = { x: cur.x, y: cur.y };
            setAutoClickVisual({
              active: true,
              cursor: { x: cur.x, y: cur.y },
              trail: path2.slice(0, idx + 1),
              clickingAt: null,
              statusText: `Kéo quán tính ${fromSq}→${toSq} (${pickedMove.san} · ${seg2Ms}ms)`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else if (elapsed < seg1Ms + clickPauseMs + seg2Ms + releasePauseMs) {
            lastCursorPosRef.current = toXY;
            setAutoClickVisual({
              active: true,
              cursor: toXY,
              trail: path2,
              clickingAt: toXY,
              statusText: `Thả quân ${pickedMove.san} tại ${toSq}`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else if (glideMs > 0 && elapsed < totalMs) {
            const p = Math.max(0, Math.min(1, (elapsed - seg1Ms - clickPauseMs - seg2Ms - releasePauseMs) / glideMs));
            const idx = Math.max(0, Math.min(glidePath.length - 1, Math.floor(p * glidePath.length)));
            const cur = glidePath[idx] || toXY;
            lastCursorPosRef.current = { x: cur.x, y: cur.y };
            setAutoClickVisual({
              active: true,
              cursor: { x: cur.x, y: cur.y },
              trail: [...path2.slice(-12), ...glidePath.slice(0, idx + 1)],
              clickingAt: null,
              statusText: `Trượt quán tính sau thả (${pickedMove.san})`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else {
            const finalPt = glidePath[glidePath.length - 1] || toXY;
            lastCursorPosRef.current = { x: finalPt.x, y: finalPt.y };
            lastCursorVelRef.current = { vx: seg2.endVx * 0.4, vy: seg2.endVy * 0.4, ts: performance.now() };
            cancelAutoClickAnim();
            handlePlayerMove(fromSq, toSq, promo);
          }
        };

        rafRef.current = window.requestAnimationFrame(step);
      }, cognitiveWaitMs);
    }, 65);
  }, [
    appendOverlayLog,
    autoClickEnabled,
    cancelAutoClickAnim,
    fen,
    gameState,
    handlePlayerMove,
    isBotThinking,
    localExportOpen,
    playerColor,
    scheduleTimer,
  ]);

  // Support ?autostart=1 and ?mode=overlay|arena|board|gate|brain query params
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const modeParam = params.get('mode');
    if (modeParam === 'overlay') setActiveTab('overlay');
    else if (modeParam === 'gate') setActiveTab('gate');
    else if (modeParam === 'brain') setActiveTab('brain');
    else if (modeParam === 'arena' || modeParam === 'board') setActiveTab('board');
    if (params.get('autostart') === '1') {
      startNewGame();
    }
    return () => clearPendingTimers();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Hard-lock Auto-Click to OFF whenever Lichess Bot Gate is enabled
  useEffect(() => {
    if (!lichessGateEnabled) return;
    cancelAutoClickAnim();
    setAutoClickEnabled(false);
    setSafetyAlert('LOCK:GATE');
  }, [cancelAutoClickAnim, lichessGateEnabled]);

  // Live Chess Clock Ticker (wall-clock delta, side-effect free updaters, strict match isolation)
  useEffect(() => {
    if (gameState !== 'playing' || localExportOpen || activeGrudgePuzzle) return;
    clockLastTickRef.current = performance.now();
    let flagged = false;
    const interval = window.setInterval(() => {
      if (flagged || gameStateRef.current !== 'playing') return;
      const now = performance.now();
      const dt = Math.min(1.5, Math.max(0, (now - clockLastTickRef.current) / 1000));
      clockLastTickRef.current = now;
      if (dt <= 0) return;

      const turn = chessRef.current.turn();
      const isPlayerTurnNow = turn === playerColorRef.current;
      if (isPlayerTurnNow) {
        const next = Math.max(0, playerSecsRef.current - dt);
        playerSecsRef.current = next;
        setPlayerSecs(next);
        if (next === 0) {
          flagged = true;
          clearPendingTimers();
          turnTokenRef.current += 1;
          setIsBotThinking(false);
          setIsBotTypingChat(false);
          setGameOutcome('shiro_win');
          soundFx.playGameOver(false);
          setGameOverInfo({
            titleVi: 'Hết thời gian (Cờ rụng)',
            subtitleVi: `Bạn đã hết giờ trước ${mimicryRef.current.persona.name}.`,
          });
          setGameState('gameover');
        }
      } else {
        const next = Math.max(0, botSecsRef.current - dt);
        botSecsRef.current = next;
        setBotSecs(next);
        if (next === 0) {
          flagged = true;
          clearPendingTimers();
          turnTokenRef.current += 1;
          setIsBotThinking(false);
          setIsBotTypingChat(false);
          setGameOutcome('shiro_loss');
          soundFx.playGameOver(true);
          setGameOverInfo({
            titleVi: 'Đối thủ hết giờ',
            subtitleVi: `${mimicryRef.current.persona.name} đã rụng cờ. Chiến thắng thuộc về bạn!`,
          });
          setGameState('gameover');
        }
      }
    }, 200);
    return () => window.clearInterval(interval);
  }, [activeGrudgePuzzle, clearPendingTimers, gameState, localExportOpen]);

  // Global Keyboard Shortcuts during gameplay (including original Alt+1 Auto-Click & Alt+3 Sync!)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) {
        return;
      }

      if (localExportOpen) {
        if (e.key === 'Escape') setLocalExportOpen(false);
        return;
      }

      if (gameState === 'playing') {
        // [SAFETY LOCK 2] Global Panic Kill-Switch: ESC hoặc F12 lập tức ngắt Auto-Click (<10ms)
        if (e.key === 'F12' || (e.key === 'Escape' && autoClickEnabledRef.current)) {
          e.preventDefault();
          cancelAutoClickAnim();
          setAutoClickEnabled(false);
          const tag = e.key === 'F12' ? 'PAUSED (F12)' : 'PAUSED (ESC)';
          setSafetyAlert(tag);
          appendOverlayLog(`[SAFETY-LOCK] ⚠️ Phím khẩn cấp ${e.key} -> Ngắt Auto-Click ngay lập tức (${tag})!`);
          return;
        }
        if ((e.ctrlKey && e.key === '/') || e.key === 'h' || e.key === 'H') {
          e.preventDefault();
          setDockCollapsed((prev) => !prev);
          return;
        }
        if (e.altKey && e.key === '1') {
          e.preventDefault();
          if (lichessGateEnabledRef.current) {
            cancelAutoClickAnim();
            setAutoClickEnabled(false);
            setSafetyAlert('LOCK:GATE');
            appendOverlayLog('[LOCK] Từ chối Alt+1: Auto-Click đã khóa cứng OFF khi Lichess Bot Gate đang hoạt động.');
            return;
          }
          setAutoClickEnabled((prev) => {
            const next = !prev;
            if (next) setSafetyAlert('');
            appendOverlayLog(`[AUTOCLICK] Phím tắt Alt+1: ${next ? 'BẬT' : 'TẮT'} tự động đi quân SigmaDrift.`);
            return next;
          });
        } else if (e.altKey && e.key === '3') {
          e.preventDefault();
          startNewGame();
        } else if (e.altKey && e.key === '6') {
          e.preventDefault();
          setAutoChatEnabled((prev) => {
            const next = !prev;
            appendOverlayLog(`[CHAT] Phím tắt Alt+6: ${next ? 'BẬT' : 'TẮT'} tự động chat trêu đối thủ.`);
            return next;
          });
        } else if (e.altKey && e.key === '7') {
          e.preventDefault();
          handleLocateChatBox();
        } else if (e.altKey && e.key === '8') {
          e.preventDefault();
          handleQuickTaunt();
        } else if (e.key === 'Escape' || e.key === 'p' || e.key === 'P') {
          e.preventDefault();
          setGameState('paused');
        } else if (e.key === 'f' || e.key === 'F') {
          e.preventDefault();
          setOrientation((o) => (o === 'w' ? 'b' : 'w'));
        } else if (e.key === 'm' || e.key === 'M') {
          e.preventDefault();
          handleToggleMute();
        }
      } else if (gameState === 'paused') {
        if (e.key === 'Escape' || e.key === 'p' || e.key === 'P') {
          e.preventDefault();
          handleResume();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [appendOverlayLog, cancelAutoClickAnim, gameState, handleLocateChatBox, handleQuickTaunt, handleResume, handleToggleMute, localExportOpen, startNewGame]);

  const handlePlayerReaction = useCallback(
    (action: PlayerReactionAction) => {
      const myEval = playerColorRef.current === 'w' ? -(analysis?.evalWhite ?? 0) : (analysis?.evalWhite ?? 0);
      const res = applyPlayerReaction(brainSoulRef.current, action, {
        myEval,
        secsLeft: botSecsRef.current,
      });
      brainSoulRef.current = res.nextState;
      saveBrainSoulState(res.nextState);
      setBrainSoulState(res.nextState);
      if (action === 'pat' || action === 'tease') {
        if (action === 'pat') neuralRewardPulseRef.current = Math.max(neuralRewardPulseRef.current, 1.0);
        if (action === 'tease') neuralProvokePulseRef.current = Math.max(neuralProvokePulseRef.current, 1.0);
        const nowSec = Date.now() / 1000;
        const nro = neuralCoreRef.current.step(
          buildSensoryVector({
            secsLeft: botSecsRef.current,
            rewardPulse: action === 'pat' ? 1.0 : 0.0,
            provokePulse: action === 'tease' ? 1.0 : 0.0,
          }),
          1.2,
          true,
          nowSec
        );
        neuralCoreRef.current.applyOjaPlasticity(action === 'pat' ? 0.6 : -0.35);
        saveNeuralCore(neuralCoreRef.current);
        setNeuralReadout(nro);
        const updRel = applyBondInteractionToStore(relationalStoreRef.current, action);
        relationalStoreRef.current = updRel;
        saveRelationalMemory(updRel);
        setRelationalStore(updRel);
      }
      appendOverlayLog(`[SOUL] ${res.noteVi}${res.barkText ? ` | "${res.barkText}"` : ''}`);

      if (res.barkText) {
        setLiveTypingState({ text: res.barkText, isTypo: false, wpm: 76 });
        scheduleTimer(() => setLiveTypingState(null), Math.round(res.typingSec * 1000) + 500);
        setChatMessages((prev) => [
          ...prev,
          {
            id: `soul-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            sender: 'bot',
            senderLabel: 'Kurogane Shiro',
            text: res.barkText,
            moveNum: Math.ceil(chessRef.current.history().length / 2) || 1,
            severity: action === 'tease' ? (res.isYandere ? 'brutal' : 'bite') : action === 'pat' ? 'info' : 'smirk',
          },
        ]);
      }

      if (res.acceptedDraw && gameStateRef.current === 'playing') {
        clearPendingTimers();
        setIsBotThinking(false);
        setGameOverInfo({
          titleVi: 'Hòa cờ',
          subtitleVi: 'Hôm nay hơi mỏi đầu hoặc thế cờ cân bằng rồi, nhận hòa nghỉ một ván nhé.',
        });
        setGameState('gameover');
      }
    },
    [analysis?.evalWhite, appendOverlayLog, clearPendingTimers, scheduleTimer]
  );

  const handleToggleAiChat = useCallback(() => {
    setAiChatEnabled((prev) => {
      const next = !prev;
      appendOverlayLog(
        `[AI-CHAT] ${next ? 'BẬT chế độ thoại Shiro (Cloud / Offline fallback).' : 'TẮT AI Chat → dùng thoại Offline v4.1.'}`
      );
      return next;
    });
  }, [appendOverlayLog]);

  const handleToggleChatLang = useCallback(() => {
    setChatLang((prev) => {
      const next = normalizeShiroChatLang(prev) === 'en' ? 'vi' : 'en';
      appendOverlayLog(
        `[AI-CHAT] Shiro chat_language → ${next === 'en' ? 'EN (English VTuber)' : 'VI (Tiếng Việt backup)'}`
      );
      return next;
    });
  }, [appendOverlayLog]);

  const handleSendShiroChat = useCallback(
    (rawMsg: string) => {
      const msg = rawMsg.trim().slice(0, 240);
      if (!msg) return;
      const moveNum = Math.ceil(chessRef.current.history().length / 2) || 1;
      setChatMessages((prev) => [
        ...prev,
        {
          id: `you-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
          sender: 'user',
          text: msg,
          moveNum,
          severity: 'info',
        },
      ]);
      pendingUserChatRef.current = msg;
      appendOverlayLog(`[YOU] "${msg}"`);

      // Parse Vietnamese intent cues for 2-move Safe Flavor / Bounded Tempo agency (0 LLM tokens)
      const chatIntent = detectShiroIntentFromChat(msg);
      if (chatIntent.flavor !== 'NONE' || chatIntent.tempoIntent !== 'NONE') {
        chatIntentRef.current = {
          flavor: chatIntent.flavor,
          tempoIntent: chatIntent.tempoIntent,
          ttl: 2,
          fromChat: true,
        };
        const intentSummary = [
          chatIntent.flavorHintVi || '',
          chatIntent.tempoIntent === 'TAUNT_OR_RUSH'
            ? 'nhịp trêu/gấp'
            : chatIntent.tempoIntent === 'CALM_SLOW'
              ? 'nhịp điềm tĩnh'
              : '',
        ]
          .filter(Boolean)
          .join(' · ');
        setLastAgencyNote(`Ý định chat (2 nước): ${intentSummary}`);
        appendOverlayLog(`[AGENCY] Ghi nhận từ chat (2 nước): ${intentSummary}`);
      }

      const bsNow = brainSoulRef.current;
      const baseLang = normalizeShiroChatLang(chatLangRef.current);
      // Match Vietnamese automatically when the user clearly writes in Vietnamese so Shiro answers naturally
      const looksVietnamese =
        /[àáảãạâầấẩẫậăằắẳẵặèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]/i.test(msg) ||
        /\b(chao|xin chao|ten gi|la ai|khoe khong|di gi|di dau|nuoc nao|nen di|goi y|ai thang|the co|danh gia|sao di|tai sao|giai thich|cam on|tam biet|em oi|anh oi|co gi|ko)\b/i.test(
          msg
        );
      const shiroLang = looksVietnamese ? 'vi' : baseLang;
      const curFacetSnap = facetControllerRef.current.snapshot();
      const curFenForChat = chessRef.current.fen();
      const topCandForChat = analysis?.candidates?.[0] ?? null;
      const factChat = topCandForChat ? extractCaissaLiteFact(curFenForChat, topCandForChat.move, shiroLang) : null;
      const historyVerbose = chessRef.current.history({ verbose: true });
      const botColorForChat: Color = playerColorRef.current === 'w' ? 'b' : 'w';
      const lastBotMoveObj = [...historyVerbose].reverse().find((m) => m.color === botColorForChat);
      const hangingSummary = (analysis?.hangingSquares || [])
        .slice(0, 3)
        .map((h) => h.square)
        .join(', ');
      const evalStr = analysis ? `${analysis.evalWhite >= 0 ? '+' : ''}${analysis.evalWhite.toFixed(2)}` : undefined;
      const ifLineStr =
        activePlanRef.current && factChat?.line ? translateIfLineEn(factChat.line, activePlanRef.current) : undefined;

      const offlineFallback = sanitizeFacetText(
        buildOfflineShiroReply({
          userMessage: msg,
          tilt: bsNow.soul.tilt,
          confidence: bsNow.soul.confidence,
          fatigue: bsNow.soul.fatigue,
          facet: curFacetSnap.facet,
          chatLanguage: shiroLang,
          evalText: evalStr,
          evalWhite: analysis?.evalWhite,
          playerColor: playerColorRef.current,
          topMoveSan: topCandForChat?.san,
          hangingSummary: hangingSummary || undefined,
          moveNumber: moveNum,
          lastBotMoveSan: lastBotMoveObj?.san,
          boardFact: factChat?.line,
          gambitName: activeOpeningLine || undefined,
          ifLine: ifLineStr,
        }),
        curFacetSnap.facet
      );

      const chatMood: ShiroCoachReaction['avatarMood'] =
        curFacetSnap.facet === 'YANDERE_BERSERK'
          ? 'yandere'
          : curFacetSnap.facet === 'SLEEPY_DEREDERE'
            ? 'sleepy'
            : curFacetSnap.facet === 'COLD_PRODIGY'
              ? 'focused'
              : 'playful';

      // Bake subtle Katana ZERO kinetic tags ([wave]/[shake]/[glitch]/[pause]) into UI display replies
      const katanaEventKind: 'blunder' | 'check' | 'sweet_trap' | 'quiet' =
        curFacetSnap.facet === 'YANDERE_BERSERK'
          ? 'blunder'
          : /bẫy|trap|gambit/i.test(offlineFallback)
            ? 'sweet_trap'
            : 'quiet';
      const styledOfflineFallback = decorateOfflineDialogue(offlineFallback, curFacetSnap.facet, katanaEventKind);

      const publishChatBubble = (text: string) => {
        setCoachReaction((prev) => ({
          trigger: null,
          avatarMood: chatMood,
          badgeSym: prev?.badgeSym ?? '',
          badgeLabel: prev?.badgeLabel ?? '',
          badgeColor: prev?.badgeColor ?? '#F472B6',
          bubbleText: text,
          promptTag: 'chat_reply',
          shouldCallLlm: false,
          throttled: false,
          isHighImpact: true,
          moveNumber: moveNum,
          timestampMs: Date.now(),
        }));
      };

      const check = shouldInvokeShiroLlm({
        aiChatEnabled: aiChatEnabledRef.current,
        cloudConfigured: cloudShiroConfiguredRef.current,
        secsLeft: botSecsRef.current,
        isUserChat: true,
        quotaGuard: shiroQuotaRef.current,
      });

      if (!check.ok) {
        setStreamingThought(null);
        setShiroTextSource('offline');
        pushRecentShiroLine(offlineFallback);
        const styledOff = autoInjectKatanaTags(styledOfflineFallback, curFacetSnap.facet, { eventKind: katanaEventKind });
        setChatMessages((prev) => [
          ...prev,
          {
            id: `shiro-off-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            sender: 'bot',
            senderLabel: 'Kurogane Shiro',
            text: styledOff,
            moveNum,
            severity: 'smirk',
          },
        ]);
        publishChatBubble(styledOff);
        appendOverlayLog(`[AI-CHAT] Offline reply (${check.reason}): "${offlineFallback}"`);
        return;
      }

      shiroQuotaRef.current.record();
      const moodInfo = getCuteMoodDisplay(bsNow.soul, {
        isGambitHunt: Boolean(activeOpeningLine?.toLowerCase().includes('gambit')),
      });
      setStreamingThought('');
      const recentHistory: ShiroHistoryTurn[] = chatMessagesRef.current
        .filter((m) => m.sender === 'user' || m.sender === 'bot')
        .slice(-6)
        .map((m) => ({
          role: m.sender === 'user' ? 'user' : 'assistant',
          content: m.text.slice(0, 180),
        }));
      const kzChat = extractKingZoneChunk(curFenForChat, botColorForChat);
      const nReadoutChat = neuralCoreRef.current.getReadout();
      const curRelForChat = getOrCreateRelationship(relationalStoreRef.current);
      const bondLineChat = formatGambitLoreBlock(curRelForChat, activeOpeningLine || '', null);
      void streamShiroThought({
        context: {
          moodLabel: moodInfo.labelVi,
          tilt: bsNow.soul.tilt,
          confidence: bsNow.soul.confidence,
          fatigue: bsNow.soul.fatigue,
          evalText: evalStr,
          kingZoneSummary: shiroLang === 'en' ? kzChat?.summaryEn : kzChat?.summaryVi,
          boardFact: factChat?.line,
          neuralTagVi: nReadoutChat.neuralTagVi || undefined,
          neuralTagEn: nReadoutChat.neuralTagEn || undefined,
          facet: curFacetSnap.facet,
          ifLine: ifLineStr,
          bondMemoryLine: bondLineChat,
          llmProvider: llmProviderRef.current,
          arrowTag: latestArrowTagRef.current || undefined,
          eventDesc:
            shiroLang === 'en'
              ? 'Player sent a chat message mid-game'
              : 'Anh vừa chủ động trò chuyện với em trong lúc chơi cờ',
          userMessage: msg,
          recentHistory,
          recentLines: recentShiroLinesRef.current,
          moveSan: moveHistoryRef.current[moveHistoryRef.current.length - 1]?.san,
          evalDeltaCp: Math.round((analysis?.evalWhite ?? 0) * 100),
          clockSecsLeft: botSecsRef.current,
          tacticalMotif: activeOpeningLine || undefined,
          rotationSeed: shiroRotationRef.current++,
          chatLanguage: shiroLang,
        },
        offlineFallbackText: offlineFallback,
        timeoutMs: LOCAL_LLM_HARD_TIMEOUT_MS,
        onDelta: (_d, fullSoFar) => {
          setShiroTextSource('local');
          setStreamingThought(fullSoFar);
        },
      }).then((res) => {
        setStreamingThought(null);
        if (res.text) {
          setShiroTextSource(res.usedLlm ? `local: ${res.modelName || 'ollama'}` : 'offline');
          pushRecentShiroLine(res.text);
          const styledText = autoInjectKatanaTags(
            decorateOfflineDialogue(res.text, curFacetSnap.facet, katanaEventKind),
            curFacetSnap.facet,
            { eventKind: katanaEventKind }
          );
          setChatMessages((prev) => [
            ...prev,
            {
              id: `shiro-chat-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
              sender: 'bot',
              senderLabel: 'Kurogane Shiro',
              text: styledText,
              moveNum,
              severity: res.usedLlm ? 'smirk' : 'info',
              cognitive: factChat
                ? {
                    boardFactLine: factChat.line,
                    hasHesitate: Boolean(res.hasHesitate),
                  }
                : undefined,
            },
          ]);
          publishChatBubble(styledText);
          playShowAndTellFromText(res.text);
          appendOverlayLog(
            res.usedLlm
              ? `[AI-CHAT] LOCAL AI (${res.elapsedMs}ms): "${res.text}"`
              : `[AI-CHAT] OFFLINE BANK (${res.fallbackReason}): "${res.text}"`
          );
        }
      });
    },
    [activeOpeningLine, analysis, appendOverlayLog]
  );

  const handleToggleSfxBlip = useCallback(() => {
    setSfxBlip((v) => !v);
  }, []);

  const handleShiroTypingChange = useCallback((isTyping: boolean) => {
    isShiroTypingRef.current = isTyping;
  }, []);

  // Derived UI data
  const turn = useMemo(() => new Chess(fen).turn(), [fen]);
  const isPlayerTurn = gameState === 'playing' && turn === playerColor;
  const material = useMemo(() => computeMaterialBalance(fen), [fen]);
  const playerMatAdv = playerColor === 'w' ? material.whiteAdv : material.blackAdv;
  const botMatAdv = playerColor === 'w' ? material.blackAdv : material.whiteAdv;

  const hangingSquares = useMemo(() => {
    if (!analysis) return [];
    return analysis.hangingSquares
      .filter((h) => h.value >= PIECE_VALUES.n)
      .map((h) => h.square);
  }, [analysis]);

  const arrowsClockActive = shouldAutoSketchArrows(sketchArrowsEnabled, botSecs, arrowsWereActiveRef.current);
  arrowsWereActiveRef.current = arrowsClockActive;
  const isLowClockForIntent = botSecs <= 55;

  const intentSketch = useMemo(() => {
    const empty = {
      shouldSketch: false,
      reason: 'none' as const,
      emotion: 'playful' as StreamerEmotion,
      labelVi: '',
      arrows: [] as IntentSequenceArrow[],
      circles: [] as BoardCircle[],
      tag: '',
      summaryPvSan: '',
    };
    if (!arrowsClockActive || gameState !== 'playing') return empty;

    let liveChess: Chess;
    try {
      liveChess = new Chess(fen);
    } catch {
      return empty;
    }

    const shiroColor: Color = playerColor === 'w' ? 'b' : 'w';
    const matchingAnalysis = analysis && analysis.fen === fen ? analysis : null;
    const evalW = matchingAnalysis?.evalWhite ?? 0;
    const mateW = matchingAnalysis?.mate ?? null;
    const prevSnap = prevEvalSnapshotRef.current;
    const evalSwing =
      prevSnap.fen && prevSnap.fen !== fen && matchingAnalysis ? Math.abs(evalW - prevSnap.evalWhite) : 0;
    if (matchingAnalysis && prevSnap.fen !== fen) {
      prevEvalSnapshotRef.current = { fen, evalWhite: evalW };
    }

    const boardPhase =
      matchingAnalysis?.phase ??
      (liveChess.moveNumber() <= 10 ? 'OPENING' : liveChess.moveNumber() >= 28 ? 'ENDGAME' : 'MIDDLEGAME');
    const tension = matchingAnalysis?.tension ?? (liveChess.inCheck() ? 0.85 : 0.25);
    const liveHanging = matchingAnalysis
      ? matchingAnalysis.hangingSquares.filter((h) => h.value >= PIECE_VALUES.n).map((h) => h.square)
      : [];

    const trigger = shouldSketchStreamerIntent({
      phase: boardPhase,
      tension,
      evalWhite: evalW,
      mate: mateW,
      shiroColor,
      facet: facetState.facet,
      lastMoveSym: lastMoveBadge?.classification.sym ?? null,
      evalSwing,
      hangingCount: liveHanging.length,
      inCheck: liveChess.inCheck(),
      hasThreat: Boolean(matchingAnalysis?.threatMoveSan),
      moveNumber: liveChess.moveNumber(),
      secsLeft: isLowClockForIntent ? 45 : 120,
    });

    if (!trigger.shouldSketch) {
      return { ...empty, emotion: trigger.emotion };
    }

    const seedPvUci =
      matchingAnalysis?.candidates?.[0]?.pv && matchingAnalysis.candidates[0].pv.length > 0
        ? matchingAnalysis.candidates[0].pv
        : (activePlanRef.current?.steps || []).map((s) => s.uci);

    const seq = buildMultiPlyIntentSequence({
      fen,
      shiroColor,
      facet: facetState.facet,
      trigger,
      seedPvUci,
      hangingSquares: liveHanging,
      maxPlies: trigger.targetPlies,
    });

    return {
      shouldSketch: seq.shouldSketch,
      reason: seq.reason,
      emotion: seq.emotion,
      labelVi: seq.labelVi,
      arrows: seq.arrows,
      circles: seq.circles.map((c) => ({
        square: c.square,
        color: c.color,
        kind: c.kind,
      })),
      tag: seq.tag,
      summaryPvSan: seq.summaryPvSan,
    };
  }, [analysis, arrowsClockActive, facetState.facet, fen, gameState, isLowClockForIntent, lastMoveBadge?.classification.sym, playerColor]);

  const intentSketchRef = useRef(intentSketch);
  intentSketchRef.current = intentSketch;
  const intentSig =
    intentSketch.shouldSketch && intentSketch.arrows.length > 0
      ? `${activeTab}:${fen}:${intentSketch.reason}:${intentSketch.arrows[0].from}->${intentSketch.arrows[0].to}:${intentSketch.arrows.length}`
      : '';

  // Choreographed 60fps streamer cursor animation keyed strictly on primitive `intentSig`
  // so 1Hz clock ticks or object identity churn can NEVER abort or freeze an active sketch!
  useEffect(() => {
    const snap = intentSketchRef.current;
    latestArrowTagRef.current = snap.tag;

    if (streamerRafRef.current !== null) {
      window.cancelAnimationFrame(streamerRafRef.current);
      streamerRafRef.current = null;
    }
    if (streamerFadeTimerRef.current !== null) {
      window.clearTimeout(streamerFadeTimerRef.current);
      streamerFadeTimerRef.current = null;
    }

    if (!intentSig || !snap.shouldSketch || snap.arrows.length === 0) {
      lastArrowSigRef.current = '';
      streamerSketchEndTsRef.current = 0;
      streamerSketchPostponedRef.current = false;
      if (isBotThinking && sketchArrowsEnabled && gameState === 'playing') {
        let inChkNow = false;
        let kingSqNow: Square | undefined;
        try {
          const bNow = new Chess(fen);
          inChkNow = bNow.inCheck();
          if (inChkNow) {
            const sideNow = bNow.turn();
            const brd = bNow.board();
            for (let r = 0; r < 8; r++) {
              for (let c = 0; c < 8; c++) {
                const pc = brd[r][c];
                if (pc && pc.type === 'k' && pc.color === sideNow) {
                  kingSqNow = pc.square;
                }
              }
            }
          }
        } catch {
          // ignore invalid transient FEN
        }
        const candsNow = analysisRef.current?.candidates ?? [];
        const evalGapCp =
          candsNow.length >= 2 ? Math.abs(candsNow[0].evalWhite - candsNow[1].evalWhite) * 100 : null;
        const emoteMod = computeUnifiedSelfModulation(
          fairPlayMonitorRef.current.snapshot().bot,
          mimicryRef.current.persona.elo,
          botSecsRef.current,
          { tension: analysisRef.current?.tension ?? 0 }
        );
        const emoteId = selectStreamerMouseEmote({
          secsLeft: botSecsRef.current,
          oppSym: lastMoveBadge?.classification.sym ?? '',
          hasMate: analysisRef.current?.mate !== null && analysisRef.current?.mate !== undefined,
          inCheck: inChkNow,
          kingDanger: inChkNow,
          isDeepTank: botSecsRef.current >= 45 && candsNow.length >= 2,
          hasAltCandidate: candsNow.length >= 2,
          evalGapCp,
          forceHesitation: emoteMod.forceHesitationEmote,
        });
        if (emoteId !== 'calm_rest') {
          const emoteScript = buildEmoteCursorScript({
            emoteId,
            orientation,
            primarySquare: (candsNow[0]?.move.from as Square | undefined) ?? lastMove?.to,
            altSquare: candsNow[1]?.move.from as Square | undefined,
            kingSquare: kingSqNow,
            attackerSquare: lastMove?.to,
            startPos: streamerCursorPosRef.current,
          });
          if (emoteScript.frames.length > 0) {
            playOverlayCursorScript(emoteScript, 320);
            return () => {
              if (streamerRafRef.current !== null) window.cancelAnimationFrame(streamerRafRef.current);
              if (streamerFadeTimerRef.current !== null) window.clearTimeout(streamerFadeTimerRef.current);
            };
          }
        }
      }

      setStreamerCursorAnim({
        frame: null,
        trail: [],
        revealedArrows: 0,
        activeArrowIdx: -1,
        arrowProgress: 0,
        revealedCircles: 0,
        activeCircleIdx: -1,
        circleProgress: 0,
        emotion: snap.emotion,
      });
      return;
    }

    lastArrowSigRef.current = intentSig;
    const altCandSq =
      analysisRef.current?.candidates && analysisRef.current.candidates.length >= 2
        ? analysisRef.current.candidates[1].move.from
        : undefined;
    const script = buildStreamerCursorScript({
      orientation,
      emotion: snap.emotion,
      arrows: snap.arrows.map((a) => ({
        from: a.from,
        to: a.to,
        side: a.side,
        isCapture: a.isCapture,
        isCheck: a.isCheck,
        curveOffset: a.curveOffset,
      })),
      circles: snap.circles.map((c) => ({ square: c.square, kind: c.kind })),
      startPos: streamerCursorPosRef.current,
      candidateSquare: altCandSq,
      timeScramble: botSecsRef.current < 15,
    });
    setIsSketchAnimating(true);

    const tStart = performance.now();
    streamerSketchEndTsRef.current = tStart + script.totalDurationMs + 650;
    streamerSketchPostponedRef.current = false;
    let fIdx = 0;
    const trailBuf: Array<{ x: number; y: number }> = [];

    const tick = (now: number) => {
      const elapsed = Math.max(0, now - tStart);
      while (fIdx < script.frames.length - 1 && script.frames[fIdx].tMs < elapsed) {
        fIdx++;
      }
      const fr = script.frames[fIdx];
      if (!fr) return;
      streamerCursorPosRef.current = { x: fr.x, y: fr.y };
      trailBuf.push({ x: fr.x, y: fr.y });
      if (trailBuf.length > 16) trailBuf.shift();

      setStreamerCursorAnim({
        frame: fr,
        trail: [...trailBuf],
        revealedArrows: fr.revealedArrows,
        activeArrowIdx: fr.activeArrowIdx,
        arrowProgress: fr.arrowProgress,
        revealedCircles: fr.revealedCircles,
        activeCircleIdx: fr.activeCircleIdx,
        circleProgress: fr.circleProgress,
        emotion: script.emotion,
      });

      if (elapsed < script.totalDurationMs) {
        streamerRafRef.current = window.requestAnimationFrame(tick);
      } else {
        streamerRafRef.current = null;
        setIsSketchAnimating(false);
        setStreamerCursorAnim({
          frame: fr,
          trail: [],
          revealedArrows: snap.arrows.length,
          activeArrowIdx: -1,
          arrowProgress: 0,
          revealedCircles: snap.circles.length,
          activeCircleIdx: -1,
          circleProgress: 0,
          emotion: script.emotion,
        });
        streamerFadeTimerRef.current = window.setTimeout(() => {
          setStreamerCursorAnim((prev) => ({ ...prev, frame: null, trail: [] }));
        }, 700);
      }
    };

    streamerRafRef.current = window.requestAnimationFrame(tick);
    return () => {
      if (streamerRafRef.current !== null) {
        window.cancelAnimationFrame(streamerRafRef.current);
        streamerRafRef.current = null;
      }
      if (streamerFadeTimerRef.current !== null) window.clearTimeout(streamerFadeTimerRef.current);
      setIsSketchAnimating(false);
    };
  }, [fen, gameState, intentSig, isBotThinking, lastMove, lastMoveBadge?.classification.sym, orientation, playOverlayCursorScript, sketchArrowsEnabled]);

  const progressiveIntentArrows: BoardArrow[] = useMemo(() => {
    if (!intentSketch.shouldSketch || intentSketch.arrows.length === 0) return [];
    const prefersReduced =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const isSyncing =
      !prefersReduced &&
      isSketchAnimating &&
      Boolean(intentSig) &&
      lastArrowSigRef.current === intentSig;
    const revCount = isSyncing ? streamerCursorAnim.revealedArrows : intentSketch.arrows.length;
    const actIdx = isSyncing ? streamerCursorAnim.activeArrowIdx : -1;
    const actProg = isSyncing ? streamerCursorAnim.arrowProgress : 0;
    return intentSketch.arrows.slice(0, 6).map((a, idx) => {
      let drawProgress = 1;
      if (isSyncing) {
        drawProgress = 0;
        if (idx < revCount) drawProgress = 1;
        else if (idx === actIdx) drawProgress = actProg;
      }
      return {
        from: a.from,
        to: a.to,
        color: a.color,
        dashed: a.dashed,
        step: a.step,
        side: a.side,
        label: a.label,
        curveOffset: a.curveOffset,
        drawProgress,
      };
    });
  }, [intentSig, intentSketch, isSketchAnimating, streamerCursorAnim.activeArrowIdx, streamerCursorAnim.arrowProgress, streamerCursorAnim.revealedArrows]);

  const progressiveIntentCircles: BoardCircle[] = useMemo(() => {
    if (!intentSketch.shouldSketch || intentSketch.circles.length === 0) return [];
    const prefersReduced =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const isSyncing =
      !prefersReduced &&
      isSketchAnimating &&
      Boolean(intentSig) &&
      lastArrowSigRef.current === intentSig;
    const revCount = isSyncing ? streamerCursorAnim.revealedCircles : intentSketch.circles.length;
    const actIdx = isSyncing ? streamerCursorAnim.activeCircleIdx : -1;
    const actProg = isSyncing ? streamerCursorAnim.circleProgress : 0;
    return intentSketch.circles.map((c, idx) => {
      let sketchProgress = 1;
      if (isSyncing) {
        sketchProgress = 0;
        if (idx < revCount) sketchProgress = 1;
        else if (idx === actIdx) sketchProgress = actProg;
      }
      return { ...c, sketchProgress };
    });
  }, [intentSig, intentSketch, streamerCursorAnim.activeCircleIdx, streamerCursorAnim.circleProgress, streamerCursorAnim.revealedCircles]);

  const virtualArrowCursorNode = streamerCursorAnim.frame ? (
    <StreamerCursorOverlay
      frame={streamerCursorAnim.frame}
      trail={streamerCursorAnim.trail}
      emotion={streamerCursorAnim.emotion}
    />
  ) : null;

  // Idle & Off-Topic Banter (10.5s - 13.5s while player thinks on a live board)
  useEffect(() => {
    if (gameState !== 'playing' || !isPlayerTurn || isBotThinking) return;
    const delayMs =
      SHIRO_IDLE_CHATTER_MIN_MS +
      Math.floor(Math.random() * (SHIRO_IDLE_CHATTER_MAX_MS - SHIRO_IDLE_CHATTER_MIN_MS));
    const tId = window.setTimeout(() => {
      if (isShiroTypingRef.current) return;
      const now = Date.now();
      if (now - lastIdleChatterTsRef.current < 9500) return;
      lastIdleChatterTsRef.current = now;
      const curLang = normalizeShiroChatLang(chatLang);
      const curFacet = facetControllerRef.current.snapshot().facet;
      const rel = getOrCreateRelationship(relationalStoreRef.current);
      const hr = new Date().getHours();
      const isLate = hr >= 23 || hr < 4;
      const recentAssistant = chatMessages
        .filter((m) => m.sender === 'bot')
        .slice(-5)
        .map((m) => m.text);
      const arrowTag = latestArrowTagRef.current || '';
      const fallbackLine = pickIdleChatterLine(curFacet, curLang, recentAssistant, {
        arrowTag: arrowTag && Math.random() < 0.45 ? arrowTag : undefined,
        affinity: rel.affinity,
        isLateNight: isLate,
      });

      const commitLine = (text: string) => {
        setCoachReaction((prev) => ({
          trigger: null,
          avatarMood:
            curFacet === 'YANDERE_BERSERK'
              ? 'yandere'
              : curFacet === 'SLEEPY_DEREDERE'
                ? 'sleepy'
                : curFacet === 'COLD_PRODIGY'
                  ? 'focused'
                  : 'playful',
          badgeSym: prev?.badgeSym ?? '',
          badgeLabel: prev?.badgeLabel ?? '',
          badgeColor: prev?.badgeColor ?? '#F59E0B',
          bubbleText: text,
          promptTag: arrowTag ? 'arrow_banter' : 'idle_chatter',
          shouldCallLlm: false,
          throttled: false,
          isHighImpact: false,
          moveNumber: prev?.moveNumber ?? 0,
          timestampMs: Date.now(),
        }));
        setChatMessages((prev) => [
          ...prev.slice(-79),
          {
            id: `shiro-idle-${Date.now()}`,
            sender: 'bot',
            senderLabel: 'Kurogane Shiro',
            text,
            moveNum: Math.max(1, Math.ceil(moveHistory.length / 2)),
            severity: 'info',
          },
        ]);
      };

      if (!aiChatEnabledRef.current || llmProviderRef.current === 'offline' || !cloudShiroConfiguredRef.current) {
        setShiroTextSource('offline');
        pushRecentShiroLine(fallbackLine);
        commitLine(autoInjectKatanaTags(fallbackLine, curFacet));
        return;
      }

      const bs = brainSoulRef.current;
      void streamShiroThought({
        context: {
          moodLabel: getCuteMoodDisplay(bs.soul).labelVi,
          tilt: bs.soul.tilt,
          confidence: bs.soul.confidence,
          fatigue: bs.soul.fatigue,
          facet: curFacet,
          idleChatter: true,
          arrowTag: arrowTag || undefined,
          bondMemoryLine: formatGambitLoreBlock(rel, activeOpeningLine || '', null),
          llmProvider: llmProviderRef.current,
          chatLanguage: curLang,
          recentLines: recentShiroLinesRef.current,
          clockSecsLeft: botSecsRef.current,
          rotationSeed: shiroRotationRef.current++,
          recentHistory: recentAssistant.slice(-4).map((c) => ({ role: 'assistant' as const, content: c.slice(0, 140) })),
        },
        offlineFallbackText: fallbackLine,
        timeoutMs: LOCAL_LLM_HARD_TIMEOUT_MS,
        onDelta: (_d, full) => {
          setShiroTextSource('local');
          setStreamingThought(full);
        },
      }).then((res) => {
        setStreamingThought(null);
        setShiroTextSource(res.usedLlm ? `local: ${res.modelName || 'ollama'}` : 'offline');
        const chosen = res.text || fallbackLine;
        pushRecentShiroLine(chosen);
        commitLine(autoInjectKatanaTags(chosen, curFacet));
        playShowAndTellFromText(chosen);
      });
    }, delayMs);
    return () => window.clearTimeout(tId);
  }, [activeOpeningLine, chatLang, chatMessages, fen, gameState, isBotThinking, isPlayerTurn, moveHistory.length]);

  const boardArrows: BoardArrow[] = useMemo(() => {
    const premoveArrow: BoardArrow | null =
      queuedPremove && isBotThinking
        ? {
            from: queuedPremove.from as Square,
            to: queuedPremove.to as Square,
            color: '#A855F7',
            dashed: true,
          }
        : null;

    const grudgeHintArrow: BoardArrow | null = (() => {
      if (!activeGrudgePuzzle || !grudgeHintVisible) return null;
      const hintUci = (activeGrudgePuzzle.bestSolutionPv.split(/\s+/)[0] || '').toLowerCase();
      if (hintUci.length < 4) return null;
      return {
        from: hintUci.slice(0, 2) as Square,
        to: hintUci.slice(2, 4) as Square,
        color: '#C084FC',
        dashed: true,
      };
    })();

    const hintArrows: BoardArrow[] = [];
    if (showHints && analysis && analysis.fen === fen && analysis.candidates.length > 0 && !isBotThinking) {
      const top1 = analysis.candidates[0];
      const top2 = analysis.candidates[1];
      if (top1) {
        hintArrows.push({
          from: top1.move.from,
          to: top1.move.to,
          color: turn === playerColor ? '#C89B54' : '#DC2626',
        });
        if (top2 && Math.abs(top1.myEval - top2.myEval) <= 0.45) {
          hintArrows.push({
            from: top2.move.from,
            to: top2.move.to,
            color: '#60A5FA',
            dashed: true,
          });
        }
      }
    }

    const threatSq =
      showHints && analysis && analysis.fen === fen && analysis.threatMoveSan && !isBotThinking
        ? resolveThreatMoveUci(fen, analysis.threatMoveSan)
        : null;
    const threatArrow: BoardArrow | null = threatSq
      ? {
          from: threatSq.from,
          to: threatSq.to,
          color: '#EF4444',
          dashed: true,
          side: 'opponent',
        }
      : null;

    return reconcileBoardArrows({
      maxArrows: 6,
      premoveArrow,
      grudgeHintArrow,
      intentArrows: progressiveIntentArrows,
      hintArrows,
      threatArrow,
    });
  }, [activeGrudgePuzzle, analysis, fen, grudgeHintVisible, isBotThinking, playerColor, progressiveIntentArrows, queuedPremove, showHints, turn]);

  // Game Over accuracy metrics
  const gameStats = useMemo(() => {
    const pMoves = moveHistory.filter((m) => m.color === playerColor);
    const bMoves = moveHistory.filter((m) => m.color !== playerColor);
    const playerAccuracy =
      pMoves.length > 0 ? pMoves.reduce((s, m) => s + m.classification.accuracy, 0) / pMoves.length : 100;
    const botAccuracy =
      bMoves.length > 0 ? bMoves.reduce((s, m) => s + m.classification.accuracy, 0) / bMoves.length : 100;
    const blunderCount = pMoves.filter((m) => ['??', '?', '✖'].includes(m.classification.sym)).length;
    return { playerAccuracy, botAccuracy, blunderCount };
  }, [moveHistory, playerColor]);

  const postGameMiniReview: PostGameReviewData | null = useMemo(() => {
    if (gameState !== 'gameover') return null;
    const tLow = gameOverInfo.titleVi.toLowerCase();
    const outcome: 'win' | 'loss' | 'draw' =
      tLow.includes('thắng') && !tLow.includes('đối thủ')
        ? 'win'
        : tLow.includes('hòa')
          ? 'draw'
          : 'loss';
    return buildPostGameMiniReview({
      moveHistory,
      playerColor,
      outcome,
      playerAccuracy: gameStats.playerAccuracy,
      botAccuracy: gameStats.botAccuracy,
      facet: facetState.facet,
      lang: normalizeShiroChatLang(chatLang),
    });
  }, [chatLang, facetState.facet, gameOverInfo.titleVi, gameState, gameStats.botAccuracy, gameStats.playerAccuracy, moveHistory, playerColor]);

  // Audit & Persona snapshot synced via sessionTick
  const persona = mimicryRef.current.persona;
  const emotion = mimicryRef.current.emotion;
  const audit = useMemo(() => mimicryRef.current.getHumanLikenessAudit(), [sessionTick]);
  const thinkHistorySec = useMemo(() => [...mimicryRef.current.thinkHistorySec], [sessionTick]);

  const evalWhite = analysis?.evalWhite ?? 0;
  const mate = analysis?.mate ?? null;

  const dynamicAvatarState = useMemo(() => {
    const shiroColor: Color = playerColor === 'w' ? 'b' : 'w';
    const shiroSign = shiroColor === 'w' ? 1 : -1;
    let inCheckSide: Color | null = null;
    try {
      const c = new Chess(fen);
      if (c.inCheck()) inCheckSide = c.turn();
    } catch {
      inCheckSide = null;
    }
    const lastHist = moveHistory[moveHistory.length - 1];
    return resolveDynamicAvatarState({
      facet: facetState.facet,
      baseMood: coachReaction?.avatarMood,
      shiroEval: evalWhite * shiroSign,
      shiroMate: mate === null ? null : mate * shiroSign,
      shiroInCheck: inCheckSide === shiroColor,
      playerInCheck: inCheckSide === playerColor,
      shiroSecsLeft: botSecs,
      isThinking: isBotThinking,
      isTalking: Boolean(streamingThought),
      gameOutcome,
      lastMoveSym: lastMoveBadge?.classification.sym ?? null,
      lastMoveByShiro: lastHist ? lastHist.color === shiroColor : false,
    });
  }, [botSecs, coachReaction?.avatarMood, evalWhite, facetState.facet, fen, gameOutcome, isBotThinking, lastMoveBadge?.classification.sym, mate, moveHistory, playerColor, streamingThought]);

  const handleToggleLichessGate = useCallback(() => {
    setLichessGateEnabled((prev) => {
      const next = !prev;
      if (next) {
        cancelAutoClickAnim();
        setAutoClickEnabled(false);
        setSafetyAlert('LOCK:GATE');
        appendGateLog('[LOCK] Lichess Bot Gate: ON -> Auto-Click màn hình đã khóa cứng OFF.');
        appendOverlayLog('[LOCK] Lichess Bot Gate ON -> Auto-Click bị khóa cứng OFF để bảo vệ an toàn 4 lớp.');
      } else {
        setLichessAutoMatch(false);
        setSafetyAlert((cur) => (cur === 'LOCK:GATE' ? '' : cur));
        appendGateLog('[GATE] Lichess Bot Gate: OFF -> Auto-Click trở về trạng thái độc lập.');
        appendOverlayLog('[GATE] Lichess Bot Gate OFF -> Đã mở lại quyền điều khiển Auto-Click thủ công.');
      }
      return next;
    });
  }, [appendGateLog, appendOverlayLog, cancelAutoClickAnim]);

  const handleToggleAutoMatch = useCallback(() => {
    if (!lichessGateEnabledRef.current) {
      appendGateLog('[WARN] Hãy bật Lichess Bot Gate trước khi kích hoạt Auto-Match.');
      return;
    }
    setLichessAutoMatch((prev) => {
      const next = !prev;
      appendGateLog(
        next
          ? `[MATCH] Bật Auto-Match (${lichessTc}) — hàng đợi sẵn sàng cho Python Daemon (shiro_lichess_gate.py).`
          : '[MATCH] Đã tắt Auto-Match.'
      );
      return next;
    });
  }, [appendGateLog, lichessTc]);

  const handleChallengeUsername = useCallback(
    (rawUser: string): { ok: boolean; message: string } => {
      const clean = rawUser.replace(/^@/, '').trim();
      if (!clean) {
        return { ok: false, message: 'Vui lòng nhập tên tài khoản Lichess.' };
      }
      if (!/^[A-Za-z0-9_-]{2,30}$/.test(clean)) {
        return { ok: false, message: 'Tên tài khoản chỉ gồm chữ, số, dấu gạch ngang hoặc gạch dưới.' };
      }
      if (!lichessGateEnabledRef.current) {
        appendGateLog(`[WARN] Không thể gửi lệnh thách đấu @${clean} khi Gate đang OFF.`);
        return { ok: false, message: 'Hãy bật Gate: ON trước khi thách đấu.' };
      }
      appendGateLog(`[CHALLENGE] Đã ghi nhận lệnh thách đấu @${clean} (${lichessTc}) — thực thi qua Python Daemon cục bộ.`);
      return { ok: true, message: '' };
    },
    [appendGateLog, lichessTc]
  );

  const handleUploadCustomPortrait = useCallback((file: File) => {
    const ALLOWED_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif']);
    const MAX_BYTES = 3 * 1024 * 1024;
    if (!ALLOWED_TYPES.has((file.type || '').toLowerCase()) || file.size > MAX_BYTES) {
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (
        typeof reader.result === 'string' &&
        /^data:image\/(?:png|jpeg|webp|gif);base64,/i.test(reader.result)
      ) {
        setCustomPortraitUrl(reader.result);
        saveCustomPortrait(reader.result);
      }
    };
    reader.readAsDataURL(file);
  }, []);

  const handleResetCustomPortrait = useCallback(() => {
    setCustomPortraitUrl(null);
    saveCustomPortrait(null);
  }, []);

  const handleStartGrudgeRevenge = useCallback(() => {
    const due = listDueWeaknessPuzzles(weaknessStoreRef.current, Math.trunc(Date.now() / 1000), 1);
    if (due.length === 0) return;
    const p = due[0];
    turnTokenRef.current += 1;
    clearPendingTimers();
    setActiveGrudgePuzzle(p);
    setGrudgeHintVisible(false);
    setGrudgeStatusNote('Tìm nước đúng nhất');
    setFen(p.fenBefore);
    setGameState('playing');
    setActiveTab('board');
    if (grudgeHintTimerRef.current !== null) {
      window.clearTimeout(grudgeHintTimerRef.current);
    }
    grudgeHintTimerRef.current = window.setTimeout(() => {
      setGrudgeHintVisible(true);
    }, 10000);
  }, [clearPendingTimers]);

  const dueGrudgeCount = listDueWeaknessPuzzles(weaknessStore).length;

  return (
    <div className="min-h-screen w-full bg-[#09090b] text-[#fafafa] flex flex-col md:flex-row">
      {/* Left 52px Vertical Icon Rail (Desktop) / Compact Bar (Mobile) */}
      <CommandHubDock
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        collapsed={dockCollapsed}
        onToggleCollapse={() => setDockCollapsed((c) => !c)}
        lichessGateEnabled={lichessGateEnabled}
        autoClickEnabled={autoClickEnabled}
        canUndo={moveHistory.length > 0 && !isBotThinking}
        muted={muted}
        onUndo={handleUndo}
        onFlipBoard={() => setOrientation((o) => (o === 'w' ? 'b' : 'w'))}
        onToggleMute={handleToggleMute}
        onPause={() => setGameState('paused')}
        onRestart={() => startNewGame()}
        onResign={handleResign}
        onBlunderDemo={loadBlunderDemo}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <div className="flex-1 min-w-0 flex flex-col">
      {/* TAB 1: BOARD-FIRST MINIMAL WORKSPACE (~70% Board, 3-Block Sidebar) */}
      {activeTab === 'board' && (
        <main className="flex-1 w-full max-w-[1380px] mx-auto px-4 sm:px-6 py-5 sm:py-8 flex flex-col lg:flex-row items-center lg:items-start justify-center gap-6 lg:gap-10">
          <section className="w-full max-w-[720px] flex flex-col items-center gap-3 min-w-0">
            {lichessGateEnabled && (
              <div
                data-testid="board-spectator-banner"
                className="w-full max-w-[720px] rounded-xl bg-[#161920] border border-[#272a35] px-4 py-2.5 flex items-center justify-between gap-2 text-[13px] text-[#e4e4e7]"
              >
                <span className="inline-flex items-center gap-2 font-medium truncate">
                  <Eye className="w-4 h-4 shrink-0 text-[#818cf8]" />
                  <span>Live Spectator · Gate ON ({lichessTc})</span>
                </span>
                <button
                  type="button"
                  onClick={() => setActiveTab('gate')}
                  className="text-[12px] font-medium text-[#818cf8] hover:text-[#a5b4fc] cursor-pointer shrink-0"
                >
                  Quản lý
                </button>
              </div>
            )}

            {activeGrudgePuzzle && (
              <div
                data-testid="grudge-puzzle-banner"
                className="w-full max-w-[720px] flex items-center justify-between gap-3 px-4 py-2.5 rounded-xl bg-[#161920] border border-[#6366f1]/50 text-[13px] text-[#f4f4f5]"
              >
                <div className="min-w-0">
                  <span className="font-semibold">Phục thù nước lỗi:</span>{' '}
                  <span className="text-[#9ca3af]">{WEAKNESS_MOTIF_LABELS_V5_VI[activeGrudgePuzzle.motifTag]}</span>
                  {grudgeStatusNote && <span className="ml-2 text-[#818cf8]">{grudgeStatusNote}</span>}
                </div>
                <button
                  type="button"
                  onClick={() => {
                    if (grudgeHintTimerRef.current !== null) {
                      window.clearTimeout(grudgeHintTimerRef.current);
                      grudgeHintTimerRef.current = null;
                    }
                    setActiveGrudgePuzzle(null);
                    setGrudgeHintVisible(false);
                    setGrudgeStatusNote('');
                    setFen(chessRef.current.fen());
                  }}
                  className="px-3 py-1 rounded-lg bg-[#222631] hover:bg-[#2c3140] text-[12px] font-medium cursor-pointer shrink-0"
                >
                  Thoát
                </button>
              </div>
            )}

            <ChessBoardView
              fen={activeGrudgePuzzle ? activeGrudgePuzzle.fenBefore : fen}
              orientation={activeGrudgePuzzle ? (activeGrudgePuzzle.fenBefore.split(' ')[1] === 'b' ? 'b' : 'w') : orientation}
              playerColor={activeGrudgePuzzle ? (activeGrudgePuzzle.fenBefore.split(' ')[1] === 'b' ? 'b' : 'w') : playerColor}
              isPlayerTurn={activeGrudgePuzzle ? true : isPlayerTurn}
              isThinking={isBotThinking}
              lastMove={lastMove}
              lastMoveBadge={lastMoveBadge}
              evalWhite={evalWhite}
              mate={mate}
              arrows={boardArrows}
              circles={progressiveIntentCircles}
              intentTrigger={intentSketch.reason}
              hangingSquares={hangingSquares}
              onPlayerMove={handlePlayerMove}
              premoveQueue={userPremoveQueue}
              onQueuePremove={handleQueuePremove}
              onClearPremoves={handleClearPremoves}
              overlayChildren={virtualArrowCursorNode}
            />
            {intentSketch.shouldSketch && intentSketch.summaryPvSan && (
              <div
                data-testid="intent-sequence-strip"
                className="w-full max-w-[720px] flex items-center justify-between gap-2 px-3 py-1.5 rounded-lg bg-[#121215]/95 border border-[#27272a] text-[11px]"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span className="inline-flex items-center gap-1 font-semibold text-[#fafafa] shrink-0">
                    <span className="w-2 h-2 rounded-full bg-[#f59e0b]" />
                    {intentSketch.labelVi}
                  </span>
                  <span className="font-mono-num text-[#a1a1aa] truncate" title={intentSketch.summaryPvSan}>
                    {intentSketch.summaryPvSan}
                  </span>
                </div>
                <div className="hidden sm:flex items-center gap-2.5 text-[10px] text-[#a1a1aa] shrink-0">
                  <span className="inline-flex items-center gap-1">
                    <span className="w-2.5 h-0.5 rounded bg-[#f59e0b]" />
                    Shiro
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="w-2.5 h-0.5 border-t border-dashed border-[#fb7185]" />
                    Đối thủ
                  </span>
                </div>
              </div>
            )}
          </section>

          <GameSidebar
            facet={facetState.facet}
            reaction={coachReaction}
            streamingThought={streamingThought}
            idleText={
              normalizeShiroChatLang(chatLang) === 'en'
                ? '[wave]Ready when you are~[/wave] [pause] Make a move.'
                : '[wave]Sẵn sàng rồi nè~[/wave] [pause] Đi một nước đi nào.'
            }
            lang={normalizeShiroChatLang(chatLang)}
            sfxBlip={sfxBlip}
            onToggleSfxBlip={handleToggleSfxBlip}
            onInterrupt={handleShiroInterrupt}
            onPlayerReaction={handlePlayerReaction}
            onTypingChange={handleShiroTypingChange}
            interruptSignal={interruptSignal}
            customPortraitUrl={customPortraitUrl}
            onUploadCustomPortrait={handleUploadCustomPortrait}
            botName="Shiro"
            botElo={persona.elo}
            botClockText={formatClock(botSecs)}
            botMatAdv={botMatAdv}
            playerColor={playerColor}
            playerClockText={formatClock(playerSecs)}
            playerMatAdv={playerMatAdv}
            isPlayerTurn={isPlayerTurn}
            isBotThinking={isBotThinking}
            thinkingLabel={thinkingLabel}
            gameOver={gameState === 'gameover'}
            moveHistory={moveHistory}
            canUndo={moveHistory.length > 0 && !isBotThinking}
            showHints={showHints}
            dueGrudgeCount={dueGrudgeCount}
            onNewGame={() => startNewGame()}
            onUndo={handleUndo}
            onToggleHints={() => setShowHints((s) => !s)}
            onStartGrudgePuzzle={handleStartGrudgeRevenge}
            dynamicAvatarMood={dynamicAvatarState.mood}
            dynamicAvatarReaction={dynamicAvatarState.reactionClipId}
            dynamicAvatarContextKey={`${dynamicAvatarState.contextTag}-${moveHistory.length}-${gameOutcome}`}
            textSource={shiroTextSource}
            localAiReady={cloudShiroConfigured}
            chatMessages={chatMessages}
            onSendShiroChat={handleSendShiroChat}
            fairPlaySnapshot={fairPlaySnapshot}
            onOpenHubTab={setActiveTab}
            queuedPremoveCount={userPremoveQueue.length}
            onClearPremoves={handleClearPremoves}
          />
        </main>
      )}

      {/* TAB 2: TRANSPARENT GLASS OVERLAY */}
      {activeTab === 'overlay' && (
        <GlassOverlayWorkspace
          fen={fen}
          pgn={chessRef.current.pgn()}
          orientation={orientation}
          playerColor={playerColor}
          isPlayerTurn={isPlayerTurn}
          isBotThinking={isBotThinking}
          thinkingLabel={thinkingLabel}
          delayFactors={lastDecisionMeta?.delayFactors || []}
          activeOpeningLine={activeOpeningLine}
          lastMove={lastMove}
          lastMoveBadge={lastMoveBadge}
          evalWhite={evalWhite}
          mate={mate}
          arrows={boardArrows}
          circles={progressiveIntentCircles}
          intentTrigger={intentSketch.reason}
          arrowCursorOverlay={virtualArrowCursorNode}
          hangingSquares={hangingSquares}
          analysis={analysis}
          persona={persona}
          audit={audit}
          overlayPreset={overlayPreset}
          onChangeOverlayPreset={(preset) => {
            setOverlayPreset(preset);
            appendOverlayLog(`[MODE] Chuyển chế độ sang ${preset}.`);
          }}
          timeControlMins={timeControlMins}
          onChangeTimeControlMins={(mins) => {
            setTimeControlMins(mins);
            timeControlMinsRef.current = mins;
            setPlayerSecs(mins * 60);
            setBotSecs(mins * 60);
            botBulletRef.current.reset();
            assistantBulletRef.current.reset();
            if (mins <= 1) {
              const curChess = chessRef.current;
              const botCol: Color = playerColorRef.current === 'w' ? 'b' : 'w';
              if (!curChess.isGameOver() && curChess.turn() === playerColorRef.current) {
                botBulletRef.current.planBatch({ fen: curChess.fen(), mySide: botCol, reason: 'INITIAL_BATCH' });
              }
              refreshBulletTelemetry();
              appendOverlayLog('[BULLET-1P] Đã bật Bullet 1 phút.');
            } else {
              setBulletTelemetry(null);
              appendOverlayLog(`[CLOCK] Đặt thời gian ván đấu thành ${mins} phút.`);
            }
          }}
          clockText={formatClock(isPlayerTurn ? playerSecs : botSecs)}
          autoClickEnabled={autoClickEnabled}
          lichessGateEnabled={lichessGateEnabled}
          onToggleAutoClick={() => {
            if (lichessGateEnabledRef.current) {
              cancelAutoClickAnim();
              setAutoClickEnabled(false);
              setSafetyAlert('LOCK:GATE');
              appendOverlayLog('[LOCK] Từ chối bật Auto-Click: Lichess Bot Gate đang hoạt động.');
              return;
            }
            setAutoClickEnabled((prev) => {
              const next = !prev;
              if (!next) cancelAutoClickAnim();
              else setSafetyAlert('');
              appendOverlayLog(`[AUTOCLICK] ${next ? 'BẬT tự động đi quân SigmaDrift.' : 'TẮT tự động đi quân.'}`);
              return next;
            });
          }}
          autoClickVisual={autoClickVisual}
          autoChatEnabled={autoChatEnabled}
          onToggleAutoChat={() => {
            setAutoChatEnabled((prev) => {
              const next = !prev;
              appendOverlayLog(`[CHAT] ${next ? 'BẬT' : 'TẮT'} tự động chat trêu đối thủ (Alt+6).`);
              return next;
            });
          }}
          chatLang={chatLang}
          onChangeChatLang={(lang) => {
            setChatLang(lang);
            appendOverlayLog(`[CHAT] Đổi ngôn ngữ sang ${lang.toUpperCase()}.`);
          }}
          chatBoxStatus={chatBoxStatus}
          chatBoxMethod={chatBoxMethod}
          onLocateChatBox={handleLocateChatBox}
          onQuickTaunt={handleQuickTaunt}
          liveTypingState={liveTypingState}
          onSyncBoard={() => startNewGame()}
          onPlayerMove={handlePlayerMove}
          moveHistory={moveHistory}
          chatMessages={chatMessages}
          overlayLogs={overlayLogs}
          onClearLogs={() => setOverlayLogs([])}
          onAppendLog={appendOverlayLog}
          bulletTelemetry={bulletTelemetry}
          safetyAlert={safetyAlert}
          coachReaction={coachReaction}
          facet={facetState.facet}
          streamingThought={streamingThought}
          sfxBlip={sfxBlip}
          onToggleSfxBlip={handleToggleSfxBlip}
          onInterruptShiro={handleShiroInterrupt}
          onShiroTypingChange={handleShiroTypingChange}
          interruptSignal={interruptSignal}
          onSendShiroChat={handleSendShiroChat}
          onPlayerReaction={handlePlayerReaction}
        />
      )}

      {/* TAB 3: GATE & API */}
      {activeTab === 'gate' && (
        <GateApiPanel
          lichessGateEnabled={lichessGateEnabled}
          onToggleLichessGate={handleToggleLichessGate}
          lichessAutoMatch={lichessAutoMatch}
          onToggleAutoMatch={handleToggleAutoMatch}
          lichessTc={lichessTc}
          onChangeLichessTc={(tc) => {
            setLichessTc(tc);
            appendGateLog(`[GATE] Chuyển thể thức tìm trận sang ${tc}.`);
          }}
          onChallengeUsername={handleChallengeUsername}
          gateLogs={gateLogs}
          onClearGateLogs={() => setGateLogs([])}
          cloudStatus={cloudStatus}
          isCheckingCloud={isCheckingCloud}
          onRefreshCloudStatus={() => void refreshCloudStatus()}
          llmProvider={llmProvider}
          onChangeLlmProvider={(m) => {
            setLlmProvider(m);
            setPingSummary(null);
          }}
          pingSummary={pingSummary}
          onTestPing={() => void handleTestPing()}
          aiChatEnabled={aiChatEnabled}
          onToggleAiChat={handleToggleAiChat}
          chatLang={chatLang}
          onToggleChatLang={handleToggleChatLang}
          onOpenLocalExport={() => setLocalExportOpen(true)}
        />
      )}

      {/* TAB 4: BRAIN & SUITE */}
      {activeTab === 'brain' && (
        <BrainSuitePanel
          brainSoulState={brainSoulState}
          activeOpeningLine={activeOpeningLine}
          facetState={facetState}
          neuralReadout={neuralReadout}
          neuralSleepNote={neuralSleepNote}
          adaptiveMemory={adaptiveMemory}
          postGameMiniReview={postGameMiniReview}
          gameStats={gameStats}
          moveCount={moveHistory.length}
          audit={audit}
          shiroAgencyEnabled={shiroAgencyEnabled}
          lastAgencyNote={lastAgencyNote}
          onToggleShiroAgency={() => {
            setShiroAgencyEnabled((prev) => {
              const next = !prev;
              appendOverlayLog(`[AGENCY] ${next ? 'BẬT' : 'TẮT'} Gu & Nhịp Shiro.`);
              return next;
            });
          }}
          onPlayerReaction={handlePlayerReaction}
          onResetNeuralCore={() => {
            const fresh = resetStoredNeuralCore();
            neuralCoreRef.current = fresh;
            setNeuralReadout(fresh.getReadout());
            setNeuralSleepNote('');
            appendOverlayLog('[NEURAL] Đã đặt lại vi mạch 24 nơ-ron về trọng số gốc.');
          }}
          relationalStore={relationalStore}
          onResetBond={() => {
            const freshBond = clearRelationalMemory();
            relationalStoreRef.current = freshBond;
            recalledMemoryIdsRef.current = new Set();
            setRelationalStore(freshBond);
            appendOverlayLog('[BOND] Đã đặt lại Long-Term Bond & Episodic Memories.');
          }}
          onRefreshAll={() => {
            setAdaptiveMemory(loadAdaptiveMemory());
            const loaded = loadBrainSoulState();
            brainSoulRef.current = loaded;
            setBrainSoulState(loaded);
            const relLoaded = loadRelationalMemory();
            relationalStoreRef.current = relLoaded;
            setRelationalStore(relLoaded);
          }}
          onClearAllMemory={() => {
            setAdaptiveMemory(clearAdaptiveMemory());
            const cleared = clearBrainSoulState();
            brainSoulRef.current = cleared;
            setBrainSoulState(cleared);
            const freshBond = clearRelationalMemory();
            relationalStoreRef.current = freshBond;
            recalledMemoryIdsRef.current = new Set();
            setRelationalStore(freshBond);
            appendOverlayLog('[MEMORY] Đã dọn sạch dữ liệu Bộ nhớ tự học, Soul & Long-Term Bond.');
          }}
          onOpenLocalExport={() => setLocalExportOpen(true)}
          fairPlaySnapshot={fairPlaySnapshot}
          fairPlayCohortLabel={`${timeControlMins < 3 ? 'Bullet' : timeControlMins < 8 ? 'Blitz' : 'Rapid'} ${botElo < 1200 ? '<1200' : botElo < 1500 ? '1200-1499' : botElo < 1800 ? '1500-1799' : botElo < 2100 ? '1800-2099' : '2100+'}`}
        />
      )}

      {/* Modals */}
      <PauseModal
        open={gameState === 'paused'}
        onResume={handleResume}
        onRestart={() => startNewGame()}
        onReturnTitle={() => {
          setGameState('playing');
          setActiveTab('board');
        }}
      />

      <GameOverModal
        open={gameState === 'gameover'}
        titleVi={gameOverInfo.titleVi}
        subtitleVi={gameOverInfo.subtitleVi}
        playerAccuracy={gameStats.playerAccuracy}
        botAccuracy={gameStats.botAccuracy}
        blunderCount={gameStats.blunderCount}
        humiliationScore={crueltyMeter}
        pgn={chessRef.current.pgn() || fen}
        miniReview={postGameMiniReview}
        dueGrudgeCount={listDueWeaknessPuzzles(weaknessStore).length}
        onStartGrudgePuzzle={handleStartGrudgeRevenge}
        onPlayAgain={() => startNewGame()}
        onReturnTitle={() => {
          setGameState('playing');
          setActiveTab('board');
        }}
      />

      <LocalExportModal
        open={localExportOpen}
        onClose={() => setLocalExportOpen(false)}
        humiliationLevel={humiliationLevel}
        defaultElo={botElo}
      />

      <SettingsDrawer
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        playerColor={playerColor}
        onChangeColor={(c) => {
          setPlayerColor(c);
          startNewGame({ color: c });
        }}
        botElo={botElo}
        onChangeElo={(elo) => {
          setBotElo(elo);
          startNewGame({ elo });
        }}
        timeControlMins={timeControlMins}
        onChangeTimeControl={(mins) => {
          clearPendingTimers();
          turnTokenRef.current += 1;
          setIsBotThinking(false);
          setIsBotTypingChat(false);
          setTimeControlMins(mins);
          timeControlMinsRef.current = mins;
          const secs = mins * 60;
          playerSecsRef.current = secs;
          botSecsRef.current = secs;
          clockLastTickRef.current = performance.now();
          setPlayerSecs(secs);
          setBotSecs(secs);
        }}
        selectedArchetype={selectedArchetype}
        onChangeArchetype={(arch) => {
          setSelectedArchetype(arch);
          startNewGame({ archetype: arch });
        }}
        chatLang={chatLang}
        onToggleChatLang={handleToggleChatLang}
        aiChatEnabled={aiChatEnabled}
        onToggleAiChat={handleToggleAiChat}
        sketchArrowsEnabled={sketchArrowsEnabled}
        onToggleSketchArrows={() => setSketchArrowsEnabled((v) => !v)}
        customPortraitUrl={customPortraitUrl}
        onUploadCustomPortrait={handleUploadCustomPortrait}
        onResetCustomPortrait={handleResetCustomPortrait}
        onBlunderDemo={loadBlunderDemo}
        onResign={handleResign}
        onPause={() => setGameState('paused')}
      />
      </div>
    </div>
  );
}
