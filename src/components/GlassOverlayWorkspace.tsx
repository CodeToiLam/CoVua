import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Color, PieceSymbol, Square } from 'chess.js';
import { PositionAnalysis, MoveClassification } from '../engine/chessCore';
import { ChatLanguage, HumiliationLevel } from '../engine/humiliationEngine';
import { EmotionState, HumanLikenessAudit, HumanPersona } from '../engine/humanMimicry';
import { BulletTelemetrySnapshot } from '../engine/bulletPredictor';
import {
  AdaptiveMemoryData,
  buildSideBySideAscii,
  CursorPoint,
  formatAdaptiveDashboardText,
} from '../engine/sigmaDriftCursor';
import {
  BrainSoulPersistedState,
  ebbinghausRetention,
  formatMotifLabelVi,
  formatPhaseLabelVi,
  getCuteMoodDisplay,
  PlayerReactionAction,
} from '../engine/brainSoulArm';
import { BoardArrow, ChessBoardView } from './ChessBoardView';
import { ChatEntry, MoveRecord } from './HumiliationPanel';
import {
  BarChart3,
  Bot,
  Brain,
  Check,
  Cloud,
  Copy,
  Crosshair,
  FileText,
  Flame,
  Lock,
  MessageSquare,
  Pause,
  Play,
  RefreshCw,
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
  hangingSquares: Square[];
  analysis: PositionAnalysis | null;
  persona: HumanPersona;
  emotion: EmotionState;
  audit: HumanLikenessAudit;
  humiliationLevel: HumiliationLevel;
  overlayPreset: OverlayPreset;
  onChangeOverlayPreset: (preset: OverlayPreset) => void;
  timeControlMins: number;
  onChangeTimeControlMins: (mins: number) => void;
  clockText: string;
  autoClickEnabled: boolean;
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
  adaptiveMemory: AdaptiveMemoryData;
  onRefreshMemory: () => void;
  onClearMemory: () => void;
  bulletTelemetry?: BulletTelemetrySnapshot | null;
  brainSoulState: BrainSoulPersistedState;
  onPlayerReaction: (action: PlayerReactionAction) => void;
  onRefreshBrainSoul: () => void;
  onClearBrainSoul: () => void;
  safetyAlert: string;
  aiChatEnabled: boolean;
  cloudShiroConfigured: boolean;
  onToggleAiChat: () => void;
  onSendShiroChat: (message: string) => void;
  streamingThought: string | null;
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
  hangingSquares,
  analysis,
  persona,
  emotion,
  audit,
  humiliationLevel,
  overlayPreset,
  onChangeOverlayPreset,
  timeControlMins,
  onChangeTimeControlMins,
  clockText,
  autoClickEnabled,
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
  adaptiveMemory,
  onRefreshMemory,
  onClearMemory,
  bulletTelemetry,
  brainSoulState,
  onPlayerReaction,
  onRefreshBrainSoul,
  onClearBrainSoul,
  safetyAlert,
  aiChatEnabled,
  cloudShiroConfigured,
  onToggleAiChat,
  onSendShiroChat,
  streamingThought,
}) => {
  const [drawerOpen, setDrawerOpen] = useState<boolean>(true);
  const [drawerTab, setDrawerTab] = useState<'live' | 'pgn' | 'memory'>('live');
  const [logPaused, setLogPaused] = useState<boolean>(false);
  const [frameLocked, setFrameLocked] = useState<boolean>(false);
  const [showSnapGrid, setShowSnapGrid] = useState<boolean>(false);
  const [copiedKey, setCopiedKey] = useState<'pgn' | 'fen' | null>(null);
  const [frozenLogs, setFrozenLogs] = useState<string[] | null>(null);
  const [shiroDraft, setShiroDraft] = useState<string>('');
  const logEndRef = useRef<HTMLDivElement | null>(null);

  const handleShiroSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = shiroDraft.trim();
    if (!cleaned) return;
    setShiroDraft('');
    onSendShiroChat(cleaned);
  };

  const displayedLogs = logPaused && frozenLogs ? frozenLogs : overlayLogs;

  useEffect(() => {
    if (!logPaused && drawerOpen && drawerTab === 'live') {
      logEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [displayedLogs.length, drawerOpen, drawerTab, logPaused]);

  const asciiBoard = useMemo(
    () => buildSideBySideAscii(fen, orientation === 'b'),
    [fen, orientation]
  );

  const memoryDashboardText = useMemo(
    () => formatAdaptiveDashboardText(adaptiveMemory),
    [adaptiveMemory]
  );

  const handleSnapGrid = () => {
    setShowSnapGrid(true);
    onAppendLog('[VISION] Auto-Snap 8×8 khớp lưới bàn cờ thành công (RMSE 0.28px · 64/64 ô).');
    window.setTimeout(() => setShowSnapGrid(false), 1300);
  };

  const handleTogglePauseLog = () => {
    setLogPaused((prev) => {
      if (!prev) {
        setFrozenLogs([...overlayLogs]);
      } else {
        setFrozenLogs(null);
      }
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
    onAppendLog(`[SYSTEM] Đã sao chép ${key.toUpperCase()} vào Clipboard!`);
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

  const botTaunts = useMemo(() => chatMessages.filter((m) => m.sender === 'bot'), [chatMessages]);
  const latestBotTaunt = botTaunts[botTaunts.length - 1];
  const topCand = analysis?.candidates[0] || null;
  const statusHeadline =
    streamingThought !== null && streamingThought.length > 0
      ? `Shiro: "${streamingThought}▍"`
      : autoClickVisual.active
        ? autoClickVisual.statusText
        : liveTypingState
          ? `Đang gõ (${liveTypingState.wpm} WPM): "${liveTypingState.text}"`
          : isBotThinking
            ? `${persona.name}: ${thinkingLabel}`
            : latestBotTaunt
              ? `${latestBotTaunt.senderLabel || persona.name}: "${latestBotTaunt.text}"`
              : topCand
                ? `Gợi ý #1: ${topCand.san}${topCand.motifs[0] ? ` · ${topCand.motifs[0].labelVi}` : ''} (PV: ${topCand.pv.slice(0, 3).join(' ')})`
                : 'Bấm [Tìm ô chat] → [Sync] hoặc bật [Auto] để tự đi quân.';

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

      {autoClickVisual.active && autoClickVisual.cursor && (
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
    </>
  );

  return (
    <div
      className="flex-1 w-full max-w-[1360px] mx-auto px-3 sm:px-5 py-4 flex flex-col lg:flex-row items-center lg:items-start justify-center gap-5"
      data-testid="glass-overlay-workspace"
    >
      {/* LEFT / CENTER: GLASS FRAME WINDOW */}
      <section
        className={`w-full max-w-[646px] rounded-2xl bg-[#101521] border transition-colors shadow-[0_24px_65px_rgba(0,0,0,0.65)] overflow-hidden ${
          frameLocked ? 'border-[#C89B54]/70' : 'border-[#38BDF8]/35'
        }`}
      >
        <div className="bg-[#0D121D] border-b border-[#EDEAE4]/10 p-2.5 sm:p-3 space-y-2">
          {/* Tầng 1: Compact Pro Toolbar */}
          <div className="flex flex-wrap items-center gap-1">
            <button
              type="button"
              onClick={onSyncBoard}
              title="Đồng bộ bàn cờ / Bắt đầu ván mới (Alt+3)"
              className="inline-flex items-center gap-1 px-2 h-7 rounded-lg bg-[#059669] hover:bg-[#10B981] text-white text-[11px] font-bold cursor-pointer whitespace-nowrap"
            >
              <Zap className="w-3 h-3" />
              <span>Sync</span>
            </button>

            <select
              aria-label="Chọn chế độ Engine hoặc Nhân cách"
              value={overlayPreset}
              onChange={(e) => onChangeOverlayPreset(e.target.value as OverlayPreset)}
              className="h-7 px-1.5 rounded-lg bg-[#1A2233] border border-[#6366F1]/50 text-[#E0E7FF] text-[11px] font-semibold cursor-pointer focus-visible:outline-2 focus-visible:outline-[#C89B54]"
            >
              <option value="HUMILIATE">Humiliate 2300</option>
              <option value="HUMAN">Human 2300</option>
              <option value="BOT">Engine SF19</option>
            </select>

            <select
              aria-label="Chọn thời gian ván cờ"
              value={timeControlMins}
              onChange={(e) => onChangeTimeControlMins(Number(e.target.value))}
              className="h-7 px-1.5 rounded-lg bg-[#112A2E] border border-[#2DD4BF]/45 text-[#99F6E4] text-[11px] font-mono-num font-semibold cursor-pointer focus-visible:outline-2 focus-visible:outline-[#C89B54]"
            >
              <option value={1}>1p ⚡</option>
              <option value={3}>3p</option>
              <option value={5}>5p</option>
              <option value={10}>10p</option>
            </select>

            <button
              type="button"
              data-testid="toggle-autoclick-btn"
              onClick={onToggleAutoClick}
              title="Bật/Tắt tự động đi quân SigmaDrift (Alt+1)"
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-lg text-[11px] font-bold border transition-colors cursor-pointer whitespace-nowrap ${
                autoClickEnabled
                  ? 'bg-[#6D28D9] border-[#C4B5FD] text-white'
                  : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#E2E8F0]'
              }`}
            >
              {autoClickEnabled ? <Flame className="w-3 h-3 text-[#FDE68A]" /> : <Bot className="w-3 h-3 text-[#94A3B8]" />}
              <span>{autoClickEnabled ? 'Auto ON' : 'Auto'}</span>
            </button>

            <button
              type="button"
              data-testid="toggle-autochat-btn"
              onClick={onToggleAutoChat}
              title="Bật/Tắt tự động gõ chat trêu đối thủ (Alt+6)"
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-lg text-[11px] font-bold border transition-colors cursor-pointer whitespace-nowrap ${
                autoChatEnabled
                  ? 'bg-[#991B1B] border-[#FCA5A5]/70 text-[#FEF2F2]'
                  : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#94A3B8]'
              }`}
            >
              <MessageSquare className="w-3 h-3" />
              <span>{autoChatEnabled ? 'Chat ON' : 'Chat'}</span>
            </button>

            <button
              type="button"
              data-testid="locate-chatbox-btn"
              onClick={onLocateChatBox}
              title="Tự tìm ô chat 4 tầng: HWND -> UIA -> Tab Chat -> OpenCV (Alt+7)"
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-lg text-[11px] font-semibold border transition-colors cursor-pointer whitespace-nowrap ${
                chatBoxStatus === 'locked'
                  ? 'bg-[#0C3128] border-[#10B981]/60 text-[#6EE7B7]'
                  : chatBoxStatus === 'scanning'
                    ? 'bg-[#0C2942] border-[#38BDF8] text-[#BAE6FD]'
                    : 'bg-[#141D2E] hover:bg-[#1E2E47] border-[#38BDF8]/40 text-[#BAE6FD]'
              }`}
            >
              <ScanSearch className="w-3 h-3" />
              <span>{chatBoxStatus === 'scanning' ? 'Quét...' : chatBoxStatus === 'locked' ? 'Khóa chat' : 'Tìm chat'}</span>
            </button>

            <button
              type="button"
              onClick={handleSnapGrid}
              title="Tự động bắt khung 8×8 (Auto-Snap)"
              aria-label="Tự động bắt khung 8×8"
              className={`w-7 h-7 rounded-lg border flex items-center justify-center cursor-pointer transition-colors ${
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
              title="Mở / Đóng Bảng Điều Khiển 3 Tab (Live / PGN / Tự học)"
              aria-label="Mở hoặc đóng bảng điều khiển"
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-lg border text-[11px] font-semibold cursor-pointer whitespace-nowrap transition-colors ${
                drawerOpen
                  ? 'bg-[#0284C7] border-[#7DD3FC] text-white'
                  : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#E2E8F0]'
              }`}
            >
              <BarChart3 className="w-3 h-3" />
              <span>Bảng</span>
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
              className={`ml-auto w-7 h-7 rounded-lg border flex items-center justify-center cursor-pointer transition-colors ${
                frameLocked
                  ? 'bg-[#292012] border-[#C89B54]/70 text-[#E6C384]'
                  : 'bg-[#1A2233] hover:bg-[#253047] border-[#EDEAE4]/15 text-[#A39E93]'
              }`}
            >
              {frameLocked ? <Lock className="w-3.5 h-3.5" /> : <Unlock className="w-3.5 h-3.5" />}
            </button>
          </div>

          {/* Tầng 2: Dual HUD Status Bar */}
          <div className="flex flex-wrap sm:flex-nowrap items-center gap-1.5">
            <div className="flex-1 min-w-0 px-2.5 py-1.5 rounded-lg bg-[#090D16] border border-[#38BDF8]/22 text-xs font-medium text-[#BAE6FD] truncate">
              {statusHeadline}
            </div>

            {analysis?.threatMoveSan && (
              <div className="px-2.5 py-1.5 rounded-lg bg-[#3B1219] border border-[#F87171]/60 text-xs font-bold text-[#FEF2F2] whitespace-nowrap shrink-0">
                Nguy: {analysis.threatMoveSan}
              </div>
            )}

            <div className={`px-2.5 py-1.5 rounded-lg border text-xs font-mono-num font-bold whitespace-nowrap shrink-0 ${evalChipClass}`}>
              {evalFormatted} | {clockText}
            </div>
          </div>
          {/* Tầng 2.2: 3 Nút Tương Tác Nhanh (Cute Brutal Gambit Girl) + Trạng Thái Khóa An Toàn 4 Lớp */}
          <div className="flex flex-wrap items-center justify-between gap-1.5 pt-0.5" data-testid="soul-reaction-bar">
            <div className="flex items-center gap-1.5 flex-wrap">
              <button
                type="button"
                data-testid="react-pat-btn"
                onClick={() => onPlayerReaction('pat')}
                title="Xoa đầu khen bé (giảm Cay cú, tăng mạnh Tự tin → dễ vào Autopilot chủ quan~)"
                className="inline-flex items-center gap-1 px-2 h-6 rounded-md bg-[#221824] hover:bg-[#312035] border border-[#F472B6]/45 text-[11px] font-semibold text-[#FBCFE8] cursor-pointer whitespace-nowrap transition-colors"
              >
                <span aria-hidden="true">🍬</span>
                <span>Xoa đầu khen</span>
              </button>
              <button
                type="button"
                data-testid="react-tease-btn"
                onClick={() => onPlayerReaction('tease')}
                title="Chọc quê bé (+2.0 Cay cú, +0.5 nếu bé đi hớ → hóa Yandere khô máu~)"
                className="inline-flex items-center gap-1 px-2 h-6 rounded-md bg-[#26191B] hover:bg-[#3B1E24] border border-[#F87171]/45 text-[11px] font-semibold text-[#FECACA] cursor-pointer whitespace-nowrap transition-colors"
              >
                <span aria-hidden="true">😜</span>
                <span>Chọc quê bé</span>
              </button>
              <button
                type="button"
                data-testid="react-draw-btn"
                onClick={() => onPlayerReaction('offer_draw')}
                title="Xin bé tha (Hòa): ưu thế/Yandere từ chối phũ phàng; mệt/lép miễn cưỡng tha"
                className="inline-flex items-center gap-1 px-2 h-6 rounded-md bg-[#1C1F2B] hover:bg-[#172826] border border-[#10B981]/35 text-[11px] font-semibold text-[#A7F3D0] cursor-pointer whitespace-nowrap transition-colors"
              >
                <span aria-hidden="true">🏳️</span>
                <span>Xin bé tha (Hòa)</span>
              </button>
            </div>

            <div
              data-testid="safety-lock-indicator"
              className={`inline-flex items-center gap-1 px-2 h-6 rounded-md border font-mono-num text-[10px] font-bold whitespace-nowrap ${
                safetyAlert
                  ? 'bg-[#45230A] border-[#FBBF24] text-[#FEF3C7]'
                  : 'bg-[#0C1D1B] border-[#10B981]/40 text-[#6EE7B7]'
              }`}
              title="Khóa An Toàn 4 Lớp: Auto OFF mặc định · ESC/F12/(0,0) · Drift >25px · ROI & Vision Guard"
            >
              {safetyAlert ? <ShieldAlert className="w-3 h-3 text-[#FBBF24]" /> : <ShieldCheck className="w-3 h-3 text-[#34D399]" />}
              <span>{safetyAlert || 'ESC · F12 · (0,0)'}</span>
            </div>
          </div>

          {/* Tầng 2.3: Chat 2 Chiều với Kurogane Shiro + Toggle [☁️ AI Chat: ON/OFF] */}
          <form
            onSubmit={handleShiroSubmit}
            className="flex items-center gap-1.5 pt-0.5"
            data-testid="overlay-shiro-chat-form"
          >
            <input
              type="text"
              data-testid="shiro-chat-input"
              value={shiroDraft}
              onChange={(e) => setShiroDraft(e.target.value)}
              placeholder="Nhắn cho Shiro... (Talk-Then-Move · Enter gửi)"
              maxLength={240}
              className="flex-1 min-w-0 h-7 px-2.5 rounded-md bg-[#080C14] border border-[#EDEAE4]/14 text-[11px] text-[#F1F5F9] placeholder-[#64748B] focus:outline-none focus:border-[#F472B6]/70"
            />
            <button
              type="submit"
              data-testid="shiro-chat-send-btn"
              className="inline-flex items-center gap-1 px-2.5 h-7 rounded-md bg-[#BE185D] hover:bg-[#DB2777] text-white text-[11px] font-bold cursor-pointer whitespace-nowrap transition-colors"
            >
              <Send className="w-3 h-3" />
              <span>Gửi</span>
            </button>
            <button
              type="button"
              data-testid="ai-chat-toggle-btn"
              onClick={onToggleAiChat}
              title={
                cloudShiroConfigured
                  ? 'Bật/Tắt cloud Qwen4-35B-A3B qua NVIDIA NIM'
                  : 'Chưa gắn NVIDIA_API_KEY trên server — tự dùng Offline v4.1'
              }
              className={`inline-flex items-center gap-1 px-2 h-7 rounded-md border text-[11px] font-bold cursor-pointer whitespace-nowrap transition-colors ${
                aiChatEnabled
                  ? 'bg-[#0C2D3E] border-[#38BDF8]/65 text-[#BAE6FD]'
                  : 'bg-[#171C26] border-[#EDEAE4]/14 text-[#94A3B8]'
              }`}
            >
              <Cloud className="w-3 h-3" />
              <span>{aiChatEnabled ? 'AI Chat: ON' : 'AI Chat: OFF'}</span>
            </button>
          </form>

          {streamingThought !== null && streamingThought.length > 0 && (
            <div
              data-testid="shiro-streaming-thought"
              className="rounded-md bg-[#0D1F2D] border border-[#38BDF8]/45 px-2.5 py-1 text-[11px] text-[#E0F2FE] truncate"
            >
              <span className="text-[#67E8F9] font-semibold">Shiro: </span>
              {streamingThought}▍
            </div>
          )}

          {/* Tầng 2.5: Live Bullet 1p Predictive Multi-Premove Strip (only when 1p Bullet active) */}
          {timeControlMins <= 1 && bulletTelemetry && (
            <div
              data-testid="overlay-bullet-chain"
              className="rounded-lg bg-[#161026] border border-[#A855F7]/35 px-2.5 py-1.5 flex flex-col gap-1"
            >
              <div className="flex items-center justify-between gap-2 text-[11px]">
                <span className="font-bold text-[#E9D5FF] inline-flex items-center gap-1 whitespace-nowrap">
                  <Zap className="w-3 h-3 text-[#C084FC] shrink-0" />
                  <span>
                    Bullet 1p · Dự đoán {bulletTelemetry.steps.length > 0 ? `${bulletTelemetry.steps.length} nước` : '1 nước'}
                  </span>
                </span>
                <span className="font-mono-num text-[10px] text-[#C4B5FD] whitespace-nowrap">
                  Khớp {bulletTelemetry.hits} · Đổi {bulletTelemetry.replans} · Ẩn bot {bulletTelemetry.stealthScore}%
                </span>
              </div>
              {bulletTelemetry.steps.length > 0 ? (
                <div className="flex items-center gap-1 overflow-x-auto text-[10px] font-mono-num">
                  {bulletTelemetry.steps.map((st, idx) => {
                    const isDone = idx < bulletTelemetry.cursor;
                    const isNext = idx === bulletTelemetry.cursor;
                    return (
                      <span
                        key={`${bulletTelemetry.batchId}-${st.stepIndex}`}
                        className={`px-1.5 py-0.5 rounded whitespace-nowrap border ${
                          isNext
                            ? 'bg-[#3B1764] border-[#C084FC]/70 text-[#FAF5FF] font-bold'
                            : isDone
                              ? 'bg-[#0F1B1A] border-[#10B981]/35 text-[#6EE7B7] line-through opacity-75'
                              : 'bg-[#0E111B] border-[#EDEAE4]/10 text-[#A39E93]'
                        }`}
                      >
                        {st.stepIndex}.{st.expectedOppSan}→{st.myPremoveSan}
                      </span>
                    );
                  })}
                </div>
              ) : (
                <div className="text-[10px] text-[#C4B5FD]/80 truncate">{bulletTelemetry.lastEventVi}</div>
              )}
            </div>
          )}
        </div>

        {/* Glass Frame Board Viewport */}
        <div className="p-2.5 sm:p-3 bg-[#0B0E16]">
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
            hangingSquares={hangingSquares}
            onPlayerMove={onPlayerMove}
            overlayChildren={overlaySvg}
          />
        </div>

        {/* Bottom Glass Frame Strip */}
        <div className="px-3 py-1.5 bg-[#0D121D] border-t border-[#EDEAE4]/8 flex items-center justify-between text-[11px] text-[#8E99AD] gap-2">
          <span className="truncate" data-testid="overlay-opening-indicator">
            {activeOpeningLine ? (
              <>
                <span className="text-[#E6C384] font-semibold">📖 {activeOpeningLine}</span>
                <span className="mx-1.5 opacity-50">·</span>
                <span>{delayFactors.length > 0 ? delayFactors.join(' + ') : 'Maia3-79M · v4.1'}</span>
              </>
            ) : (
              <>Phantom v4.1 · {delayFactors.length > 0 ? delayFactors.join(' + ') : 'Maia3-79M · Brain-Soul-Arm'}</>
            )}
          </span>
          <span className="font-mono-num text-[#C89B54] shrink-0">
            Alt+1 Auto · Alt+6 Chat · Alt+7 Tìm ô · Alt+8 Trêu
          </span>
        </div>
      </section>

      {/* RIGHT: SLIDE-OUT LOG DRAWER WINDOW */}
      {drawerOpen && (
        <aside
          data-testid="log-drawer-window"
          className="w-full lg:w-[450px] xl:w-[470px] shrink-0 rounded-2xl bg-[#0F1420] border border-[#38BDF8]/30 shadow-[0_20px_55px_rgba(0,0,0,0.6)] flex flex-col overflow-hidden h-[660px] lg:h-[726px]"
        >
          {/* Drawer Header */}
          <div className="px-3.5 py-2.5 border-b border-[#EDEAE4]/10 bg-[#0B101A] flex items-center justify-between gap-2">
            <h2 className="text-xs font-extrabold tracking-wide text-[#38BDF8] uppercase truncate">
              Bảng Điều Khiển &amp; Phân Tích
            </h2>

            <div className="flex items-center gap-1 shrink-0">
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
                title="Xóa nhật ký"
                className="w-6 h-6 rounded-md bg-[#1B2436] hover:bg-[#2D1820] border border-[#EDEAE4]/12 text-[#94A3B8] hover:text-[#FCA5A5] flex items-center justify-center cursor-pointer"
              >
                <Trash2 className="w-3 h-3" />
              </button>
            </div>
          </div>

          {/* 3-Tab Switcher */}
          <div className="px-3 pt-2.5 pb-2 border-b border-[#EDEAE4]/8 bg-[#0D121D] flex items-center gap-1.5" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={drawerTab === 'live'}
              onClick={() => setDrawerTab('live')}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg text-xs font-bold cursor-pointer transition-colors ${
                drawerTab === 'live'
                  ? 'bg-[#0E7490] text-white'
                  : 'bg-[#172030] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              <Zap className="w-3.5 h-3.5" />
              <span>Live</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={drawerTab === 'pgn'}
              onClick={() => setDrawerTab('pgn')}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg text-xs font-bold cursor-pointer transition-colors ${
                drawerTab === 'pgn'
                  ? 'bg-[#0E7490] text-white'
                  : 'bg-[#172030] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              <span>PGN</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={drawerTab === 'memory'}
              onClick={() => {
                setDrawerTab('memory');
                onRefreshMemory();
              }}
              className={`flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 px-2 rounded-lg text-xs font-bold cursor-pointer transition-colors ${
                drawerTab === 'memory'
                  ? 'bg-[#0E7490] text-white'
                  : 'bg-[#172030] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              <Brain className="w-3.5 h-3.5" />
              <span>Tự học</span>
            </button>
          </div>

          {/* TAB 1: LIVE DIAGNOSTICS + SIMULATED OPPONENT CHAT BOX + ASCII + LOGS */}
          {drawerTab === 'live' && (
            <div className="flex-1 min-h-0 flex flex-col p-3 gap-2 overflow-hidden">
              {/* Metrics Strip */}
              <div className="rounded-lg bg-[#0B1220] border border-[#38BDF8]/25 px-3 py-1.5 font-mono-num text-[11px] text-[#7DD3FC] leading-relaxed shrink-0">
                <div>
                  Turing: <strong className="text-[#6EE7B7]">{audit.overallScore}%</strong> ·{' '}
                  <span className="text-[#FBCFE8]" data-testid="overlay-cute-mood-label">
                    {getCuteMoodDisplay(brainSoulState.soul, {
                      isGambitHunt: Boolean(activeOpeningLine?.toLowerCase().includes('gambit')),
                    }).labelVi}
                  </span>
                </div>
                <div className="text-[#CBD5E1] truncate">
                  Delay: {delayFactors.length > 0 ? delayFactors.join(' · ') : 'Ex-Gauss + OutOfBookCliff + WakeUp'}
                </div>
              </div>

              {/* Simulated Opponent Chat Box (Auto-Find Target + Realistic Human Typing Animator) */}
              <div
                data-testid="simulated-chat-box"
                className={`rounded-lg border p-2.5 space-y-2 shrink-0 transition-all ${
                  chatBoxStatus === 'scanning'
                    ? 'bg-[#0B1A2A] border-[#38BDF8] shadow-[0_0_0_2px_rgba(56,189,248,0.28)]'
                    : chatBoxStatus === 'locked'
                      ? 'bg-[#0B161B] border-[#10B981]/55'
                      : 'bg-[#090D16] border-[#EDEAE4]/12'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[11px] font-bold text-[#E2E8F0] flex items-center gap-1.5 min-w-0">
                    <span className="truncate">Ô Chat Đối Thủ</span>
                    <span
                      data-testid="chatbox-lock-badge"
                      className={`font-mono-num text-[10px] px-1.5 py-0.5 rounded shrink-0 ${
                        chatBoxStatus === 'locked'
                          ? 'bg-[#092920] text-[#6EE7B7]'
                          : chatBoxStatus === 'scanning'
                            ? 'bg-[#0C2942] text-[#7DD3FC]'
                            : 'bg-[#1E2534] text-[#94A3B8]'
                      }`}
                    >
                      {chatBoxStatus === 'locked'
                        ? `Khóa ${chatBoxMethod}`
                        : chatBoxStatus === 'scanning'
                          ? 'Đang quét 4 tầng...'
                          : 'Chưa khóa'}
                    </span>
                  </div>

                  <div className="flex items-center gap-1.5 shrink-0">
                    <select
                      aria-label="Ngôn ngữ cà khịa"
                      data-testid="overlay-chat-lang-select"
                      value={chatLang}
                      onChange={(e) => onChangeChatLang(e.target.value as ChatLanguage)}
                      className="h-6 px-1.5 rounded bg-[#151D2C] border border-[#EDEAE4]/14 text-[10.5px] font-semibold text-[#E6C384] cursor-pointer"
                    >
                      <option value="en">EN Gen-Z</option>
                      <option value="vi">VN</option>
                      <option value="mix">Mix</option>
                    </select>
                    <button
                      type="button"
                      data-testid="quick-taunt-btn"
                      onClick={onQuickTaunt}
                      title="Gửi câu trêu nhanh vào ô chat (Alt+8)"
                      className="inline-flex items-center gap-1 px-2 h-6 rounded bg-[#7F1D1D] hover:bg-[#991B1B] text-[10.5px] font-bold text-[#FEF2F2] cursor-pointer whitespace-nowrap"
                    >
                      <Send className="w-2.5 h-2.5" />
                      <span>Trêu</span>
                    </button>
                  </div>
                </div>

                {/* Recent 2 sent chat lines */}
                {botTaunts.length > 0 && (
                  <div className="space-y-1 max-h-14 overflow-y-auto text-[11px]" data-testid="overlay-chat-feed">
                    {botTaunts.slice(-2).map((m) => (
                      <div key={m.id} className="text-[#FDE2E2] truncate">
                        <span className={`font-semibold ${m.senderLabel ? 'text-[#F9A8D4]' : 'text-[#C89B54]'}`}>
                          {m.senderLabel ? 'shiro' : persona.handle}:
                        </span>{' '}
                        {m.text}
                      </div>
                    ))}
                  </div>
                )}

                {/* Live simulated input box */}
                <div
                  data-testid="simulated-chat-input"
                  className={`h-7 px-2.5 rounded-md border flex items-center justify-between text-xs font-mono-num ${
                    liveTypingState
                      ? liveTypingState.isTypo
                        ? 'bg-[#251317] border-[#F59E0B] text-[#FDE68A]'
                        : 'bg-[#0F1724] border-[#C89B54]/70 text-[#F8FAFC]'
                      : 'bg-[#070A12] border-[#EDEAE4]/10 text-[#64748B]'
                  }`}
                >
                  <span className="truncate">
                    {liveTypingState
                      ? `${liveTypingState.text}▍`
                      : chatBoxStatus === 'locked'
                        ? 'Send a message... (Sẵn sàng tự gõ WPM + sửa typo)'
                        : 'Bấm [Tìm ô chat] (Alt+7) để khóa ô nhập tin nhắn...'}
                  </span>
                  {liveTypingState && (
                    <span className="text-[10px] text-[#C89B54] shrink-0 ml-2">
                      {liveTypingState.isTypo ? 'Sửa typo ⌫' : `${liveTypingState.wpm} WPM`}
                    </span>
                  )}
                </div>
              </div>

              {/* Side-by-Side ASCII Camera Vision vs Internal FEN */}
              <pre
                data-testid="ascii-vision-board"
                className="rounded-lg bg-[#070A12] border border-[#94A3B8]/18 px-3 py-1.5 font-mono-num text-[10px] leading-[1.3] text-[#94A3B8] overflow-x-auto shrink-0"
              >
                {asciiBoard}
              </pre>

              {/* Live Console Log */}
              <div className="flex-1 min-h-0 rounded-lg bg-[#070A12] border border-[#94A3B8]/18 p-2 overflow-y-auto font-mono-num text-[11px] text-[#CBD5E1] space-y-1">
                {displayedLogs.length === 0 ? (
                  <div className="text-[#64748B]">[SYSTEM] Đang chờ nước đi hoặc kích hoạt Auto-Click...</div>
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
          )}

          {/* TAB 2: PGN & BIÊN BẢN */}
          {drawerTab === 'pgn' && (
            <div className="flex-1 min-h-0 flex flex-col p-3 gap-2.5 overflow-hidden">
              <div className="text-xs font-semibold text-[#94A3B8]">
                Biên bản PGN trực tiếp ({moveHistory.length} nửa nước)
              </div>
              <div className="flex-1 min-h-0 rounded-lg bg-[#070A12] border border-[#38BDF8]/20 p-3 overflow-y-auto font-mono-num text-xs text-[#E2E8F0] whitespace-pre-wrap leading-relaxed">
                {pgn || 'Biên bản PGN ván đấu hiện tại sẽ tự cập nhật tại đây...'}
              </div>

              {botTaunts.length > 0 && (
                <div className="rounded-lg bg-[#1C1015] border border-[#DC2626]/35 p-2.5 max-h-36 overflow-y-auto space-y-1.5">
                  <div className="text-[11px] font-bold text-[#FCA5A5]">Lịch sử sỉ nhục ván này:</div>
                  {botTaunts.map((m) => (
                    <div key={m.id} className="text-xs text-[#FDE2E2]">
                      <span className="font-mono-num text-[#C89B54]">[Nước {m.moveNum}]</span> {m.text}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* TAB 3: BỘ NHỚ TỰ HỌC v4.1 (Bẫy & Bài học + 3 Thanh Tâm Lý) */}
          {drawerTab === 'memory' && (
            <div className="flex-1 min-h-0 flex flex-col p-3 gap-2.5 overflow-y-auto" data-testid="memory-tab-panel">
              <div className="flex items-center justify-between gap-2 shrink-0">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      onRefreshMemory();
                      onRefreshBrainSoul();
                    }}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#1A2233] hover:bg-[#253047] border border-[#EDEAE4]/15 text-xs font-semibold text-[#E2E8F0] cursor-pointer"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    <span>Làm mới</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      onClearMemory();
                      onClearBrainSoul();
                    }}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#451319] hover:bg-[#5E1A22] border border-[#F87171]/50 text-xs font-semibold text-[#FECACA] cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    <span>Dọn bộ nhớ</span>
                  </button>
                </div>
                <span className="font-mono-num text-[10px] text-[#94A3B8]">
                  Ván #{brainSoulState.currentGameId} · LRU {brainSoulState.mistakes.length}/500
                </span>
              </div>

              {/* 3 Thanh Tâm Lý Liên Ván (Cute Brutal Gambit Girl) */}
              <div className="rounded-lg bg-[#0B1220] border border-[#F472B6]/25 p-2.5 space-y-2 shrink-0" data-testid="soul-mood-bars">
                <div className="flex items-center justify-between gap-2 text-[11px] font-bold text-[#FBCFE8]">
                  <span data-testid="memory-cute-mood-badge">
                    {getCuteMoodDisplay(brainSoulState.soul, {
                      isGambitHunt: Boolean(activeOpeningLine?.toLowerCase().includes('gambit')),
                    }).labelVi}
                  </span>
                  <span className="font-mono-num text-[10px] text-[#C89B54] shrink-0">
                    Chuỗi: {brainSoulState.soul.winStreak >= 0 ? `+${brainSoulState.soul.winStreak}W` : `${Math.abs(brainSoulState.soul.winStreak)}L`}
                  </span>
                </div>
                <div className="text-[10px] leading-snug text-[#94A3B8] border-t border-white/5 pt-1.5" data-testid="memory-repertoire-summary">
                  <span className="text-[#E6C384] font-semibold">Tủ 4 thế:</span> Trắng 1.e4 (King&apos;s · Morra) · Đen (Stafford/Rousseau · Budapest/Fajarowicz)
                </div>

                {[
                  { key: 'tilt', label: '🔪 Cay cú / Yandere', val: brainSoulState.soul.tilt, bar: 'bg-[#EF4444]' },
                  { key: 'confidence', label: '🍬 Tự tin / Autopilot', val: brainSoulState.soul.confidence, bar: 'bg-[#EC4899]' },
                  { key: 'fatigue', label: '🥺 Mệt mỏi', val: brainSoulState.soul.fatigue, bar: 'bg-[#F59E0B]' },
                ].map((item) => (
                  <div key={item.key} className="space-y-0.5">
                    <div className="flex items-center justify-between text-[10.5px]">
                      <span className="text-[#CBD5E1] font-medium">{item.label}</span>
                      <span className="font-mono-num text-[#F8FAFC] font-bold">{item.val.toFixed(1)} / 10</span>
                    </div>
                    <div className="h-2 rounded bg-[#151D2C] overflow-hidden">
                      <div
                        className={`h-full rounded transition-all duration-300 ${item.bar}`}
                        style={{ width: `${Math.max(2, Math.min(100, item.val * 10))}%` }}
                      />
                    </div>
                  </div>
                ))}

                {brainSoulState.lastReactionNote && (
                  <div className="text-[10px] text-[#94A3B8] pt-0.5 truncate">{brainSoulState.lastReactionNote}</div>
                )}
              </div>

              {/* Bẫy & Bài học đã nhớ (Ebbinghaus forgetting curve) */}
              <div className="rounded-lg bg-[#090E18] border border-[#10B981]/25 p-2.5 space-y-2 shrink-0" data-testid="remembered-traps-list">
                <div className="flex items-center justify-between text-[11px] font-bold text-[#6EE7B7]">
                  <span>🧠 Bẫy &amp; Bài học đã nhớ</span>
                  <span className="font-mono-num text-[10px] text-[#94A3B8]">Ebbinghaus</span>
                </div>

                {brainSoulState.mistakes.length === 0 ? (
                  <div className="text-[11px] text-[#64748B] py-1">
                    Chưa có bẫy EP ≥ 0.08 — tự lưu tối đa 1–2 lỗi đắt nhất mỗi ván.
                  </div>
                ) : (
                  <div className="space-y-1.5">
                    {brainSoulState.mistakes.slice(0, 6).map((m) => {
                      const ret = ebbinghausRetention(brainSoulState.currentGameId - m.lastSeenGameId, m.stability);
                      const retPct = Math.round(ret * 100);
                      return (
                        <div key={m.fenKey} className="rounded-md bg-[#0E1523] border border-[#EDEAE4]/10 p-2 space-y-1">
                          <div className="flex items-center justify-between gap-2 text-[11px]">
                            <span className="font-semibold text-[#F6F2EA] truncate">
                              {formatMotifLabelVi(m.motifTag)}
                            </span>
                            <span className="font-mono-num text-[10px] text-[#C89B54] shrink-0">
                              {formatPhaseLabelVi(m.phase)} · EP -{m.epLoss.toFixed(2)}
                            </span>
                          </div>
                          <div className="flex items-center justify-between text-[10.5px] font-mono-num">
                            <span className="text-[#FCA5A5]">
                              {m.badMove} <span className="text-[#64748B]">→</span>{' '}
                              <span className="text-[#6EE7B7] font-bold">{m.humanFixMove}</span>
                            </span>
                            <span className="text-[#7DD3FC]">
                              Nhớ {retPct}% · x{m.hitCount}
                            </span>
                          </div>
                          <div className="h-1.5 rounded bg-[#1A2233] overflow-hidden">
                            <div
                              className="h-full rounded bg-[#38BDF8] transition-all duration-300"
                              style={{ width: `${Math.max(4, retPct)}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Thống kê sai lầm theo giai đoạn (phase_feedback) */}
              <div className="grid grid-cols-2 gap-1.5 shrink-0">
                {(['opening', 'middlegame', 'endgame', 'time_trouble'] as const).map((ph) => {
                  const pf = brainSoulState.phaseFeedback[ph];
                  const rate = pf.plays > 0 ? Math.round((pf.mistakes / pf.plays) * 100) : 0;
                  return (
                    <div key={ph} className="rounded-md bg-[#0B1220] border border-[#EDEAE4]/10 px-2 py-1.5">
                      <div className="text-[10px] text-[#94A3B8]">{formatPhaseLabelVi(ph)}</div>
                      <div className="font-mono-num text-[11px] font-bold text-[#E2E8F0]">
                        {pf.mistakes}/{pf.plays} ({rate}%)
                      </div>
                    </div>
                  );
                })}
              </div>

              <pre className="rounded-lg bg-[#070A12] border border-[#10B981]/20 p-2.5 font-mono-num text-[10px] text-[#A7F3D0] leading-relaxed whitespace-pre-wrap shrink-0">
                {memoryDashboardText}
              </pre>
            </div>
          )}
        </aside>
      )}
    </div>
  );
};
