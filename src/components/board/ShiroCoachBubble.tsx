import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Volume2, VolumeX } from 'lucide-react';
import type { ShiroAvatarMood, ShiroCoachReaction } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import {
  buildTypewriterTimeline,
  getFacetBlipProfile,
  KatanaTagEffect,
} from '../../engine/shiroDialogueTags';
import {
  detectFxFromText,
  resolveReactionClipId,
  type ShiroAvatarTextFx,
} from '../../engine/shiroAvatarDirector';
import { ShiroLayeredAvatar } from './ShiroLayeredAvatar';
import { soundFx } from '../../utils/soundFx';

interface ShiroAvatarSvgProps {
  mood: ShiroAvatarMood;
  facet: ShiroFacet;
  size?: number;
  isTalking?: boolean;
  reactionClipId?: string;
  reactionTriggerKey?: number;
  blipPulse?: number;
  textFx?: ShiroAvatarTextFx;
}

export const ShiroAvatarSvg: React.FC<ShiroAvatarSvgProps> = ({
  mood,
  facet,
  size = 52,
  isTalking = false,
  reactionClipId = '',
  reactionTriggerKey = 0,
  blipPulse = 0,
  textFx,
}) => {
  return (
    <ShiroLayeredAvatar
      mood={mood}
      facet={facet}
      size={size}
      isTalking={isTalking}
      reactionClipId={reactionClipId}
      reactionTriggerKey={reactionTriggerKey}
      blipPulse={blipPulse}
      textFx={textFx}
    />
  );
};

