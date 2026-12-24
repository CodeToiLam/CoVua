import React, { useState } from 'react';
import { Check, Copy, Play, RotateCcw, Home, Sparkles, Zap } from 'lucide-react';
import type { PostGameReviewData } from '../../engine/shiroCoachReactor';
import { ShiroAvatarSvg } from '../board/ShiroCoachBubble';

interface PauseModalProps {
  open: boolean;
  onResume: () => void;
  onRestart: () => void;
  onReturnTitle: () => void;
}

export const PauseModal: React.FC<PauseModalProps> = ({
  open,
  onResume,
  onRestart,
  onReturnTitle,
}) => {
  if (!open) return null;
  return (
    <div
      className="fixed inset-0 z-40 bg-[#07090D]/80 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Tạm dừng ván đấu"
    >
      <div className="w-full max-w-sm rounded-2xl bg-[#131720] border border-[#EDEAE4]/14 p-6 shadow-2xl space-y-5">
        <div>
          <h2 className="font-display text-2xl font-bold text-[#F6F2EA]">Tạm dừng ván đấu</h2>
          <p className="text-xs text-[#A39E93] mt-1">Đồng hồ đã tạm dừng. Nhấn Tiếp tục hoặc Esc để quay lại bàn cờ.</p>
        </div>

        <div className="flex flex-col gap-2.5">
          <button
            type="button"
            onClick={onResume}
            className="w-full inline-flex items-center justify-center gap-2 py-3 px-4 rounded-xl bg-[#C89B54] hover:bg-[#D5AA66] text-[#0B0D11] font-bold text-sm cursor-pointer"
          >
            <Play className="w-4 h-4 fill-current" />
            <span>Tiếp tục chơi</span>
          </button>
          <button
            type="button"
            onClick={onRestart}
            className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-[#1C2230] hover:bg-[#252D3F] border border-[#EDEAE4]/10 text-[#EDEAE4] font-semibold text-sm cursor-pointer"
          >
            <RotateCcw className="w-4 h-4" />
            <span>Đánh lại từ đầu</span>
          </button>
          <button
            type="button"
            onClick={onReturnTitle}
            className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-transparent hover:bg-[#191E2A] text-[#A39E93] hover:text-[#EDEAE4] font-semibold text-sm cursor-pointer"
          >
            <Home className="w-4 h-4" />
            <span>Đóng &amp; về bàn cờ</span>
          </button>
        </div>
      </div>
    </div>
  );
};

interface GameOverModalProps {
  open: boolean;
  titleVi: string;
  subtitleVi: string;
  playerAccuracy: number;
  botAccuracy: number;
  blunderCount: number;
  humiliationScore: number;
  pgn: string;
  miniReview?: PostGameReviewData | null;
  dueGrudgeCount?: number;
  onStartGrudgePuzzle?: () => void;
  onPlayAgain: () => void;
  onReturnTitle: () => void;
}

export const GameOverModal: React.FC<GameOverModalProps> = ({
  open,
  titleVi,
  subtitleVi,
  playerAccuracy,
  botAccuracy,
  blunderCount,
  humiliationScore,
  pgn,
  miniReview,
  dueGrudgeCount = 0,
  onStartGrudgePuzzle,
  onPlayAgain,
  onReturnTitle,
}) => {
  const [copied, setCopied] = useState(false);

  if (!open) return null;

  const handleCopyPgn = async () => {
    try {
      await navigator.clipboard.writeText(pgn);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-40 bg-[#07090D]/82 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Kết thúc ván đấu"
    >
      <div className="w-full max-w-md rounded-2xl bg-[#131720] border border-[#EDEAE4]/14 p-6 shadow-2xl space-y-5">
        <div>
          <h2 className="font-display text-3xl font-bold text-[#F6F2EA]">{titleVi}</h2>
          <p className="text-sm text-[#A39E93] mt-1">{subtitleVi}</p>
        </div>

        {/* 3 crisp tabular-nums stat tiles */}
        <div className="grid grid-cols-3 gap-2.5">
          <div className="rounded-xl bg-[#0F1219] border border-[#EDEAE4]/8 p-3">
            <div className="text-[11px] text-[#7D786F]">Độ chính xác</div>
            <div className="font-mono-num text-xl font-bold text-[#F6F2EA] mt-1">{Math.round(playerAccuracy)}%</div>
            <div className="text-[11px] text-[#A39E93] font-mono-num">Bot {Math.round(botAccuracy)}%</div>
          </div>
          <div className="rounded-xl bg-[#0F1219] border border-[#EDEAE4]/8 p-3">
            <div className="text-[11px] text-[#7D786F]">Sai lầm bị bắt</div>
            <div className="font-mono-num text-xl font-bold text-[#FCA5A5] mt-1">{blunderCount}</div>
            <div className="text-[11px] text-[#A39E93]">Lỗi (? / ??)</div>
          </div>
          <div className="rounded-xl bg-[#0F1219] border border-[#EDEAE4]/8 p-3">
            <div className="text-[11px] text-[#7D786F]">Độ sỉ nhục</div>
            <div className="font-mono-num text-xl font-bold text-[#C89B54] mt-1">{humiliationScore}</div>
            <div className="text-[11px] text-[#A39E93]">Trên thang 100</div>
          </div>
        </div>

        {miniReview && (
          <div
            data-testid="post-game-mini-review"
            className="rounded-xl bg-[#0E131D] border border-[#C89B54]/28 p-3.5 space-y-2.5"
          >
            <div className="flex items-center gap-2.5">
              <ShiroAvatarSvg
                mood={miniReview.outcome === 'win' ? 'impressed' : miniReview.outcome === 'loss' ? 'excited' : 'playful'}
                facet={miniReview.facet}
                size={38}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold text-[#F6F2EA] truncate">Shiro Mini Review</span>
                  <span className="text-[10px] font-bold text-[#E6C384] bg-[#241E14] border border-[#C89B54]/40 px-2 py-0.5 rounded-md whitespace-nowrap">
                    {miniReview.ratingBadge}
                  </span>
                </div>
                <div className="text-[10px] text-[#8E99AD] truncate">
                  {miniReview.facet} · {miniReview.lang.toUpperCase()}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-[11px]">
              <div className="rounded-lg bg-[#090D16] border border-[#10B981]/25 px-2.5 py-1.5 min-w-0">
                <div className="inline-flex items-center gap-1 text-[10px] text-[#6EE7B7] font-semibold">
                  <Sparkles className="w-3 h-3 shrink-0" />
                  <span>{miniReview.lang === 'en' ? 'Best Moment' : 'Nước sáng nhất'}</span>
                </div>
                <div className="font-mono-num text-[#F6F2EA] font-bold truncate mt-0.5">
                  {miniReview.bestMoment
                    ? `${miniReview.bestMoment.moveNumber}.${miniReview.bestMoment.san} ${miniReview.bestMoment.sym}`
                    : '—'}
                </div>
              </div>

              <div className="rounded-lg bg-[#090D16] border border-[#F59E0B]/25 px-2.5 py-1.5 min-w-0">
                <div className="inline-flex items-center gap-1 text-[10px] text-[#FCD34D] font-semibold">
                  <Zap className="w-3 h-3 shrink-0" />
                  <span>{miniReview.lang === 'en' ? 'Turning Point' : 'Bước ngoặt'}</span>
                </div>
                <div className="font-mono-num text-[#F6F2EA] font-bold truncate mt-0.5">
                  {miniReview.turningPoint
                    ? `${miniReview.turningPoint.moveNumber}.${miniReview.turningPoint.san} ${miniReview.turningPoint.sym}`
                    : '—'}
                </div>
              </div>
            </div>

            <p className="text-xs leading-relaxed text-[#E2E8F0]">{miniReview.summaryText}</p>
            {onStartGrudgePuzzle && (
              <button
                type="button"
                data-testid="btn-grudge-puzzle"
                onClick={onStartGrudgePuzzle}
                disabled={dueGrudgeCount <= 0}
                className="w-full inline-flex items-center justify-center gap-2 py-2 px-3 rounded-lg bg-[#3B0764]/90 hover:bg-[#581C87] disabled:opacity-45 disabled:cursor-not-allowed border border-[#C084FC]/50 text-[#F3E8FF] font-semibold text-xs cursor-pointer transition-colors"
              >
                <Zap className="w-3.5 h-3.5 text-[#E879F9]" />
                <span>
                  {dueGrudgeCount > 0
                    ? `Sửa sai cùng Shiro (Grudge Puzzle · ${dueGrudgeCount})`
                    : 'Sửa sai cùng Shiro (Grudge Puzzle · 0 bài đến hạn)'}
                </span>
              </button>
            )}
          </div>
        )}

        <div className="flex flex-col gap-2.5">
          <button
            type="button"
            data-start="true"
            onClick={onPlayAgain}
            className="w-full inline-flex items-center justify-center gap-2 py-3 px-4 rounded-xl bg-[#C89B54] hover:bg-[#D5AA66] text-[#0B0D11] font-bold text-sm cursor-pointer"
          >
            <RotateCcw className="w-4 h-4" />
            <span>Chơi ván mới</span>
          </button>

          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={handleCopyPgn}
              className="inline-flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl bg-[#1C2230] hover:bg-[#252D3F] border border-[#EDEAE4]/10 text-[#EDEAE4] font-semibold text-xs cursor-pointer"
            >
              {copied ? <Check className="w-3.5 h-3.5 text-[#10B981]" /> : <Copy className="w-3.5 h-3.5 text-[#C89B54]" />}
              <span>{copied ? 'Đã chép PGN' : 'Sao chép PGN'}</span>
            </button>

            <button
              type="button"
              onClick={onReturnTitle}
              className="inline-flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl bg-[#1C2230] hover:bg-[#252D3F] border border-[#EDEAE4]/10 text-[#A39E93] hover:text-[#EDEAE4] font-semibold text-xs cursor-pointer"
            >
              <Home className="w-3.5 h-3.5" />
              <span>Về bàn cờ</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
