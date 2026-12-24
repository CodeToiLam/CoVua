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
import { decorateOfflineDialogue } from './engine/shiroDialogueTags';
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
import { BoardArrow, BoardCircle, ChessBoardView } from './components/board/ChessBoardView';
import {
  buildArrowLineWaypoints,
  buildIntentArrowsFromPosition,
  shouldAutoSketchArrows,
} from './engine/shiroIntentArrows';
import { pickIdleChatterLine } from './engine/shiroTauntBanks';
import {
  SHIRO_IDLE_CHATTER_MAX_MS,
  SHIRO_IDLE_CHATTER_MIN_MS,
} from './engine/shiroTalkEngine';
import { ShiroCoachBubble } from './components/board/ShiroCoachBubble';
import { ChatEntry, HumiliationPanel, MoveRecord } from './components/board/HumiliationPanel';
import {
  AutoClickVisualState,
  ChatBoxLockStatus,
  GlassOverlayWorkspace,
  LiveTypingState,
  OverlayPreset,
} from './components/tabs/GlassOverlayWorkspace';
import { LocalExportModal } from './components/modals/LocalExportModal';
import { GameOverModal, PauseModal } from './components/modals/GameModals';
import {
  AdaptiveMemoryData,
  clearAdaptiveMemory,
  estimateFittsDurationMs,
  generateBallisticInertiaPath,
  generateReleaseGlidePath,
  loadAdaptiveMemory,
  saveAdaptiveGame,
  squareToBoardXY,
} from './engine/sigmaDriftCursor';
import { soundFx } from './utils/soundFx';
import { Eye, RotateCcw } from 'lucide-react';

type GameState = 'playing' | 'paused' | 'gameover';