export const KatanaRichText: React.FC<{ text: string; className?: string }> = ({ text, className }) => {
  const groups = useMemo(() => {
    const timeline = buildTypewriterTimeline(text, 0, 0);
    const out: Array<{ text: string; effect: Exclude<KatanaTagEffect, 'pause'> }> = [];
    for (const item of timeline) {
      const last = out[out.length - 1];
      if (last && last.effect === item.effect) {
        last.text += item.ch;
      } else {
        out.push({ text: item.ch, effect: item.effect });
      }
    }
    return out;
  }, [text]);

  return (
    <span className={className}>
      {groups.map((g, i) => {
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
    </span>
  );
};

export function getKatanaThemeVars(facet: ShiroFacet, mood?: ShiroAvatarMood): React.CSSProperties {
  if (facet === 'YANDERE_BERSERK' || mood === 'yandere') {
    return {
      ['--katana-accent' as string]: '#FB7185',
      ['--katana-border' as string]: 'rgba(251, 113, 133, 0.72)',
      ['--katana-glow' as string]: 'rgba(244, 63, 94, 0.24)',
    };
  }
  if (facet === 'COLD_PRODIGY' || mood === 'focused') {
    return {
      ['--katana-accent' as string]: '#38BDF8',
      ['--katana-border' as string]: 'rgba(56, 189, 248, 0.68)',
      ['--katana-glow' as string]: 'rgba(14, 165, 233, 0.22)',
    };
  }
  if (facet === 'SLEEPY_DEREDERE' || mood === 'sleepy') {
    return {
      ['--katana-accent' as string]: '#A78BFA',
      ['--katana-border' as string]: 'rgba(167, 139, 250, 0.65)',
      ['--katana-glow' as string]: 'rgba(139, 92, 246, 0.20)',
    };
  }
  return {
    ['--katana-accent' as string]: '#F472B6',
    ['--katana-border' as string]: 'rgba(244, 114, 182, 0.68)',
    ['--katana-glow' as string]: 'rgba(236, 72, 153, 0.20)',
  };
}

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

  const isStreaming = Boolean(streamingThought && streamingThought.trim());
  const bubbleRaw = (streamingThought && streamingThought.trim()) || reaction?.bubbleText || idleText;
  const reactionTs = reaction?.timestampMs ?? 0;
  const hasReaction = Boolean(reaction);
  const timeline = useMemo(() => buildTypewriterTimeline(bubbleRaw, 17, 220), [bubbleRaw]);

  const [visibleCount, setVisibleCount] = useState<number>(timeline.length);
  const [cutFlash, setCutFlash] = useState<boolean>(false);
  const [blipPulse, setBlipPulse] = useState<number>(0);
  const [reactionTriggerKey, setReactionTriggerKey] = useState<number>(0);
  const timerRef = useRef<number | null>(null);
  const blipDecayRef = useRef<number | null>(null);
  const lastRawRef = useRef<string>('');
  const lastReactionTsRef = useRef<number>(0);
  const sfxRef = useRef<boolean>(sfxBlip);
  const facetRef = useRef<ShiroFacet>(facet);
  const onTypingChangeRef = useRef<typeof onTypingChange>(onTypingChange);
  sfxRef.current = sfxBlip;
  facetRef.current = facet;
  onTypingChangeRef.current = onTypingChange;

  const textFx = useMemo(() => detectFxFromText(bubbleRaw), [bubbleRaw]);
  const reactionClipId = useMemo(() => {
    if (!reaction) return '';
    if (mood === 'yandere') return resolveReactionClipId({ eventKind: 'yandere_spike', tilt: 8.5 });
    if (mood === 'shocked') return resolveReactionClipId({ eventKind: 'time_scramble' });
    if (mood === 'excited') return resolveReactionClipId({ eventKind: 'player_blunder' });
    if (mood === 'impressed') return resolveReactionClipId({ eventKind: 'brilliant' });
    return '';
  }, [reaction, mood]);

  useEffect(() => {
    if (reactionTs > 0 && reactionClipId) {
      setReactionTriggerKey((k) => k + 1);
    }
  }, [reactionTs, reactionClipId]);

  useEffect(() => {
    const prevRaw = lastRawRef.current;
    const prevTs = lastReactionTsRef.current;

    // Ignore unrelated parent re-renders (such as 250ms chess clock ticks) when content hasn't changed
    if (prevRaw === bubbleRaw && (!reactionTs || prevTs === reactionTs)) {
      if (!isStreaming && timerRef.current === null) {
        onTypingChangeRef.current?.(false);
      }
      return;
    }

    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }

    lastRawRef.current = bubbleRaw;
    lastReactionTsRef.current = reactionTs;

    // For live streaming growth (or seamless handoff from streamed text to final text), reveal immediately without restarting
    if (
      prevRaw &&
      ((isStreaming && bubbleRaw.startsWith(prevRaw.slice(0, Math.min(8, prevRaw.length)))) ||
        (!isStreaming && prevRaw.startsWith(bubbleRaw.slice(0, Math.min(8, bubbleRaw.length)))))
    ) {
      setVisibleCount(timeline.length);
      onTypingChangeRef.current?.(isStreaming);
      return;
    }

    if (timeline.length === 0) {
      setVisibleCount(0);
      onTypingChangeRef.current?.(false);
      return;
    }

    // Initial idle message displays calmly without animating on first load
    if (!prevRaw && !hasReaction && !isStreaming) {
      setVisibleCount(timeline.length);
      onTypingChangeRef.current?.(false);
      return;
    }

    let idx = 0;
    setVisibleCount(0);
    onTypingChangeRef.current?.(true);

    const step = () => {
      idx += 1;
      setVisibleCount(idx);
      const item = timeline[idx - 1];
      if (item && item.ch.trim()) {
        const pulse = idx % 2 === 1 ? 0.9 : 0.42;
        setBlipPulse(pulse);
        if (blipDecayRef.current !== null) window.clearTimeout(blipDecayRef.current);
        blipDecayRef.current = window.setTimeout(() => setBlipPulse(0), 110);
        if (sfxRef.current && idx % 2 === 1) {
          const prof = getFacetBlipProfile(facetRef.current);
          soundFx.playShiroBlip(prof.freqHz, prof.durationMs, prof.wave, prof.jitterHz);
        }
      }
      if (idx < timeline.length) {
        timerRef.current = window.setTimeout(step, item?.delayMs ?? 17);
      } else {
        timerRef.current = null;
        onTypingChangeRef.current?.(false);
      }
    };

    timerRef.current = window.setTimeout(step, 16);
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      if (blipDecayRef.current !== null) {
        window.clearTimeout(blipDecayRef.current);
        blipDecayRef.current = null;
      }
    };
  }, [bubbleRaw, timeline, isStreaming, hasReaction, reactionTs]);

  useEffect(() => {
    if (interruptSignal > 0) {
      setCutFlash(true);
      const t = window.setTimeout(() => setCutFlash(false), 360);
      return () => window.clearTimeout(t);
    }
  }, [interruptSignal]);

  const isMidTypewriter = visibleCount < timeline.length || isStreaming;

  const handleBubbleClick = () => {
    if (!isMidTypewriter) return;
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setVisibleCount(timeline.length);
    setBlipPulse(0);
    setCutFlash(true);
    window.setTimeout(() => setCutFlash(false), 360);
    onTypingChangeRef.current?.(false);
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

  const themeVars = useMemo(() => getKatanaThemeVars(facet, mood), [facet, mood]);
  const facetTag =
    facet === 'YANDERE_BERSERK'
      ? 'BERSERK'
      : facet === 'COLD_PRODIGY'
        ? 'PRODIGY'
        : facet === 'SLEEPY_DEREDERE'
          ? 'DEREDERE'
          : 'TRICKSTER';

  return (
    <div
      data-testid="shiro-coach-cluster"
      style={themeVars}
      className="flex items-start gap-2.5 w-full min-w-0"
    >
      <ShiroAvatarSvg
        mood={mood}
        facet={facet}
        size={62}
        isTalking={isMidTypewriter}
        reactionClipId={reactionClipId}
        reactionTriggerKey={reactionTriggerKey}
        blipPulse={blipPulse}
        textFx={textFx}
      />

      <div className="relative flex-1 min-w-0">
        <span
          aria-hidden="true"
          style={{ backgroundColor: 'var(--katana-accent)' }}
          className="absolute -left-[6px] top-[24px] w-2.5 h-2.5 rotate-45 shadow-[0_0_8px_var(--katana-accent)] z-[0]"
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
          className={`katana-bubble relative z-[1] pl-3.5 pr-2.5 py-2 flex flex-col gap-1 min-h-[60px] transition-colors ${
            isMidTypewriter ? 'cursor-pointer' : ''
          }`}
        >
          <div className="relative z-[2] flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 min-w-0">
              <span
                style={{ color: 'var(--katana-accent)' }}
                className="font-mono-num text-[9.5px] font-extrabold tracking-[0.14em] uppercase whitespace-nowrap truncate"
              >
                SHIRO · {facetTag}
              </span>
              {isMidTypewriter && (
                <span className="font-mono-num text-[9px] font-bold text-[#FDE68A] opacity-80 whitespace-nowrap hidden sm:inline">
                  [CLICK TO CUT]
                </span>
              )}
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              {reaction?.badgeSym && (
                <div
                  data-testid="shiro-move-badge"
                  style={{
                    borderColor: `${reaction.badgeColor}88`,
                    backgroundColor: `${reaction.badgeColor}20`,
                    color: reaction.badgeColor,
                  }}
                  className="shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded-[3px] border font-mono-num text-[10px] font-extrabold whitespace-nowrap"
                  title={lang === 'en' ? `Last move: ${reaction.badgeLabel}` : `Nước vừa đi: ${reaction.badgeLabel}`}
                >
                  <span>{reaction.badgeSym}</span>
                  <span className="hidden sm:inline font-sans font-bold text-[9.5px] tracking-wide">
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
                  className={`w-5 h-5 rounded-[3px] border flex items-center justify-center cursor-pointer transition-colors ${
                    sfxBlip
                      ? 'bg-[#291724] border-[#F472B6]/65 text-[#F9A8D4]'
                      : 'bg-[#090C14] border-[#EDEAE4]/15 text-[#64748B] hover:text-[#CBD5E1]'
                  }`}
                >
                  {sfxBlip ? <Volume2 className="w-2.5 h-2.5" /> : <VolumeX className="w-2.5 h-2.5" />}
                </button>
              )}
            </div>
          </div>

          <p className="relative z-[2] text-[12.5px] leading-snug text-[#F8F5EF] font-medium min-w-0 break-words">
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
            <span aria-hidden="true" className="katana-caret" />
            {cutFlash && (
              <span
                data-testid="shiro-interrupt-flash"
                className="ml-1 font-mono-num text-[11px] font-extrabold text-[#FB7185] shiro-interrupt-flash inline-block"
              >
                —!
              </span>
            )}
          </p>
        </div>
      </div>
    </div>
  );
};
