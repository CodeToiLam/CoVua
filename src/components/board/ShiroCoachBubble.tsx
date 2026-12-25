import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ImagePlus, Volume2, VolumeX } from 'lucide-react';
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
  isThinking?: boolean;
  speechText?: string;
  reactionClipId?: string;
  reactionTriggerKey?: number;
  blipPulse?: number;
  textFx?: ShiroAvatarTextFx;
  customPortraitUrl?: string | null;
}

export const ShiroAvatarSvg: React.FC<ShiroAvatarSvgProps> = ({
  mood,
  facet,
  size = 64,
  isTalking = false,
  isThinking = false,
  speechText = '',
  reactionClipId = '',
  reactionTriggerKey = 0,
  blipPulse = 0,
  textFx,
  customPortraitUrl,
}) => {
  return (
    <ShiroLayeredAvatar
      mood={mood}
      facet={facet}
      size={size}
      isTalking={isTalking}
      isThinking={isThinking}
      speechText={speechText}
      reactionClipId={reactionClipId}
      reactionTriggerKey={reactionTriggerKey}
      blipPulse={blipPulse}
      textFx={textFx}
      customPortraitUrl={customPortraitUrl}
    />
  );
};

function renderKatanaGroups(
  groups: Array<{ text: string; effect: Exclude<KatanaTagEffect, 'pause'> }>
) {
  let charOffset = 0;
  return groups.map((g, gi) => {
    if (g.effect === 'shake') {
      // Group per word so micro-tremor feels crisp and readable, never jarring letter chaos
      const words = g.text.split(/(\s+)/);
      return (
        <span key={gi} className="inline">
          {words.map((w, wi) => {
            if (!w) return null;
            if (/^\s+$/.test(w)) return <React.Fragment key={wi}>{w}</React.Fragment>;
            const idx = charOffset++;
            return (
              <span
                key={wi}
                className="shiro-tag-shake"
                style={{ animationDelay: `${(idx % 4) * -70}ms` }}
              >
                {w}
              </span>
            );
          })}
        </span>
      );
    }
    if (g.effect === 'wave') {
      const chars = Array.from(g.text);
      return (
        <span key={gi} className="inline">
          {chars.map((ch, ci) => {
            const idx = charOffset++;
            if (ch === ' ') {
              return (
                <span key={ci} className="inline-block w-[0.26em]" aria-hidden="true">
                  {' '}
                </span>
              );
            }
            return (
              <span
                key={ci}
                className="shiro-tag-wave"
                style={{ animationDelay: `${idx * 65}ms` }}
              >
                {ch}
              </span>
            );
          })}
        </span>
      );
    }
    if (g.effect === 'glitch') {
      charOffset += g.text.length;
      return (
        <span key={gi} className="shiro-tag-glitch">
          {g.text}
        </span>
      );
    }
    if (g.effect === 'whisper') {
      charOffset += g.text.length;
      return (
        <span key={gi} className="shiro-tag-whisper">
          {g.text}
        </span>
      );
    }
    if (g.effect === 'accent') {
      charOffset += g.text.length;
      return (
        <span key={gi} className="shiro-tag-accent">
          {g.text}
        </span>
      );
    }
    charOffset += g.text.length;
    return <React.Fragment key={gi}>{g.text}</React.Fragment>;
  });
}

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

  return <span className={className}>{renderKatanaGroups(groups)}</span>;
};

export function getKatanaThemeVars(facet: ShiroFacet, mood?: ShiroAvatarMood): React.CSSProperties {
  const isDanger = facet === 'YANDERE_BERSERK' || mood === 'yandere';
  return {
    ['--accent' as string]: isDanger ? '#ef4444' : '#6366f1',
  };
}

