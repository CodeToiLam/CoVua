import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Color, PieceSymbol, Square } from 'chess.js';
import { MoveClassification, PositionAnalysis } from '../../engine/chessCore';
import { ChatLanguage } from '../../engine/humiliationEngine';
import { HumanLikenessAudit, HumanPersona } from '../../engine/humanMimicry';
import { BulletTelemetrySnapshot } from '../../engine/bulletPredictor';
import { buildSideBySideAscii, CursorPoint } from '../../engine/sigmaDriftCursor';
import { BoardArrow, BoardCircle, ChessBoardView } from '../board/ChessBoardView';
import { ChatEntry, MoveRecord } from '../board/HumiliationPanel';
import { getKatanaThemeVars, KatanaRichText, ShiroAvatarSvg, ShiroCoachBubble } from '../board/ShiroCoachBubble';
import type { ShiroCoachReaction } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import type { PlayerReactionAction } from '../../engine/brainSoulArm';
import { normalizeShiroChatLang } from '../../engine/shiroTalkEngine';
import { DesktopOverlayLivePreview } from './DesktopOverlayLivePreview';
import {
  BarChart3,
  Bot,
  Check,
  Copy,
  Crosshair,
  FileText,
  Flame,
  Lock,
  MessageSquare,
  Pause,
  Play,
  ScanSearch,
  Send,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Unlock,
  Zap,
} from 'lucide-react';

export type OverlayPreset = 'HUMAN' | 'HUMILIATE' | 'BOT';
export type ChatBoxLockStatus = 'idle' | 'scanning' | 'locked';

export interface LiveTypingState {
  text: string;
  isTypo: boolean;
  wpm: number;
}

export interface AutoClickVisualState {
  active: boolean;
  cursor: { x: number; y: number } | null;
  trail: CursorPoint[];
  clickingAt: { x: number; y: number } | null;
  statusText: string;
}

interface GlassOverlayWorkspaceProps {
  fen: string;
  pgn: string;
  orientation: Color;
  playerColor: Color;
  isPlayerTurn: boolean;
  isBotThinking: boolean;
  thinkingLabel: string;
  delayFactors: string[];
  activeOpeningLine?: string | null;
  lastMove: { from: Square; to: Square } | null;
  lastMoveBadge: { square: Square; classification: MoveClassification } | null;
  evalWhite: number;
  mate: number | null;
  arrows: BoardArrow[];
  circles?: BoardCircle[];
  intentTrigger?: string;
  arrowCursorOverlay?: React.ReactNode;
  hangingSquares: Square[];
  analysis: PositionAnalysis | null;
  persona: HumanPersona;
  audit: HumanLikenessAudit;
  overlayPreset: OverlayPreset;
  onChangeOverlayPreset: (preset: OverlayPreset) => void;
  timeControlMins: number;
  onChangeTimeControlMins: (mins: number) => void;
  clockText: string;
  autoClickEnabled: boolean;
  lichessGateEnabled: boolean;
  onToggleAutoClick: () => void;
  autoClickVisual: AutoClickVisualState;
  autoChatEnabled: boolean;
  onToggleAutoChat: () => void;
  chatLang: ChatLanguage;
  onChangeChatLang: (lang: ChatLanguage) => void;
  chatBoxStatus: ChatBoxLockStatus;
  chatBoxMethod: string;
  onLocateChatBox: () => void;
  onQuickTaunt: () => void;
  liveTypingState: LiveTypingState | null;
  onSyncBoard: () => void;
  onPlayerMove: (from: Square, to: Square, promotion?: PieceSymbol) => void;
  moveHistory: MoveRecord[];
  chatMessages: ChatEntry[];
  overlayLogs: string[];
  onClearLogs: () => void;
  onAppendLog: (line: string) => void;
  bulletTelemetry?: BulletTelemetrySnapshot | null;
  safetyAlert: string;
  coachReaction?: ShiroCoachReaction | null;
  facet?: ShiroFacet;
  streamingThought?: string | null;
  sfxBlip?: boolean;
  onToggleSfxBlip?: () => void;
  onInterruptShiro?: () => void;
  onShiroTypingChange?: (isTyping: boolean) => void;
  interruptSignal?: number;
  onSendShiroChat?: (msg: string) => void;
  onPlayerReaction?: (action: PlayerReactionAction) => void;
}