const INITIAL_CLOCK_SECS = 600; // 10+0 Rapid (chính)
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
  const [timeControlMins, setTimeControlMins] = useState<number>(10);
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
  const arrowsWereActiveRef = useRef<boolean>(true);
  const [virtualArrowCursor, setVirtualArrowCursor] = useState<{ x: number; y: number } | null>(null);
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
      setGameOverInfo({ titleVi, subtitleVi });
      setIsBotThinking(false);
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
        const posAnalysis = analyzePosition(targetFen, 2, 5);
        if (turnTokenRef.current !== token) return;
        setAnalysis(posAnalysis);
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
      if (chess.isGameOver() || chess.turn() === pColor) return;

      pendingBotClassificationRef.current = oppLastClassification;
      setIsBotThinking(true);
      const isBullet1m = timeControlMinsRef.current <= 1;
      setThinkingLabel(isBullet1m ? 'Bullet 1p · Kiểm tra chuỗi dự đoán...' : 'Đang đọc thế cờ...');

      scheduleTimer(() => {
        if (turnTokenRef.current !== token) return;
        if (gameStateRef.current !== 'playing') {
          setIsBotThinking(false);
          return;
        }

        const currentFen = chessRef.current.fen();
        const simChess = new Chess(currentFen);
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
              const applied = liveChess.move({
                from: bRes.from as Square,
                to: bRes.to as Square,
                promotion: bRes.promotion || 'q',
              });
              if (!applied) {
                setIsBotThinking(false);
                return;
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

        const posAnalysis = analyzePosition(currentFen, 2, 5);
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

        const decision = mimicryRef.current.chooseMove({
          chess: simChess,
          analysis: posAnalysis,
          intensity: humiliationLevelRef.current,
          oppLastClassification,
          secsLeft: botSecsRef.current,
          totalSecs: timeControlMinsRef.current * 60,
          oppThinkSec,
          chatLang: chatLangRef.current,
          fastDemoScale: isBullet1m ? 0.30 : 0.45,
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

        const waitMs = isBullet1m
          ? bulletMissDelayMs !== null
            ? Math.max(bulletMissDelayMs, Math.min(decision.thinkMs, 980))
            : Math.min(decision.thinkMs, 820)
          : decision.thinkMs;

        setThinkingLabel(
          isBullet1m && bulletMissDelayMs !== null ? 'Bullet 1p · Lệch dự đoán, tính lại' : decision.pacingTagVi
        );
        setSessionTick((t) => t + 1);

        // Talk-Then-Move: Step 1 locked `decision` above; Step 2 streams Shiro's thought (max 3.5s); Step 3 executes move
        const commitBotMove = () => {
          if (turnTokenRef.current !== token) return;
          if (gameStateRef.current !== 'playing') {
            setIsBotThinking(false);
            return;
          }

          const liveChess = chessRef.current;
          const legalBefore = liveChess.moves().length;
          const mvNumBefore = liveChess.moveNumber();
          const botColor = liveChess.turn();

          const applied = liveChess.move({
            from: decision.candidate.move.from,
            to: decision.candidate.move.to,
            promotion: decision.candidate.move.promotion,
          });

          if (!applied) {
            setIsBotThinking(false);
            return;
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

        // Muscle Memory timing: MASTERED snaps smoothly; LEARNING pauses with Double-Take hesitation
        const baseEffectiveWaitMs =
          mmProfile.tier === 'MASTERED'
            ? Math.max(220, Math.round(waitMs * 0.62))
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
        const refractoryMult = nReadout.yandereRefractory ? 1.22 : 1.0;
        const planExtraMs = Math.round(planCont.extraPauseSec * 1000);
        const effectiveWaitMs = Math.max(
          180,
          Math.round(tempoRes.adjustedDelaySec * refractoryMult * nextFacet.tempoMult * planCont.tempoMult * 1000) + planExtraMs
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
          let budgetTimerId: ReturnType<typeof setTimeout> | null = null;
          const safeCommitBotMove = () => {
            if (moveCommitted) return;
            moveCommitted = true;
            if (budgetTimerId !== null) {
              clearTimeout(budgetTimerId);
              budgetTimerId = null;
            }
            commitBotMove();
          };
          const isTurnStillRelevant = () =>
            shiroGameSeqRef.current === gameSeq && chessRef.current.history().length - startPly <= 2;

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
            // Dong ho < 60s hoac nuoc dau tien: di quan ngay theo nhip tu nhien, KHONG huy Cloud stream
            scheduleTimer(safeCommitBotMove, effectiveWaitMs);
          } else {
            // Dong ho >= 60s: doi toi da 1.8s truoc khi di quan, van de Cloud chay tiep toi 4.5s
            budgetTimerId = setTimeout(safeCommitBotMove, syncPlan.waitBudgetMs);
          }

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
            onDelta: (_delta, fullSoFar) => {
              if (isTurnStillRelevant()) {
                setStreamingThought(fullSoFar);
              }
            },
          }).then((res) => {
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
            if (!moveCommitted) {
              if (budgetTimerId !== null) {
                clearTimeout(budgetTimerId);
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

      mimicryRef.current.reset(arch, elo, humiliationLevelRef.current);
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
      shiroGameSeqRef.current += 1;
      setCoachReaction(null);
      const fresh = new Chess();
      chessRef.current = fresh;
      const startFen = fresh.fen();

      setFen(startFen);
      setOrientation(pColor);
      setLastMove(null);
      setLastMoveBadge(null);
      setAnalysis(null);
      setMoveHistory([]);
      setChatMessages([]);
      setCrueltyMeter(22);
      setIsBotThinking(false);
      setIsBotTypingChat(false);
      setQueuedPremove(null);
      queuedPremoveRef.current = null;
      setLiveTypingState(null);
      setThinkingLabel('Sẵn sàng đối đầu');
      setActiveOpeningLine(null);
      setLastDecisionMeta(null);
      playerTurnStartRef.current = Date.now();
      const startClockSecs = timeControlMinsRef.current * 60;
      setPlayerSecs(startClockSecs);
      setBotSecs(startClockSecs);
      pendingBotClassificationRef.current = null;
      setSessionTick((t) => t + 1);
      setGameState('playing');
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
              ? `[wave]Chuẩn quá rồi!![/wave] Anh phục thù thành công bài ${WEAKNESS_MOTIF_LABELS_V5_VI[activeGrudgePuzzle.motifTag]} (Stage ${graded.updated?.ebbinghausStage ?? 1}) ♡`
              : `[wave]Clean revenge![/wave] Solved ${activeGrudgePuzzle.motifTag} (Stage ${graded.updated?.ebbinghausStage ?? 1}) ♡`;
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
          window.setTimeout(() => {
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
      const preAnalysis = analysisRef.current;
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
      let thinkDelayMs = bulletMissSurpriseMs !== null ? bulletMissSurpriseMs : timeControlMinsRef.current <= 1 ? 260 : 340;
      let mouseUrgency = timeControlMinsRef.current <= 1 ? 1.62 : 1.48;
      let isFastReflex = true;
      let pacingTag = bulletMissSurpriseMs !== null ? 'Bullet 1p · Tính lại chuỗi' : 'Phản xạ nhanh';

      if (preset !== 'BOT') {
        const dec = assistantMimicryRef.current.chooseMove({
          chess: new Chess(currentFen),
          analysis: posAnalysis,
          intensity: preset === 'HUMILIATE' ? humiliationLevelRef.current : 'subtle',
          oppLastClassification: null,
          secsLeft: playerSecsRef.current,
          totalSecs: timeControlMinsRef.current * 60,
          fastDemoScale: timeControlMinsRef.current <= 1 ? 0.28 : 0.36,
        });
        if (dec) {
          pickedMove = dec.candidate;
          const clkV46 = computeHumanThinkClockV46({
            fen: currentFen,
            ply: chessRef.current.history().length,
            remainingMs: Math.max(0, botSecsRef.current * 1000),
            incrementMs: 0,
            legalMoveCount: posAnalysis.candidates.length,
            inGambitBook: Boolean(dec.openingLineVi),
            phase: (posAnalysis.phase?.toLowerCase() as 'opening' | 'middlegame' | 'endgame') || 'middlegame',
            facet: facetControllerRef.current.snapshot().facet,
            tilt: brainSoulRef.current.soul.tilt,
            fatigue: brainSoulRef.current.soul.fatigue,
            evalGapCp:
              posAnalysis.candidates.length >= 2
                ? Math.abs((posAnalysis.candidates[0].myEval - posAnalysis.candidates[1].myEval) * 100)
                : 999,
            isQuietPosition: !pickedMove.move.captured && !pickedMove.san.includes('+'),
          });
          thinkDelayMs =
            bulletMissSurpriseMs !== null
              ? Math.max(bulletMissSurpriseMs, Math.min(clkV46.thinkTimeMs, 860))
              : Math.max(180, Math.min(timeControlMinsRef.current <= 1 ? 720 : 1250, clkV46.thinkTimeMs));
          mouseUrgency = timeControlMinsRef.current <= 1 ? Math.max(1.52, dec.mouseUrgency) : dec.mouseUrgency;
          isFastReflex = dec.isFastReflex || clkV46.mode === 'SNAP_MOVE';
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

  // Live Chess Clock Ticker (every 250ms while playing and no overlay modal open)
  useEffect(() => {
    if (gameState !== 'playing' || localExportOpen) return;
    const interval = window.setInterval(() => {
      const turn = chessRef.current.turn();
      const isPlayerTurnNow = turn === playerColorRef.current;
      if (isPlayerTurnNow) {
        setPlayerSecs((prev) => {
          const next = Math.max(0, prev - 0.25);
          if (next === 0) {
            clearPendingTimers();
            soundFx.playGameOver(false);
            setGameOverInfo({
              titleVi: 'Hết thời gian (Cờ rụng)',
              subtitleVi: `Bạn đã hết giờ trước ${mimicryRef.current.persona.name}.`,
            });
            setGameState('gameover');
          }
          return next;
        });
      } else {
        setBotSecs((prev) => {
          const next = Math.max(0, prev - 0.25);
          if (next === 0) {
            clearPendingTimers();
            soundFx.playGameOver(true);
            setGameOverInfo({
              titleVi: 'Đối thủ hết giờ',
              subtitleVi: `${mimicryRef.current.persona.name} đã rụng cờ. Chiến thắng thuộc về bạn!`,
            });
            setGameState('gameover');
          }
          return next;
        });
      }
    }, 250);
    return () => window.clearInterval(interval);
  }, [clearPendingTimers, gameState, localExportOpen]);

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
          titleVi: 'Hòa cờ (Bé tha cho anh~)',
          subtitleVi: 'Em hơi mệt hoặc lép xíu rồi ㅠㅠ nên miễn cưỡng gật đầu tha cho anh ván này đó ♡',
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
        setChatMessages((prev) => [
          ...prev,
          {
            id: `shiro-off-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
            sender: 'bot',
            senderLabel: 'Kurogane Shiro',
            text: styledOfflineFallback,
            moveNum,
            severity: 'smirk',
          },
        ]);
        publishChatBubble(styledOfflineFallback);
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
          chatLanguage: shiroLang,
        },
        offlineFallbackText: offlineFallback,
        timeoutMs: SHIRO_ASYNC_TALK_TIMEOUT_MS,
        onDelta: (_d, fullSoFar) => setStreamingThought(fullSoFar),
      }).then((res) => {
        setStreamingThought(null);
        if (res.text) {
          const styledText = decorateOfflineDialogue(res.text, curFacetSnap.facet, katanaEventKind);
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
          appendOverlayLog(
            res.usedLlm
              ? `[AI-CHAT] Cloud (${res.elapsedMs}ms): "${res.text}"`
              : `[AI-CHAT] Fallback Offline (${res.fallbackReason}): "${res.text}"`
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

  const intentSketch = useMemo(() => {
    if (!arrowsClockActive || gameState !== 'playing' || isBotThinking) {
      return { arrows: [] as BoardArrow[], circles: [] as BoardCircle[], tag: '' };
    }
    const shiroColor: Color = playerColor === 'w' ? 'b' : 'w';
    const planUci = (activePlanRef.current?.steps || []).filter((s) => s.side === 'bot').map((s) => s.uci);
    const fallbackMovesUci =
      turn === shiroColor && analysis?.candidates?.length
        ? analysis.candidates.slice(0, 2).map((c) => `${c.move.from}${c.move.to}`)
        : [];
    const res = buildIntentArrowsFromPosition({
      fen,
      shiroColor,
      facet: facetState.facet,
      planMovesUci: planUci,
      fallbackMovesUci,
      hangingSquares,
      allowDecoy: true,
      alwaysShowIntent: true,
    });
    return {
      arrows: res.arrows.map((a) => ({
        from: a.from,
        to: a.to,
        color: a.color,
        dashed: a.dashed,
      })),
      circles: res.circles.map((c) => ({
        square: c.square,
        color: c.color,
      })),
      tag: res.tag,
    };
  }, [analysis, arrowsClockActive, facetState.facet, fen, gameState, hangingSquares, isBotThinking, playerColor, turn]);

  useEffect(() => {
    latestArrowTagRef.current = intentSketch.tag;
    if (intentSketch.arrows.length === 0) {
      setVirtualArrowCursor(null);
      lastArrowSigRef.current = '';
      return;
    }
    const first = intentSketch.arrows[0];
    const sig = `${activeTab}:${fen}:${first.from}->${first.to}`;
    if (sig === lastArrowSigRef.current) return;
    lastArrowSigRef.current = sig;
    const pts = buildArrowLineWaypoints(first.from, first.to, orientation, 14);
    let idx = 0;
    const timer = window.setInterval(() => {
      if (idx >= pts.length) {
        window.clearInterval(timer);
        window.setTimeout(() => setVirtualArrowCursor(null), 180);
        return;
      }
      setVirtualArrowCursor(pts[idx]);
      idx += 1;
    }, 38);
    return () => {
      window.clearInterval(timer);
      setVirtualArrowCursor(null);
    };
  }, [activeTab, fen, intentSketch, orientation]);

  const virtualArrowCursorNode = virtualArrowCursor ? (
    <div
      aria-hidden="true"
      data-testid="shiro-rightclick-cursor"
      className="pointer-events-none absolute z-30 -ml-3 -mt-3 transition-all duration-75"
      style={{
        left: `${(virtualArrowCursor.x / 800) * 100}%`,
        top: `${(virtualArrowCursor.y / 800) * 100}%`,
      }}
    >
      <div className="relative w-6 h-6 rounded-full bg-[#F59E0B]/30 border-2 border-[#FDE68A] shadow-[0_0_16px_rgba(245,158,11,0.95)] flex items-center justify-center">
        <div className="w-2 h-2 rounded-full bg-white" />
      </div>
    </div>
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
        commitLine(fallbackLine);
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
          recentHistory: recentAssistant.slice(-4).map((c) => ({ role: 'assistant' as const, content: c.slice(0, 140) })),
        },
        offlineFallbackText: fallbackLine,
        timeoutMs: SHIRO_ASYNC_TALK_TIMEOUT_MS,
        onDelta: (_d, full) => setStreamingThought(full),
      }).then((res) => {
        setStreamingThought(null);
        commitLine(res.text || fallbackLine);
      });
    }, delayMs);
    return () => window.clearTimeout(tId);
  }, [activeOpeningLine, chatLang, chatMessages, fen, gameState, isBotThinking, isPlayerTurn, moveHistory.length]);

  const boardArrows: BoardArrow[] = useMemo(() => {
    if (queuedPremove && isBotThinking) {
      return [
        {
          from: queuedPremove.from as Square,
          to: queuedPremove.to as Square,
          color: '#A855F7',
          dashed: true,
        },
      ];
    }
    const base: BoardArrow[] = [];
    if (showHints && analysis && analysis.candidates.length > 0 && !isBotThinking) {
      const top1 = analysis.candidates[0];
      const top2 = analysis.candidates[1];
      if (top1) {
        base.push({
          from: top1.move.from,
          to: top1.move.to,
          color: turn === playerColor ? '#C89B54' : '#DC2626',
        });
        if (top2 && Math.abs(top1.myEval - top2.myEval) <= 0.45) {
          base.push({
            from: top2.move.from,
            to: top2.move.to,
            color: '#60A5FA',
            dashed: true,
          });
        }
      }
    }
    if (activeGrudgePuzzle && grudgeHintVisible) {
      const hintUci = (activeGrudgePuzzle.bestSolutionPv.split(/\s+/)[0] || '').toLowerCase();
      if (hintUci.length >= 4) {
        base.push({
          from: hintUci.slice(0, 2) as Square,
          to: hintUci.slice(2, 4) as Square,
          color: 'rgba(192, 132, 252, 0.55)',
          dashed: true,
        });
      }
    }
    if (intentSketch.arrows.length > 0) {
      return [...base, ...intentSketch.arrows];
    }
    return base;
  }, [activeGrudgePuzzle, analysis, grudgeHintVisible, intentSketch.arrows, isBotThinking, playerColor, queuedPremove, showHints, turn]);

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

  return (
    <div className="min-h-screen w-full bg-[#0B0D11] text-[#EDEAE4] flex flex-col">
      {/* Unified Centered Floating Command Hub Dock */}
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
      />

      {/* TAB 1: UNIFIED BOARD (Arena + Live Spectator Mirror when Gate ON) */}
      {activeTab === 'board' && (
        <main className="flex-1 w-full max-w-[1320px] mx-auto px-3 sm:px-5 pb-5 pt-2 flex flex-col lg:flex-row items-center lg:items-start justify-center gap-5 lg:gap-6">
          <section className="w-full max-w-[630px] flex flex-col gap-2.5">
            {lichessGateEnabled && (
              <div
                data-testid="board-spectator-banner"
                className="rounded-xl bg-[#0D211B] border border-[#34D399]/40 px-3.5 py-2 flex items-center justify-between gap-2 text-xs text-[#A7F3D0]"
              >
                <span className="inline-flex items-center gap-2 font-semibold truncate">
                  <Eye className="w-3.5 h-3.5 shrink-0 text-[#34D399]" />
                  <span>Live Spectator · Gate ON ({lichessTc}) — Auto-Click đã khóa cứng OFF</span>
                </span>
                <button
                  type="button"
                  onClick={() => setActiveTab('gate')}
                  className="text-[11px] font-bold text-[#6EE7B7] hover:text-white underline cursor-pointer shrink-0"
                >
                  Quản lý
                </button>
              </div>
            )}

            {/* Top Player Strip (Bot) */}
            <div className="flex items-center justify-between gap-3 px-3.5 py-2 rounded-xl bg-[#131720] border border-[#EDEAE4]/10">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-9 h-9 rounded-lg bg-[#1D2330] border border-[#C89B54]/40 flex items-center justify-center font-display font-bold text-sm text-[#E6C384] shrink-0">
                  {persona.name.slice(0, 1)}
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[#F6F2EA] truncate">
                    <span>{persona.name}</span>
                    <span className="font-mono-num text-xs text-[#C89B54]">{persona.elo}</span>
                    {botMatAdv > 0 && (
                      <span className="font-mono-num text-xs text-[#6EE7B7]">+{botMatAdv}</span>
                    )}
                  </div>
                  <div className="text-xs text-[#FBCFE8] truncate">
                    {isBotThinking
                      ? thinkingLabel
                      : getCuteMoodDisplay(brainSoulState.soul, {
                          isGambitHunt: Boolean(lastDecisionMeta?.isManicMode || activeOpeningLine?.toLowerCase().includes('gambit')),
                          isAfterBlunder: Boolean(lastDecisionMeta?.isBlunderDoubleTake),
                        }).labelVi}
                  </div>
                </div>
              </div>

              <div
                className={`px-3 py-1.5 rounded-lg font-mono-num text-base font-bold border shrink-0 ${
                  !isPlayerTurn && gameState === 'playing'
                    ? 'bg-[#261619] border-[#DC2626]/60 text-[#FEF2F2]'
                    : 'bg-[#0F1219] border-[#EDEAE4]/10 text-[#A39E93]'
                }`}
              >
                {formatClock(botSecs)}
              </div>
            </div>

            {/* Integrated ShiroCoachBubble + 3 Quick Reaction Buttons */}
            <div className="space-y-1.5">
              <ShiroCoachBubble
                reaction={coachReaction}
                facet={facetState.facet}
                streamingThought={streamingThought}
                idleText={
                  normalizeShiroChatLang(chatLang) === 'en'
                    ? '[wave]Ready when you are~[/wave] [pause] make a move and let us see what you cook!'
                    : '[wave]Sẵn sàng rồi nè~[/wave] [pause] đi một nước đi để em xem anh tính gì nào!'
                }
                lang={normalizeShiroChatLang(chatLang)}
                sfxBlip={sfxBlip}
                onToggleSfxBlip={handleToggleSfxBlip}
                onInterrupt={handleShiroInterrupt}
                onTypingChange={handleShiroTypingChange}
                interruptSignal={interruptSignal}
              />
              <div className="flex items-center gap-1.5" data-testid="board-quick-reactions">
                <button
                  type="button"
                  data-testid="board-react-pat-btn"
                  onClick={() => handlePlayerReaction('pat')}
                  className="flex-1 inline-flex items-center justify-center gap-1 h-8 rounded-lg bg-[#221824] hover:bg-[#312035] border border-[#F472B6]/35 text-[11px] font-semibold text-[#FBCFE8] cursor-pointer whitespace-nowrap transition-colors"
                >
                  <span aria-hidden="true">🍬</span>
                  <span>Xoa đầu</span>
                </button>
                <button
                  type="button"
                  data-testid="board-react-tease-btn"
                  onClick={() => handlePlayerReaction('tease')}
                  className="flex-1 inline-flex items-center justify-center gap-1 h-8 rounded-lg bg-[#26191B] hover:bg-[#3B1E24] border border-[#F87171]/35 text-[11px] font-semibold text-[#FECACA] cursor-pointer whitespace-nowrap transition-colors"
                >
                  <span aria-hidden="true">😜</span>
                  <span>Chọc quê</span>
                </button>
                <button
                  type="button"
                  data-testid="board-react-draw-btn"
                  onClick={() => handlePlayerReaction('offer_draw')}
                  className="flex-1 inline-flex items-center justify-center gap-1 h-8 rounded-lg bg-[#172826] hover:bg-[#1E3633] border border-[#10B981]/35 text-[11px] font-semibold text-[#A7F3D0] cursor-pointer whitespace-nowrap transition-colors"
                >
                  <span aria-hidden="true">🏳️</span>
                  <span>Xin hòa</span>
                </button>
                <button
                  type="button"
                  data-testid="board-sketch-arrows-toggle"
                  onClick={() => setSketchArrowsEnabled((v) => !v)}
                  aria-pressed={sketchArrowsEnabled}
                  title={
                    botSecs < 35
                      ? 'Đồng hồ < 35s — tự tạm tắt vẽ mũi tên'
                      : 'Bật/tắt Shiro vẽ mũi tên ý đồ kiểu Chess.com (tự tắt khi < 35s)'
                  }
                  className={`inline-flex items-center justify-center gap-1 px-2.5 h-8 rounded-lg border text-[11px] font-semibold cursor-pointer whitespace-nowrap transition-colors shrink-0 ${
                    sketchArrowsEnabled
                      ? 'bg-[#2A2012] border-[#F59E0B]/55 text-[#FDE68A]'
                      : 'bg-[#141821] border-[#EDEAE4]/12 text-[#8E99AD]'
                  }`}
                >
                  <span aria-hidden="true">🎯</span>
                  <span>Mũi tên</span>
                </button>
              </div>
            </div>

            {activeGrudgePuzzle && (
              <div
                data-testid="grudge-puzzle-banner"
                className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#2E1065]/90 border border-[#C084FC]/50 text-xs text-[#F3E8FF]"
              >
                <div className="min-w-0">
                  <span className="font-bold">⚔ Phục thù nước lỗi:</span>{' '}
                  <span className="text-[#E9D5FF]">{WEAKNESS_MOTIF_LABELS_V5_VI[activeGrudgePuzzle.motifTag]}</span>
                  {grudgeStatusNote && <span className="ml-2 text-[#FDE68A]">{grudgeStatusNote}</span>}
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
                  className="px-2 py-0.5 rounded-md bg-[#4C1D95] hover:bg-[#5B21B6] text-[11px] font-semibold cursor-pointer shrink-0"
                >
                  Thoát
                </button>
              </div>
            )}

            {/* Unified Interactive Chessboard + Eval Bar */}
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
              circles={intentSketch.circles}
              hangingSquares={hangingSquares}
              onPlayerMove={handlePlayerMove}
              overlayChildren={virtualArrowCursorNode}
            />

            {/* Bottom Player Strip (Human User) */}
            <div className="flex items-center justify-between gap-3 px-3.5 py-2 rounded-xl bg-[#131720] border border-[#EDEAE4]/10">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-9 h-9 rounded-lg bg-[#EFECE4] text-[#11151E] flex items-center justify-center font-display font-bold text-sm shrink-0">
                  B
                </div>
                <div className="min-w-0">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[#F6F2EA]">
                    <span>Bạn ({playerColor === 'w' ? 'Trắng' : 'Đen'})</span>
                    {playerMatAdv > 0 && (
                      <span className="font-mono-num text-xs text-[#6EE7B7]">+{playerMatAdv}</span>
                    )}
                  </div>
                  <div className="text-xs text-[#A39E93]">
                    {isPlayerTurn ? 'Lượt của bạn — chọn quân để đi' : isBotThinking ? 'Đối thủ đang suy nghĩ...' : 'Chờ lượt'}
                  </div>
                </div>
              </div>

              <div
                className={`px-3 py-1.5 rounded-lg font-mono-num text-base font-bold border shrink-0 ${
                  isPlayerTurn && gameState === 'playing'
                    ? 'bg-[#241E14] border-[#C89B54]/70 text-[#F6F2EA]'
                    : 'bg-[#0F1219] border-[#EDEAE4]/10 text-[#A39E93]'
                }`}
              >
                {formatClock(playerSecs)}
              </div>
            </div>

            {/* Compact Inline Setup Bar (replaces removed TitleScreen) */}
            <div
              data-testid="board-inline-setup"
              className="rounded-xl bg-[#11151E] border border-[#EDEAE4]/10 px-3 py-2 flex flex-wrap items-center gap-2 text-xs"
            >
              <div className="flex items-center rounded-lg bg-[#090C12] border border-[#EDEAE4]/10 p-0.5 shrink-0">
                <button
                  type="button"
                  onClick={() => {
                    setPlayerColor('w');
                    startNewGame({ color: 'w' });
                  }}
                  className={`px-2.5 h-7 rounded-md font-semibold cursor-pointer ${
                    playerColor === 'w' ? 'bg-[#EDEAE4] text-[#0B0D11]' : 'text-[#94A3B8] hover:text-white'
                  }`}
                >
                  Trắng
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPlayerColor('b');
                    startNewGame({ color: 'b' });
                  }}
                  className={`px-2.5 h-7 rounded-md font-semibold cursor-pointer ${
                    playerColor === 'b' ? 'bg-[#334155] text-white' : 'text-[#94A3B8] hover:text-white'
                  }`}
                >
                  Đen
                </button>
              </div>

              <select
                aria-label="Chọn Elo đối thủ"
                value={botElo}
                onChange={(e) => {
                  const nextElo = Number(e.target.value);
                  setBotElo(nextElo);
                  startNewGame({ elo: nextElo });
                }}
                className="h-8 px-2 rounded-lg bg-[#090C12] border border-[#EDEAE4]/12 font-mono-num text-[#E6C384] font-semibold cursor-pointer"
              >
                {[1500, 1850, 2150, 2350].map((elo) => (
                  <option key={elo} value={elo}>
                    {elo} Elo
                  </option>
                ))}
              </select>

              <select
                aria-label="Chọn thời gian ván đấu"
                value={timeControlMins}
                onChange={(e) => {
                  const mins = Number(e.target.value);
                  setTimeControlMins(mins);
                  timeControlMinsRef.current = mins;
                  setPlayerSecs(mins * 60);
                  setBotSecs(mins * 60);
                }}
                className="h-8 px-2 rounded-lg bg-[#090C12] border border-[#EDEAE4]/12 font-mono-num text-[#99F6E4] font-semibold cursor-pointer"
              >
                <option value={10}>10p Rapid (Chính)</option>
                <option value={3}>3p Blitz</option>
                <option value={1}>1p Bullet</option>
                <option value={5}>5p Blitz</option>
              </select>

              <select
                aria-label="Chọn phong cách nhân cách"
                value={selectedArchetype}
                onChange={(e) => {
                  const arch = e.target.value;
                  setSelectedArchetype(arch);
                  startNewGame({ archetype: arch });
                }}
                className="h-8 px-2 rounded-lg bg-[#090C12] border border-[#EDEAE4]/12 text-[#EDEAE4] font-semibold cursor-pointer flex-1 min-w-[120px]"
              >
                {PERSONA_ARCHETYPES.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.archetypeVi}
                  </option>
                ))}
              </select>

              <button
                type="button"
                onClick={() => startNewGame()}
                className="inline-flex items-center gap-1 px-3 h-8 rounded-lg bg-[#C89B54] hover:bg-[#D8AB64] text-[#0B0D11] font-bold cursor-pointer whitespace-nowrap shrink-0"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Ván mới</span>
              </button>
            </div>
          </section>

          {/* Right Dock: Chat, MultiPV Analysis & Turing Audit */}
          <HumiliationPanel
            persona={persona}
            emotion={emotion}
            humiliationLevel={humiliationLevel}
            onChangeHumiliationLevel={setHumiliationLevel}
            chatLang={chatLang}
            onChangeChatLang={setChatLang}
            crueltyMeter={crueltyMeter}
            chatMessages={chatMessages}
            isBotTypingChat={isBotTypingChat}
            isBotThinking={isBotThinking}
            thinkingLabel={thinkingLabel}
            activeOpeningLine={activeOpeningLine}
            lastDecisionMeta={lastDecisionMeta}
            analysis={analysis}
            moveHistory={moveHistory}
            thinkHistorySec={thinkHistorySec}
            audit={audit}
            showHints={showHints}
            onToggleHints={() => setShowHints((s) => !s)}
            timeControlMins={timeControlMins}
            bulletTelemetry={bulletTelemetry}
            cuteMoodLabel={
              getCuteMoodDisplay(brainSoulState.soul, {
                isGambitHunt: Boolean(lastDecisionMeta?.isManicMode || activeOpeningLine?.toLowerCase().includes('gambit')),
                isAfterBlunder: Boolean(lastDecisionMeta?.isBlunderDoubleTake),
              }).labelVi
            }
            cuteMoodTone={
              getCuteMoodDisplay(brainSoulState.soul, {
                isGambitHunt: Boolean(lastDecisionMeta?.isManicMode || activeOpeningLine?.toLowerCase().includes('gambit')),
                isAfterBlunder: Boolean(lastDecisionMeta?.isBlunderDoubleTake),
              }).tone
            }
            isAutopilot={getCuteMoodDisplay(brainSoulState.soul).isAutopilot}
            aiChatEnabled={aiChatEnabled}
            cloudShiroConfigured={cloudShiroConfigured}
            onToggleAiChat={handleToggleAiChat}
            onToggleChatLang={handleToggleChatLang}
            onSendShiroChat={handleSendShiroChat}
            onPlayerReaction={handlePlayerReaction}
            streamingThought={streamingThought}
            facetState={facetState}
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
          circles={intentSketch.circles}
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
        onStartGrudgePuzzle={() => {
          const due = listDueWeaknessPuzzles(weaknessStoreRef.current, Math.trunc(Date.now() / 1000), 1);
          if (due.length === 0) return;
          const p = due[0];
          setActiveGrudgePuzzle(p);
          setGrudgeHintVisible(false);
          setGrudgeStatusNote('Tìm nước đúng nhất (Gợi ý mũi tên sau 10s)');
          setFen(p.fenBefore);
          setGameState('playing');
          setActiveTab('board');
          if (grudgeHintTimerRef.current !== null) {
            window.clearTimeout(grudgeHintTimerRef.current);
          }
          grudgeHintTimerRef.current = window.setTimeout(() => {
            setGrudgeHintVisible(true);
          }, 10000);
        }}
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
    </div>
  );
}