const FACET_LABELS: Record<ShiroFacet, string> = {
  TRICKSTER: 'Trickster',
  COLD_PRODIGY: 'Prodigy',
  YANDERE_BERSERK: 'Berserk',
  SLEEPY_DEREDERE: 'Deredere',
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
  customPortraitUrl?: string | null;
  onUploadCustomPortrait?: (file: File) => void;
  avatarSize?: number;
  compact?: boolean;
  isThinking?: boolean;
  dynamicMood?: string;
  dynamicReactionClipId?: string;
  avatarContextKey?: string;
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
  customPortraitUrl = null,
  onUploadCustomPortrait,
  avatarSize = 68,
  compact = false,
  isThinking = false,
  dynamicMood,
  dynamicReactionClipId,
  avatarContextKey = '',
}) => {
  const mood: string =
    dynamicMood ||
    reaction?.avatarMood ||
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
  const timeline = useMemo(
    () => buildTypewriterTimeline(bubbleRaw, 18, 220, isStreaming),
    [bubbleRaw, isStreaming]
  );

  const [visibleCount, setVisibleCount] = useState<number>(timeline.length);
  const [cutFlash, setCutFlash] = useState<boolean>(false);
  const [blipPulse, setBlipPulse] = useState<number>(0);
  const [reactionTriggerKey, setReactionTriggerKey] = useState<number>(0);
  const timerRef = useRef<number | null>(null);
  const blipDecayRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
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
    if (dynamicReactionClipId) return dynamicReactionClipId;
    if (!reaction) return '';
    if (mood === 'yandere') return resolveReactionClipId({ eventKind: 'yandere_spike', tilt: 8.5 });
    if (mood === 'shocked') return resolveReactionClipId({ eventKind: 'time_scramble' });
    if (mood === 'excited') return resolveReactionClipId({ eventKind: 'player_blunder' });
    if (mood === 'impressed') return resolveReactionClipId({ eventKind: 'brilliant' });
    if (mood === 'teary' || mood === 'sad') return resolveReactionClipId({ eventKind: 'defeat' });
    if (mood === 'smug') return resolveReactionClipId({ eventKind: 'victory' });
    return '';
  }, [dynamicReactionClipId, reaction, mood]);

  useEffect(() => {
    if ((reactionTs > 0 || avatarContextKey) && reactionClipId) {
      setReactionTriggerKey((k) => k + 1);
    }
  }, [reactionTs, avatarContextKey, reactionClipId]);

  useEffect(() => {
    const prevRaw = lastRawRef.current;
    const prevTs = lastReactionTsRef.current;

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
        timerRef.current = window.setTimeout(step, item?.delayMs ?? 18);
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
      const t = window.setTimeout(() => setCutFlash(false), 320);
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
    window.setTimeout(() => setCutFlash(false), 300);
    onTypingChangeRef.current?.(false);
    onInterrupt?.();
  };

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

  const isYandere = facet === 'YANDERE_BERSERK';

  return (
    <div
      data-testid="shiro-coach-cluster"
      style={getKatanaThemeVars(facet, mood as ShiroAvatarMood)}
      className={`rounded-xl bg-[#18181b] border transition-colors ${
        isYandere ? 'border-[#ef4444]/55' : 'border-[#27272a]'
      } ${compact ? 'p-3' : 'p-3.5'}`}
    >
      <div className="flex items-start gap-3 min-w-0">
        <ShiroLayeredAvatar
          mood={mood}
          facet={facet}
          size={avatarSize}
          isTalking={isMidTypewriter}
          isThinking={isThinking}
          speechText={bubbleRaw}
          reactionClipId={reactionClipId}
          reactionTriggerKey={reactionTriggerKey}
          blipPulse={blipPulse}
          textFx={textFx}
          customPortraitUrl={customPortraitUrl}
        />

        <div className="flex-1 min-w-0 flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-[13px] font-semibold text-[#fafafa] shrink-0 pr-0.5">
                Shiro
              </span>
              <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#a1a1aa] shrink-0">
                <span
                  className={`w-1.5 h-1.5 rounded-full ${isYandere ? 'bg-[#ef4444]' : 'bg-[#6366f1]'}`}
                />
                {FACET_LABELS[facet]}
              </span>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              {onUploadCustomPortrait && (
                <>
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) onUploadCustomPortrait(f);
                      e.target.value = '';
                    }}
                  />
                  <button
                    type="button"
                    data-testid="shiro-upload-portrait-btn"
                    onClick={() => fileInputRef.current?.click()}
                    title="Đổi ảnh/clip Shiro tùy chỉnh"
                    aria-label="Đổi ảnh/clip Shiro tùy chỉnh"
                    className="w-7 h-7 rounded-lg text-[#9ca3af] hover:text-[#f4f4f5] hover:bg-[#222631] flex items-center justify-center cursor-pointer transition-colors"
                  >
                    <ImagePlus className="w-3.5 h-3.5" />
                  </button>
                </>
              )}

              {onToggleSfxBlip && (
                <button
                  type="button"
                  data-testid="shiro-sfx-blip-toggle"
                  onClick={onToggleSfxBlip}
                  aria-label={sfxBlip ? 'Mute voice blips' : 'Unmute voice blips'}
                  title={sfxBlip ? 'Voice blips: ON' : 'Voice blips: OFF'}
                  className={`w-7 h-7 rounded-lg flex items-center justify-center cursor-pointer transition-colors ${
                    sfxBlip
                      ? 'bg-[#6366f1]/20 text-[#a5b4fc]'
                      : 'text-[#9ca3af] hover:text-[#f4f4f5] hover:bg-[#222631]'
                  }`}
                >
                  {sfxBlip ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                </button>
              )}
            </div>
          </div>

          <div className="relative min-w-0">
            {/* Sharp Katana ZERO speech pointer linking portrait -> box */}
            <span
              aria-hidden="true"
              className={`absolute -left-[4px] top-3.5 w-2 h-2 rotate-45 z-10 ${
                isYandere ? 'bg-[#ef4444]' : 'bg-[#6366f1]'
              }`}
            />
            <div
              data-testid="shiro-coach-bubble"
              onClick={handleBubbleClick}
              role={isMidTypewriter ? 'button' : undefined}
              tabIndex={isMidTypewriter ? 0 : undefined}
              title={isMidTypewriter ? (lang === 'en' ? 'Click to cut in' : 'Nhấn để ngắt lời') : undefined}
              onKeyDown={(e) => {
                if (isMidTypewriter && (e.key === 'Enter' || e.key === ' ')) {
                  e.preventDefault();
                  handleBubbleClick();
                }
              }}
              className={`shiro-katana-box ${isYandere ? 'shiro-katana-box-yandere' : ''} ${
                cutFlash ? 'shiro-box-settle' : ''
              } pl-3 pr-4 py-2.5 text-[13.5px] leading-relaxed text-[#fafafa] break-words min-h-[2.75rem] ${
                isMidTypewriter ? 'cursor-pointer' : ''
              }`}
            >
              {cutFlash && (
                <span
                  aria-hidden="true"
                  data-testid="shiro-interrupt-flash"
                  className="shiro-slash-overlay"
                />
              )}
              <div className="relative z-[1]">
                {renderKatanaGroups(renderedSpans)}
                {isMidTypewriter && <span aria-hidden="true" className="shiro-type-cursor" />}
              </div>
            </div>
          </div>

          {reaction?.badgeSym && (
            <div className="pt-0.5">
              <span
                data-testid="shiro-move-badge"
                className="inline-flex items-center gap-1.5 text-[11px] font-medium text-[#9ca3af]"
              >
                <span className="font-mono-num font-semibold text-[#f4f4f5]">{reaction.badgeSym}</span>
                <span>{reaction.badgeLabel}</span>
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
