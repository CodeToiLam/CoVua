import React, { useEffect, useState } from 'react';
import { Chess, Color, PieceSymbol, Square } from 'chess.js';
import { ChessPieceSvg, PhantomCrestSvg } from './ChessPieces';
import { HumiliationLevel } from '../engine/humiliationEngine';
import { PERSONA_ARCHETYPES } from '../engine/humanMimicry';
import { REPERTOIRE_SUMMARY } from '../engine/openingRepertoire';
import { BookOpen, Code2, Flame, Layers, Play, ShieldCheck, Swords, Zap } from 'lucide-react';

export type WorkspaceMode = 'overlay' | 'arena';

interface TitleScreenProps {
  appMode: WorkspaceMode;
  onSelectAppMode: (mode: WorkspaceMode) => void;
  timeControlMins: number;
  onSelectTimeControl: (mins: number) => void;
  selectedArchetype: string;
  onSelectArchetype: (id: string) => void;
  humiliationLevel: HumiliationLevel;
  onSelectHumiliation: (level: HumiliationLevel) => void;
  botElo: number;
  onSelectElo: (elo: number) => void;
  playerColor: Color;
  onSelectPlayerColor: (c: Color) => void;
  onStartGame: () => void;
  onOpenLocalExport: () => void;
}

const SHOWCASE_FEN = 'r1bq1rk1/ppp2ppp/2n2n2/2b1p1N1/2B1P3/2NP4/PPP2PPP/R1BQK2R w KQ - 2 7';

