import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ImagePlus, Volume2, VolumeX } from 'lucide-react';
import type { ShiroAvatarMood, ShiroCoachReaction } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import {
  autoInjectKatanaTags,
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
  groups: Array<{ text: string; effect: Exclude<KatanaTagEffect, 'pause'>; speed?: 'normal' | 'fast' | 'slow' }>
) {
  let charOffset = 0;
  const splitChars = (text: string, cls: string) =>
    Array.from(text).map((ch, ci) => {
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
          className={cls}
          style={{ ['--char-idx' as string]: idx }}
        >
          {ch}
        </span>
      );
    });

  return groups.map((g, gi) => {
    if (g.effect === 'shake') {
      return <span key={gi} className="inline">{splitChars(g.text, 'shiro-tag-shake')}</span>;
    }
    if (g.effect === 'wave') {
      return <span key={gi} className="inline">{splitChars(g.text, 'shiro-tag-wave')}</span>;
    }
    if (g.effect === 'glitch') {
      return <span key={gi} className="inline">{splitChars(g.text, 'shiro-tag-glitch')}</span>;
    }
    if (g.effect === 'slam') {
      // Word-level slam: whole words hammer onto screen with scale overshoot
      return (
        <span key={gi} className="inline">
          {g.text.split(/(\s+)/).map((tok, wi) => {
            if (!tok) return null;
            if (/^\s+$/.test(tok)) return <React.Fragment key={wi}>{tok}</React.Fragment>;
            charOffset += tok.length;
            return (
              <span key={wi} className="shiro-tag-slam">
                {tok}
              </span>
            );
          })}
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
    if (g.speed === 'slow') {
      return <span key={gi} className="shiro-tag-slow">{g.text}</span>;
    }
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
  onPlayerReaction?: (action: 'pat' | 'tease' | 'offer_draw') => void;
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
  textSource?: string | null;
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
  onPlayerReaction,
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
  textSource = null,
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
  const rawIncoming = (streamingThought && streamingThought.trim()) || reaction?.bubbleText || idleText;
  const bubbleRaw = useMemo(
    () =>
      isStreaming
        ? rawIncoming
        : autoInjectKatanaTags(rawIncoming, facet, {
            eventKind:
              mood === 'yandere' || reaction?.badgeSym === '??' || reaction?.badgeSym === '✖'
                ? 'blunder'
                : mood === 'shocked'
                  ? 'check'
                  : reaction?.badgeSym === '#'
                    ? 'mate'
                    : 'quiet',
          }),
    [rawIncoming, isStreaming, facet, mood, reaction?.badgeSym]
  );
  const reactionTs = reaction?.timestampMs ?? 0;
  const hasReaction = Boolean(reaction);
  const timeline = useMemo(
    () => buildTypewriterTimeline(bubbleRaw, 18, 220, isStreaming),
    [bubbleRaw, isStreaming]
  );

  const [visibleCount, setVisibleCount] = useState<number>(timeline.length);
  const [cutFlash, setCutFlash] = useState<boolean>(false);
  const [slamBumpKey, setSlamBumpKey] = useState<number>(0);
  const [shatterShards, setShatterShards] = useState<
    Array<{ id: number; ch: string; leftPct: number; topPx: number; sx: number; sy: number; sr: number; color: string }>
  >([]);
  const [respondProgress, setRespondProgress] = useState<number>(1);
  const [blipPulse, setBlipPulse] = useState<number>(0);
  const [reactionTriggerKey, setReactionTriggerKey] = useState<number>(0);
  const timerRef = useRef<number | null>(null);
  const blipDecayRef = useRef<number | null>(null);
  const shatterTimerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const lastRawRef = useRef<string>('');
  const lastReactionTsRef = useRef<number>(0);
  const sfxRef = useRef<boolean>(sfxBlip);
  const facetRef = useRef<ShiroFacet>(facet);
  const onTypingChangeRef = useRef<typeof onTypingChange>(onTypingChange);
  sfxRef.current = sfxBlip;
  facetRef.current = facet;
  onTypingChangeRef.current = onTypingChange;

  const triggerGlassShatter = (chars: Array<{ ch: string; effect: Exclude<KatanaTagEffect, 'pause'> }>) => {
    const visibleChars = chars.filter((c) => c.ch.trim()).slice(0, 30);
    const shards = visibleChars.map((c, i) => ({
      id: Date.now() + i,
      ch: c.ch,
      leftPct: Math.min(92, 4 + ((i * 88) / Math.max(1, visibleChars.length))),
      topPx: 10 + (i % 3) * 14,
      sx: ((i % 2 === 0 ? -1 : 1) * (18 + ((i * 23) % 58))),
      sy: 52 + ((i * 19) % 72),
      sr: ((i % 2 === 0 ? -1 : 1) * (70 + ((i * 37) % 190))),
      color:
        c.effect === 'shake'
          ? '#ff5f6d'
          : c.effect === 'wave'
            ? '#67e8f9'
            : c.effect === 'slam'
              ? '#fbbf24'
              : '#f4f4f5',
    }));
    setShatterShards(shards);
    setCutFlash(true);
    if (sfxRef.current) soundFx.playShiroShatter();
    if (shatterTimerRef.current !== null) window.clearTimeout(shatterTimerRef.current);
    shatterTimerRef.current = window.setTimeout(() => {
      setShatterShards([]);
      setCutFlash(false);
    }, 700);
  };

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
      setRespondProgress(1);
      onTypingChangeRef.current?.(false);
      return;
    }

    let idx = 0;
    setVisibleCount(0);
    setRespondProgress(0);
    onTypingChangeRef.current?.(true);

    const step = () => {
      idx += 1;
      setVisibleCount(idx);
      setRespondProgress(Math.min(1, idx / Math.max(1, timeline.length)));
      const item = timeline[idx - 1];
      if (item && item.ch.trim()) {
        const pulse = idx % 2 === 1 ? 0.9 : 0.42;
        setBlipPulse(pulse);
        if (blipDecayRef.current !== null) window.clearTimeout(blipDecayRef.current);
        blipDecayRef.current = window.setTimeout(() => setBlipPulse(0), 110);
        if (item.effect === 'slam' && (idx === 1 || timeline[idx - 2]?.effect !== 'slam')) {
          setSlamBumpKey((k) => k + 1);
          if (sfxRef.current) soundFx.playShiroSlam();
        } else if (sfxRef.current && idx % 2 === 1) {
          const prof = getFacetBlipProfile(facetRef.current);
          const fMul = item.speed === 'slow' ? 0.62 : item.speed === 'fast' ? 1.24 : item.effect === 'shake' ? 1.12 : 1.0;
          const dMs = item.speed === 'slow' ? prof.durationMs + 8 : item.speed === 'fast' ? 12 : prof.durationMs;
          soundFx.playShiroBlip(Math.round(prof.freqHz * fMul), dMs, prof.wave, prof.jitterHz);
        }
      }
      if (idx < timeline.length) {
        timerRef.current = window.setTimeout(step, item?.delayMs ?? 18);
      } else {
        timerRef.current = null;
        setRespondProgress(1);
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
      triggerGlassShatter(timeline.slice(0, Math.max(1, visibleCount)));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [interruptSignal]);

  const isMidTypewriter = visibleCount < timeline.length || isStreaming;
  const _respondPct = respondProgress;
  void _respondPct;

  const handleBubbleClick = () => {
    if (!isMidTypewriter) return;
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    triggerGlassShatter(timeline.slice(0, Math.max(1, visibleCount)));
    setVisibleCount(timeline.length);
    setRespondProgress(1);
    setBlipPulse(0);
    onTypingChangeRef.current?.(false);
    onInterrupt?.();
  };

  const renderedSpans = useMemo(() => {
    const slice = timeline.slice(0, visibleCount);
    const groups: Array<{ text: string; effect: Exclude<KatanaTagEffect, 'pause'>; speed?: 'normal' | 'fast' | 'slow' }> = [];
    for (const item of slice) {
      const last = groups[groups.length - 1];
      if (last && last.effect === item.effect && last.speed === item.speed) {
        last.text += item.ch;
      } else {
        groups.push({ text: item.ch, effect: item.effect, speed: item.speed });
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
              {textSource && (
                <span
                  data-testid="shiro-source-badge"
                  className={`px-1.5 py-0.5 rounded text-[9.5px] font-mono-num font-semibold uppercase tracking-wide border shrink-0 ${
                    textSource.startsWith('local')
                      ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                      : 'bg-zinc-800 border-zinc-700 text-zinc-400'
                  }`}
                >
                  {textSource.startsWith('local') ? textSource.toUpperCase() : 'OFFLINE BANK'}
                </span>
              )}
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
              key={slamBumpKey > 0 ? `b-${slamBumpKey}` : 'b-0'}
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
                cutFlash ? 'shiro-box-settle' : (slamBumpKey > 0 || /\[(?:slam|shake)\]/i.test(bubbleRaw)) ? 'shiro-impact-shake' : ''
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
              {shatterShards.length > 0 && (
                <div aria-hidden="true" data-testid="shiro-glass-shatter" className="pointer-events-none absolute inset-0 overflow-hidden z-[5]">
                  {shatterShards.map((sd) => (
                    <span
                      key={sd.id}
                      className="shiro-shard-char"
                      style={{
                        left: `${sd.leftPct}%`,
                        top: `${sd.topPx}px`,
                        color: sd.color,
                        ['--sx' as string]: `${sd.sx}px`,
                        ['--sy' as string]: `${sd.sy}px`,
                        ['--sr' as string]: `${sd.sr}deg`,
                      }}
                    >
                      {sd.ch}
                    </span>
                  ))}
                </div>
              )}
              <div className="relative z-[1]">
                {renderKatanaGroups(renderedSpans)}
                {isMidTypewriter && <span aria-hidden="true" className="shiro-type-cursor" />}
              </div>
            </div>
          </div>

          {/* RESPOND bar temporarily hidden per user request; keep clean normal reaction buttons */}
          {onPlayerReaction && (
            <div className="pt-0.5 grid grid-cols-3 gap-1">
              {([
                { id: 'pat', vi: 'Xoa đầu', en: 'Pat' },
                { id: 'tease', vi: 'Chọc quê', en: 'Tease' },
                { id: 'offer_draw', vi: 'Xin hòa', en: 'Draw' },
              ] as const).map((btn) => (
                <button
                  key={btn.id}
                  type="button"
                  onClick={() => onPlayerReaction(btn.id)}
                  className="h-6 rounded-md text-[10px] font-medium bg-[#18181b] hover:bg-[#27272a] border border-[#27272a] text-[#e4e4e7] cursor-pointer transition-colors"
                >
                  {lang === 'en' ? btn.en : btn.vi}
                </button>
              ))}
            </div>
          )}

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
