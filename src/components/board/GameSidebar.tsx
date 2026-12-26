import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Lightbulb,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Swords,
  Undo2,
  Wrench,
} from 'lucide-react';
import { Color } from 'chess.js';
import type { ChatEntry, MoveRecord } from './HumiliationPanel';
import type { ShiroCoachReaction } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import type { MatchFairPlaySnapshot } from '../../engine/fairPlayMonitor';
import { stripDialogueTags } from '../../engine/shiroDialogueTags';
import { ShiroCoachBubble } from './ShiroCoachBubble';
import type { HubTab } from '../tabs/CommandHubDock';

export type SidebarPageIndex = 0 | 1 | 2;

interface GameSidebarProps {
  facet: ShiroFacet;
  reaction: ShiroCoachReaction | null;
  streamingThought?: string | null;
  idleText: string;
  lang: 'en' | 'vi';
  sfxBlip: boolean;
  onToggleSfxBlip: () => void;
  onInterrupt: () => void;
  onPlayerReaction?: (action: 'pat' | 'tease' | 'offer_draw') => void;
  onTypingChange: (isTyping: boolean) => void;
  interruptSignal: number;
  customPortraitUrl: string | null;
  onUploadCustomPortrait: (file: File) => void;
  botName: string;
  botElo: number;
  botClockText: string;
  botMatAdv: number;
  playerColor: Color;
  playerClockText: string;
  playerMatAdv: number;
  isPlayerTurn: boolean;
  isBotThinking: boolean;
  thinkingLabel: string;
  gameOver: boolean;
  moveHistory: MoveRecord[];
  canUndo: boolean;
  showHints: boolean;
  dueGrudgeCount: number;
  onNewGame: () => void;
  onUndo: () => void;
  onToggleHints: () => void;
  onStartGrudgePuzzle: () => void;
  dynamicAvatarMood?: string;
  dynamicAvatarReaction?: string;
  dynamicAvatarContextKey?: string;
  textSource?: string | null;
  localAiReady?: boolean;
  chatMessages?: ChatEntry[];
  onSendShiroChat?: (message: string) => void;
  fairPlaySnapshot?: MatchFairPlaySnapshot | null;
  onOpenHubTab?: (tab: HubTab) => void;
  queuedPremoveCount?: number;
  onClearPremoves?: () => void;
}

const PAGE_LABELS = ['Shiro', 'Analysis', 'Config'] as const;

