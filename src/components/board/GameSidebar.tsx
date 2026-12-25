import React, { useEffect, useMemo, useRef } from 'react';
import { Lightbulb, RotateCcw, Swords, Undo2 } from 'lucide-react';
import { Color } from 'chess.js';
import type { MoveRecord } from './HumiliationPanel';
import type { ShiroCoachReaction } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import { ShiroCoachBubble } from './ShiroCoachBubble';

interface GameSidebarProps {
  facet: ShiroFacet;
  reaction: ShiroCoachReaction | null;
  streamingThought?: string | null;
  idleText: string;
  lang: 'en' | 'vi';
  sfxBlip: boolean;
  onToggleSfxBlip: () => void;
  onInterrupt: () => void;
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
}

export const GameSidebar: React.FC<GameSidebarProps> = ({
  facet,
  reaction,
  streamingThought,
  idleText,
  lang,
  sfxBlip,
  onToggleSfxBlip,
  onInterrupt,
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
}) => {
  const scrollRef = useRef<HTMLDivElement | null>(null);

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
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [pairs.length]);

  const isYandere = facet === 'YANDERE_BERSERK';
  const activeBorder = isYandere ? 'border-[#ef4444]/60' : 'border-[#6366f1]/70';

  return (
    <aside className="w-full lg:w-[340px] xl:w-[360px] shrink-0 flex flex-col gap-4">
      {/* BLOCK 1: Shiro Companion */}
      <ShiroCoachBubble
        reaction={reaction}
        facet={facet}
        streamingThought={streamingThought}
        idleText={idleText}
        lang={lang}
        sfxBlip={sfxBlip}
        onToggleSfxBlip={onToggleSfxBlip}
        onInterrupt={onInterrupt}
        onTypingChange={onTypingChange}
        interruptSignal={interruptSignal}
        customPortraitUrl={customPortraitUrl}
        onUploadCustomPortrait={onUploadCustomPortrait}
        avatarSize={68}
        isThinking={isBotThinking}
        dynamicMood={dynamicAvatarMood}
        dynamicReactionClipId={dynamicAvatarReaction}
        avatarContextKey={dynamicAvatarContextKey}
      />

      {/* BLOCK 2: Clocks & Move List */}
      <div className="rounded-xl bg-[#18181b] border border-[#27272a] flex flex-col overflow-hidden">
        {/* Compact side-by-side tabular-nums clocks */}
        <div className="grid grid-cols-2 divide-x divide-[#27272a] border-b border-[#27272a]">
          <div
            className={`px-4 py-3 flex flex-col gap-0.5 transition-colors border-t-2 ${
              !isPlayerTurn && !gameOver ? activeBorder : 'border-transparent'
            }`}
          >
            <div className="flex items-center justify-between gap-1 text-[11px] text-[#a1a1aa] truncate">
              <span className="truncate font-medium">
                {botName} · {botElo}
              </span>
              {botMatAdv > 0 && <span className="font-mono-num text-[#fafafa]">+{botMatAdv}</span>}
            </div>
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-mono-num text-xl font-semibold tracking-tight text-[#fafafa]">
                {botClockText}
              </span>
              {isBotThinking && (
                <span className="text-[11px] text-[#a1a1aa] truncate">{thinkingLabel}</span>
              )}
            </div>
          </div>

          <div
            className={`px-4 py-3 flex flex-col gap-0.5 transition-colors border-t-2 ${
              isPlayerTurn && !gameOver ? activeBorder : 'border-transparent'
            }`}
          >
            <div className="flex items-center justify-between gap-1 text-[11px] text-[#a1a1aa] truncate">
              <span className="truncate font-medium">
                Bạn ({playerColor === 'w' ? 'Trắng' : 'Đen'})
              </span>
              {playerMatAdv > 0 && (
                <span className="font-mono-num text-[#fafafa]">+{playerMatAdv}</span>
              )}
            </div>
            <span className="font-mono-num text-xl font-semibold tracking-tight text-[#fafafa]">
              {playerClockText}
            </span>
          </div>
        </div>

        {/* Clean 2-column PGN move list */}
        <div
          ref={scrollRef}
          className="h-[260px] lg:h-[318px] overflow-y-auto px-3 py-2.5 text-[13px] bg-[#121215]"
          aria-label="Biên bản nước đi"
        >
          {pairs.length === 0 ? (
            <div className="h-full flex items-center justify-center text-[13px] text-[#71717a]">
              Chưa có nước đi nào
            </div>
          ) : (
            <div className="space-y-0.5">
              {pairs.map((row) => (
                <div
                  key={row.num}
                  className="grid grid-cols-[2.2rem_1fr_1fr] items-center px-2 py-1 rounded-md hover:bg-[#18181b]"
                >
                  <span className="font-mono-num text-[12px] text-[#71717a]">{row.num}.</span>
                  <span className="font-mono-num font-medium text-[#fafafa]">
                    {row.white?.san ?? ''}
                  </span>
                  <span className="font-mono-num font-medium text-[#d4d4d8]">
                    {row.black?.san ?? ''}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* BLOCK 3: Minimal Action Bar (3 buttons + Grudge Revenge only when Game Over) */}
      <div className="flex flex-col gap-2">
        <div className="grid grid-cols-3 gap-2">
          <button
            type="button"
            data-testid="action-new-game-btn"
            onClick={onNewGame}
            className="h-10 px-3 rounded-lg bg-[#6366f1] hover:bg-[#5457e5] text-[#ffffff] text-[13px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5 shrink-0" />
            <span>Ván mới</span>
          </button>

          <button
            type="button"
            data-testid="action-undo-btn"
            onClick={onUndo}
            disabled={!canUndo}
            className="h-10 px-3 rounded-lg bg-[#18181b] hover:bg-[#222227] border border-[#27272a] disabled:opacity-40 text-[#fafafa] text-[13px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors"
          >
            <Undo2 className="w-3.5 h-3.5 shrink-0" />
            <span>Lùi nước</span>
          </button>

          <button
            type="button"
            data-testid="action-hint-btn"
            onClick={onToggleHints}
            aria-pressed={showHints}
            className={`h-10 px-3 rounded-lg border text-[13px] font-medium inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors ${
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
            className="h-10 px-4 rounded-lg bg-[#18181b] hover:bg-[#222227] border border-[#27272a] text-[#fafafa] text-[13px] font-medium inline-flex items-center justify-center gap-2 cursor-pointer transition-colors"
          >
            <Swords className="w-3.5 h-3.5 text-[#818cf8] shrink-0" />
            <span>Phục thù nước lỗi ({dueGrudgeCount})</span>
          </button>
        )}
      </div>
    </aside>
  );
};
