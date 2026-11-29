import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Chess, Color, PieceSymbol, Square } from 'chess.js';
import {
  analyzePosition,
  classifyMove,
  MoveClassification,
  PIECE_VALUES,
  PositionAnalysis,
} from './engine/chessCore';
import { HumiliationLevel } from './engine/humiliationEngine';
import { HumanMimicrySession } from './engine/humanMimicry';
import { TitleScreen, WorkspaceMode } from './components/TitleScreen';
import { BoardArrow, ChessBoardView } from './components/ChessBoardView';
import { ChatEntry, HumiliationPanel, MoveRecord } from './components/HumiliationPanel';
import {
  AutoClickVisualState,
  GlassOverlayWorkspace,
  OverlayPreset,
} from './components/GlassOverlayWorkspace';
import { LocalExportModal } from './components/LocalExportModal';
import { GameOverModal, PauseModal } from './components/GameModals';
import { PhantomCrestSvg } from './components/ChessPieces';
import {
  AdaptiveMemoryData,
  clearAdaptiveMemory,
  generateSigmaDriftPath,
  loadAdaptiveMemory,
  saveAdaptiveGame,
  squareToBoardXY,
} from './engine/sigmaDriftCursor';
import { soundFx } from './utils/soundFx';
import {
  Code2,
  Flag,
  Flame,
  Layers,
  Pause,
  RefreshCw,
  RotateCcw,
  Swords,
  Undo2,
  Volume2,
  VolumeX,
} from 'lucide-react';

type GameState = 'title' | 'playing' | 'paused' | 'gameover';

