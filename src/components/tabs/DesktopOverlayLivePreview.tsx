import React, { useMemo, useState } from 'react';
import {
  Check,
  Download,
  Lock,
  Move,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import {
  buildOverlayConfigPatch,
  SHARED_OVERLAY_UI_SPEC,
} from '../../engine/overlayUiSpec';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import type { ShiroCoachReaction } from '../../engine/shiroCoachReactor';
import { ShiroCoachBubble } from '../board/ShiroCoachBubble';
import { ChessBoardView, type BoardArrow } from '../board/ChessBoardView';
import type { Color, PieceSymbol, Square } from 'chess.js';

type PreviewScenario = 'opening' | 'blunder' | 'sweet_trap' | 'mate';

const SCENARIO_PRESETS: Record<
  PreviewScenario,
  { label: string; fen: string; line: string; facet: ShiroFacet; arrows: BoardArrow[] }
> = {
  opening: {
    label: 'Opening',
    fen: 'rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2',
    line: '[wave]Standard start~[/wave] [pause] [accent]f2–f4[/accent] soon?',
    facet: 'TRICKSTER',
    arrows: [
      { from: 'g1', to: 'f3', color: SHARED_OVERLAY_UI_SPEC.arrows.primaryColor },
      { from: 'f2', to: 'f4', color: SHARED_OVERLAY_UI_SPEC.arrows.candidateColor },
    ],
  },
  blunder: {
    label: 'Blunder',
    fen: 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4',
    line: '[shake]Oops![/shake] [pause] [accent]f7[/accent] is screaming right now.',
    facet: 'YANDERE_BERSERK',
    arrows: [
      { from: 'f3', to: 'g5', color: SHARED_OVERLAY_UI_SPEC.arrows.attackColor },
      { from: 'c4', to: 'f7', color: SHARED_OVERLAY_UI_SPEC.arrows.primaryColor },
    ],
  },
  sweet_trap: {
    label: 'Sweet Trap',
    fen: 'rnbqkb1r/ppp2ppp/3p1n2/4N3/4P3/8/PPPP1PPP/RNBQKB1R b KQkq - 0 4',
    line: '[whisper]Go ahead, take the knight...[/whisper] [pause] [wave]See what happens~[/wave]',
    facet: 'SLEEPY_DEREDERE',
    arrows: [
      { from: 'd6', to: 'e5', color: SHARED_OVERLAY_UI_SPEC.arrows.candidateColor },
      { from: 'd1', to: 'h5', color: SHARED_OVERLAY_UI_SPEC.arrows.secondaryColor },
    ],
  },
  mate: {
    label: 'Checkmate',
    fen: 'r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 0 4',
    line: '[glitch]Checkmate.[/glitch] [pause] [slow]Clean and surgical.[/slow]',
    facet: 'COLD_PRODIGY',
    arrows: [
      { from: 'c4', to: 'f7', color: SHARED_OVERLAY_UI_SPEC.arrows.attackColor },
    ],
  },
};

interface DesktopOverlayLivePreviewProps {
  chatLang: 'en' | 'vi';
  autoChatEnabled: boolean;
  sfxBlip: boolean;
  customPortraitUrl?: string | null;
  onToggleSfxBlip?: () => void;
  onExportOverlayConfig?: (patch: ReturnType<typeof buildOverlayConfigPatch>) => void;
  onPlayerMove?: (from: Square, to: Square, promotion?: PieceSymbol) => void;
  orientation?: Color;
}

export const DesktopOverlayLivePreview: React.FC<DesktopOverlayLivePreviewProps> = ({
  chatLang,
  autoChatEnabled,
  sfxBlip,
  customPortraitUrl = null,
  onToggleSfxBlip,
  onExportOverlayConfig,
  orientation = 'w',
}) => {
  const [opacity, setOpacity] = useState<number>(SHARED_OVERLAY_UI_SPEC.layout.overlayDefaultOpacity);
  const [scenario, setScenario] = useState<PreviewScenario>('blunder');
  const [facetOverride, setFacetOverride] = useState<ShiroFacet>('YANDERE_BERSERK');
  const [showArrows, setShowArrows] = useState<boolean>(true);
  const [copiedJson, setCopiedJson] = useState<boolean>(false);

  const currentScenario = SCENARIO_PRESETS[scenario];
  const isYandere = facetOverride === 'YANDERE_BERSERK';

  const previewReaction: ShiroCoachReaction = useMemo(
    () => ({
      trigger: null,
      avatarMood:
        facetOverride === 'YANDERE_BERSERK'
          ? 'yandere'
          : facetOverride === 'COLD_PRODIGY'
            ? 'focused'
            : facetOverride === 'SLEEPY_DEREDERE'
              ? 'sleepy'
              : 'playful',
      badgeSym: scenario === 'blunder' ? '??' : scenario === 'mate' ? '#' : scenario === 'sweet_trap' ? '!' : '',
      badgeLabel: currentScenario.label,
      badgeColor: isYandere ? SHARED_OVERLAY_UI_SPEC.palette.accentDanger : SHARED_OVERLAY_UI_SPEC.palette.accentIndigo,
      bubbleText: currentScenario.line,
      promptTag: scenario,
      shouldCallLlm: false,
      throttled: false,
      isHighImpact: true,
      moveNumber: 4,
      timestampMs: 100 + Object.keys(SCENARIO_PRESETS).indexOf(scenario),
    }),
    [scenario, facetOverride, currentScenario, isYandere]
  );

  const handleSelectScenario = (next: PreviewScenario) => {
    setScenario(next);
    setFacetOverride(SCENARIO_PRESETS[next].facet);
  };

  const configPatch = useMemo(
    () =>
      buildOverlayConfigPatch({
        opacity,
        sketchArrowsEnabled: showArrows,
        chatLanguage: chatLang,
        autoChat: autoChatEnabled,
        sfxBlip,
        facet: facetOverride,
      }),
    [opacity, showArrows, chatLang, autoChatEnabled, sfxBlip, facetOverride]
  );

  const handleExport = () => {
    const jsonText = JSON.stringify(configPatch, null, 2);
    if (onExportOverlayConfig) {
      onExportOverlayConfig(configPatch);
    } else if (typeof navigator !== 'undefined' && navigator.clipboard) {
      void navigator.clipboard.writeText(jsonText);
    }
    try {
      const blob = new Blob([jsonText], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'chess_overlay_config.patch.json';
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      // ignore download errors in headless contexts
    }
    setCopiedJson(true);
    window.setTimeout(() => setCopiedJson(false), 1800);
  };

  return (
    <div
      data-testid="desktop-overlay-live-preview"
      className="w-full max-w-[1280px] mx-auto grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_320px] gap-5"
    >
      {/* LEFT: 1:1 Simulated Windows 11 Desktop Stage with Floating Frameless Shiro Overlay */}
      <div className="rounded-xl border border-[#27272a] bg-[#09090b] overflow-hidden flex flex-col">
        {/* Simulated Windows desktop top caption */}
        <div className="h-9 px-3.5 bg-[#121215] border-b border-[#27272a] flex items-center justify-between text-[11px] text-[#a1a1aa]">
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-[#6366f1]" />
            <span className="font-medium text-[#fafafa]">Windows Desktop · 1:1 Overlay Preview</span>
            <span className="hidden sm:inline text-[#71717a]">
              spec v{SHARED_OVERLAY_UI_SPEC.version}
            </span>
          </div>
          <span className="font-mono-num text-[11px] text-[#71717a]">
            α={Math.round(opacity * 100)}% · r={SHARED_OVERLAY_UI_SPEC.layout.overlayFrameRadiusPx}px
          </span>
        </div>

        {/* Desktop Wallpaper Canvas + Browser Chess Board + Floating Frameless PyQt6 Overlay */}
        <div
          className="relative p-4 sm:p-6 min-h-[540px] flex flex-col lg:flex-row items-center lg:items-start justify-center gap-5"
          style={{
            background:
              'radial-gradient(circle at 18% 20%, rgba(99,102,241,0.12), transparent 45%), #09090b',
          }}
        >
          {/* Underlying Chess Board with 1 Slim Top Bar Overlay + 5px Eval Bar (everything else invisible) */}
          <div className="w-full max-w-[450px] relative">
            {/* Single 40px Slim Dark Zinc Bar above board */}
            <div
              className="mb-1.5 h-10 px-2.5 rounded-[10px] border flex items-center justify-between gap-2 text-[11px]"
              style={{
                backgroundColor: `rgba(9, 9, 11, ${Math.min(1, opacity)})`,
                borderColor: isYandere
                  ? 'rgba(239, 68, 68, 0.55)'
                  : SHARED_OVERLAY_UI_SPEC.palette.borderSubtle,
              }}
            >
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{
                    backgroundColor: isYandere
                      ? SHARED_OVERLAY_UI_SPEC.palette.accentDanger
                      : SHARED_OVERLAY_UI_SPEC.palette.accentIndigo,
                  }}
                />
                <span className="font-mono-num font-semibold text-[#fafafa] bg-[#18181b] border border-[#27272a] rounded px-1.5 py-0.5 shrink-0">
                  {scenario === 'mate' ? '+M1' : scenario === 'blunder' ? '+2.4' : '+0.3'} | 02:58
                </span>
                <span className="text-[#a1a1aa] truncate">
                  {currentScenario.label} · {isYandere ? 'Danger' : 'Balanced'}
                </span>
              </div>
              <div className="flex items-center gap-1 text-[#d4d4d8] shrink-0 text-[11px]">
                <span className="px-1.5 py-0.5 rounded hover:bg-[#18181b]" title="Auto-snap">⌖</span>
                <span className="px-1.5 py-0.5 rounded bg-[#6366f1]/20 border border-[#6366f1]/45 text-[#c7d2fe] font-medium">Chat</span>
                <span className="px-1.5 py-0.5 rounded hover:bg-[#18181b]">◫</span>
                <span className="px-1 py-0.5 text-[#71717a]">×</span>
              </div>
            </div>
            {/* Invisible board frame — only a razor-thin 5px floating eval bar on left */}
            <div className="flex items-stretch gap-1.5">
              <div className="w-[5px] rounded-full bg-[#18181b] overflow-hidden relative shrink-0">
                <div
                  className="absolute bottom-0 left-0 right-0 bg-[#f4f4f5] rounded-full"
                  style={{ height: scenario === 'mate' ? '92%' : scenario === 'blunder' ? '68%' : '52%' }}
                />
                <div className="absolute top-1/2 left-0 right-0 h-[1.5px] bg-[#6366f1]" />
              </div>
              <div className="flex-1 min-w-0">
                <ChessBoardView
                  fen={currentScenario.fen}
                  orientation={orientation}
                  playerColor={orientation}
                  isPlayerTurn={false}
                  isThinking={false}
                  lastMove={null}
                  lastMoveBadge={null}
                  evalWhite={scenario === 'mate' ? 10 : scenario === 'blunder' ? 2.4 : 0.3}
                  mate={scenario === 'mate' ? 0 : null}
                  arrows={showArrows ? currentScenario.arrows : []}
                  circles={[]}
                  hangingSquares={[]}
                  onPlayerMove={() => {}}
                />
              </div>
            </div>
          </div>

          {/* Floating Frameless PyQt6 Shiro Panel: [52px Icon Rail] | [Merged Mode Strip + Katana Chat Card] */}
          <div
            data-testid="live-preview-floating-hud"
            className="shiro-glass-surface w-full shrink-0 border flex overflow-hidden shadow-[0_20px_60px_rgba(0,0,0,0.65)]"
            style={{
              maxWidth: `${Math.max(380, SHARED_OVERLAY_UI_SPEC.layout.overlayDrawerWidthPx + 52)}px`,
              borderRadius: `${SHARED_OVERLAY_UI_SPEC.layout.overlayFrameRadiusPx}px`,
              backgroundColor: `rgba(9, 9, 11, ${opacity})`,
              borderColor: isYandere
                ? 'rgba(239, 68, 68, 0.55)'
                : SHARED_OVERLAY_UI_SPEC.palette.borderSubtle,
            }}
          >
            {/* Left 52px Icon Rail */}
            <div className="w-[46px] shrink-0 bg-[#121215] border-r border-[#27272a] py-3 flex flex-col items-center justify-between">
              <div className="flex flex-col items-center gap-2">
                <div className="w-7 h-7 rounded-lg bg-[#18181b] border border-[#27272a] flex items-center justify-center">
                  <span
                    className="w-2 h-2 rounded-full"
                    style={{
                      backgroundColor: isYandere
                        ? SHARED_OVERLAY_UI_SPEC.palette.accentDanger
                        : SHARED_OVERLAY_UI_SPEC.palette.accentIndigo,
                    }}
                  />
                </div>
                <div className="w-7 h-7 rounded-lg bg-[#6366f1]/20 border border-[#6366f1]/45 text-[#a5b4fc] flex items-center justify-center text-[12px]">
                  ✦
                </div>
                <div className="w-7 h-7 rounded-lg text-[#71717a] flex items-center justify-center text-[12px]">♟</div>
                <div className="w-7 h-7 rounded-lg text-[#71717a] flex items-center justify-center text-[12px]">◫</div>
                <div className="w-7 h-7 rounded-lg text-[#71717a] flex items-center justify-center text-[12px]">◎</div>
              </div>
              <div className="flex flex-col items-center gap-1.5 text-[#71717a] text-[12px]">
                <span>⤢</span>
                <span>×</span>
              </div>
            </div>

            {/* Right Main Surface: Merged Mode Strip + Hero Shiro Katana Box */}
            <div className="flex-1 min-w-0 p-2.5 space-y-2.5">
              {/* Merged Compact Mode Strip inside Shiro Chat */}
              <div className="rounded-lg bg-[#121215] border border-[#27272a] px-2 py-1.5 flex items-center justify-between gap-1 text-[10px]">
                <div className="flex items-center gap-1 min-w-0 flex-wrap">
                  <span className="px-2 py-0.5 rounded bg-[#6366f1] text-white font-semibold">Sync</span>
                  <span className="px-1.5 py-0.5 rounded bg-[#18181b] border border-[#27272a] text-[#fafafa] truncate">Shiro von Muzio</span>
                  <span className="px-1.5 py-0.5 rounded bg-[#18181b] border border-[#27272a] text-[#a1a1aa]">Auto</span>
                  <span className="px-1.5 py-0.5 rounded bg-[#18181b] border border-[#27272a] text-[#a1a1aa]">Lichess</span>
                </div>
                <span className="font-mono-num text-[9px] text-[#71717a] border border-[#27272a] rounded px-1 py-0.5 shrink-0">
                  ESC·F12
                </span>
              </div>

              {/* Companion Portrait + Katana ZERO Box */}
              <ShiroCoachBubble
                reaction={previewReaction}
                facet={facetOverride}
                idleText={currentScenario.line}
                lang={chatLang}
                sfxBlip={sfxBlip}
                onToggleSfxBlip={onToggleSfxBlip}
                customPortraitUrl={customPortraitUrl}
                avatarSize={SHARED_OVERLAY_UI_SPEC.layout.overlayAvatarSizePx}
                compact
              />

              {/* Compact action footer matching PyQt6 */}
              <div className="grid grid-cols-4 gap-1 text-[10px]">
                <div className="h-7 rounded-md bg-[#18181b] border border-[#27272a] flex items-center justify-center text-[#d4d4d8]">Xoa đầu</div>
                <div className="h-7 rounded-md bg-[#18181b] border border-[#27272a] flex items-center justify-center text-[#d4d4d8]">Chọc quê</div>
                <div className="h-7 rounded-md bg-[#18181b] border border-[#27272a] flex items-center justify-center text-[#d4d4d8]">Xin hòa</div>
                <div className="h-7 rounded-md bg-[#18181b] border border-[#27272a] flex items-center justify-center text-[#a5b4fc]">Grudge</div>
              </div>
              <div className="rounded-lg bg-[#121215] border border-[#27272a] px-2.5 py-1.5 flex items-center justify-between text-[10px] text-[#71717a]">
                <span className="inline-flex items-center gap-1.5">
                  <ShieldCheck className="w-3 h-3 text-[#818cf8]" />
                  Right-click arrows · Log-Normal Clock
                </span>
                <span className="inline-flex items-center gap-1 text-[#a1a1aa]">
                  <Move className="w-3 h-3" />
                  <Lock className="w-2.5 h-2.5" />
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* RIGHT: Live Preview Controls */}
      <div className="rounded-xl border border-[#27272a] bg-[#18181b] p-4 flex flex-col gap-4 h-fit">
        <div className="flex items-center gap-2 text-[13px] font-semibold text-[#fafafa]">
          <SlidersHorizontal className="w-4 h-4 text-[#818cf8]" />
          <span>Overlay Controls</span>
        </div>

        {/* Opacity */}
        <label className="space-y-1.5 block">
          <div className="flex items-center justify-between text-[12px]">
            <span className="text-[#a1a1aa]">Glass Opacity</span>
            <span className="font-mono-num text-[#fafafa]">{Math.round(opacity * 100)}%</span>
          </div>
          <input
            type="range"
            min={SHARED_OVERLAY_UI_SPEC.layout.overlayMinOpacity}
            max={SHARED_OVERLAY_UI_SPEC.layout.overlayMaxOpacity}
            step={0.01}
            value={opacity}
            onChange={(e) => setOpacity(Number(e.target.value))}
            className="w-full accent-[#6366f1]"
          />
        </label>

        {/* Facet switcher */}
        <div className="space-y-1.5">
          <span className="text-[12px] text-[#a1a1aa]">Persona Facet</span>
          <div className="grid grid-cols-2 gap-1.5">
            {(
              [
                ['TRICKSTER', 'Trickster'],
                ['COLD_PRODIGY', 'Prodigy'],
                ['YANDERE_BERSERK', 'Berserk'],
                ['SLEEPY_DEREDERE', 'Deredere'],
              ] as Array<[ShiroFacet, string]>
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setFacetOverride(id)}
                className={`h-8 rounded-lg text-[12px] font-medium border cursor-pointer transition-colors ${
                  facetOverride === id
                    ? id === 'YANDERE_BERSERK'
                      ? 'bg-[#ef4444]/15 border-[#ef4444]/60 text-[#fafafa]'
                      : 'bg-[#6366f1]/15 border-[#6366f1]/60 text-[#fafafa]'
                    : 'bg-[#121215] border-[#27272a] text-[#a1a1aa] hover:text-[#fafafa]'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Scenario tester */}
        <div className="space-y-1.5">
          <span className="text-[12px] text-[#a1a1aa] inline-flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-[#818cf8]" />
            Test Scenario
          </span>
          <div className="grid grid-cols-2 gap-1.5">
            {(Object.keys(SCENARIO_PRESETS) as PreviewScenario[]).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => handleSelectScenario(k)}
                className={`h-8 rounded-lg text-[12px] font-medium border cursor-pointer transition-colors ${
                  scenario === k
                    ? 'bg-[#27272a] border-[#3f3f46] text-[#fafafa]'
                    : 'bg-[#121215] border-[#27272a] text-[#a1a1aa] hover:text-[#fafafa]'
                }`}
              >
                {SCENARIO_PRESETS[k].label}
              </button>
            ))}
          </div>
        </div>

        {/* Intent arrows toggle */}
        <div className="flex items-center justify-between py-2 border-y border-[#27272a] text-[12.5px]">
          <span className="text-[#fafafa]">Intent Arrows</span>
          <button
            type="button"
            onClick={() => setShowArrows((v) => !v)}
            className={`px-3 h-7 rounded-md text-[11.5px] font-medium border cursor-pointer ${
              showArrows
                ? 'bg-[#6366f1]/20 border-[#6366f1]/60 text-[#fafafa]'
                : 'bg-[#121215] border-[#27272a] text-[#a1a1aa]'
            }`}
          >
            {showArrows ? 'ON' : 'OFF'}
          </button>
        </div>

        {/* Export config JSON */}
        <button
          type="button"
          data-testid="export-overlay-config-btn"
          onClick={handleExport}
          className="h-9 px-3 rounded-lg bg-[#6366f1] hover:bg-[#5457e5] text-white text-[12.5px] font-medium inline-flex items-center justify-center gap-2 cursor-pointer transition-colors"
        >
          {copiedJson ? <Check className="w-3.5 h-3.5" /> : <Download className="w-3.5 h-3.5" />}
          <span>{copiedJson ? 'Exported config' : 'Export overlay config'}</span>
        </button>

        <pre className="rounded-lg bg-[#09090b] border border-[#27272a] p-2.5 text-[10.5px] font-mono-num text-[#a1a1aa] overflow-x-auto leading-relaxed">
          {JSON.stringify(configPatch, null, 2)}
        </pre>
      </div>
    </div>
  );
};
