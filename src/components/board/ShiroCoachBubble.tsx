import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Volume2, VolumeX } from 'lucide-react';
import type { ShiroAvatarMood, ShiroCoachReaction } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import {
  buildTypewriterTimeline,
  getFacetBlipProfile,
  KatanaTagEffect,
} from '../../engine/shiroDialogueTags';
import { soundFx } from '../../utils/soundFx';

interface ShiroAvatarSvgProps {
  mood: ShiroAvatarMood;
  facet: ShiroFacet;
  size?: number;
}

export const ShiroAvatarSvg: React.FC<ShiroAvatarSvgProps> = ({ mood, facet, size = 44 }) => {
  const accent =
    facet === 'YANDERE_BERSERK' || mood === 'yandere'
      ? '#FB7185'
      : facet === 'COLD_PRODIGY' || mood === 'focused'
        ? '#38BDF8'
        : facet === 'SLEEPY_DEREDERE' || mood === 'sleepy'
          ? '#A78BFA'
          : '#E6C384';

  const bgRing =
    facet === 'YANDERE_BERSERK' || mood === 'yandere'
      ? 'from-[#2A0E1A] to-[#130A10] border-[#FB7185]/60'
      : facet === 'COLD_PRODIGY' || mood === 'focused'
        ? 'from-[#0E1E2E] to-[#0A1019] border-[#38BDF8]/55'
        : facet === 'SLEEPY_DEREDERE' || mood === 'sleepy'
          ? 'from-[#1E1630] to-[#0F0C18] border-[#A78BFA]/55'
          : 'from-[#241E14] to-[#11151E] border-[#C89B54]/60';

  const renderEyes = () => {
    if (mood === 'shocked') {
      return (
        <>
          <circle cx="17" cy="24" r="3.4" fill="#0B0E16" />
          <circle cx="27" cy="24" r="3.4" fill="#0B0E16" />
          <circle cx="18" cy="22.8" r="1.2" fill="#FFFFFF" />
          <circle cx="28" cy="22.8" r="1.2" fill="#FFFFFF" />
          <path d="M13 19.5 L19 18" stroke="#475569" strokeWidth="1.4" strokeLinecap="round" />
          <path d="M31 19.5 L25 18" stroke="#475569" strokeWidth="1.4" strokeLinecap="round" />
        </>
      );
    }
    if (mood === 'impressed' || mood === 'excited') {
      return (
        <>
          <circle cx="17" cy="24.2" r="2.8" fill={accent} />
          <circle cx="27" cy="24.2" r="2.8" fill={accent} />
          <circle cx="17" cy="24.2" r="1.2" fill="#FFFFFF" />
          <circle cx="27" cy="24.2" r="1.2" fill="#FFFFFF" />
          <circle cx="14.5" cy="28" r="1.7" fill="#FDA4AF" opacity="0.55" />
          <circle cx="29.5" cy="28" r="1.7" fill="#FDA4AF" opacity="0.55" />
        </>
      );
    }
    if (mood === 'sleepy') {
      return (
        <>
          <path d="M14 24.5 Q17 26.2 20 24.5" fill="none" stroke="#334155" strokeWidth="1.9" strokeLinecap="round" />
          <path d="M24 24.5 Q27 26.2 30 24.5" fill="none" stroke="#334155" strokeWidth="1.9" strokeLinecap="round" />
          <text x="31" y="15" fontSize="6.5" fill={accent} fontWeight="700">
            z
          </text>
        </>
      );
    }
    if (mood === 'yandere') {
      return (
        <>
          <ellipse cx="17" cy="24.2" rx="2.7" ry="3.1" fill="#E11D48" />
          <ellipse cx="27" cy="24.2" rx="2.7" ry="3.1" fill="#E11D48" />
          <circle cx="17" cy="24.2" r="1.1" fill="#0B0E16" />
          <circle cx="27" cy="24.2" r="1.1" fill="#0B0E16" />
          <circle cx="18" cy="23.1" r="0.8" fill="#FECDD3" />
          <circle cx="28" cy="23.1" r="0.8" fill="#FECDD3" />
        </>
      );
    }
    if (mood === 'focused') {
      return (
        <>
          <rect x="14.4" y="22.8" width="5.2" height="2.6" rx="1.2" fill="#0F172A" />
          <rect x="24.4" y="22.8" width="5.2" height="2.6" rx="1.2" fill="#0F172A" />
          <circle cx="17.8" cy="23.8" r="0.9" fill={accent} />
          <circle cx="27.8" cy="23.8" r="0.9" fill={accent} />
          <path d="M13.5 20.5 L20 21.4" stroke="#475569" strokeWidth="1.4" strokeLinecap="round" />
          <path d="M30.5 20.5 L24 21.4" stroke="#475569" strokeWidth="1.4" strokeLinecap="round" />
        </>
      );
    }
    return (
      <>
        <ellipse cx="17" cy="24.2" rx="2.5" ry="2.9" fill="#1E293B" />
        <ellipse cx="27" cy="24.2" rx="2.5" ry="2.9" fill="#1E293B" />
        <circle cx="17.9" cy="23.1" r="1.0" fill={accent} />
        <circle cx="27.9" cy="23.1" r="1.0" fill={accent} />
        <circle cx="14.6" cy="27.8" r="1.6" fill="#FDA4AF" opacity="0.45" />
        <circle cx="29.4" cy="27.8" r="1.6" fill="#FDA4AF" opacity="0.45" />
      </>
    );
  };

  const renderMouth = () => {
    if (mood === 'shocked') {
      return <ellipse cx="22" cy="30.6" rx="2.2" ry="2.5" fill="#BE123C" opacity="0.85" />;
    }
    if (mood === 'excited' || mood === 'impressed') {
      return <path d="M18.6 29.6 Q22 33.4 25.4 29.6" fill="none" stroke="#334155" strokeWidth="1.7" strokeLinecap="round" />;
    }
    if (mood === 'yandere') {
      return <path d="M18.2 30.2 Q22 33.6 25.8 29.6" fill="none" stroke="#9F1239" strokeWidth="1.8" strokeLinecap="round" />;
    }
    if (mood === 'focused') {
      return <path d="M19.4 30.4 L24.6 30.2" fill="none" stroke="#475569" strokeWidth="1.6" strokeLinecap="round" />;
    }
    if (mood === 'sleepy') {
      return <circle cx="22" cy="30.5" r="1.4" fill="none" stroke="#475569" strokeWidth="1.4" />;
    }
    return <path d="M19 30.1 Q22.5 32.3 25.2 29.6" fill="none" stroke="#334155" strokeWidth="1.7" strokeLinecap="round" />;
  };

  return (
    <div
      data-testid="shiro-coach-avatar"
      data-mood={mood}
      style={{ width: size, height: size }}
      className={`rounded-xl bg-gradient-to-b border shadow-md flex items-center justify-center shrink-0 overflow-hidden ${bgRing}`}
      title={`Kurogane Shiro · ${facet} · ${mood}`}
    >
      <svg viewBox="0 0 44 44" width={size - 2} height={size - 2} aria-hidden="true">
        <path d="M7 39 Q6 12 22 7 Q38 12 37 39 Z" fill="#CBD5E1" />
        <path d="M14 11 L22 14 L15 16 Z" fill={accent} />
        <path d="M30 11 L22 14 L29 16 Z" fill={accent} />
        <circle cx="22" cy="14" r="2.2" fill={accent} stroke="#0B0E16" strokeWidth="0.9" />
        <path d="M11.5 22 Q11.5 34.8 22 35.4 Q32.5 34.8 32.5 22 Q32.5 14.5 22 14.5 Q11.5 14.5 11.5 22 Z" fill="#FFF4EC" />
        <path d="M10.5 22 L15 16.5 L16.5 21.2 L22 15.8 L24.8 20.6 L28.5 16.8 L33.5 22.2 Q32 12 22 11 Q12 12 10.5 22 Z" fill="#E2E8F0" />
        {renderEyes()}
        {renderMouth()}
        <path d="M9.5 21 Q8.5 32 12 38 L14 37 Q11.8 31 12.2 22 Z" fill="#E2E8F0" />
        <path d="M34.5 21 Q35.5 32 32 38 L30 37 Q32.2 31 31.8 22 Z" fill="#E2E8F0" />
      </svg>
    </div>
  );
};