const INITIAL_CLOCK_SECS = 300; // 5+0 Blitz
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
  const [gameState, setGameState] = useState<GameState>('title');
  const [appMode, setAppMode] = useState<WorkspaceMode>('overlay');
  const [overlayPreset, setOverlayPreset] = useState<OverlayPreset>('HUMILIATE');
  const [timeControlMins, setTimeControlMins] = useState<number>(5);
  const [autoClickEnabled, setAutoClickEnabled] = useState<boolean>(false);
  const [autoClickVisual, setAutoClickVisual] = useState<AutoClickVisualState>({
    active: false,
    cursor: null,
    trail: [],
    clickingAt: null,
    statusText: '',
  });
  const [overlayLogs, setOverlayLogs] = useState<string[]>([
    '[SYSTEM] Phantom Chess 2-in-1 đã sẵn sàng (Glass Overlay + SigmaDrift Auto-Click + Humiliate Engine).',
  ]);
  const [adaptiveMemory, setAdaptiveMemory] = useState<AdaptiveMemoryData>(() => loadAdaptiveMemory());

  const [selectedArchetype, setSelectedArchetype] = useState<string>('shark');
  const [humiliationLevel, setHumiliationLevel] = useState<HumiliationLevel>('humiliate');
  const [botElo, setBotElo] = useState<number>(2150);
  const [playerColor, setPlayerColor] = useState<Color>('w');
  const [orientation, setOrientation] = useState<Color>('w');

  const chessRef = useRef<Chess>(new Chess());
  const mimicryRef = useRef<HumanMimicrySession>(new HumanMimicrySession('shark', 2150));
  const assistantMimicryRef = useRef<HumanMimicrySession>(new HumanMimicrySession('fox', 2300));
  const timersRef = useRef<number[]>([]);
  const rafRef = useRef<number | null>(null);
  const lastCursorPosRef = useRef<{ x: number; y: number }>({ x: 400, y: 400 });
  const autoClickBusyRef = useRef<boolean>(false);
  const turnTokenRef = useRef<number>(0);

  // Refs for reading fresh state inside async timeouts
  const gameStateRef = useRef<GameState>(gameState);
  const humiliationLevelRef = useRef<HumiliationLevel>(humiliationLevel);
  const overlayPresetRef = useRef<OverlayPreset>(overlayPreset);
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
  const [crueltyMeter, setCrueltyMeter] = useState<number>(24);
  const [isBotThinking, setIsBotThinking] = useState<boolean>(false);
  const [isBotTypingChat, setIsBotTypingChat] = useState<boolean>(false);
  const [thinkingLabel, setThinkingLabel] = useState<string>('Sẵn sàng đối đầu');
  const [lastDecisionMeta, setLastDecisionMeta] = useState<{
    pacingTagVi: string;
    isBlunderDoubleTake: boolean;
    isPredatorMode: boolean;
    disrespectLabel: string | null;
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
      appendOverlayLog(`[MEMORY] Đã ghi nhận ván đấu (${resStr} · Acc ${Math.round(myAcc)}%) vào Bộ nhớ tự học.`);
      return true;
    },
    [appendOverlayLog]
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
    (oppLastClassification: MoveClassification | null, token: number) => {
      const chess = chessRef.current;
      const pColor = playerColorRef.current;
      if (chess.isGameOver() || chess.turn() === pColor) return;

      pendingBotClassificationRef.current = oppLastClassification;
      setIsBotThinking(true);
      setThinkingLabel('Đang đọc thế cờ...');

      scheduleTimer(() => {
        if (turnTokenRef.current !== token) return;
        if (gameStateRef.current !== 'playing') {
          setIsBotThinking(false);
          return;
        }

        const currentFen = chessRef.current.fen();
        const posAnalysis = analyzePosition(currentFen, 2, 5);
        if (turnTokenRef.current !== token) return;
        setAnalysis(posAnalysis);

        const simChess = new Chess(currentFen);
        const decision = mimicryRef.current.chooseMove({
          chess: simChess,
          analysis: posAnalysis,
          intensity: humiliationLevelRef.current,
          oppLastClassification,
          secsLeft: botSecsRef.current,
          totalSecs: INITIAL_CLOCK_SECS,
          fastDemoScale: 0.45,
        });

        if (!decision) {
          setIsBotThinking(false);
          checkTerminalState(chessRef.current, pColor);
          return;
        }

        setThinkingLabel(decision.pacingTagVi);
        setSessionTick((t) => t + 1);

        // Wait human-like cognitive duration (including Blunder Double-Take disbelief pause)
        scheduleTimer(() => {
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
            isBlunderDoubleTake: decision.isBlunderDoubleTake,
            isPredatorMode: decision.isPredatorMode,
            disrespectLabel: decision.disrespectLabel,
          });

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

          // Human typing latency before sending Humiliation taunt
          if (decision.taunt) {
            const tauntPayload = decision.taunt;
            setIsBotTypingChat(true);
            const delayMs = Math.min(1700, Math.max(450, Math.round(tauntPayload.typingDelayMs * 0.55)));
            scheduleTimer(() => {
              if (turnTokenRef.current !== token) return;
              setIsBotTypingChat(false);
              setChatMessages((prev) => [
                ...prev,
                {
                  id: `${tauntPayload.id}-${Date.now()}`,
                  sender: 'bot',
                  text: tauntPayload.text,
                  moveNum: mvNumBefore,
                  severity: tauntPayload.severity,
                },
              ]);
              appendOverlayLog(`[HUMILIATE] ${mimicryRef.current.persona.name}: "${tauntPayload.text}"`);
              soundFx.playTauntPing();
            }, delayMs);
          }

          appendOverlayLog(
            `[ENGINE] Đối thủ đi ${applied.san} (${botClass.sym} · ${decision.pacingTagVi})${decision.isPredatorMode ? ' [SĂN MỒI]' : ''}`
          );

          setSessionTick((t) => t + 1);
          pendingBotClassificationRef.current = null;

          if (!checkTerminalState(liveChess, pColor)) {
            runAsyncAnalysis(newFen, token);
          }
        }, decision.thinkMs);
      }, 45);
    },
    [appendOverlayLog, checkTerminalState, runAsyncAnalysis, scheduleTimer]
  );

  const startNewGame = useCallback(
    (overrides?: { archetype?: string; elo?: number; color?: Color }) => {
      clearPendingTimers();
      turnTokenRef.current += 1;
      const token = turnTokenRef.current;

      const arch = overrides?.archetype ?? selectedArchetype;
      const elo = overrides?.elo ?? botElo;
      const pColor = overrides?.color ?? playerColor;

      mimicryRef.current.reset(arch, elo);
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
      setThinkingLabel('Sẵn sàng đối đầu');
      setLastDecisionMeta(null);
      const startClockSecs = timeControlMinsRef.current * 60;
      setPlayerSecs(startClockSecs);
      setBotSecs(startClockSecs);
      pendingBotClassificationRef.current = null;
      setSessionTick((t) => t + 1);
      setGameState('playing');
      appendOverlayLog(
        `[SYSTEM] Đồng bộ bàn cờ mới · Bạn cầm ${pColor === 'w' ? 'Trắng' : 'Đen'} · Preset ${overlayPresetRef.current} · ${timeControlMinsRef.current}p.`
      );

      if (pColor === 'b') {
        // Bot plays White immediately
        scheduleTimer(() => {
          triggerBotTurn(null, token);
        }, 80);
      } else {
        runAsyncAnalysis(startFen, token);
      }
    },
    [appendOverlayLog, botElo, clearPendingTimers, playerColor, runAsyncAnalysis, scheduleTimer, selectedArchetype, triggerBotTurn]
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
    setGameState('playing');
    soundFx.playBlunderSting();

    scheduleTimer(() => {
      triggerBotTurn(blunderClass, token);
    }, 80);
  }, [clearPendingTimers, scheduleTimer, triggerBotTurn]);

  const handlePlayerMove = useCallback(
    (from: Square, to: Square, promotion?: PieceSymbol) => {
      if (gameStateRef.current !== 'playing' || isBotThinking) return;
      const chess = chessRef.current;
      const pColor = playerColorRef.current;
      if (chess.turn() !== pColor) return;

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
      }

      if (checkTerminalState(chess, pColor)) return;

      const token = turnTokenRef.current;
      triggerBotTurn(playerClass, token);
    },
    [checkTerminalState, isBotThinking, triggerBotTurn]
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
  }, [clearPendingTimers, gameState, runAsyncAnalysis, triggerBotTurn]);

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

  // Live SigmaDrift / WindMouse Auto-Click Executor (Runs automatically on player's turn when Auto is ON!)
  useEffect(() => {
    if (!autoClickEnabled || gameState !== 'playing' || isBotThinking || localExportOpen) {
      return;
    }
    const chess = chessRef.current;
    if (chess.isGameOver() || chess.turn() !== playerColor) return;
    if (autoClickBusyRef.current) return;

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
      let thinkDelayMs = 480;

      if (preset !== 'BOT') {
        const dec = assistantMimicryRef.current.chooseMove({
          chess: new Chess(currentFen),
          analysis: posAnalysis,
          intensity: preset === 'HUMILIATE' ? humiliationLevelRef.current : 'subtle',
          oppLastClassification: null,
          secsLeft: playerSecsRef.current,
          totalSecs: timeControlMinsRef.current * 60,
          fastDemoScale: 0.36,
        });
        if (dec) {
          pickedMove = dec.candidate;
          thinkDelayMs = Math.max(380, Math.min(1300, dec.thinkMs));
        }
      }

      const fromSq = pickedMove.move.from;
      const toSq = pickedMove.move.to;
      const promo = pickedMove.move.promotion as PieceSymbol | undefined;

      setAutoClickVisual({
        active: true,
        cursor: lastCursorPosRef.current,
        trail: [],
        clickingAt: null,
        statusText: `Auto-Click (${preset}) chuẩn bị đi ${pickedMove.san}...`,
      });
      appendOverlayLog(
        `[AUTOCLICK] Chọn ${pickedMove.san} (${fromSq}→${toSq}) · Chế độ ${preset} · Trễ ${(thinkDelayMs / 1000).toFixed(2)}s.`
      );

      scheduleTimer(() => {
        if (turnTokenRef.current !== token || gameStateRef.current !== 'playing') {
          cancelAutoClickAnim();
          return;
        }

        const flipped = orientationRef.current === 'b';
        const fromXY = squareToBoardXY(fromSq, flipped, 0.12);
        const toXY = squareToBoardXY(toSq, flipped, 0.12);
        const path1 = generateSigmaDriftPath(
          lastCursorPosRef.current.x,
          lastCursorPosRef.current.y,
          fromXY.x,
          fromXY.y
        );
        const path2 = generateSigmaDriftPath(fromXY.x, fromXY.y, toXY.x, toXY.y);

        const seg1Ms = 260;
        const clickPauseMs = 110;
        const seg2Ms = 310;
        const releasePauseMs = 80;
        const totalMs = seg1Ms + clickPauseMs + seg2Ms + releasePauseMs;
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
              statusText: `SigmaDrift đang trỏ ô ${fromSq}...`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else if (elapsed < seg1Ms + clickPauseMs) {
            lastCursorPosRef.current = fromXY;
            setAutoClickVisual({
              active: true,
              cursor: fromXY,
              trail: path1,
              clickingAt: fromXY,
              statusText: `Giữ chuột tại ${fromSq}...`,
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
              statusText: `SigmaDrift đang kéo quân ${fromSq}→${toSq} (${pickedMove.san})`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else if (elapsed < totalMs) {
            lastCursorPosRef.current = toXY;
            setAutoClickVisual({
              active: true,
              cursor: toXY,
              trail: path2,
              clickingAt: toXY,
              statusText: `Thả quân ${pickedMove.san} tại ${toSq}`,
            });
            rafRef.current = window.requestAnimationFrame(step);
          } else {
            lastCursorPosRef.current = toXY;
            cancelAutoClickAnim();
            handlePlayerMove(fromSq, toSq, promo);
          }
        };

        rafRef.current = window.requestAnimationFrame(step);
      }, thinkDelayMs);
    }, 90);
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

  // Support ?autostart=1 and ?mode=overlay|arena query params
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const modeParam = params.get('mode');
    if (modeParam === 'arena' || modeParam === 'overlay') {
      setAppMode(modeParam);
    }
    if (params.get('autostart') === '1') {
      startNewGame();
    }
    return () => clearPendingTimers();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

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
        if (e.altKey && e.key === '1') {
          e.preventDefault();
          setAutoClickEnabled((prev) => {
            const next = !prev;
            appendOverlayLog(`[AUTOCLICK] Phím tắt Alt+1: ${next ? 'BẬT' : 'TẮT'} tự động đi quân SigmaDrift.`);
            return next;
          });
        } else if (e.altKey && e.key === '3') {
          e.preventDefault();
          startNewGame();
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
  }, [appendOverlayLog, gameState, handleResume, handleToggleMute, localExportOpen, startNewGame]);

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

  const boardArrows: BoardArrow[] = useMemo(() => {
    if (!showHints || !analysis || analysis.candidates.length === 0 || isBotThinking) return [];
    const list: BoardArrow[] = [];
    const top1 = analysis.candidates[0];
    const top2 = analysis.candidates[1];
    if (top1) {
      list.push({
        from: top1.move.from,
        to: top1.move.to,
        color: turn === playerColor ? '#C89B54' : '#DC2626',
      });
      if (top2 && Math.abs(top1.myEval - top2.myEval) <= 0.45) {
        list.push({
          from: top2.move.from,
          to: top2.move.to,
          color: '#60A5FA',
          dashed: true,
        });
      }
    }
    return list;
  }, [analysis, isBotThinking, playerColor, showHints, turn]);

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

  // Audit & Persona snapshot synced via sessionTick
  const persona = mimicryRef.current.persona;
  const emotion = mimicryRef.current.emotion;
  const audit = useMemo(() => mimicryRef.current.getHumanLikenessAudit(), [sessionTick]);
  const thinkHistorySec = useMemo(() => [...mimicryRef.current.thinkHistorySec], [sessionTick]);

  const evalWhite = analysis?.evalWhite ?? 0;
  const mate = analysis?.mate ?? null;

  return (
    <>
      {gameState === 'title' ? (
        <TitleScreen
          appMode={appMode}
          onSelectAppMode={setAppMode}
          selectedArchetype={selectedArchetype}
          onSelectArchetype={setSelectedArchetype}
          humiliationLevel={humiliationLevel}
          onSelectHumiliation={setHumiliationLevel}
          botElo={botElo}
          onSelectElo={setBotElo}
          playerColor={playerColor}
          onSelectPlayerColor={setPlayerColor}
          onStartGame={() => startNewGame()}
          onOpenLocalExport={() => setLocalExportOpen(true)}
        />
      ) : (
        <div className="min-h-screen w-full bg-[#0B0D11] text-[#EDEAE4] flex flex-col">
          {/* Compact Top Perimeter Utility Strip with 2-in-1 Mode Switcher */}
          <header className="w-full border-b border-[#EDEAE4]/8 bg-[#0F1219] px-3 sm:px-4 lg:px-6 h-13 flex items-center justify-between gap-2 sm:gap-3 shrink-0">
            <div className="flex items-center gap-2 sm:gap-3 min-w-0">
              <button
                type="button"
                onClick={() => {
                  clearPendingTimers();
                  turnTokenRef.current += 1;
                  setIsBotThinking(false);
                  setGameState('title');
                }}
                className="flex items-center gap-2 text-left cursor-pointer group shrink-0"
                aria-label="Về màn hình chính"
                title="Về màn hình chính"
              >
                <PhantomCrestSvg className="w-7 h-7" />
                <span className="hidden md:inline font-display font-bold text-base tracking-tight text-[#F6F2EA] group-hover:text-[#C89B54] transition-colors">
                  Phantom Chess
                </span>
              </button>

              {/* 2-in-1 Workspace Switcher */}
              <div
                className="flex items-center p-0.5 rounded-lg bg-[#090C12] border border-[#EDEAE4]/12 shrink-0"
                role="group"
                aria-label="Chuyển đổi giao diện 2 trong 1"
              >
                <button
                  type="button"
                  data-testid="mode-overlay-btn"
                  onClick={() => setAppMode('overlay')}
                  className={`inline-flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-md text-[11px] sm:text-xs font-bold transition-colors cursor-pointer whitespace-nowrap ${
                    appMode === 'overlay'
                      ? 'bg-[#0E7490] text-white'
                      : 'text-[#A39E93] hover:text-[#EDEAE4]'
                  }`}
                >
                  <Layers className="w-3.5 h-3.5 shrink-0" />
                  <span className="hidden sm:inline">Overlay &amp; Auto</span>
                  <span className="sm:hidden">Overlay</span>
                </button>
                <button
                  type="button"
                  data-testid="mode-arena-btn"
                  onClick={() => setAppMode('arena')}
                  className={`inline-flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-md text-[11px] sm:text-xs font-bold transition-colors cursor-pointer whitespace-nowrap ${
                    appMode === 'arena'
                      ? 'bg-[#C89B54] text-[#0B0D11]'
                      : 'text-[#A39E93] hover:text-[#EDEAE4]'
                  }`}
                >
                  <Swords className="w-3.5 h-3.5 shrink-0" />
                  <span className="hidden sm:inline">Đấu Trường</span>
                  <span className="sm:hidden">Sỉ nhục</span>
                </button>
              </div>
            </div>

            {/* Compact Action Controls */}
            <div className="flex items-center gap-1 sm:gap-2 shrink-0">
              <button
                type="button"
                onClick={loadBlunderDemo}
                className="inline-flex items-center gap-1 sm:gap-1.5 px-2 sm:px-3 py-1.5 rounded-lg bg-[#261418] hover:bg-[#351A20] border border-[#DC2626]/45 text-[11px] sm:text-xs font-semibold text-[#FCA5A5] cursor-pointer whitespace-nowrap"
                title="Tải thế cờ treo Hậu để kiểm tra ngay Blunder Double-Take & đòn Sỉ nhục"
              >
                <Flame className="w-3.5 h-3.5 shrink-0" />
                <span className="hidden md:inline">Thử thế cờ sai lầm</span>
                <span className="md:hidden">Sai lầm</span>
              </button>

              <button
                type="button"
                onClick={() => setLocalExportOpen(true)}
                className="hidden sm:inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg bg-[#191F2C] hover:bg-[#232B3D] border border-[#EDEAE4]/12 text-xs font-semibold text-[#E6C384] cursor-pointer whitespace-nowrap"
              >
                <Code2 className="w-3.5 h-3.5 shrink-0" />
                <span className="hidden md:inline">Mã Python Local</span>
                <span className="md:hidden">Python</span>
              </button>

              <button
                type="button"
                onClick={handleUndo}
                disabled={moveHistory.length === 0 || isBotThinking}
                aria-label="Đi lại nước trước"
                title="Đi lại nước trước"
                className="w-7 h-7 sm:w-8 sm:h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] disabled:opacity-40 text-[#D6D0C4] flex items-center justify-center cursor-pointer"
              >
                <Undo2 className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
              </button>

              <button
                type="button"
                onClick={() => setOrientation((o) => (o === 'w' ? 'b' : 'w'))}
                aria-label="Xoay bàn cờ (F)"
                title="Xoay bàn cờ (F)"
                className="hidden sm:flex w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] items-center justify-center cursor-pointer"
              >
                <RefreshCw className="w-4 h-4" />
              </button>

              <button
                type="button"
                onClick={handleToggleMute}
                aria-label={muted ? 'Bật âm thanh (M)' : 'Tắt âm thanh (M)'}
                title={muted ? 'Bật âm thanh (M)' : 'Tắt âm thanh (M)'}
                className="hidden sm:flex w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] items-center justify-center cursor-pointer"
              >
                {muted ? <VolumeX className="w-4 h-4 text-[#7D786F]" /> : <Volume2 className="w-4 h-4" />}
              </button>

              <button
                type="button"
                onClick={() => setGameState('paused')}
                aria-label="Tạm dừng (P)"
                title="Tạm dừng (P)"
                className="w-7 h-7 sm:w-8 sm:h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] flex items-center justify-center cursor-pointer"
              >
                <Pause className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
              </button>

              <button
                type="button"
                onClick={() => startNewGame()}
                aria-label="Đánh lại ván mới"
                title="Đánh lại ván mới"
                className="hidden sm:flex w-8 h-8 rounded-lg bg-[#161B26] hover:bg-[#212838] text-[#D6D0C4] items-center justify-center cursor-pointer"
              >
                <RotateCcw className="w-4 h-4" />
              </button>

              <button
                type="button"
                onClick={handleResign}
                aria-label="Đầu hàng"
                title="Đầu hàng"
                className="w-7 h-7 sm:w-8 sm:h-8 rounded-lg bg-[#161B26] hover:bg-[#2A161A] text-[#A39E93] hover:text-[#FCA5A5] flex items-center justify-center cursor-pointer"
              >
                <Flag className="w-3.5 h-3.5 sm:w-4 sm:h-4" />
              </button>
            </div>
          </header>

          {/* 2-IN-1 WORKSPACE RENDERING */}
          {appMode === 'overlay' ? (
            <GlassOverlayWorkspace
              fen={fen}
              pgn={chessRef.current.pgn()}
              orientation={orientation}
              playerColor={playerColor}
              isPlayerTurn={isPlayerTurn}
              isBotThinking={isBotThinking}
              thinkingLabel={thinkingLabel}
              lastMove={lastMove}
              lastMoveBadge={lastMoveBadge}
              evalWhite={evalWhite}
              mate={mate}
              arrows={boardArrows}
              hangingSquares={hangingSquares}
              analysis={analysis}
              persona={persona}
              emotion={emotion}
              audit={audit}
              humiliationLevel={humiliationLevel}
              overlayPreset={overlayPreset}
              onChangeOverlayPreset={(preset) => {
                setOverlayPreset(preset);
                appendOverlayLog(`[MODE] Chuyển chế độ sang ${preset}.`);
              }}
              timeControlMins={timeControlMins}
              onChangeTimeControlMins={(mins) => {
                setTimeControlMins(mins);
                setPlayerSecs(mins * 60);
                setBotSecs(mins * 60);
                appendOverlayLog(`[CLOCK] Đặt thời gian ván đấu thành ${mins} phút.`);
              }}
              clockText={formatClock(isPlayerTurn ? playerSecs : botSecs)}
              autoClickEnabled={autoClickEnabled}
              onToggleAutoClick={() => {
                setAutoClickEnabled((prev) => {
                  const next = !prev;
                  if (!next) cancelAutoClickAnim();
                  appendOverlayLog(
                    `[AUTOCLICK] ${next ? 'BẬT tự động đi quân SigmaDrift (WindMouse).' : 'TẮT tự động đi quân.'}`
                  );
                  return next;
                });
              }}
              autoClickVisual={autoClickVisual}
              onSyncBoard={() => startNewGame()}
              onPlayerMove={handlePlayerMove}
              moveHistory={moveHistory}
              chatMessages={chatMessages}
              overlayLogs={overlayLogs}
              onClearLogs={() => setOverlayLogs([])}
              onAppendLog={appendOverlayLog}
              adaptiveMemory={adaptiveMemory}
              onRefreshMemory={() => setAdaptiveMemory(loadAdaptiveMemory())}
              onClearMemory={() => {
                setAdaptiveMemory(clearAdaptiveMemory());
                appendOverlayLog('[MEMORY] Đã dọn sạch dữ liệu Bộ nhớ tự học!');
              }}
            />
          ) : (
            /* Main Tournament Arena (Mode 2) */
            <main className="flex-1 w-full max-w-[1320px] mx-auto px-4 lg:px-6 py-4 flex flex-col lg:flex-row items-center lg:items-start justify-center gap-5 lg:gap-7">
              {/* Center Stage: Opponent Bar + Chessboard + Player Bar */}
              <section className="w-full max-w-[630px] flex flex-col gap-2.5">
                {/* Top Player Strip (Bot) */}
                <div className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl bg-[#131720] border border-[#EDEAE4]/10">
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
                      <div className="text-xs text-[#A39E93] truncate">
                        {isBotThinking ? thinkingLabel : emotion.moodLabelVi}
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

                {/* Interactive Chessboard + Eval Bar */}
                <ChessBoardView
                  fen={fen}
                  orientation={orientation}
                  playerColor={playerColor}
                  isPlayerTurn={isPlayerTurn}
                  isThinking={isBotThinking}
                  lastMove={lastMove}
                  lastMoveBadge={lastMoveBadge}
                  evalWhite={evalWhite}
                  mate={mate}
                  arrows={boardArrows}
                  hangingSquares={hangingSquares}
                  onPlayerMove={handlePlayerMove}
                />

                {/* Bottom Player Strip (Human User) */}
                <div className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-xl bg-[#131720] border border-[#EDEAE4]/10">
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
              </section>

              {/* Right Dock: Humiliation Chat, MultiPV Analysis & Human Mimicry Audit */}
              <HumiliationPanel
                persona={persona}
                emotion={emotion}
                humiliationLevel={humiliationLevel}
                onChangeHumiliationLevel={setHumiliationLevel}
                crueltyMeter={crueltyMeter}
                chatMessages={chatMessages}
                isBotTypingChat={isBotTypingChat}
                isBotThinking={isBotThinking}
                thinkingLabel={thinkingLabel}
                lastDecisionMeta={lastDecisionMeta}
                analysis={analysis}
                moveHistory={moveHistory}
                thinkHistorySec={thinkHistorySec}
                audit={audit}
                showHints={showHints}
                onToggleHints={() => setShowHints((s) => !s)}
              />
            </main>
          )}
        </div>
      )}

      {/* Modals */}
      <PauseModal
        open={gameState === 'paused'}
        onResume={handleResume}
        onRestart={() => startNewGame()}
        onReturnTitle={() => {
          clearPendingTimers();
          turnTokenRef.current += 1;
          setIsBotThinking(false);
          setGameState('title');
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
        onPlayAgain={() => startNewGame()}
        onReturnTitle={() => {
          clearPendingTimers();
          turnTokenRef.current += 1;
          setIsBotThinking(false);
          setGameState('title');
        }}
      />

      <LocalExportModal
        open={localExportOpen}
        onClose={() => setLocalExportOpen(false)}
        humiliationLevel={humiliationLevel}
        defaultElo={botElo}
      />
    </>
  );
}