export const GameSidebar: React.FC<GameSidebarProps> = ({
  facet,
  reaction,
  streamingThought,
  idleText,
  lang,
  sfxBlip,
  onToggleSfxBlip,
  onInterrupt,
  onPlayerReaction,
  onTypingChange,
  interruptSignal,
  customPortraitUrl,
  onUploadCustomPortrait,
  botName,
  botElo,
  botClockText,
  botMatAdv,
  playerColor,
  playerClockText,
  playerMatAdv,
  isPlayerTurn,
  isBotThinking,
  thinkingLabel,
  gameOver,
  moveHistory,
  canUndo,
  showHints,
  dueGrudgeCount,
  onNewGame,
  onUndo,
  onToggleHints,
  onStartGrudgePuzzle,
  dynamicAvatarMood,
  dynamicAvatarReaction,
  dynamicAvatarContextKey,
  textSource = null,
  localAiReady = false,
  chatMessages = [],
  onSendShiroChat,
  fairPlaySnapshot = null,
  onOpenHubTab,
  queuedPremoveCount = 0,
  onClearPremoves,
}) => {
  const [page, setPage] = useState<SidebarPageIndex>(0);
  const [draft, setDraft] = useState('');
  const movesScrollRef = useRef<HTMLDivElement | null>(null);
  const chatScrollRef = useRef<HTMLDivElement | null>(null);

  const pairs = useMemo(() => {
    const rows: { num: number; white?: MoveRecord; black?: MoveRecord }[] = [];
    for (let i = 0; i < moveHistory.length; i += 2) {
      rows.push({
        num: Math.floor(i / 2) + 1,
        white: moveHistory[i],
        black: moveHistory[i + 1],
      });
    }
    return rows;
  }, [moveHistory]);

  useEffect(() => {
    if (movesScrollRef.current && page === 1) {
      movesScrollRef.current.scrollTop = movesScrollRef.current.scrollHeight;
    }
  }, [pairs.length, page]);

  useEffect(() => {
    if (chatScrollRef.current && page === 0) {
      chatScrollRef.current.scrollTop = chatScrollRef.current.scrollHeight;
    }
  }, [chatMessages.length, page]);

  // Quick-flip sidebar pages via [ and ] keys when not focused in text input
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (document.activeElement?.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
      if (e.key === '[') {
        setPage((p) => ((p + 2) % 3) as SidebarPageIndex);
      } else if (e.key === ']') {
        setPage((p) => ((p + 1) % 3) as SidebarPageIndex);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const isYandere = facet === 'YANDERE_BERSERK';
  const activeBorder = isYandere ? 'border-[#ef4444]/60' : 'border-[#6366f1]/70';
  const stepPage = (delta: number) => setPage((p) => ((p + delta + 3) % 3) as SidebarPageIndex);

  const submitChat = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = draft.trim();
    if (!clean || !onSendShiroChat) return;
    onSendShiroChat(clean);
    setDraft('');
  };

  return (
    <aside className="w-full lg:w-[332px] xl:w-[344px] shrink-0 flex flex-col gap-2.5">
      {/* SINGLE-SLOT PAGED / FLIP CARD (Replaces stacked Shiro + Moves + Chat blocks) */}
      <div
        data-testid="sidebar-paged-card"
        data-page={page}
        className="rounded-xl bg-[#18181b] border border-[#27272a] flex flex-col overflow-hidden"
      >
        {/* Slim Segmented Pill Header + < 1 / 3 > Quick-Flip */}
        <div className="h-9 px-2 border-b border-[#27272a] bg-[#121215] flex items-center justify-between gap-1.5">
          <div role="tablist" aria-label="Trang thanh bên" className="flex items-center gap-0.5 bg-[#09090b] p-0.5 rounded-lg border border-[#27272a]">
            {PAGE_LABELS.map((lbl, idx) => {
              const active = page === idx;
              return (
                <button
                  key={lbl}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  data-testid={`sidebar-page-pill-${idx}`}
                  onClick={() => setPage(idx as SidebarPageIndex)}
                  className={`h-6 px-2 rounded-md text-[10.5px] font-semibold inline-flex items-center gap-1 cursor-pointer transition-colors ${
                    active ? 'bg-[#6366f1] text-white' : 'text-[#a1a1aa] hover:text-[#fafafa]'
                  }`}
                >
                  {idx === 0 && <Sparkles className="w-3 h-3" />}
                  {idx === 1 && <ShieldCheck className="w-3 h-3" />}
                  {idx === 2 && <Wrench className="w-3 h-3" />}
                  <span>{lbl}</span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-1 shrink-0">
            {page !== 0 && (
              <button
                type="button"
                data-testid="mini-avatar-pill"
                onClick={() => setPage(0)}
                title="Quay lại Shiro"
                className="h-5 px-1.5 rounded-full bg-[#18181b] border border-[#27272a] inline-flex items-center gap-1 text-[9.5px] text-[#d4d4d8] cursor-pointer hover:border-[#6366f1]/60"
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    isYandere ? 'bg-[#ef4444]' : textSource?.startsWith('local') || localAiReady ? 'bg-emerald-400' : 'bg-[#6366f1]'
                  }`}
                />
                <span>Shiro</span>
              </button>
            )}
            <button
              type="button"
              data-testid="sidebar-page-prev"
              onClick={() => stepPage(-1)}
              aria-label="Trang trước"
              className="w-5 h-5 rounded text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a] flex items-center justify-center cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
            <span className="font-mono-num text-[10px] text-[#a1a1aa] w-7 text-center">
              {page + 1}/3
            </span>
            <button
              type="button"
              data-testid="sidebar-page-next"
              onClick={() => stepPage(1)}
              aria-label="Trang sau"
              className="w-5 h-5 rounded text-[#a1a1aa] hover:text-[#fafafa] hover:bg-[#27272a] flex items-center justify-center cursor-pointer"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Ultra-compact Always-Visible Clock Strip */}
        <div className="grid grid-cols-2 divide-x divide-[#27272a] border-b border-[#27272a]">
          <div className={`px-3 py-1.5 flex items-center justify-between gap-2 border-t-2 ${!isPlayerTurn && !gameOver ? activeBorder : 'border-transparent'}`}>
            <div className="min-w-0">
              <div className="text-[10px] text-[#a1a1aa] truncate font-medium">
                {botName} · {botElo} {botMatAdv > 0 ? `+${botMatAdv}` : ''}
              </div>
              {isBotThinking && <div className="text-[9.5px] text-[#818cf8] truncate">{thinkingLabel}</div>}
            </div>
            <span className="font-mono-num text-[16px] font-semibold text-[#fafafa] shrink-0">{botClockText}</span>
          </div>

          <div className={`px-3 py-1.5 flex items-center justify-between gap-2 border-t-2 ${isPlayerTurn && !gameOver ? activeBorder : 'border-transparent'}`}>
            <div className="min-w-0">
              <div className="text-[10px] text-[#a1a1aa] truncate font-medium">
                Bạn ({playerColor === 'w' ? 'W' : 'B'}) {playerMatAdv > 0 ? `+${playerMatAdv}` : ''}
              </div>
              {queuedPremoveCount > 0 && (
                <button
                  type="button"
                  onClick={onClearPremoves}
                  className="text-[9.5px] text-purple-300 hover:text-purple-200 cursor-pointer"
                >
                  PM ×{queuedPremoveCount} (hủy)
                </button>
              )}
            </div>
            <span className="font-mono-num text-[16px] font-semibold text-[#fafafa] shrink-0">{playerClockText}</span>
          </div>
        </div>

        {/* Unified Single-Viewport Page Slot */}
        <div className="h-[348px] flex flex-col overflow-hidden bg-[#121215]">
          {page === 0 && (
            <div className="flex-1 flex flex-col min-h-0 p-2 gap-2">
              <ShiroCoachBubble
                reaction={reaction}
                facet={facet}
                streamingThought={streamingThought}
                idleText={idleText}
                lang={lang}
                sfxBlip={sfxBlip}
                onToggleSfxBlip={onToggleSfxBlip}
                onInterrupt={onInterrupt}
                onPlayerReaction={onPlayerReaction}
                onTypingChange={onTypingChange}
                interruptSignal={interruptSignal}
                customPortraitUrl={customPortraitUrl}
                onUploadCustomPortrait={onUploadCustomPortrait}
                avatarSize={54}
                compact
                isThinking={isBotThinking}
                dynamicMood={dynamicAvatarMood}
                dynamicReactionClipId={dynamicAvatarReaction}
                avatarContextKey={dynamicAvatarContextKey}
                textSource={textSource}
              />

              <div
                ref={chatScrollRef}
                className="flex-1 min-h-0 overflow-y-auto px-2 py-1.5 rounded-lg bg-[#09090b]/70 border border-[#27272a] space-y-1.5 text-[11.5px]"
                aria-label="Hội thoại nhanh với Shiro"
              >
                {chatMessages.length === 0 ? (
                  <div className="h-full flex items-center justify-center text-[11px] text-[#71717a] text-center px-2">
                    Nhắn tin cho Shiro hoặc đi nước đầu để bắt đầu trò chuyện.
                  </div>
                ) : (
                  chatMessages.slice(-14).map((m) => (
                    <div
                      key={m.id}
                      className={`px-2 py-1 rounded-md leading-snug ${
                        m.sender === 'user'
                          ? 'bg-[#1e1b4b]/70 border border-[#3730a3]/60 text-[#e0e7ff] ml-6'
                          : 'bg-[#18181b] border border-[#27272a] text-[#d4d4d8] mr-4'
                      }`}
                    >
                      <span className="font-semibold text-[9.5px] uppercase tracking-wide text-[#a1a1aa] mr-1.5">
                        {m.sender === 'user' ? 'You' : 'Shiro'}:
                      </span>
                      <span>{stripDialogueTags(m.text)}</span>
                    </div>
                  ))
                )}
              </div>

              {onSendShiroChat && (
                <form onSubmit={submitChat} className="flex items-center gap-1.5 shrink-0">
                  <input
                    type="text"
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    placeholder={lang === 'en' ? 'Chat with Shiro...' : 'Nhắn cho Shiro...'}
                    className="flex-1 h-8 px-2.5 rounded-lg bg-[#09090b] border border-[#27272a] focus:border-[#6366f1] outline-none text-[12px] text-[#fafafa] placeholder:text-[#71717a]"
                  />
                  <button
                    type="submit"
                    aria-label="Gửi tin nhắn"
                    className="w-8 h-8 rounded-lg bg-[#6366f1] hover:bg-[#5457e5] text-white flex items-center justify-center cursor-pointer shrink-0"
                  >
                    <Send className="w-3.5 h-3.5" />
                  </button>
                </form>
              )}
            </div>
          )}

          {page === 1 && (
            <div className="flex-1 flex flex-col min-h-0 p-2 gap-2">
              {/* Compact Fair-Play Strip */}
              {fairPlaySnapshot && (
                <div className="grid grid-cols-2 gap-1.5 shrink-0">
                  {(['player', 'bot'] as const).map((side) => {
                    const st = fairPlaySnapshot[side];
                    const lbl = side === 'player' ? 'Player' : 'Shiro';
                    return (
                      <div key={side} className="rounded-lg bg-[#18181b] border border-[#27272a] px-2 py-1.5 text-[10px]">
                        <div className="flex items-center justify-between font-semibold text-[#fafafa]">
                          <span>{lbl}</span>
                          <span className="font-mono-num text-emerald-300">{st.humanLikenessScore}%</span>
                        </div>
                        <div className="mt-1 h-1 rounded-full bg-[#27272a] overflow-hidden">
                          <div
                            className="h-full bg-[#6366f1] transition-all"
                            style={{ width: `${Math.min(100, Math.max(0, st.irwin.score))}%` }}
                          />
                        </div>
                        <div className="mt-0.5 flex items-center justify-between text-[9px] text-[#a1a1aa]">
                          <span className={st.synergyTriggered ? 'text-[#fca5a5] font-semibold' : ''}>
                            I:{st.irwin.score} · K:{st.kaladin.score}{st.irwinKaladinSynergyScore > 0 ? ` · S:${st.irwinKaladinSynergyScore}` : ''}
                          </span>
                          <span>{st.riskLevel}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {/* 2-Column PGN Move List */}
              <div
                ref={movesScrollRef}
                className="flex-1 min-h-0 overflow-y-auto px-2 py-1.5 rounded-lg bg-[#09090b]/60 border border-[#27272a] text-[12px]"
                aria-label="Biên bản nước đi"
              >
                {pairs.length === 0 ? (
                  <div className="h-full flex items-center justify-center text-[12px] text-[#71717a]">
                    Chưa có nước đi nào
                  </div>
                ) : (
                  <div className="space-y-0.5">
                    {pairs.map((row) => (
                      <div
                        key={row.num}
                        className="grid grid-cols-[2rem_1fr_1fr] items-center px-1.5 py-0.5 rounded hover:bg-[#18181b]"
                      >
                        <span className="font-mono-num text-[11px] text-[#71717a]">{row.num}.</span>
                        <span className="font-mono-num font-medium text-[#fafafa]">{row.white?.san ?? ''}</span>
                        <span className="font-mono-num font-medium text-[#d4d4d8]">{row.black?.san ?? ''}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {page === 2 && (
            <div className="flex-1 overflow-y-auto p-2.5 flex flex-col gap-2 text-[12px]">
              <div className="rounded-lg bg-[#18181b] border border-[#27272a] p-2.5 flex items-center justify-between">
                <span className="text-[#a1a1aa]">Local AI (Ollama)</span>
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-mono-num font-semibold border ${
                    localAiReady
                      ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                      : 'bg-zinc-800 border-zinc-700 text-zinc-400'
                  }`}
                >
                  {localAiReady ? 'READY' : 'OFFLINE BANK'}
                </span>
              </div>

              <div className="rounded-lg bg-[#18181b] border border-[#27272a] p-2.5 space-y-1.5">
                <div className="text-[10.5px] font-semibold text-[#a1a1aa] uppercase tracking-wider">Quick Switches</div>
                <button
                  type="button"
                  onClick={onToggleSfxBlip}
                  className="w-full h-8 px-2.5 rounded-md bg-[#121215] border border-[#27272a] flex items-center justify-between text-[#fafafa] hover:border-[#3f3f46] cursor-pointer"
                >
                  <span>Voice Blips</span>
                  <span className={`font-mono-num text-[10.5px] ${sfxBlip ? 'text-emerald-300' : 'text-[#71717a]'}`}>
                    {sfxBlip ? 'ON' : 'OFF'}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={onToggleHints}
                  className="w-full h-8 px-2.5 rounded-md bg-[#121215] border border-[#27272a] flex items-center justify-between text-[#fafafa] hover:border-[#3f3f46] cursor-pointer"
                >
                  <span>Engine & Intent Arrows</span>
                  <span className={`font-mono-num text-[10.5px] ${showHints ? 'text-[#818cf8]' : 'text-[#71717a]'}`}>
                    {showHints ? 'ON' : 'OFF'}
                  </span>
                </button>
              </div>

              {onOpenHubTab && (
                <div className="rounded-lg bg-[#18181b] border border-[#27272a] p-2.5 space-y-1.5">
                  <div className="text-[10.5px] font-semibold text-[#a1a1aa] uppercase tracking-wider">Full Panels</div>
                  <div className="grid grid-cols-3 gap-1.5">
                    <button
                      type="button"
                      onClick={() => onOpenHubTab('overlay')}
                      className="h-8 rounded-md bg-[#121215] border border-[#27272a] text-[11px] font-medium text-[#fafafa] hover:border-[#6366f1]/60 cursor-pointer"
                    >
                      Overlay
                    </button>
                    <button
                      type="button"
                      onClick={() => onOpenHubTab('gate')}
                      className="h-8 rounded-md bg-[#121215] border border-[#27272a] text-[11px] font-medium text-[#fafafa] hover:border-[#6366f1]/60 cursor-pointer"
                    >
                      Gate
                    </button>
                    <button
                      type="button"
                      onClick={() => onOpenHubTab('brain')}
                      className="h-8 rounded-md bg-[#121215] border border-[#27272a] text-[11px] font-medium text-[#fafafa] hover:border-[#6366f1]/60 cursor-pointer"
                    >
                      Brain
                    </button>
                  </div>
                </div>
              )}

              <div className="text-[10.5px] text-[#71717a] px-1">
                Phím tắt: <code className="text-[#a1a1aa]">[</code> / <code className="text-[#a1a1aa]">]</code> lật trang · <code className="text-[#a1a1aa]">Esc</code> hủy premove
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Slim 3-Button Action Footer */}
      <div className="flex flex-col gap-1.5">
        <div className="grid grid-cols-3 gap-1.5">
          <button
            type="button"
            data-testid="action-new-game-btn"
            onClick={onNewGame}
            className="h-9 px-2.5 rounded-lg bg-[#6366f1] hover:bg-[#5457e5] text-[#ffffff] text-[12px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5 shrink-0" />
            <span>Ván mới</span>
          </button>

          <button
            type="button"
            data-testid="action-undo-btn"
            onClick={onUndo}
            disabled={!canUndo}
            className="h-9 px-2.5 rounded-lg bg-[#18181b] hover:bg-[#222227] border border-[#27272a] disabled:opacity-40 text-[#fafafa] text-[12px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            <Undo2 className="w-3.5 h-3.5 shrink-0" />
            <span>Lùi nước</span>
          </button>

          <button
            type="button"
            data-testid="action-hint-btn"
            onClick={onToggleHints}
            aria-pressed={showHints}
            className={`h-9 px-2.5 rounded-lg border text-[12px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors ${
              showHints
                ? 'bg-[#6366f1]/15 border-[#6366f1]/60 text-[#fafafa]'
                : 'bg-[#18181b] hover:bg-[#222227] border-[#27272a] text-[#fafafa]'
            }`}
          >
            <Lightbulb className="w-3.5 h-3.5 shrink-0" />
            <span>Gợi ý</span>
          </button>
        </div>

        {gameOver && dueGrudgeCount > 0 && (
          <button
            type="button"
            data-testid="action-grudge-revenge-btn"
            onClick={onStartGrudgePuzzle}
            className="h-9 px-3 rounded-lg bg-[#18181b] hover:bg-[#222227] border border-[#27272a] text-[#fafafa] text-[12px] font-medium inline-flex items-center justify-center gap-2 cursor-pointer transition-colors"
          >
            <Swords className="w-3.5 h-3.5 text-[#818cf8] shrink-0" />
            <span>Phục thù nước lỗi ({dueGrudgeCount})</span>
          </button>
        )}
      </div>
    </aside>
  );
};
