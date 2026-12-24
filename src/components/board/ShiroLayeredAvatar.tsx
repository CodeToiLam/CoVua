import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { ShiroAvatarMood } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import {
  computeBlinkIntervalMs,
  ShiroAvatarDirector,
  type ShiroAvatarTextFx,
} from '../../engine/shiroAvatarDirector';

export interface ShiroLayeredAvatarProps {
  mood: ShiroAvatarMood;
  facet: ShiroFacet;
  size?: number;
  isTalking?: boolean;
  reactionClipId?: string;
  reactionTriggerKey?: number;
  blipPulse?: number;
  textFx?: ShiroAvatarTextFx;
  customPortraitUrl?: string | null;
}

const FACET_TO_PORTRAIT_KEY: Record<ShiroFacet, string> = {
  TRICKSTER: 'trickster',
  COLD_PRODIGY: 'cold_prodigy',
  YANDERE_BERSERK: 'yandere_berserk',
  SLEEPY_DEREDERE: 'sleepy_deredere',
};

const clipExistsCache = new Map<string, boolean>();
const CUSTOM_PORTRAIT_STORAGE_KEY = 'shiro_custom_portrait_data_v1';

export function loadSavedCustomPortrait(): string | null {
  try {
    const val = window.localStorage.getItem(CUSTOM_PORTRAIT_STORAGE_KEY);
    return val && (val.startsWith('data:image/') || val.startsWith('blob:')) ? val : null;
  } catch {
    return null;
  }
}

export function saveCustomPortrait(dataUrl: string | null): void {
  try {
    if (!dataUrl) {
      window.localStorage.removeItem(CUSTOM_PORTRAIT_STORAGE_KEY);
    } else if (dataUrl.startsWith('data:image/') && dataUrl.length < 3_500_000) {
      window.localStorage.setItem(CUSTOM_PORTRAIT_STORAGE_KEY, dataUrl);
    }
  } catch {
    // Ignore storage quota errors cleanly
  }
}

export const ShiroLayeredAvatar: React.FC<ShiroLayeredAvatarProps> = ({
  mood: _mood,
  facet,
  size = 64,
  isTalking = false,
  reactionClipId = '',
  reactionTriggerKey = 0,
  blipPulse = 0,
  textFx = 'none',
  customPortraitUrl = null,
}) => {
  const directorRef = useRef<ShiroAvatarDirector | null>(null);
  if (!directorRef.current) {
    directorRef.current = new ShiroAvatarDirector(facet);
  }

  const [isBlinking, setIsBlinking] = useState(false);
  const [lipOpen, setLipOpen] = useState(false);
  const [activeClipUrl, setActiveClipUrl] = useState<string | null>(null);

  const blinkCountRef = useRef(0);
  const lastTriggerRef = useRef(reactionTriggerKey);

  // Sync facet and talking state with ShiroAvatarDirector (priority #1 for custom clips)
  useEffect(() => {
    const dir = directorRef.current;
    if (!dir) return;
    const now = Date.now();
    dir.setFacet(facet, now);
    dir.setTalking(isTalking, now);
    if (reactionClipId && reactionTriggerKey !== lastTriggerRef.current) {
      lastTriggerRef.current = reactionTriggerKey;
      dir.triggerReaction(reactionClipId, now);
    }
    const snap = dir.step(now);
    const clipUrl = `/assets/shiro_clips/${snap.filename}`;

    if (customPortraitUrl) {
      setActiveClipUrl(null);
      return;
    }

    const cached = clipExistsCache.get(clipUrl);
    if (cached === true) {
      setActiveClipUrl(clipUrl);
      return;
    }
    if (cached === false) {
      setActiveClipUrl(null);
      return;
    }

    let cancelled = false;
    fetch(clipUrl, { method: 'HEAD' })
      .then((res) => {
        const ct = res.headers.get('content-type') || '';
        const ok = res.ok && ct.toLowerCase().includes('image/');
        clipExistsCache.set(clipUrl, ok);
        if (!cancelled) setActiveClipUrl(ok ? clipUrl : null);
      })
      .catch(() => {
        clipExistsCache.set(clipUrl, false);
        if (!cancelled) setActiveClipUrl(null);
      });
    return () => {
      cancelled = true;
    };
  }, [facet, isTalking, reactionClipId, reactionTriggerKey, customPortraitUrl]);

  // Subtle natural blinking rhythm
  useEffect(() => {
    if (activeClipUrl || customPortraitUrl) return;
    let alive = true;
    let timer: number | null = null;
    const schedule = () => {
      blinkCountRef.current += 1;
      const wait = computeBlinkIntervalMs(blinkCountRef.current * 97);
      timer = window.setTimeout(() => {
        if (!alive) return;
        setIsBlinking(true);
        timer = window.setTimeout(() => {
          if (!alive) return;
          setIsBlinking(false);
          schedule();
        }, 125);
      }, wait);
    };
    schedule();
    return () => {
      alive = false;
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [activeClipUrl, customPortraitUrl]);

  // Subtle idle/talk mouth alternation when speaking
  useEffect(() => {
    if (!isTalking || activeClipUrl || customPortraitUrl) {
      setLipOpen(false);
      return;
    }
    setLipOpen(blipPulse > 0.35);
    const id = window.setInterval(() => {
      setLipOpen((prev) => !prev);
    }, 170);
    return () => window.clearInterval(id);
  }, [isTalking, blipPulse, activeClipUrl, customPortraitUrl]);

  const portraitSrc = useMemo(() => {
    if (customPortraitUrl) return customPortraitUrl;
    if (activeClipUrl) return activeClipUrl;
    const facetKey = FACET_TO_PORTRAIT_KEY[facet] || 'trickster';
    const expr = isBlinking ? 'blink' : isTalking && lipOpen ? 'talk' : 'idle';
    return `/assets/shiro_portraits/${facetKey}_${expr}.svg`;
  }, [customPortraitUrl, activeClipUrl, facet, isBlinking, isTalking, lipOpen]);

  const isYandere = facet === 'YANDERE_BERSERK';
  const hasShake = textFx === 'shake' || textFx === 'glitch';

  const borderClass = isYandere
    ? 'border-red-500/70'
    : isTalking
      ? 'border-zinc-500/80'
      : 'border-zinc-800';

  const motionClass = hasShake
    ? 'shiro-soft-shake'
    : isTalking
      ? 'shiro-talk-pop'
      : 'shiro-breath';

  return (
    <div
      data-testid="shiro-layered-avatar"
      data-facet={facet}
      data-talking={isTalking ? '1' : '0'}
      data-render-mode={customPortraitUrl ? 'custom' : activeClipUrl ? 'clip' : 'portrait'}
      className={`relative shrink-0 overflow-hidden rounded-2xl bg-zinc-900/90 border transition-all duration-200 select-none ${borderClass} ${motionClass}`}
      style={{ width: size, height: size }}
    >
      <img
        src={portraitSrc}
        alt="Shiro"
        draggable={false}
        className="w-full h-full object-cover object-top block"
      />
    </div>
  );
};
