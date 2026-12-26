import React, { useMemo } from 'react';
import {
  Brain,
  Code2,
  Heart,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Trash2,
  Zap,
} from 'lucide-react';
import type { MatchFairPlaySnapshot, SideFairPlayReport } from '../../engine/fairPlayMonitor';
import {
  BrainSoulPersistedState,
  GambitBranchKey,
  PlayerReactionAction,
  WeaknessMotif,
  ebbinghausRetention,
  formatMotifLabelVi,
  formatPhaseLabelVi,
  formatWeaknessMotifVi,
  getCuteMoodDisplay,
} from '../../engine/brainSoulArm';
import {
  LIQUID_LABELS_VI,
  MOTOR_LABELS_VI,
  NeuralReadout,
  SENSORY_LABELS_VI,
} from '../../engine/shiroNeuralCore';
import { FacetState } from '../../engine/shiroFacetsPlan';
import {
  getOrCreateRelationship,
  getTopMemories,
  RelationalMemoryStore,
  resolveRelationshipTier,
  SIGNATURE_GAMBIT_LABELS,
  SIGNATURE_GAMBITS,
} from '../../engine/shiroRelationalMemory';
import type { PostGameReviewData } from '../../engine/shiroCoachReactor';
import { AdaptiveMemoryData, formatAdaptiveDashboardText } from '../../engine/sigmaDriftCursor';
import {
  HumanLikenessAudit,
  MAIA_BASE_TEMP,
  MAIA_TOP_P,
  runHumanLikenessBenchmarkV48,
} from '../../engine/humanMimicry';
import { ShiroAvatarSvg } from '../board/ShiroCoachBubble';

interface BrainSuitePanelProps {
  brainSoulState: BrainSoulPersistedState;
  activeOpeningLine?: string | null;
  facetState: FacetState;
  neuralReadout: NeuralReadout;
  neuralSleepNote?: string;
  adaptiveMemory: AdaptiveMemoryData;
  postGameMiniReview: PostGameReviewData | null;
  gameStats: { playerAccuracy: number; botAccuracy: number; blunderCount: number };
  moveCount: number;
  audit: HumanLikenessAudit;
  shiroAgencyEnabled: boolean;
  lastAgencyNote: string;
  onToggleShiroAgency: () => void;
  onPlayerReaction: (action: PlayerReactionAction) => void;
  onResetNeuralCore: () => void;
  relationalStore: RelationalMemoryStore;
  onResetBond: () => void;
  onRefreshAll: () => void;
  onClearAllMemory: () => void;
  onOpenLocalExport: () => void;
  fairPlaySnapshot?: MatchFairPlaySnapshot | null;
  fairPlayCohortLabel?: string;
}