export const TitleScreen: React.FC<TitleScreenProps> = ({
  appMode,
  onSelectAppMode,
  timeControlMins,
  onSelectTimeControl,
  selectedArchetype,
  onSelectArchetype,
  humiliationLevel,
  onSelectHumiliation,
  botElo,
  onSelectElo,
  playerColor,
  onSelectPlayerColor,
  onStartGame,
  onOpenLocalExport,
}) => {
  const [hoverSq, setHoverSq] = useState<Square | null>(null);
  const previewBoard = new Chess(SHOWCASE_FEN).board();

  // Start handshake: Enter or Space immediately enters playing state
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) {
        return;
      }
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        onStartGame();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onStartGame]);

  const intensityOptions: { id: HumiliationLevel; label: string; sub: string }[] = [
    { id: 'subtle', label: 'Mỉa mai nhẹ', sub: 'Châm biếm tinh tế' },
    { id: 'ruthless', label: 'Tàn nhẫn', sub: 'Ép đòn không nương tay' },
    { id: 'humiliate', label: 'Sỉ nhục cực độ', sub: 'Trừng phạt & cà khịa gắt' },
  ];

  const eloSteps = [1500, 1850, 2150, 2350];

  return (
    <div className="min-h-screen w-full bg-[#0B0D11] text-[#EDEAE4] flex flex-col justify-between relative overflow-hidden">
      {/* Subtle ambient depth gradient without neon */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(circle at 26% 48%, rgba(200, 155, 84, 0.08), transparent 52%), radial-gradient(circle at 82% 24%, rgba(185, 28, 28, 0.07), transparent 46%)',
        }}
      />

      {/* Main Asymmetric Split Stage */}
      <main className="relative z-10 flex-1 w-full max-w-[1320px] mx-auto px-6 lg:px-12 py-8 lg:py-10 grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center">
        {/* Left Focal Centerpiece: Interactive Grandmaster Showcase Board */}
        <section className="lg:col-span-6 flex flex-col items-center lg:items-start">
          <div className="relative w-full max-w-[490px] aspect-square rounded-2xl p-3 bg-[#131720] border border-[#EDEAE4]/10 shadow-[0_24px_70px_rgba(0,0,0,0.65)]">
            <div className="relative w-full h-full grid grid-cols-8 grid-rows-8 rounded-lg overflow-hidden border border-[#EDEAE4]/12">
              {previewBoard.map((row, rIdx) =>
                row.map((cell, cIdx) => {
                  const isLight = (rIdx + cIdx) % 2 === 0;
                  const sqName = `${String.fromCharCode(97 + cIdx)}${8 - rIdx}` as Square;
                  const isAttackHighlight = sqName === 'g5' || sqName === 'f7' || sqName === 'c4';
                  const isHovered = hoverSq === sqName;
                  return (
                    <div
                      key={sqName}
                      onMouseEnter={() => setHoverSq(sqName)}
                      onMouseLeave={() => setHoverSq(null)}
                      className="relative flex items-center justify-center transition-transform duration-150"
                      style={{
                        backgroundColor: isLight ? '#E6DEC8' : '#617366',
                        boxShadow: isAttackHighlight
                          ? 'inset 0 0 0 2.5px rgba(220, 38, 38, 0.72)'
                          : isHovered
                            ? 'inset 0 0 0 2px rgba(200, 155, 84, 0.85)'
                            : undefined,
                      }}
                    >
                      {cell && (
                        <div className="w-[84%] h-[84%] transition-transform duration-150" style={{ transform: isHovered ? 'scale(1.08)' : 'scale(1)' }}>
                          <ChessPieceSvg type={cell.type as PieceSymbol} color={cell.color as Color} />
                        </div>
                      )}
                      {sqName === 'f7' && (
                        <span className="absolute top-1 right-1 w-5 h-5 rounded-full bg-[#DC2626] text-white text-[10px] font-bold flex items-center justify-center shadow">
                          !!
                        </span>
                      )}
                    </div>
                  );
                })
              )}

              {/* Subtle SVG tactical attack line over showcase board (Ng5 + Bc4 -> f7) */}
              <svg viewBox="0 0 800 800" className="pointer-events-none absolute inset-0 w-full h-full">
                <defs>
                  <marker id="title-arrow" markerWidth="6" markerHeight="6" refX="3.5" refY="3" orient="auto">
                    <path d="M0,0 L6,3 L0,6 Z" fill="rgba(220,38,38,0.85)" />
                  </marker>
                </defs>
                <line x1="650" y1="350" x2="558" y2="162" stroke="rgba(220,38,38,0.78)" strokeWidth="12" strokeLinecap="round" markerEnd="url(#title-arrow)" />
                <line x1="250" y1="450" x2="538" y2="162" stroke="rgba(200,155,84,0.75)" strokeWidth="10" strokeDasharray="16 12" strokeLinecap="round" />
              </svg>
            </div>

            {/* Clean unboxed board caption */}
            <div className="mt-3 px-1 flex items-center justify-between text-xs text-[#A39E93]">
              <span>Phong cách Cuồng sát · Vienna / Evans Gambit</span>
              <span className="font-mono-num text-[#C89B54]">Thí quân · Săn Vua</span>
            </div>
          </div>
        </section>

        {/* Right Negative-Space Column: Title Lockup & Match Setup */}
        <section className="lg:col-span-6 flex flex-col gap-6 max-w-xl">
          <div className="flex items-center gap-4">
            <PhantomCrestSvg className="w-14 h-14 shrink-0" />
            <div>
              <h1 className="font-display text-4xl sm:text-5xl font-bold tracking-tight text-[#F6F2EA] leading-[1.08]">
                Phantom Chess
              </h1>
              <p className="mt-1.5 text-sm text-[#A39E93]">
                Bot giả lập kỳ thủ thật · Lối đánh Điên cuồng · Vienna / Evans &amp; Dragon / Benko / Marshall
              </p>
            </div>
          </div>

          {/* Setup Surface */}
          <div className="rounded-2xl bg-[#131720] border border-[#EDEAE4]/10 p-5 sm:p-6 flex flex-col gap-4">
            {/* 2-in-1 Workspace Mode Selector */}
            <div>
              <div className="flex items-baseline justify-between mb-2">
                <label className="text-xs font-semibold text-[#D6D0C4]">Giao diện 2 trong 1</label>
                <span className="text-xs text-[#A39E93]">Chuyển đổi bất cứ lúc nào khi đang chơi</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => onSelectAppMode('overlay')}
                  className={`px-3 py-2.5 rounded-xl border text-left transition-colors cursor-pointer ${
                    appMode === 'overlay'
                      ? 'bg-[#102433] border-[#38BDF8]/75 text-[#F0F9FF]'
                      : 'bg-[#0F1219] border-[#EDEAE4]/8 text-[#A39E93] hover:text-[#EDEAE4]'
                  }`}
                >
                  <div className="text-xs font-bold flex items-center gap-1.5">
                    <Layers className="w-3.5 h-3.5 text-[#38BDF8] shrink-0" />
                    <span>Khung Overlay &amp; Auto-Click</span>
                  </div>
                  <div className="text-[11px] opacity-75 mt-0.5 truncate">Bản nâng cấp khung cũ + Bảng 3 tab</div>
                </button>

                <button
                  type="button"
                  onClick={() => onSelectAppMode('arena')}
                  className={`px-3 py-2.5 rounded-xl border text-left transition-colors cursor-pointer ${
                    appMode === 'arena'
                      ? 'bg-[#261418] border-[#C89B54]/75 text-[#F6F2EA]'
                      : 'bg-[#0F1219] border-[#EDEAE4]/8 text-[#A39E93] hover:text-[#EDEAE4]'
                  }`}
                >
                  <div className="text-xs font-bold flex items-center gap-1.5">
                    <Swords className="w-3.5 h-3.5 text-[#C89B54] shrink-0" />
                    <span>Đấu Trường Sỉ Nhục</span>
                  </div>
                  <div className="text-[11px] opacity-75 mt-0.5 truncate">Chat cà khịa + MultiPV + Turing Audit</div>
                </button>
              </div>
            </div>

            {/* Opening Repertoire & Manic Style Summary Strip */}
            <div
              data-testid="repertoire-summary-card"
              className="rounded-xl bg-[#0F1219] border border-[#C89B54]/25 px-3.5 py-2.5 flex flex-col gap-1.5"
            >
              <div className="flex items-center justify-between gap-2 text-[11px] flex-wrap">
                <span className="font-bold text-[#E6C384] inline-flex items-center gap-1.5">
                  <BookOpen className="w-3.5 h-3.5 text-[#C89B54] shrink-0" />
                  <span>Tủ khai cuộc cố định</span>
                </span>
                <div className="flex items-center gap-2.5">
                  <span
                    className="font-semibold text-[#6EE7B7] inline-flex items-center gap-1"
                    data-testid="title-shield-badge"
                  >
                    <ShieldCheck className="w-3 h-3 text-[#10B981] shrink-0" />
                    <span>Khiên ≤15 nước</span>
                  </span>
                  <span className="font-semibold text-[#FCA5A5] inline-flex items-center gap-1">
                    <Flame className="w-3 h-3 text-[#EF4444] shrink-0" />
                    <span>Phong cách Điên cuồng</span>
                  </span>
                </div>
              </div>
              <div className="flex flex-col gap-1 text-[11px] leading-snug">
                <div className="text-[#D6D0C4]">
                  <span className="text-[#F6F2EA] font-semibold">Trắng:</span>{' '}
                  <span className="text-[#E6C384] font-semibold">{REPERTOIRE_SUMMARY.whitePrimary}</span> (chủ đạo) ·{' '}
                  <span>{REPERTOIRE_SUMMARY.whiteSecondary}</span> (phụ)
                </div>
                <div className="text-[#D6D0C4]">
                  <span className="text-[#F6F2EA] font-semibold">Đen:</span>{' '}
                  <span className="text-[#FCA5A5] font-medium">{REPERTOIRE_SUMMARY.blackCore.join(' · ')}</span>{' '}
                  <span className="text-[#8E99AD]">+ ứng biến cố định</span>
                </div>
              </div>
            </div>

            {/* Humiliation Intensity */}
            <div>
              <div className="flex items-baseline justify-between mb-2">
                <label className="text-xs font-semibold text-[#D6D0C4]">Cấp độ sỉ nhục &amp; tàn nhẫn</label>
                <span className="text-xs text-[#A39E93]">Tự đổi sang chế độ Săn mồi khi bạn đi sai</span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {intensityOptions.map((opt) => {
                  const active = humiliationLevel === opt.id;
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => onSelectHumiliation(opt.id)}
                      className={`text-left px-3 py-2.5 rounded-xl border transition-colors cursor-pointer ${
                        active
                          ? opt.id === 'humiliate'
                            ? 'bg-[#2A1417] border-[#DC2626]/70 text-[#FEF2F2]'
                            : 'bg-[#1D222E] border-[#C89B54]/70 text-[#F6F2EA]'
                          : 'bg-[#0F1219] border-[#EDEAE4]/8 text-[#A39E93] hover:text-[#EDEAE4] hover:border-[#EDEAE4]/20'
                      }`}
                    >
                      <div className="text-xs font-semibold whitespace-nowrap">{opt.label}</div>
                      <div className="text-[11px] opacity-75 mt-0.5 truncate">{opt.sub}</div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Opponent Human Persona */}
            <div>
              <div className="flex items-baseline justify-between mb-2">
                <label className="text-xs font-semibold text-[#D6D0C4]">Nhân cách đối thủ giả lập</label>
                <span className="text-xs text-[#A39E93]">Mỗi ván tự biến thiên nhịp đánh</span>
              </div>
              <div className="grid grid-cols-2 gap-2">
                {PERSONA_ARCHETYPES.map((arch) => {
                  const active = selectedArchetype === arch.id;
                  return (
                    <button
                      key={arch.id}
                      type="button"
                      onClick={() => onSelectArchetype(arch.id)}
                      className={`px-3 py-2 rounded-xl border text-left transition-colors cursor-pointer ${
                        active
                          ? 'bg-[#1D222E] border-[#C89B54]/70 text-[#F6F2EA]'
                          : 'bg-[#0F1219] border-[#EDEAE4]/8 text-[#A39E93] hover:text-[#EDEAE4]'
                      }`}
                    >
                      <div className="text-xs font-semibold flex items-center justify-between">
                        <span>{arch.name}</span>
                        <span className="font-mono-num text-[11px] text-[#C89B54]">@{arch.handle}</span>
                      </div>
                      <div className="text-[11px] opacity-75 mt-0.5">{arch.archetypeVi}</div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Time Control Selector (including Bullet 1p Predictive Multi-Premove) */}
            <div>
              <div className="flex items-baseline justify-between mb-1.5 gap-2">
                <label className="text-xs font-semibold text-[#D6D0C4]">Nhịp thời gian</label>
                <span className="text-[11px] text-[#A39E93] truncate">
                  {timeControlMins <= 1
                    ? 'Bullet 1p: Dự đoán chuẩn 1 nước · Cân bằng chống lộ bot'
                    : 'Chọn Bullet 1p để bật dự đoán chuẩn 1 nước'}
                </span>
              </div>
              <div className="grid grid-cols-4 gap-1.5">
                {[
                  { mins: 1, label: '1p Bullet', bullet: true },
                  { mins: 3, label: '3p Blitz', bullet: false },
                  { mins: 5, label: '5p Blitz', bullet: false },
                  { mins: 10, label: '10p Rapid', bullet: false },
                ].map((tc) => {
                  const active = timeControlMins === tc.mins;
                  return (
                    <button
                      key={tc.mins}
                      type="button"
                      data-testid={tc.bullet ? 'tc-bullet-1m-btn' : `tc-${tc.mins}m-btn`}
                      onClick={() => onSelectTimeControl(tc.mins)}
                      className={`py-2 px-2 rounded-lg text-xs font-semibold border transition-colors cursor-pointer inline-flex items-center justify-center gap-1 whitespace-nowrap ${
                        active
                          ? tc.bullet
                            ? 'bg-[#25153A] border-[#A855F7]/80 text-[#F3E8FF]'
                            : 'bg-[#1D222E] border-[#C89B54]/75 text-[#F6F2EA]'
                          : 'bg-[#0F1219] border-[#EDEAE4]/10 text-[#A39E93] hover:text-[#EDEAE4]'
                      }`}
                    >
                      {tc.bullet && <Zap className="w-3 h-3 text-[#C084FC] shrink-0" />}
                      <span>{tc.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* ELO & Side row */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-[#D6D0C4] mb-2">Mức ELO mô phỏng</label>
                <div className="grid grid-cols-4 gap-1.5">
                  {eloSteps.map((e) => (
                    <button
                      key={e}
                      type="button"
                      onClick={() => onSelectElo(e)}
                      className={`py-2 rounded-lg text-xs font-mono-num font-semibold border transition-colors cursor-pointer ${
                        botElo === e
                          ? 'bg-[#C89B54] border-[#C89B54] text-[#0B0D11]'
                          : 'bg-[#0F1219] border-[#EDEAE4]/10 text-[#A39E93] hover:text-[#EDEAE4]'
                      }`}
                    >
                      {e}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-[#D6D0C4] mb-2">Bạn cầm quân</label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => onSelectPlayerColor('w')}
                    className={`py-2 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                      playerColor === 'w'
                        ? 'bg-[#F3EFE6] border-[#F3EFE6] text-[#12151C]'
                        : 'bg-[#0F1219] border-[#EDEAE4]/10 text-[#A39E93] hover:text-[#EDEAE4]'
                    }`}
                  >
                    Trắng (Đi trước)
                  </button>
                  <button
                    type="button"
                    onClick={() => onSelectPlayerColor('b')}
                    className={`py-2 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                      playerColor === 'b'
                        ? 'bg-[#252B39] border-[#C89B54]/70 text-[#F6F2EA]'
                        : 'bg-[#0F1219] border-[#EDEAE4]/10 text-[#A39E93] hover:text-[#EDEAE4]'
                    }`}
                  >
                    Đen (Đi sau)
                  </button>
                </div>
              </div>
            </div>

            {/* Primary & Secondary Actions (<= 2 clean CTAs) */}
            <div className="pt-1 flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
              <button
                type="button"
                data-start="true"
                onClick={onStartGame}
                className="flex-1 inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-[#C89B54] hover:bg-[#D5AA66] text-[#0B0D11] font-bold text-sm transition-colors cursor-pointer whitespace-nowrap"
              >
                <Play className="w-4 h-4 fill-current" />
                <span>Bắt đầu ván đấu</span>
              </button>

              <button
                type="button"
                onClick={onOpenLocalExport}
                className="inline-flex items-center justify-center gap-2 px-4 py-3.5 rounded-xl bg-[#1A202D] hover:bg-[#232B3B] border border-[#EDEAE4]/12 text-[#EDEAE4] font-semibold text-sm transition-colors cursor-pointer whitespace-nowrap"
              >
                <Code2 className="w-4 h-4 text-[#C89B54]" />
                <span>Mã Python Local</span>
              </button>
            </div>
          </div>
        </section>
      </main>

      {/* Single flat, borderless control hint line in bottom safe margin */}
      <footer className="relative z-10 w-full px-6 py-4 text-center text-xs text-[#7D786F]">
        Enter / Space Bắt đầu · Click chọn quân để đi · F Xoay bàn cờ · P Tạm dừng
      </footer>
    </div>
  );
};