interface ShiroCoachBubbleProps {
  reaction: ShiroCoachReaction | null;
  facet: ShiroFacet;
  streamingThought?: string | null;
  idleText: string;
  lang: 'en' | 'vi';
  sfxBlip?: boolean;
  onToggleSfxBlip?: () => void;
  onInterrupt?: () => void;
  onTypingChange?: (isTyping: boolean) => void;
  interruptSignal?: number;
}

export const ShiroCoachBubble: React.FC<ShiroCoachBubbleProps> = ({
  reaction,
  facet,
  streamingThought,
  idleText,
  lang,
  sfxBlip = false,
  onToggleSfxBlip,
  onInterrupt,
  onTypingChange,
  interruptSignal = 0,
}) => {
  const mood: ShiroAvatarMood =
    reaction?.avatarMood ??
    (facet === 'YANDERE_BERSERK'
      ? 'yandere'
      : facet === 'SLEEPY_DEREDERE'
        ? 'sleepy'
        : facet === 'COLD_PRODIGY'
          ? 'focused'
          : 'playful');

  const bubbleRaw = (streamingThought && streamingThought.trim()) || reaction?.bubbleText || idleText;
  const timeline = useMemo(() => buildTypewriterTimeline(bubbleRaw, 17, 220), [bubbleRaw]);

  const [visibleCount, setVisibleCount] = useState<number>(timeline.length);
  const [cutFlash, setCutFlash] = useState<boolean>(false);
  const timerRef = useRef<number | null>(null);
  const lastRawRef = useRef<string>('');
  const sfxRef = useRef<boolean>(sfxBlip);
  const facetRef = useRef<ShiroFacet>(facet);
  sfxRef.current = sfxBlip;
  facetRef.current = facet;

  useEffect(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    const prevRaw = lastRawRef.current;
    lastRawRef.current = bubbleRaw;

    // For live streaming growth, reveal immediately without restarting from 0
    if (streamingThought && prevRaw && bubbleRaw.startsWith(prevRaw.slice(0, Math.min(8, prevRaw.length)))) {
      setVisibleCount(timeline.length);
      onTypingChange?.(true);
      return;
    }

    if (timeline.length === 0) {
      setVisibleCount(0);
      onTypingChange?.(false);
      return;
    }

    // Initial idle message displays calmly without animating on first load
    if (!prevRaw && !reaction && !streamingThought) {
      setVisibleCount(timeline.length);
      onTypingChange?.(false);
      return;
    }

    let idx = 0;
    setVisibleCount(0);
    onTypingChange?.(true);

    const step = () => {
      idx += 1;
      setVisibleCount(idx);
      const item = timeline[idx - 1];
      if (sfxRef.current && item && item.ch.trim() && idx % 2 === 1) {
        const prof = getFacetBlipProfile(facetRef.current);
        soundFx.playShiroBlip(prof.freqHz, prof.durationMs, prof.wave, prof.jitterHz);
      }
      if (idx < timeline.length) {
        timerRef.current = window.setTimeout(step, item?.delayMs ?? 17);
      } else {
        timerRef.current = null;
        onTypingChange?.(false);
      }
    };

    timerRef.current = window.setTimeout(step, 16);
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
    };
  }, [bubbleRaw, timeline, streamingThought, reaction, onTypingChange]);

  useEffect(() => {
    if (interruptSignal > 0) {
      setCutFlash(true);
      const t = window.setTimeout(() => setCutFlash(false), 360);
      return () => window.clearTimeout(t);
    }
  }, [interruptSignal]);

  const isMidTypewriter = visibleCount < timeline.length || Boolean(streamingThought);

  const handleBubbleClick = () => {
    if (!isMidTypewriter) return;
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setVisibleCount(timeline.length);
    setCutFlash(true);
    window.setTimeout(() => setCutFlash(false), 360);
    onTypingChange?.(false);
    onInterrupt?.();
  };

  // Group visible chars back into spans by effect so CSS shake/wave/glitch stay smooth
  const renderedSpans = useMemo(() => {
    const slice = timeline.slice(0, visibleCount);
    const groups: Array<{ text: string; effect: Exclude<KatanaTagEffect, 'pause'> }> = [];
    for (const item of slice) {
      const last = groups[groups.length - 1];
      if (last && last.effect === item.effect) {
        last.text += item.ch;
      } else {
        groups.push({ text: item.ch, effect: item.effect });
      }
    }
    return groups;
  }, [timeline, visibleCount]);

  return (
    <div
      data-testid="shiro-coach-cluster"
      className="flex items-center gap-2.5 w-full min-w-0"
    >
      <ShiroAvatarSvg mood={mood} facet={facet} size={42} />

      <div className="relative flex-1 min-w-0">
        <span
          aria-hidden="true"
          className="absolute -left-[6px] top-1/2 -translate-y-1/2 w-3 h-3 rotate-45 bg-[#121826] border-l border-b border-[#EDEAE4]/14 rounded-[1px]"
        />
        <div
          data-testid="shiro-coach-bubble"
          onClick={handleBubbleClick}
          role={isMidTypewriter ? 'button' : undefined}
          tabIndex={isMidTypewriter ? 0 : undefined}
          onKeyDown={(e) => {
            if (isMidTypewriter && (e.key === 'Enter' || e.key === ' ')) {
              e.preventDefault();
              handleBubbleClick();
            }
          }}
          title={
            isMidTypewriter
              ? lang === 'en'
                ? 'Click to cut off Shiro'
                : 'Chạm để ngắt lời Shiro'
              : undefined
          }
          className={`relative z-[1] rounded-xl bg-[#121826] border px-3 py-2 flex items-center justify-between gap-2 min-h-[42px] transition-colors ${
            isMidTypewriter
              ? 'cursor-pointer border-[#F472B6]/40 hover:border-[#FB7185]/65'
              : 'border-[#EDEAE4]/14'
          }`}
        >
          <p className="text-[12px] leading-snug text-[#F6F2EA] line-clamp-2 min-w-0 flex-1">
            {renderedSpans.map((g, i) => {
              if (g.effect === 'shake') {
                return (
                  <span key={i} className="shiro-tag-shake">
                    {g.text}
                  </span>
                );
              }
              if (g.effect === 'wave') {
                return (
                  <span key={i} className="shiro-tag-wave">
                    {g.text}
                  </span>
                );
              }
              if (g.effect === 'glitch') {
                return (
                  <span key={i} className="shiro-tag-glitch">
                    {g.text}
                  </span>
                );
              }
              return <React.Fragment key={i}>{g.text}</React.Fragment>;
            })}
            {cutFlash && (
              <span
                data-testid="shiro-interrupt-flash"
                className="ml-1 font-mono-num text-[11px] font-extrabold text-[#FB7185] shiro-interrupt-flash inline-block"
              >
                —!
              </span>
            )}
          </p>

          <div className="flex items-center gap-1.5 shrink-0">
            {reaction?.badgeSym && (
              <div
                data-testid="shiro-move-badge"
                style={{
                  borderColor: `${reaction.badgeColor}88`,
                  backgroundColor: `${reaction.badgeColor}20`,
                  color: reaction.badgeColor,
                }}
                className="shrink-0 inline-flex items-center gap-1 px-2 py-1 rounded-lg border font-mono-num text-[11px] font-extrabold whitespace-nowrap"
                title={lang === 'en' ? `Last move: ${reaction.badgeLabel}` : `Nước vừa đi: ${reaction.badgeLabel}`}
              >
                <span>{reaction.badgeSym}</span>
                <span className="hidden sm:inline font-sans font-bold text-[10px] tracking-wide">
                  {reaction.badgeLabel}
                </span>
              </div>
            )}

            {onToggleSfxBlip && (
              <button
                type="button"
                data-testid="shiro-sfx-blip-toggle"
                onClick={(e) => {
                  e.stopPropagation();
                  onToggleSfxBlip();
                }}
                aria-label={sfxBlip ? 'Mute Shiro voice blips' : 'Enable Shiro voice blips'}
                title={
                  sfxBlip
                    ? lang === 'en'
                      ? 'Voice Blip: ON'
                      : 'Tiếng thoại: BẬT'
                    : lang === 'en'
                      ? 'Voice Blip: OFF'
                      : 'Tiếng thoại: TẮT'
                }
                className={`w-6 h-6 rounded-md border flex items-center justify-center cursor-pointer transition-colors ${
                  sfxBlip
                    ? 'bg-[#291724] border-[#F472B6]/55 text-[#F9A8D4]'
                    : 'bg-[#0D111A] border-[#EDEAE4]/12 text-[#64748B] hover:text-[#CBD5E1]'
                }`}
              >
                {sfxBlip ? <Volume2 className="w-3 h-3" /> : <VolumeX className="w-3 h-3" />}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