export const BrainSuitePanel: React.FC<BrainSuitePanelProps> = ({
  brainSoulState,
  activeOpeningLine,
  facetState,
  neuralReadout,
  neuralSleepNote = '',
  adaptiveMemory,
  postGameMiniReview,
  gameStats,
  moveCount,
  audit,
  shiroAgencyEnabled,
  lastAgencyNote,
  onToggleShiroAgency,
  onPlayerReaction,
  onResetNeuralCore,
  relationalStore,
  onResetBond,
  onRefreshAll,
  onClearAllMemory,
  onOpenLocalExport,
  fairPlaySnapshot = null,
  fairPlayCohortLabel = '',
}) => {
  const moodDisplay = getCuteMoodDisplay(brainSoulState.soul, {
    isGambitHunt: Boolean(activeOpeningLine?.toLowerCase().includes('gambit')),
  });

  const memoryDashboardText = useMemo(
    () => formatAdaptiveDashboardText(adaptiveMemory),
    [adaptiveMemory]
  );

  const calibrationBench = useMemo(
    () => runHumanLikenessBenchmarkV48({ numGames: 20, targetElo: 2000, movesPerGame: 20 }),
    []
  );

  const bondRel = useMemo(
    () => getOrCreateRelationship(relationalStore, relationalStore.activeOpponentId),
    [relationalStore]
  );
  const bondTier = useMemo(() => resolveRelationshipTier(bondRel), [bondRel]);
  const topMemories = useMemo(
    () => getTopMemories(relationalStore, bondRel.opponentId, 3),
    [relationalStore, bondRel.opponentId]
  );
  const affinityPct = Math.max(0, Math.min(100, (bondRel.affinity + 100) / 2));
  const respectPct = Math.max(0, Math.min(100, bondRel.respect));
  const tierBadgeClass = bondTier.isGrudge
    ? 'bg-[#2A1219] border-[#F43F5E]/55 text-[#FDA4AF]'
    : bondTier.isRivalDere
      ? 'bg-[#27182B] border-[#F472B6]/55 text-[#FBCFE8]'
      : bondTier.tier === 'Worthy Rival'
        ? 'bg-[#10222E] border-[#38BDF8]/45 text-[#7DD3FC]'
        : bondTier.tier === 'Secretly Fond'
          ? 'bg-[#291724] border-[#EC4899]/45 text-[#F9A8D4]'
          : bondTier.tier === 'Toy'
            ? 'bg-[#241B12] border-[#F59E0B]/45 text-[#FDE68A]'
            : 'bg-[#171C26] border-[#EDEAE4]/18 text-[#CBD5E1]';

  const facetBadgeClass =
    facetState.facet === 'COLD_PRODIGY'
      ? 'bg-[#0F172A] border-[#38BDF8]/50 text-[#7DD3FC]'
      : facetState.facet === 'YANDERE_BERSERK'
        ? 'bg-[#2A1219] border-[#F43F5E]/60 text-[#FDA4AF]'
        : facetState.facet === 'SLEEPY_DEREDERE'
          ? 'bg-[#1E1B2E] border-[#A78BFA]/45 text-[#DDD6FE]'
          : 'bg-[#1F1A12] border-[#F59E0B]/45 text-[#FDE68A]';

  return (
    <main
      className="flex-1 w-full max-w-[1200px] mx-auto px-3 sm:px-5 py-4 space-y-4"
      data-testid="brain-suite-panel"
    >
      {/* Compact Header Action Strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-[#131720] border border-[#EDEAE4]/10 px-4 py-3">
        <div className="flex items-center gap-3 min-w-0">
          <Brain className="w-5 h-5 text-[#F472B6] shrink-0" />
          <div className="min-w-0">
            <h1 className="font-display text-lg font-bold text-[#F6F2EA] truncate">
              Shiro Brain, Review &amp; Python Suite
            </h1>
            <p className="text-[11px] text-[#A39E93] font-mono-num">
              Ván #{brainSoulState.currentGameId} · LRU {brainSoulState.mistakes.length}/500 · Turing {audit.overallScore}%
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onRefreshAll}
            className="inline-flex items-center gap-1.5 px-3 h-9 rounded-lg bg-[#1A2233] hover:bg-[#253047] border border-[#EDEAE4]/14 text-xs font-semibold text-[#E2E8F0] cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>Làm mới</span>
          </button>
          <button
            type="button"
            onClick={onClearAllMemory}
            className="inline-flex items-center gap-1.5 px-3 h-9 rounded-lg bg-[#3A141A] hover:bg-[#4E1B23] border border-[#F87171]/45 text-xs font-semibold text-[#FECACA] cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>Dọn bộ nhớ</span>
          </button>
          <button
            type="button"
            data-testid="brain-export-suite-btn"
            onClick={onOpenLocalExport}
            className="inline-flex items-center gap-1.5 px-3.5 h-9 rounded-lg bg-[#C89B54] hover:bg-[#D8AB64] text-[#0B0D11] text-xs font-bold cursor-pointer"
          >
            <Code2 className="w-3.5 h-3.5" />
            <span>Xuất Python Suite</span>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* LEFT: Soul + Facet + 24N LTC/LIF */}
        <section className="lg:col-span-6 space-y-4">
          {/* Soul Psychology Card */}
          <div className="rounded-2xl bg-[#131720] border border-[#F472B6]/22 p-4 space-y-3" data-testid="soul-mood-bars">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span className="text-sm font-bold text-[#FBCFE8] truncate" data-testid="memory-cute-mood-badge">
                  {moodDisplay.labelVi}
                </span>
                <span
                  data-testid="brain-facet-badge"
                  title={`Dynamic Facet · Hysteresis ${facetState.movesHeld}/${facetState.minHoldMoves}`}
                  className={`font-mono-num text-[10px] font-bold px-2 py-0.5 rounded border whitespace-nowrap ${facetBadgeClass}`}
                >
                  {facetState.badgeLabel}
                </span>
              </div>
              <span className="font-mono-num text-xs text-[#E6C384] shrink-0">
                Chuỗi {brainSoulState.soul.winStreak >= 0 ? `+${brainSoulState.soul.winStreak}W` : `${Math.abs(brainSoulState.soul.winStreak)}L`}
              </span>
            </div>

            <div className="text-[11px] text-[#94A3B8]">
              Hysteresis mặt nạ: <strong className="font-mono-num text-[#E2E8F0]">{facetState.movesHeld}/{facetState.minHoldMoves}</strong> nước · Tủ 4 thế: King&apos;s · Morra · Stafford · Budapest
            </div>

            <div className="space-y-2.5 pt-1">
              {[
                { key: 'tilt', label: 'Cay cú / Yandere', val: brainSoulState.soul.tilt, bar: 'bg-[#EF4444]' },
                { key: 'confidence', label: 'Tự tin / Autopilot', val: brainSoulState.soul.confidence, bar: 'bg-[#EC4899]' },
                { key: 'fatigue', label: 'Mệt mỏi', val: brainSoulState.soul.fatigue, bar: 'bg-[#F59E0B]' },
              ].map((item) => (
                <div key={item.key} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-[#CBD5E1] font-medium">{item.label}</span>
                    <span className="font-mono-num text-[#F8FAFC] font-bold">{item.val.toFixed(1)} / 10</span>
                  </div>
                  <div className="h-2 rounded-full bg-[#0B0D11] overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${item.bar}`}
                      style={{ width: `${Math.max(2, Math.min(100, item.val * 10))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>

            <div className="pt-2 border-t border-[#EDEAE4]/8 flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => onPlayerReaction('pat')}
                className="inline-flex items-center gap-1 px-2.5 h-8 rounded-lg bg-[#221824] hover:bg-[#312035] border border-[#F472B6]/40 text-xs font-semibold text-[#FBCFE8] cursor-pointer"
              >
                <span aria-hidden="true">🍬</span>
                <span>Xoa đầu</span>
              </button>
              <button
                type="button"
                onClick={() => onPlayerReaction('tease')}
                className="inline-flex items-center gap-1 px-2.5 h-8 rounded-lg bg-[#26191B] hover:bg-[#3B1E24] border border-[#F87171]/40 text-xs font-semibold text-[#FECACA] cursor-pointer"
              >
                <span aria-hidden="true">😜</span>
                <span>Chọc quê</span>
              </button>
              <button
                type="button"
                onClick={() => onPlayerReaction('offer_draw')}
                className="inline-flex items-center gap-1 px-2.5 h-8 rounded-lg bg-[#172826] hover:bg-[#1E3633] border border-[#10B981]/35 text-xs font-semibold text-[#A7F3D0] cursor-pointer"
              >
                <span aria-hidden="true">🏳️</span>
                <span>Xin hòa</span>
              </button>
              {brainSoulState.lastReactionNote && (
                <span className="text-[11px] text-[#94A3B8] truncate">{brainSoulState.lastReactionNote}</span>
              )}
            </div>
          </div>

          {/* Long-Term Bond & Episodic Memories (Letta/MemGPT Core Memory Blocks) */}
          <div className="rounded-2xl bg-[#131720] border border-[#EC4899]/24 p-4 space-y-3" data-testid="long-term-bond-card">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <Heart className="w-4 h-4 text-[#F472B6] shrink-0" />
                <span className="text-sm font-bold text-[#F6F2EA] truncate">Signature Gambits &amp; Bond</span>
                <span
                  data-testid="bond-tier-badge"
                  className={`font-mono-num text-[10px] font-bold px-2 py-0.5 rounded border whitespace-nowrap ${tierBadgeClass}`}
                >
                  {bondTier.tier}
                  {bondTier.isRivalDere ? ' · Rival-Dere' : bondTier.isGrudge ? ' · Grudge' : ''}
                </span>
              </div>
              <button
                type="button"
                data-testid="reset-bond-btn"
                onClick={onResetBond}
                className="px-2.5 h-7 rounded-lg bg-[#2A141A] hover:bg-[#3B1C24] border border-[#F87171]/40 text-[11px] font-semibold text-[#FECACA] cursor-pointer"
              >
                Reset Bond
              </button>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono-num text-[#94A3B8]">
              <span>
                Opponent: <strong className="text-[#E2E8F0]">{bondRel.opponentId}</strong>
              </span>
              <span>
                {bondRel.gamesPlayed}g ({bondRel.wins}W-{bondRel.losses}L-{bondRel.draws}D) · Streak{' '}
                {bondRel.streak > 0 ? `+${bondRel.streak}` : bondRel.streak}
              </span>
            </div>

            <div className="space-y-2">
              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[#CBD5E1] font-medium">Affinity</span>
                  <span className="font-mono-num font-bold text-[#F9A8D4]" data-testid="bond-affinity-value">
                    {bondRel.affinity >= 0 ? `+${bondRel.affinity.toFixed(0)}` : bondRel.affinity.toFixed(0)} / 100
                  </span>
                </div>
                <div className="relative h-2 rounded-full bg-[#0B0D11] overflow-hidden">
                  <div className="absolute inset-y-0 left-1/2 w-px bg-white/25 z-10" />
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${bondRel.affinity < 0 ? 'bg-[#EF4444]' : 'bg-[#EC4899]'}`}
                    style={{ width: `${Math.max(2, affinityPct)}%` }}
                  />
                </div>
              </div>

              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[#CBD5E1] font-medium">Respect</span>
                  <span className="font-mono-num font-bold text-[#7DD3FC]" data-testid="bond-respect-value">
                    {bondRel.respect.toFixed(0)} / 100
                  </span>
                </div>
                <div className="h-2 rounded-full bg-[#0B0D11] overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-300 bg-[#38BDF8]"
                    style={{ width: `${Math.max(2, respectPct)}%` }}
                  />
                </div>
              </div>
            </div>

            <div className="space-y-1.5 pt-2 border-t border-[#EDEAE4]/8">
              <div className="text-[11px] font-semibold text-[#A39E93]">
                Extracted Habits ({bondRel.knownHabits.length}/3)
              </div>
              {bondRel.knownHabits.length === 0 ? (
                <div className="text-[11px] text-[#64748B]">
                  Play a few games so Shiro learns your favorite opening, queen-trade rate, and blunder phase.
                </div>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {bondRel.knownHabits.slice(0, 3).map((hab) => (
                    <span
                      key={hab}
                      className="text-[10.5px] font-mono-num px-2 py-0.5 rounded bg-[#0D111A] border border-[#EDEAE4]/12 text-[#E2E8F0]"
                    >
                      {hab}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-1.5 pt-2 border-t border-[#EDEAE4]/8">
              <div className="text-[11px] font-semibold text-[#A39E93]">
                4 Signature Gambits (Seen · A/D · W-L)
              </div>
              <div className="grid grid-cols-2 gap-1.5" data-testid="signature-gambits-grid">
                {SIGNATURE_GAMBITS.map((gk) => {
                  const st = bondRel.gambitHistory?.[gk] ?? { seen: 0, accepted: 0, declined: 0, wins: 0, losses: 0, draws: 0 };
                  return (
                    <div
                      key={gk}
                      className="rounded-lg bg-[#0D111A] border border-[#EDEAE4]/8 px-2.5 py-1.5 text-[10.5px]"
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="text-[#F6F2EA] font-semibold truncate">{SIGNATURE_GAMBIT_LABELS[gk]}</span>
                        <span className="font-mono-num text-[#E6C384] shrink-0">{st.seen}g</span>
                      </div>
                      <div className="font-mono-num text-[10px] text-[#94A3B8]">
                        A{st.accepted}/D{st.declined} · {st.wins}W-{st.losses}L
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="space-y-1.5 pt-2 border-t border-[#EDEAE4]/8">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-semibold text-[#A39E93]">Top Episodic Memories</span>
                <span className="font-mono-num text-[#64748B]">{relationalStore.memories.length}/80</span>
              </div>
              {topMemories.length === 0 ? (
                <div className="text-[11px] text-[#64748B]">
                  No memories yet — big swings, promotions, streaks, and rematches are saved automatically.
                </div>
              ) : (
                <div className="space-y-1.5" data-testid="bond-memories-list">
                  {topMemories.map((mem) => (
                    <div
                      key={mem.id}
                      className="rounded-lg bg-[#0D111A] border border-[#EDEAE4]/8 px-2.5 py-1.5 flex items-start justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="text-[11px] text-[#F6F2EA] leading-snug">{mem.summaryEn}</div>
                        <div className="text-[10px] font-mono-num text-[#94A3B8] mt-0.5">
                          {mem.openingTag || mem.eventType}
                        </div>
                      </div>
                      <span className="font-mono-num text-[10px] font-bold text-[#F9A8D4] shrink-0">
                        {mem.salienceScore.toFixed(1)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Compact 24N LTC/LIF Microcircuit */}
          <div className="rounded-2xl bg-[#131720] border border-[#38BDF8]/25 p-4 space-y-3" data-testid="neural-microcircuit-card">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm font-bold text-[#7DD3FC]">Vi mạch 24 Nơ-ron (LTC + LIF)</span>
              <div className="flex items-center gap-2">
                <span
                  data-testid="neural-spike-status"
                  className={`font-mono-num text-[11px] font-bold ${
                    neuralReadout.yandereSpike
                      ? 'text-[#FDA4AF]'
                      : neuralReadout.yandereRefractoryLeft > 0
                        ? 'text-[#FCD34D]'
                        : 'text-[#6EE7B7]'
                  }`}
                >
                  {neuralReadout.yandereSpike
                    ? 'Bùng nổ Yandere'
                    : neuralReadout.yandereRefractoryLeft > 0
                      ? `Kỳ trơ (${neuralReadout.yandereRefractoryLeft}n)`
                      : 'Ổn định'}
                </span>
                <button
                  type="button"
                  data-testid="reset-neural-core-btn"
                  onClick={onResetNeuralCore}
                  className="px-2.5 h-7 rounded-lg bg-[#1A2233] hover:bg-[#253047] border border-[#EDEAE4]/18 text-[11px] font-semibold text-[#E2E8F0] cursor-pointer"
                >
                  Reset
                </button>
              </div>
            </div>

            <div className="space-y-1.5">
              {[
                { key: 'da', label: 'Dopamine', val: neuralReadout.dopamine, color: 'bg-[#EC4899]' },
                { key: 'cort', label: 'Cortisol', val: neuralReadout.cortisol, color: 'bg-[#EF4444]' },
                { key: 'adr', label: 'Adrenaline', val: neuralReadout.adrenaline, color: 'bg-[#06B6D4]' },
              ].map((chem) => {
                const pct = Math.round(Math.max(0, Math.min(1, chem.val)) * 100);
                return (
                  <div key={chem.key} className="flex items-center gap-2.5 text-xs">
                    <span className="w-20 text-[#CBD5E1] font-medium shrink-0">{chem.label}</span>
                    <div className="flex-1 h-2 rounded-full bg-[#0B0D11] overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-300 ${chem.color}`}
                        style={{ width: `${Math.max(2, pct)}%` }}
                      />
                    </div>
                    <span className="w-9 text-right font-mono-num text-[#F8FAFC] font-bold">{pct}%</span>
                  </div>
                );
              })}
            </div>

            <div className="space-y-1.5 pt-2 border-t border-[#EDEAE4]/8">
              <div className="flex items-center justify-between text-[11px] font-mono-num text-[#94A3B8]">
                <span>8 Cảm biến (S) · 12 LTC (L) · 4 LIF (M)</span>
                <span>Bước #{neuralReadout.totalSteps}</span>
              </div>
              <div className="grid grid-cols-8 gap-1.5" data-testid="neural-24-grid">
                {[...neuralReadout.sensory, ...neuralReadout.liquid, ...neuralReadout.motorU]
                  .slice(0, 24)
                  .map((pot, idx) => {
                    const mag = Math.max(0, Math.min(1, Math.abs(pot)));
                    const isSensory = idx < 8;
                    const isLiquid = idx >= 8 && idx < 20;
                    const label = isSensory
                      ? SENSORY_LABELS_VI[idx]
                      : isLiquid
                        ? LIQUID_LABELS_VI[idx - 8]
                        : MOTOR_LABELS_VI[idx - 20];
                    const bgColor = isSensory
                      ? `rgba(56, 189, 248, ${(0.18 + mag * 0.72).toFixed(2)})`
                      : isLiquid
                        ? pot >= 0
                          ? `rgba(236, 72, 153, ${(0.18 + mag * 0.76).toFixed(2)})`
                          : `rgba(239, 68, 68, ${(0.18 + mag * 0.76).toFixed(2)})`
                        : `rgba(251, 191, 36, ${(0.22 + mag * 0.78).toFixed(2)})`;
                    return (
                      <div
                        key={idx}
                        title={`#${idx + 1} ${label}: ${pot.toFixed(2)}`}
                        className="h-6 rounded border border-white/15 flex items-center justify-center text-[9.5px] font-mono-num font-bold text-white/90"
                        style={{ backgroundColor: bgColor }}
                      >
                        {isSensory ? 'S' : isLiquid ? 'L' : 'M'}
                      </div>
                    );
                  })}
              </div>
              {neuralSleepNote && (
                <div className="text-[11px] font-mono-num text-[#6EE7B7] truncate" data-testid="neural-sleep-note">
                  {neuralSleepNote}
                </div>
              )}
            </div>
          </div>
        </section>

        {/* RIGHT: Post-Game Mini Review + Traps + Cognitive Loop + Adaptive Summary */}
        <section className="lg:col-span-6 space-y-4">
          {/* Post-Game Mini Review */}
          <div className="rounded-2xl bg-[#131720] border border-[#C89B54]/28 p-4 space-y-3" data-testid="brain-mini-review">
            <div className="flex items-center gap-3">
              <ShiroAvatarSvg
                mood={
                  postGameMiniReview
                    ? postGameMiniReview.outcome === 'win'
                      ? 'impressed'
                      : postGameMiniReview.outcome === 'loss'
                        ? 'excited'
                        : 'playful'
                    : brainSoulState.soul.tilt >= 6.5 || facetState.facet === 'YANDERE_BERSERK'
                      ? 'yandere'
                      : facetState.facet === 'SLEEPY_DEREDERE'
                        ? 'sleepy'
                        : facetState.facet === 'COLD_PRODIGY'
                          ? 'focused'
                          : 'playful'
                }
                facet={facetState.facet}
                size={46}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-bold text-[#F6F2EA]">Post-Game Mini Review</span>
                  <span className="font-mono-num text-[11px] font-bold text-[#E6C384]">
                    {postGameMiniReview ? postGameMiniReview.ratingBadge : `${moveCount} nửa nước`}
                  </span>
                </div>
                <div className="text-[11px] text-[#A39E93] font-mono-num">
                  Bạn {Math.round(gameStats.playerAccuracy)}% · Bot {Math.round(gameStats.botAccuracy)}% · Lỗi {gameStats.blunderCount}
                </div>
              </div>
            </div>

            {postGameMiniReview ? (
              <div className="space-y-2.5">
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-[#0D111A] border border-[#10B981]/25 px-3 py-2">
                    <div className="inline-flex items-center gap-1 text-[10px] text-[#6EE7B7] font-semibold">
                      <Sparkles className="w-3 h-3" />
                      <span>{postGameMiniReview.lang === 'en' ? 'Best Moment' : 'Nước sáng nhất'}</span>
                    </div>
                    <div className="font-mono-num text-[#F6F2EA] font-bold mt-0.5">
                      {postGameMiniReview.bestMoment
                        ? `${postGameMiniReview.bestMoment.moveNumber}.${postGameMiniReview.bestMoment.san} ${postGameMiniReview.bestMoment.sym}`
                        : '—'}
                    </div>
                  </div>
                  <div className="rounded-lg bg-[#0D111A] border border-[#F59E0B]/25 px-3 py-2">
                    <div className="inline-flex items-center gap-1 text-[10px] text-[#FCD34D] font-semibold">
                      <Zap className="w-3 h-3" />
                      <span>{postGameMiniReview.lang === 'en' ? 'Turning Point' : 'Bước ngoặt'}</span>
                    </div>
                    <div className="font-mono-num text-[#F6F2EA] font-bold mt-0.5">
                      {postGameMiniReview.turningPoint
                        ? `${postGameMiniReview.turningPoint.moveNumber}.${postGameMiniReview.turningPoint.san} ${postGameMiniReview.turningPoint.sym}`
                        : '—'}
                    </div>
                  </div>
                </div>
                <p className="text-xs text-[#E2E8F0] leading-relaxed">{postGameMiniReview.summaryText}</p>
              </div>
            ) : (
              <p className="text-xs text-[#94A3B8] leading-relaxed">
                Hoàn thành ván đấu hiện tại (chiếu hết, hết giờ hoặc đầu hàng) để mở báo cáo Mini Review cùng nước sáng nhất &amp; bước ngoặt.
              </p>
            )}
          </div>

          {/* Cognitive Loop & Agency */}
          <div className="rounded-2xl bg-[#131720] border border-[#EDEAE4]/10 p-4 space-y-3" data-testid="unified-cognitive-loop-card">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-[#E6C384]">Vòng lặp Nhận thức &amp; Gambit</span>
              <span className="font-mono-num text-[#94A3B8]">
                Bắt bài: {brainSoulState.opponentWeaknesses?.recentExploitHits ?? 0}
              </span>
            </div>

            <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] font-mono-num text-[#CBD5E1]">
              {(['fork', 'pin', 'back_rank', 'king_safety', 'time_trouble_blunder'] as WeaknessMotif[]).map((mk) => (
                <span key={mk}>
                  {formatWeaknessMotifVi(mk)}: <strong className="text-[#FDE68A]">{brainSoulState.opponentWeaknesses?.motifs?.[mk] ?? 0}</strong>
                </span>
              ))}
            </div>

            <div className="grid grid-cols-2 gap-2 pt-1 border-t border-[#EDEAE4]/8">
              {(['kings_gambit', 'smith_morra', 'stafford', 'budapest'] as GambitBranchKey[]).map((gk) => {
                const gw = brainSoulState.gambitWeights?.[gk];
                if (!gw) return null;
                return (
                  <div key={gk} className="rounded-lg bg-[#0D111A] border border-[#EDEAE4]/8 px-2.5 py-2 text-[11px]">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[#F6F2EA] font-semibold truncate">{gw.labelVi}</span>
                      <span className={`font-mono-num font-bold shrink-0 ${gw.isPouting ? 'text-[#FCA5A5]' : 'text-[#6EE7B7]'}`}>
                        {gw.weightMult.toFixed(2)}x
                      </span>
                    </div>
                    <div className="font-mono-num text-[10px] text-[#94A3B8]">
                      {gw.wins}W-{gw.draws}D-{gw.losses}L{gw.isPouting ? ' · Dỗi' : ''}
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="flex items-center justify-between gap-2 pt-2 border-t border-[#EDEAE4]/8">
              <span className="text-[11px] text-[#94A3B8] truncate" title={lastAgencyNote}>
                {lastAgencyNote || 'Nước ngang cơ ≤0.15 · Nhịp 0.75–1.45x'}
              </span>
              <button
                type="button"
                data-testid="shiro-agency-toggle"
                onClick={onToggleShiroAgency}
                className={`shrink-0 px-2.5 h-7 rounded-lg border text-[11px] font-mono-num font-bold cursor-pointer ${
                  shiroAgencyEnabled
                    ? 'bg-[#0F2B28] border-[#10B981]/50 text-[#6EE7B7]'
                    : 'bg-[#161B26] border-[#EDEAE4]/15 text-[#94A3B8]'
                }`}
              >
                Gu &amp; Nhịp: {shiroAgencyEnabled ? 'BẬT' : 'TẮT'}
              </button>
            </div>
          </div>

          {/* Human-Likeness Telemetry Card (Calibration v4.8) */}
          <div
            className="rounded-2xl bg-[#131720] border border-[#38BDF8]/25 p-4 space-y-3"
            data-testid="human-likeness-telemetry-card"
          >
            <div className="flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="text-xs font-bold text-[#7DD3FC]">
                  Chỉ số Giống Người (Human-Likeness Telemetry)
                </div>
                <div className="text-[10px] font-mono-num text-[#8E99AD]">
                  Calibration v{calibrationBench.version} · {calibrationBench.numGames} ván · ~{calibrationBench.targetElo} Elo
                </div>
              </div>
              <span className="shrink-0 px-2 py-0.5 rounded-md bg-[#0E2231] border border-[#38BDF8]/35 text-[10px] font-mono-num text-[#BAE6FD]">
                T_base {MAIA_BASE_TEMP.toFixed(2)} · TopP {MAIA_TOP_P.toFixed(2)}
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div className="rounded-xl bg-[#0D111A] border border-[#EDEAE4]/8 p-2.5">
                <div className="text-[10px] text-[#8E99AD]">Top-1 %</div>
                <div className="font-mono-num text-base font-bold text-[#F6F2EA] mt-0.5">
                  {calibrationBench.top1Pct.toFixed(1)}%
                </div>
                <div className="text-[10px] font-mono-num text-[#6EE7B7]">Chuẩn 33–43%</div>
              </div>
              <div className="rounded-xl bg-[#0D111A] border border-[#EDEAE4]/8 p-2.5">
                <div className="text-[10px] text-[#8E99AD]">ACPL trung bình</div>
                <div className="font-mono-num text-base font-bold text-[#F6F2EA] mt-0.5">
                  {calibrationBench.avgAcplPawns.toFixed(2)}
                </div>
                <div className="text-[10px] font-mono-num text-[#6EE7B7]">Chuẩn 0.31–0.46</div>
              </div>
              <div className="rounded-xl bg-[#0D111A] border border-[#EDEAE4]/8 p-2.5">
                <div className="text-[10px] text-[#8E99AD]">Độ lệch phong độ</div>
                <div className="font-mono-num text-base font-bold text-[#F6F2EA] mt-0.5">
                  {calibrationBench.consistencyStd.toFixed(2)}
                </div>
                <div className="text-[10px] font-mono-num text-[#6EE7B7]">Chuẩn 6.0–9.5</div>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between text-[10px] font-mono-num text-[#94A3B8]">
                <span>
                  Top-2: {calibrationBench.top2Pct.toFixed(1)}% · Top-3: {calibrationBench.top3Pct.toFixed(1)}%
                </span>
                <span>
                  S:{calibrationBench.profileCounts.SHARP_FOCUS} · N:{calibrationBench.profileCounts.NORMAL_HUMAN} · L:{calibrationBench.profileCounts.SLOPPY_FATIGUED}
                </span>
              </div>
              <div className="flex items-end gap-0.5 h-8 px-1 py-1 rounded-lg bg-[#0D111A] border border-[#EDEAE4]/8">
                {calibrationBench.gameAccuracies.map((acc, idx) => {
                  const pct = Math.max(12, Math.min(100, ((acc - 60) / 40) * 100));
                  const barColor =
                    acc >= 90 ? 'bg-[#10B981]/80' : acc >= 80 ? 'bg-[#38BDF8]/75' : 'bg-[#F59E0B]/80';
                  return (
                    <div
                      key={idx}
                      title={`Ván #${idx + 1}: ${acc.toFixed(1)}%`}
                      className={`flex-1 rounded-t-[2px] ${barColor}`}
                      style={{ height: `${pct}%` }}
                    />
                  );
                })}
              </div>
            </div>
          </div>

          {/* Real-Time Fair-Play / Anti-Cheat Scoring Engine (Irwin + Kaladin inspired) */}
          {fairPlaySnapshot && (() => {
            const riskStyle = (risk: SideFairPlayReport['riskLevel']) => {
              if (risk === 'HIGH') return 'bg-[#2A1219] border-[#EF4444]/60 text-[#FCA5A5]';
              if (risk === 'ELEVATED') return 'bg-[#2A1D12] border-[#F97316]/55 text-[#FDBA74]';
              if (risk === 'MODERATE') return 'bg-[#242012] border-[#EAB308]/50 text-[#FDE047]';
              if (risk === 'LOW') return 'bg-[#0F261F] border-[#10B981]/45 text-[#6EE7B7]';
              return 'bg-[#171C26] border-[#EDEAE4]/15 text-[#94A3B8]';
            };
            const renderSide = (label: string, rep: SideFairPlayReport) => (
              <div key={rep.side} className="rounded-xl bg-[#0D111A] border border-[#EDEAE4]/8 p-2.5 space-y-2">
                <div className="flex items-center justify-between gap-1.5">
                  <span className="text-[11px] font-bold text-[#F6F2EA] truncate">{label}</span>
                  <span className={`font-mono-num text-[9.5px] font-bold px-1.5 py-0.5 rounded border whitespace-nowrap ${riskStyle(rep.riskLevel)}`}>
                    {rep.riskLevel === 'INSUFFICIENT_DATA' ? `MẪU ${rep.effectiveSamples}` : rep.riskLevel}
                  </span>
                </div>
                <div className="flex items-baseline justify-between font-mono-num">
                  <div>
                    <span className="text-[10px] text-[#8E99AD] mr-1">Giống người</span>
                    <span className="text-sm font-bold text-[#6EE7B7]">{rep.humanLikenessScore}%</span>
                  </div>
                  <div className="text-[10px] text-[#FCA5A5]">
                    Nghi vấn <strong>{rep.suspicionScore}%</strong>
                  </div>
                </div>
                {(rep.decisions?.count > 0 || rep.cohortAdjusted) && (
                  <div className="flex items-center justify-between gap-1 text-[9.5px] font-mono-num text-[#94A3B8]">
                    <span className="truncate">
                      {rep.decisions?.count > 0
                        ? `Dec ${rep.decisions.count} · T1 ${Math.round(rep.decisions.top1Rate * 100)}% · ${rep.decisions.acplCp.toFixed(0)}cp`
                        : 'Dec 0'}
                    </span>
                    {rep.cohortAdjusted && (
                      <span
                        className={`px-1 rounded border whitespace-nowrap ${
                          rep.cohortAdjusted.verdict === 'UNUSUAL'
                            ? 'border-[#EF4444]/40 text-[#FCA5A5]'
                            : rep.cohortAdjusted.verdict === 'WATCH'
                              ? 'border-[#F59E0B]/40 text-[#FDE68A]'
                              : 'border-[#10B981]/35 text-[#6EE7B7]'
                        }`}
                      >
                        u={rep.cohortAdjusted.unusualness.toFixed(2)} {rep.cohortAdjusted.verdict}
                      </span>
                    )}
                  </div>
                )}
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[10px] font-mono-num">
                    <span className="text-[#94A3B8]">Irwin (PV/CPL)</span>
                    <span className="text-[#E2E8F0]">{rep.irwin.score} · T1 {Math.round(rep.irwin.top1Rate * 100)}% · {rep.irwin.acplCp.toFixed(0)}cp</span>
                  </div>
                  <div className="h-1.5 rounded-full bg-[#18181b] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[#6366f1] transition-all duration-300"
                      style={{ width: `${Math.max(2, rep.irwin.score)}%` }}
                    />
                  </div>
                </div>
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[10px] font-mono-num">
                    <span className="text-[#94A3B8]">Kaladin (Nhịp)</span>
                    <span className="text-[#E2E8F0]">{rep.kaladin.score} · CV {rep.kaladin.timeCv.toFixed(2)} · r {rep.kaladin.complexityCorrelation.toFixed(2)}</span>
                  </div>
                  <div className="h-1.5 rounded-full bg-[#18181b] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[#f59e0b] transition-all duration-300"
                      style={{ width: `${Math.max(2, rep.kaladin.score)}%` }}
                    />
                  </div>
                </div>
                <div className="space-y-1" data-testid={`fair-play-synergy-${rep.side}`}>
                  <div className="flex items-center justify-between text-[10px] font-mono-num">
                    <span className={rep.synergyTriggered ? 'text-[#FCA5A5] font-semibold' : 'text-[#94A3B8]'}>
                      Synergy (Crit×Speed)
                    </span>
                    <span className={rep.synergyTriggered ? 'text-[#FCA5A5] font-bold' : 'text-[#94A3B8]'}>
                      {rep.irwinKaladinSynergyScore}{rep.synergyHits > 0 ? ` · ${rep.synergyHits} snipe` : ''}
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-[#18181b] overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${
                        rep.synergyTriggered ? 'bg-[#ef4444]' : 'bg-[#475569]'
                      }`}
                      style={{ width: `${Math.max(rep.irwinKaladinSynergyScore > 0 ? 3 : 0, rep.irwinKaladinSynergyScore)}%` }}
                    />
                  </div>
                </div>
                {rep.flags.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-0.5">
                    {rep.flags.slice(0, 3).map((fl) => (
                      <span
                        key={fl.code}
                        title={fl.detail}
                        className={`text-[9.5px] px-1.5 py-0.5 rounded border ${
                          fl.severity === 'high'
                            ? 'bg-[#2A1219] border-[#EF4444]/40 text-[#FCA5A5]'
                            : 'bg-[#1F1A12] border-[#F59E0B]/35 text-[#FDE68A]'
                        }`}
                      >
                        {fl.label}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
            return (
              <div
                className="rounded-2xl bg-[#131720] border border-[#6366f1]/30 p-4 space-y-3"
                data-testid="fair-play-monitor-card"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <ShieldAlert className="w-4 h-4 text-[#818cf8] shrink-0" />
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-[#E0E7FF] truncate">
                        Fair-Play &amp; Suspicion Engine (Irwin + Kaladin)
                      </div>
                      <div className="text-[10px] font-mono-num text-[#8E99AD] truncate">
                        Match: {fairPlaySnapshot.matchId} · Conf P:{Math.round(fairPlaySnapshot.player.confidence * 100)}% / B:{Math.round(fairPlaySnapshot.bot.confidence * 100)}%{fairPlayCohortLabel ? ` · vs ${fairPlayCohortLabel}` : ''}
                      </div>
                    </div>
                  </div>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {renderSide('Bạn (Player)', fairPlaySnapshot.player)}
                  {renderSide('Shiro (Bot)', fairPlaySnapshot.bot)}
                </div>
              </div>
            );
          })()}

          {/* Ebbinghaus Traps */}
          <div className="rounded-2xl bg-[#131720] border border-[#10B981]/22 p-4 space-y-2.5" data-testid="remembered-traps-list">
            <div className="flex items-center justify-between text-xs">
              <span className="font-bold text-[#6EE7B7]">Bẫy &amp; Bài học đã nhớ (Ebbinghaus)</span>
              <span className="font-mono-num text-[#94A3B8]">{brainSoulState.mistakes.length} mục</span>
            </div>

            {brainSoulState.mistakes.length === 0 ? (
              <div className="text-xs text-[#64748B] py-1">
                Chưa có bẫy EP ≥ 0.08 — tự lưu tối đa 1–2 lỗi đắt nhất mỗi ván.
              </div>
            ) : (
              <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                {brainSoulState.mistakes.slice(0, 6).map((m) => {
                  const retPct = Math.round(ebbinghausRetention(brainSoulState.currentGameId - m.lastSeenGameId, m.stability) * 100);
                  return (
                    <div key={m.fenKey} className="rounded-lg bg-[#0D111A] border border-[#EDEAE4]/8 p-2.5 space-y-1">
                      <div className="flex items-center justify-between text-[11px]">
                        <span className="font-semibold text-[#F6F2EA] truncate">{formatMotifLabelVi(m.motifTag)}</span>
                        <span className="font-mono-num text-[10px] text-[#C89B54] shrink-0">
                          {formatPhaseLabelVi(m.phase)} · EP -{m.epLoss.toFixed(2)}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[11px] font-mono-num">
                        <span className="text-[#FCA5A5]">
                          {m.badMove} <span className="text-[#64748B]">→</span> <span className="text-[#6EE7B7] font-bold">{m.humanFixMove}</span>
                        </span>
                        <span className="text-[#7DD3FC]">Nhớ {retPct}% · x{m.hitCount}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}

            <div className="grid grid-cols-4 gap-1.5 pt-2 border-t border-[#EDEAE4]/8">
              {(['opening', 'middlegame', 'endgame', 'time_trouble'] as const).map((ph) => {
                const pf = brainSoulState.phaseFeedback[ph];
                const rate = pf.plays > 0 ? Math.round((pf.mistakes / pf.plays) * 100) : 0;
                return (
                  <div key={ph} className="rounded-md bg-[#0D111A] px-2 py-1.5">
                    <div className="text-[10px] text-[#8E99AD] truncate">{formatPhaseLabelVi(ph)}</div>
                    <div className="font-mono-num text-[11px] font-bold text-[#E2E8F0]">{rate}%</div>
                  </div>
                );
              })}
            </div>
          </div>

          <pre className="rounded-xl bg-[#070A12] border border-[#10B981]/18 p-3 font-mono-num text-[10px] text-[#A7F3D0] leading-relaxed whitespace-pre-wrap max-h-40 overflow-y-auto">
            {memoryDashboardText}
          </pre>
        </section>
      </div>
    </main>
  );
};