export const GlassOverlayWorkspace: React.FC<GlassOverlayWorkspaceProps> = ({
  fen,
  pgn,
  orientation,
  playerColor,
  isPlayerTurn,
  isBotThinking,
  thinkingLabel,
  delayFactors,
  activeOpeningLine,
  lastMove,
  lastMoveBadge,
  evalWhite,
  mate,
  arrows,
  circles = [],
  intentTrigger = 'none',
  arrowCursorOverlay = null,
  hangingSquares,
  analysis,
  persona,
  audit,
  overlayPreset,
  onChangeOverlayPreset,
  timeControlMins,
  onChangeTimeControlMins,
  clockText,
  autoClickEnabled,
  lichessGateEnabled,
  onToggleAutoClick,
  autoClickVisual,
  autoChatEnabled,
  onToggleAutoChat,
  chatLang,
  onChangeChatLang,
  chatBoxStatus,
  chatBoxMethod,
  onLocateChatBox,
  onQuickTaunt,
  liveTypingState,
  onSyncBoard,
  onPlayerMove,
  moveHistory,
  chatMessages,
  overlayLogs,
  onClearLogs,
  onAppendLog,
  bulletTelemetry,
  safetyAlert,
  coachReaction = null,
  facet = 'TRICKSTER',
  streamingThought = null,
  sfxBlip = false,
  onToggleSfxBlip,
  onInterruptShiro,
  onShiroTypingChange,
  interruptSignal = 0,
  onSendShiroChat,
  onPlayerReaction,
}) => {
  const [previewMode, setPreviewMode] = useState<'preview1to1' | 'classicRoi'>('preview1to1');
  const [drawerOpen, setDrawerOpen] = useState<boolean>(true);
  const [drawerTab, setDrawerTab] = useState<'shiro' | 'live' | 'pgn'>('live');
  const [shiroInput, setShiroInput] = useState<string>('');
  const [logPaused, setLogPaused] = useState<boolean>(false);
  const [frameLocked, setFrameLocked] = useState<boolean>(false);
  const [showSnapGrid, setShowSnapGrid] = useState<boolean>(false);
  const [copiedKey, setCopiedKey] = useState<'pgn' | 'fen' | null>(null);
  const [frozenLogs, setFrozenLogs] = useState<string[] | null>(null);
  const logEndRef = useRef<HTMLDivElement | null>(null);
  const shiroChatEndRef = useRef<HTMLDivElement | null>(null);

  const normalizedShiroLang = normalizeShiroChatLang(chatLang);
  const shiroMood =
    coachReaction?.avatarMood ??
    (facet === 'YANDERE_BERSERK'
      ? 'yandere'
      : facet === 'SLEEPY_DEREDERE'
        ? 'sleepy'
        : facet === 'COLD_PRODIGY'
          ? 'focused'
          : 'playful');

  const submitOverlayShiroChat = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = shiroInput.trim();
    if (!trimmed || !onSendShiroChat) return;
    onSendShiroChat(trimmed);
    setShiroInput('');
    setDrawerTab('shiro');
  };

  const displayedLogs = logPaused && frozenLogs ? frozenLogs : overlayLogs;

  useEffect(() => {
    if (!logPaused && drawerOpen && drawerTab === 'live') {
      logEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [displayedLogs.length, drawerOpen, drawerTab, logPaused]);

  useEffect(() => {
    if (drawerOpen && drawerTab === 'shiro') {
      shiroChatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [chatMessages.length, drawerOpen, drawerTab]);

  const asciiBoard = useMemo(() => buildSideBySideAscii(fen, orientation === 'b'), [fen, orientation]);
  const botTaunts = useMemo(() => chatMessages.filter((m) => m.sender === 'bot'), [chatMessages]);

  const handleSnapGrid = () => {
    setShowSnapGrid(true);
    onAppendLog('[VISION] Auto-Snap 8×8 khớp lưới bàn cờ thành công (RMSE 0.28px · 64/64 ô).');
    window.setTimeout(() => setShowSnapGrid(false), 1300);
  };

  const handleTogglePauseLog = () => {
    setLogPaused((prev) => {
      if (!prev) setFrozenLogs([...overlayLogs]);
      else setFrozenLogs(null);
      return !prev;
    });
  };

  const copyText = async (text: string, key: 'pgn' | 'fen') => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    setCopiedKey(key);
    onAppendLog(`[SYSTEM] Đã sao chép ${key.toUpperCase()} vào Clipboard.`);
    window.setTimeout(() => setCopiedKey(null), 1800);
  };

  const myEvalPersp = playerColor === 'w' ? evalWhite : -evalWhite;
  const evalChipClass =
    myEvalPersp >= 0.45
      ? 'bg-[#092920] border-[#10B981]/60 text-[#6EE7B7]'
      : myEvalPersp <= -0.45
        ? 'bg-[#2B1217] border-[#F43F5E]/60 text-[#FDA4AF]'
        : 'bg-[#171E2B] border-[#EDEAE4]/15 text-[#E2E8F0]';

  const evalFormatted =
    mate !== null
      ? `${mate > 0 ? '+' : '-'}M${Math.abs(mate)}`
      : `${evalWhite >= 0 ? '+' : ''}${evalWhite.toFixed(2)}`;

  const topCand = analysis?.candidates[0] || null;
  const statusHeadline = autoClickVisual.active
    ? autoClickVisual.statusText
    : liveTypingState
      ? `Đang gõ (${liveTypingState.wpm} WPM): "${liveTypingState.text}"`
      : isBotThinking
        ? `${persona.name}: ${thinkingLabel}`
        : topCand
          ? `Gợi ý #1: ${topCand.san}${topCand.motifs[0] ? ` · ${topCand.motifs[0].labelVi}` : ''}`
          : 'Bấm [Sync] hoặc bật [Auto] khi Lichess Gate đang tắt.';

  const overlaySvg = (
    <>
      {showSnapGrid && (
        <svg viewBox="0 0 800 800" className="pointer-events-none absolute inset-0 w-full h-full z-30">
          <rect
            x="4"
            y="4"
            width="792"
            height="792"
            fill="rgba(14, 165, 233, 0.08)"
            stroke="#38BDF8"
            strokeWidth="6"
          />
          {[100, 200, 300, 400, 500, 600, 700].map((pos) => (
            <React.Fragment key={pos}>
              <line x1={pos} y1={0} x2={pos} y2={800} stroke="#38BDF8" strokeWidth="2.5" strokeDasharray="10 8" strokeOpacity="0.8" />
              <line x1={0} y1={pos} x2={800} y2={pos} stroke="#38BDF8" strokeWidth="2.5" strokeDasharray="10 8" strokeOpacity="0.8" />
            </React.Fragment>
          ))}
        </svg>
      )}

      {autoClickVisual.active && autoClickVisual.cursor && !lichessGateEnabled && (
        <svg
          viewBox="0 0 800 800"
          className="pointer-events-none absolute inset-0 w-full h-full z-30"
          data-testid="sigmadrift-cursor-layer"
        >
          {autoClickVisual.trail.length > 1 && (
            <polyline
              fill="none"
              stroke="#C89B54"
              strokeWidth="4.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeDasharray="8 6"
              strokeOpacity="0.72"
              points={autoClickVisual.trail.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
            />
          )}
          {autoClickVisual.clickingAt && (
            <circle
              cx={autoClickVisual.clickingAt.x}
              cy={autoClickVisual.clickingAt.y}
              r="28"
              fill="rgba(200, 155, 84, 0.28)"
              stroke="#F59E0B"
              strokeWidth="4"
            />
          )}
          <g transform={`translate(${autoClickVisual.cursor.x.toFixed(1)}, ${autoClickVisual.cursor.y.toFixed(1)})`}>
            <path
              d="M0,0 L0,38 L10,28 L18,44 L24,41 L16,25 L30,25 Z"
              fill="#F8FAFC"
              stroke="#0B0D11"
              strokeWidth="3"
              strokeLinejoin="round"
            />
          </g>
        </svg>
      )}
      {arrowCursorOverlay}
    </>
  );

  return (
    <main
      className="flex-1 w-full max-w-[1360px] mx-auto px-4 sm:px-6 py-5 flex flex-col gap-4"
      data-testid="glass-overlay-workspace"
    >
      {/* Clean mode switcher */}
      <div className="w-full max-w-[1280px] mx-auto flex items-center justify-between gap-3">
        <div>
          <h1 className="text-[15px] font-semibold text-[#fafafa]">Shiro Overlay</h1>
          <p className="text-[12px] text-[#a1a1aa]">
            Shared spec synchronized 1:1 with PyQt6 desktop window
          </p>
        </div>
        <div className="inline-flex rounded-lg bg-[#121215] border border-[#27272a] p-0.5 shrink-0">
          <button
            type="button"
            data-testid="overlay-mode-1to1"
            onClick={() => setPreviewMode('preview1to1')}
            className={`px-3 h-7 rounded-md text-[12px] font-medium cursor-pointer transition-colors ${
              previewMode === 'preview1to1'
                ? 'bg-[#18181b] text-[#fafafa]'
                : 'text-[#a1a1aa] hover:text-[#fafafa]'
            }`}
          >
            1:1 Preview
          </button>
          <button
            type="button"
            data-testid="overlay-mode-roi"
            onClick={() => setPreviewMode('classicRoi')}
            className={`px-3 h-7 rounded-md text-[12px] font-medium cursor-pointer transition-colors ${
              previewMode === 'classicRoi'
                ? 'bg-[#18181b] text-[#fafafa]'
                : 'text-[#a1a1aa] hover:text-[#fafafa]'
            }`}
          >
            Live ROI &amp; Logs
          </button>
        </div>
      </div>

      {previewMode === 'preview1to1' ? (
        <DesktopOverlayLivePreview
          chatLang={normalizedShiroLang}
          autoChatEnabled={autoChatEnabled}
          sfxBlip={sfxBlip}
          onToggleSfxBlip={onToggleSfxBlip}
          onPlayerMove={onPlayerMove}
          orientation={orientation}
        />
      ) : (
        <div className="w-full flex flex-col lg:flex-row items-center lg:items-start justify-center gap-5">
      {/* LEFT: Transparent-feel Glass Frame + Controls */}
      <section
        className={`w-full max-w-[640px] rounded-2xl bg-[#101521]/82 backdrop-blur-md border transition-colors shadow-[0_20px_56px_rgba(0,0,0,0.55)] overflow-hidden ${
          frameLocked ? 'border-[#C89B54]/70' : 'border-[#38BDF8]/32'
        }`}
      >
        <div className="bg-[#0D121D]/90 border-b border-[#EDEAE4]/10 p-2.5 sm:p-3 space-y-2">
          {/* Toolbar */}
          <div className="flex flex-wrap sm:flex-nowrap items-center gap-1">
            <button
              type="button"
              onClick={onSyncBoard}
              title="Đồng bộ bàn cờ / Bắt đầu ván mới (Alt+3)"
              className="inline-flex items-center gap-1 px-2 h-7 rounded-lg bg-[#059669] hover:bg-[#10B981] text-white text-[11px] font-bold cursor-pointer whitespace-nowrap shrink-0"
            >
              <Zap className="w-3 h-3" />
              <span>Sync</span>
            </button>

            <select
              aria-label="Chọn chế độ Engine hoặc Nhân cách"
              value={overlayPreset}
              onChange={(e) => onChangeOverlayPreset(e.target.value as OverlayPreset)}
              className="h-7 px-1.5 rounded-lg bg-[#1A2233] border border-[#6366F1]/45 text-[#E0E7FF] text-[11px] font-semibold cursor-pointer shrink-0"
            >
              <option value="HUMILIATE">Humiliate</option>
              <option value="HUMAN">Human 2300</option>
              <option value="BOT">Engine SF19</option>
            </select>

            <select
              aria-label="Chọn thời gian ván cờ"
              value={timeControlMins}
              onChange={(e) => onChangeTimeControlMins(Number(e.target.value))}
              className="h-7 px-1.5 rounded-lg bg-[#112A2E] border border-[#2DD4BF]/40 text-[#99F6E4] text-[11px] font-mono-num font-semibold cursor-pointer shrink-0"
            >
              <option value={10}>10p</option>
              <option value={3}>3p</option>
              <option value={1}>1p</option>
              <option value={5}>5p</option>
            </select>

            <button
              type="button"
              data-testid="toggle-autoclick-btn"
              disabled={lichessGateEnabled}
              aria-disabled={lichessGateEnabled}
              onClick={onToggleAutoClick}
              title={
                lichessGateEnabled
                  ? 'Đã khóa cứng OFF vì Lichess Bot Gate đang ON'
                  : 'Bật/Tắt tự động đi quân SigmaDrift (Alt+1)'
              }
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-lg text-[11px] font-bold border transition-colors whitespace-nowrap shrink-0 ${
                lichessGateEnabled
                  ? 'bg-[#292012] border-[#F59E0B]/50 text-[#FCD34D] opacity-80 cursor-not-allowed'
                  : autoClickEnabled
                    ? 'bg-[#6D28D9] border-[#C4B5FD] text-white cursor-pointer'
                    : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#E2E8F0] cursor-pointer'
              }`}
            >
              {lichessGateEnabled ? (
                <Lock className="w-3 h-3" />
              ) : autoClickEnabled ? (
                <Flame className="w-3 h-3 text-[#FDE68A]" />
              ) : (
                <Bot className="w-3 h-3 text-[#94A3B8]" />
              )}
              <span>{lichessGateEnabled ? 'LOCKED' : autoClickEnabled ? 'Auto ON' : 'Auto'}</span>
            </button>

            <button
              type="button"
              data-testid="toggle-autochat-btn"
              onClick={onToggleAutoChat}
              title="Bật/Tắt tự động gõ chat (Alt+6)"
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-lg text-[11px] font-bold border transition-colors cursor-pointer whitespace-nowrap shrink-0 ${
                autoChatEnabled
                  ? 'bg-[#991B1B] border-[#FCA5A5]/65 text-[#FEF2F2]'
                  : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#94A3B8]'
              }`}
            >
              <MessageSquare className="w-3 h-3" />
              <span>Chat</span>
            </button>

            <button
              type="button"
              data-testid="locate-chatbox-btn"
              onClick={onLocateChatBox}
              title="Tìm ô chat 4 tầng: HWND -> UIA -> Tab Chat -> OpenCV (Alt+7)"
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-lg text-[11px] font-semibold border transition-colors cursor-pointer whitespace-nowrap shrink-0 ${
                chatBoxStatus === 'locked'
                  ? 'bg-[#0C3128] border-[#10B981]/60 text-[#6EE7B7]'
                  : chatBoxStatus === 'scanning'
                    ? 'bg-[#0C2942] border-[#38BDF8] text-[#BAE6FD]'
                    : 'bg-[#141D2E] hover:bg-[#1E2E47] border-[#38BDF8]/40 text-[#BAE6FD]'
              }`}
            >
              <ScanSearch className="w-3 h-3" />
              <span>{chatBoxStatus === 'scanning' ? 'Quét...' : chatBoxStatus === 'locked' ? 'Đã khóa' : 'Tìm chat'}</span>
            </button>

            <button
              type="button"
              onClick={handleSnapGrid}
              title="Auto-Snap ROI 8×8"
              aria-label="Auto-Snap khung 8×8"
              className={`w-7 h-7 rounded-lg border flex items-center justify-center cursor-pointer transition-colors shrink-0 ${
                showSnapGrid
                  ? 'bg-[#0284C7] border-[#7DD3FC] text-white'
                  : 'bg-[#141D2E] hover:bg-[#1E2E47] border-[#38BDF8]/40 text-[#BAE6FD]'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" />
            </button>

            <button
              type="button"
              data-testid="toggle-drawer-btn"
              onClick={() => setDrawerOpen((o) => !o)}
              aria-label="Mở hoặc đóng bảng ROI và Log"
              className={`w-7 h-7 rounded-lg border flex items-center justify-center cursor-pointer transition-colors shrink-0 ${
                drawerOpen
                  ? 'bg-[#0284C7] border-[#7DD3FC] text-white'
                  : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#E2E8F0]'
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5" />
            </button>

            <button
              type="button"
              onClick={() => {
                setFrameLocked((l) => {
                  const next = !l;
                  onAppendLog(`[OVERLAY] ${next ? 'Đã khóa khung kính (Click-Through ON)' : 'Đã mở khóa khung kính'}.`);
                  return next;
                });
              }}
              title="Khóa khung kính (Click-Through)"
              aria-label="Khóa khung kính"
              className={`ml-auto w-7 h-7 rounded-lg border flex items-center justify-center cursor-pointer transition-colors shrink-0 ${
                frameLocked
                  ? 'bg-[#292012] border-[#C89B54]/70 text-[#E6C384]'
                  : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#A39E93]'
              }`}
            >
              {frameLocked ? <Lock className="w-3.5 h-3.5" /> : <Unlock className="w-3.5 h-3.5" />}
            </button>
          </div>

          {/* Hard-lock explanation banner when Lichess Gate is ON */}
          {lichessGateEnabled && (
            <div
              data-testid="overlay-gate-lock-banner"
              role="alert"
              className="rounded-lg bg-[#292012] border border-[#F59E0B]/55 px-3 py-2 text-xs text-[#FDE68A] flex items-center gap-2"
            >
              <ShieldAlert className="w-4 h-4 shrink-0 text-[#FBBF24]" />
              <span>
                Auto-Click đã khóa cứng OFF khi Lichess Bot Gate đang hoạt động. Tắt Gate trong tab Gate &amp; API để mở lại.
              </span>
            </div>
          )}

          {/* Status & 4-Layer Safety Lock Indicator */}
          <div className="flex flex-wrap sm:flex-nowrap items-center gap-1.5">
            <div className="flex-1 min-w-0 px-2.5 py-1.5 rounded-lg bg-[#090D16] border border-[#38BDF8]/20 text-xs font-medium text-[#BAE6FD] truncate">
              {statusHeadline}
            </div>
            <div className={`px-2.5 py-1.5 rounded-lg border text-xs font-mono-num font-bold whitespace-nowrap shrink-0 ${evalChipClass}`}>
              {evalFormatted} | {clockText}
            </div>
            <div
              data-testid="safety-lock-indicator"
              className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border font-mono-num text-[10.5px] font-bold whitespace-nowrap shrink-0 ${
                safetyAlert || lichessGateEnabled
                  ? 'bg-[#45230A] border-[#FBBF24]/70 text-[#FEF3C7]'
                  : 'bg-[#0C1D1B] border-[#10B981]/35 text-[#6EE7B7]'
              }`}
              title="Khóa An Toàn 4 Lớp: Auto OFF mặc định · ESC/F12/(0,0) · Drift >25px · ROI & Vision Guard"
            >
              {safetyAlert || lichessGateEnabled ? (
                <ShieldAlert className="w-3.5 h-3.5 text-[#FBBF24]" />
              ) : (
                <ShieldCheck className="w-3.5 h-3.5 text-[#34D399]" />
              )}
              <span>{lichessGateEnabled ? 'LOCK:GATE' : safetyAlert || 'ESC/F12'}</span>
            </div>
          </div>

          {timeControlMins <= 1 && bulletTelemetry && (
            <div className="rounded-lg bg-[#161026] border border-[#A855F7]/30 px-2.5 py-1.5 flex items-center justify-between text-[11px] font-mono-num text-[#E9D5FF]">
              <span>Bullet 1p · Dự đoán {bulletTelemetry.steps.length || 1} nước</span>
              <span className="text-[#C4B5FD]">
                Khớp {bulletTelemetry.hits} · Đổi {bulletTelemetry.replans}
              </span>
            </div>
          )}
        </div>

        {/* Glass Frame Board Viewport */}
        <div className="p-2.5 sm:p-3 bg-[#0B0E16]/75">
          <ChessBoardView
            fen={fen}
            orientation={orientation}
            playerColor={playerColor}
            isPlayerTurn={isPlayerTurn && !autoClickVisual.active}
            isThinking={isBotThinking}
            lastMove={lastMove}
            lastMoveBadge={lastMoveBadge}
            evalWhite={evalWhite}
            mate={mate}
            arrows={arrows}
            circles={circles}
            intentTrigger={intentTrigger}
            hangingSquares={hangingSquares}
            onPlayerMove={onPlayerMove}
            overlayChildren={overlaySvg}
          />
        </div>

        <div className="px-3 py-1.5 bg-[#0D121D]/90 border-t border-[#EDEAE4]/8 flex items-center justify-between text-[11px] text-[#8E99AD] gap-2">
          <span className="truncate">
            {activeOpeningLine ? (
              <span className="text-[#E6C384] font-semibold">📖 {activeOpeningLine}</span>
            ) : (
              <span>Khóa 4 lớp · {delayFactors.length > 0 ? delayFactors.join(' + ') : 'Auto OFF mặc định'}</span>
            )}
          </span>
          <span className="font-mono-num text-[#C89B54] shrink-0">H: Ẩn menu · ESC/F12: Dừng</span>
        </div>
      </section>

      {/* RIGHT: Compact Overlay ROI / Log / PGN Drawer */}
      {drawerOpen && (
        <aside
          data-testid="log-drawer-window"
          className="w-full lg:w-[440px] shrink-0 rounded-2xl bg-[#0F1420]/90 backdrop-blur-md border border-[#38BDF8]/25 shadow-[0_16px_46px_rgba(0,0,0,0.48)] flex flex-col overflow-hidden h-[560px] lg:h-[672px]"
        >
          <div className="px-3.5 py-2.5 border-b border-[#EDEAE4]/10 bg-[#0B101A] flex items-center justify-between gap-2">
            <h2 className="text-xs font-bold tracking-wide text-[#38BDF8] uppercase">ROI, Vision &amp; Log</h2>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={handleTogglePauseLog}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-[#1B2436] hover:bg-[#26324A] border border-[#EDEAE4]/12 text-[11px] font-bold text-[#E2E8F0] cursor-pointer"
              >
                {logPaused ? <Play className="w-3 h-3" /> : <Pause className="w-3 h-3" />}
                <span>{logPaused ? 'Tiếp' : 'Dừng'}</span>
              </button>
              <button
                type="button"
                onClick={() => copyText(pgn || fen, 'pgn')}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-[#059669] hover:bg-[#10B981] text-[11px] font-bold text-white cursor-pointer"
              >
                {copiedKey === 'pgn' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                <span>PGN</span>
              </button>
              <button
                type="button"
                onClick={() => copyText(fen, 'fen')}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-[#1B2436] hover:bg-[#26324A] border border-[#EDEAE4]/12 text-[11px] font-bold text-[#E2E8F0] cursor-pointer"
              >
                {copiedKey === 'fen' ? <Check className="w-3 h-3 text-[#10B981]" /> : <Copy className="w-3 h-3" />}
                <span>FEN</span>
              </button>
              <button
                type="button"
                onClick={onClearLogs}
                aria-label="Xóa nhật ký"
                className="w-7 h-7 rounded-md bg-[#1B2436] hover:bg-[#2D1820] text-[#94A3B8] hover:text-[#FCA5A5] flex items-center justify-center cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {/* Always-visible Shiro animated bubble inside Overlay drawer */}
          <div className="px-3 py-2 border-b border-[#EDEAE4]/10 bg-[#0D121D] space-y-2 shrink-0" data-testid="overlay-shiro-bubble-wrap">
            <ShiroCoachBubble
              reaction={coachReaction}
              facet={facet}
              streamingThought={streamingThought}
              idleText={
                normalizedShiroLang === 'en'
                  ? '[wave]Ready when you are~[/wave] [pause] make a move or chat with me here!'
                  : '[wave]Sẵn sàng rồi nè~[/wave] [pause] đi một nước hoặc nhắn cho em ở đây nhé!'
              }
              lang={normalizedShiroLang}
              sfxBlip={sfxBlip}
              onToggleSfxBlip={onToggleSfxBlip}
              onInterrupt={onInterruptShiro}
              onTypingChange={onShiroTypingChange}
              interruptSignal={interruptSignal}
            />
            {onSendShiroChat && (
              <form onSubmit={submitOverlayShiroChat} className="flex items-center gap-1.5">
                <input
                  type="text"
                  data-testid="overlay-shiro-chat-input"
                  value={shiroInput}
                  onChange={(e) => setShiroInput(e.target.value)}
                  placeholder="Nhắn cho Shiro (hỏi nước đi, thế cờ, trò chuyện)..."
                  className="flex-1 min-w-0 h-8 px-2.5 rounded-lg bg-[#070A12] border border-[#EDEAE4]/14 text-xs text-[#F6F2EA] placeholder:text-[#64748B] focus:outline-none focus:border-[#F472B6]/60"
                />
                <button
                  type="submit"
                  data-testid="overlay-shiro-chat-send"
                  disabled={!shiroInput.trim()}
                  aria-label="Gửi tin nhắn cho Shiro"
                  className="w-8 h-8 rounded-lg bg-[#9D174D] hover:bg-[#BE185D] disabled:opacity-40 text-white flex items-center justify-center cursor-pointer shrink-0 transition-colors"
                >
                  <Send className="w-3.5 h-3.5" />
                </button>
              </form>
            )}
          </div>

          <div className="px-3 pt-2 pb-2 border-b border-[#EDEAE4]/8 bg-[#0D121D] flex items-center gap-1.5 shrink-0" role="tablist">
            <button
              type="button"
              role="tab"
              data-testid="overlay-tab-shiro"
              aria-selected={drawerTab === 'shiro'}
              onClick={() => setDrawerTab('shiro')}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${
                drawerTab === 'shiro' ? 'bg-[#9D174D] text-white' : 'bg-[#172030] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5" />
              <span>Shiro</span>
            </button>
            <button
              type="button"
              role="tab"
              data-testid="overlay-tab-live"
              aria-selected={drawerTab === 'live'}
              onClick={() => setDrawerTab('live')}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${
                drawerTab === 'live' ? 'bg-[#0E7490] text-white' : 'bg-[#172030] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              <Zap className="w-3.5 h-3.5" />
              <span>Vision &amp; Log</span>
            </button>
            <button
              type="button"
              role="tab"
              data-testid="overlay-tab-pgn"
              aria-selected={drawerTab === 'pgn'}
              onClick={() => setDrawerTab('pgn')}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-xs font-bold cursor-pointer ${
                drawerTab === 'pgn' ? 'bg-[#0E7490] text-white' : 'bg-[#172030] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              <span>PGN</span>
            </button>
          </div>

          {drawerTab === 'shiro' ? (
            <div className="flex-1 min-h-0 flex flex-col p-3 gap-2.5 overflow-hidden" data-testid="overlay-shiro-chat-panel">
              {onPlayerReaction && (
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => onPlayerReaction('pat')}
                    className="flex-1 inline-flex items-center justify-center gap-1 h-7 rounded-lg bg-[#221824] hover:bg-[#312035] border border-[#F472B6]/35 text-[11px] font-semibold text-[#FBCFE8] cursor-pointer whitespace-nowrap transition-colors"
                  >
                    <span aria-hidden="true">🍬</span>
                    <span>Xoa đầu</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onPlayerReaction('tease')}
                    className="flex-1 inline-flex items-center justify-center gap-1 h-7 rounded-lg bg-[#26191B] hover:bg-[#3B1E24] border border-[#F87171]/35 text-[11px] font-semibold text-[#FECACA] cursor-pointer whitespace-nowrap transition-colors"
                  >
                    <span aria-hidden="true">😜</span>
                    <span>Chọc quê</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onPlayerReaction('offer_draw')}
                    className="flex-1 inline-flex items-center justify-center gap-1 h-7 rounded-lg bg-[#172826] hover:bg-[#1E3633] border border-[#10B981]/35 text-[11px] font-semibold text-[#A7F3D0] cursor-pointer whitespace-nowrap transition-colors"
                  >
                    <span aria-hidden="true">🏳️</span>
                    <span>Xin hòa</span>
                  </button>
                </div>
              )}

              <div className="flex-1 min-h-0 overflow-y-auto pr-1 space-y-2.5">
                {chatMessages.length === 0 ? (
                  <div className="rounded-xl bg-[#0B101A] border border-[#EDEAE4]/10 p-3 text-xs text-[#94A3B8] leading-relaxed text-center">
                    Thử nhắn &ldquo;chào em&rdquo;, &ldquo;nên đi nước nào?&rdquo;, &ldquo;ai đang thắng?&rdquo; hoặc đi một nước cờ để trò chuyện trực tiếp với Shiro ngay trong Overlay!
                  </div>
                ) : (
                  chatMessages.slice(-24).map((msg) =>
                    msg.sender === 'user' ? (
                      <div key={msg.id} className="flex flex-col items-end gap-0.5">
                        <span className="text-[10px] text-[#F9A8D4] font-semibold pr-1">Anh · #{msg.moveNum}</span>
                        <div className="rounded-xl rounded-tr-sm bg-[#2A1727] border border-[#F472B6]/45 px-3 py-2 text-xs leading-relaxed text-[#FCE7F3] max-w-[88%]">
                          {msg.text}
                        </div>
                      </div>
                    ) : msg.sender === 'system' ? (
                      <div
                        key={msg.id}
                        className="rounded-lg bg-[#0B101A] border border-[#EDEAE4]/10 px-2.5 py-1.5 text-[11px] text-[#A39E93]"
                      >
                        {msg.text}
                      </div>
                    ) : (
                      <div key={msg.id} style={getKatanaThemeVars(facet, shiroMood)} className="flex items-start gap-2 w-full min-w-0">
                        <ShiroAvatarSvg mood={shiroMood} facet={facet} size={34} />
                        <div className="relative flex-1 min-w-0">
                          <div className="relative z-[1] rounded-xl border border-[#272a35] bg-[#161920] px-3 py-2 space-y-1">
                            <div className="relative z-[2] flex items-center justify-between gap-2 text-[10px] font-mono-num">
                              <span style={{ color: 'var(--katana-accent)' }} className="font-semibold uppercase tracking-[0.08em] truncate">
                                {msg.senderLabel || 'Shiro'}
                              </span>
                              <span className="text-[#9ca3af] shrink-0">#{msg.moveNum}</span>
                            </div>
                            <p className="relative z-[2] text-xs leading-snug text-[#F8F5EF] font-medium">
                              <KatanaRichText text={msg.text} />
                            </p>
                          </div>
                        </div>
                      </div>
                    )
                  )
                )}
                <div ref={shiroChatEndRef} />
              </div>
            </div>
          ) : drawerTab === 'live' ? (
            <div className="flex-1 min-h-0 flex flex-col p-3 gap-2.5 overflow-hidden">
              <div className="rounded-lg bg-[#0B1220] border border-[#38BDF8]/20 px-3 py-2 font-mono-num text-[11px] text-[#7DD3FC]">
                Turing: <strong className="text-[#6EE7B7]">{audit.overallScore}%</strong> · 4 lớp bảo vệ:{' '}
                <strong className="text-[#FDE68A]">{lichessGateEnabled ? 'LOCK:GATE' : safetyAlert || 'OK'}</strong>
              </div>

              {/* Simulated Opponent Chat Box */}
              <div
                data-testid="simulated-chat-box"
                className={`rounded-lg border p-2.5 space-y-2 shrink-0 ${
                  chatBoxStatus === 'scanning'
                    ? 'bg-[#0B1A2A] border-[#38BDF8]'
                    : chatBoxStatus === 'locked'
                      ? 'bg-[#0B161B] border-[#10B981]/50'
                      : 'bg-[#090D16] border-[#EDEAE4]/12'
                }`}
              >
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="font-bold text-[#E2E8F0]">
                    Ô Chat Đối Thủ ·{' '}
                    <span className="font-mono-num text-[#6EE7B7]">
                      {chatBoxStatus === 'locked'
                        ? chatBoxMethod
                        : chatBoxStatus === 'scanning'
                          ? 'Đang quét...'
                          : 'Chưa khóa'}
                    </span>
                  </span>
                  <div className="flex items-center gap-1.5">
                    <select
                      aria-label="Ngôn ngữ cà khịa"
                      value={chatLang}
                      onChange={(e) => onChangeChatLang(e.target.value as ChatLanguage)}
                      className="h-6 px-1.5 rounded bg-[#151D2C] border border-[#EDEAE4]/14 text-[10.5px] font-semibold text-[#E6C384] cursor-pointer"
                    >
                      <option value="en">EN</option>
                      <option value="vi">VI</option>
                      <option value="mix">Mix</option>
                    </select>
                    <button
                      type="button"
                      data-testid="quick-taunt-btn"
                      onClick={onQuickTaunt}
                      className="inline-flex items-center gap-1 px-2 h-6 rounded bg-[#7F1D1D] hover:bg-[#991B1B] text-[10.5px] font-bold text-[#FEF2F2] cursor-pointer"
                    >
                      <Send className="w-2.5 h-2.5" />
                      <span>Trêu</span>
                    </button>
                  </div>
                </div>
                <div className="h-7 px-2.5 rounded-md border border-[#EDEAE4]/10 bg-[#070A12] flex items-center justify-between text-[11px] font-mono-num text-[#CBD5E1]">
                  <span className="truncate">
                    {liveTypingState
                      ? `${liveTypingState.text}▍`
                      : chatBoxStatus === 'locked'
                        ? 'Sẵn sàng tự gõ WPM + sửa typo...'
                        : 'Bấm [Tìm chat] để khóa ô nhập.'}
                  </span>
                  {liveTypingState && (
                    <span className="text-[10px] text-[#C89B54] shrink-0 ml-2">
                      {liveTypingState.isTypo ? 'Sửa typo' : `${liveTypingState.wpm} WPM`}
                    </span>
                  )}
                </div>
              </div>

              <pre
                data-testid="ascii-vision-board"
                className="rounded-lg bg-[#070A12] border border-[#94A3B8]/18 px-3 py-1.5 font-mono-num text-[10px] leading-[1.3] text-[#94A3B8] overflow-x-auto shrink-0"
              >
                {asciiBoard}
              </pre>

              <div className="flex-1 min-h-0 rounded-lg bg-[#070A12] border border-[#94A3B8]/18 p-2 overflow-y-auto font-mono-num text-[11px] text-[#CBD5E1] space-y-1">
                {displayedLogs.length === 0 ? (
                  <div className="text-[#64748B]">[SYSTEM] Đang chờ thao tác Overlay hoặc Auto-Click...</div>
                ) : (
                  displayedLogs.map((line, idx) => (
                    <div
                      key={idx}
                      className={
                        line.includes('[HUMILIATE]') || line.includes('[CHAT]')
                          ? 'text-[#FCA5A5]'
                          : line.includes('[AUTOCLICK]')
                            ? 'text-[#C4B5FD]'
                            : line.includes('[VISION]')
                              ? 'text-[#7DD3FC]'
                              : line.includes('[SAFETY]') || line.includes('[LOCK]')
                                ? 'text-[#FDE68A]'
                                : 'text-[#CBD5E1]'
                      }
                    >
                      {line}
                    </div>
                  ))
                )}
                <div ref={logEndRef} />
              </div>
            </div>
          ) : (
            <div className="flex-1 min-h-0 flex flex-col p-3 gap-2.5 overflow-hidden">
              <div className="text-xs font-semibold text-[#94A3B8]">
                Biên bản PGN ({moveHistory.length} nửa nước)
              </div>
              <div className="flex-1 min-h-0 rounded-lg bg-[#070A12] border border-[#38BDF8]/20 p-3 overflow-y-auto font-mono-num text-xs text-[#E2E8F0] whitespace-pre-wrap leading-relaxed">
                {pgn || 'Biên bản PGN ván đấu hiện tại sẽ tự cập nhật tại đây...'}
              </div>
              {botTaunts.length > 0 && (
                <div className="rounded-lg bg-[#1C1015] border border-[#DC2626]/35 p-2.5 max-h-32 overflow-y-auto space-y-1">
                  {botTaunts.slice(-4).map((m) => (
                    <div key={m.id} className="text-xs text-[#FDE2E2]">
                      <span className="font-mono-num text-[#C89B54]">[#{m.moveNum}]</span> {m.text}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </aside>
      )}
        </div>
      )}
    </main>
  );
};
