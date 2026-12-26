import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { ShiroAvatarMood } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import {
  AVATAR_STICKER_BASE_PATH,
  computeBlinkIntervalMs,
  DEFAULT_GOAT_PORTRAIT_URL,
  resolveExpressionSticker,
  SHIRO_STICKER_FILENAMES,
  ShiroAvatarDirector,
  type ShiroAvatarTextFx,
} from '../../engine/shiroAvatarDirector';

export interface ShiroLayeredAvatarProps {
  mood: ShiroAvatarMood | string;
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

const CUSTOM_PORTRAIT_STORAGE_KEY = 'shiro_custom_portrait_data_v1';

// Cache clip availability per session; avoid spamming failing HEAD requests when only stickers exist
const clipExistsCache = new Map<string, boolean>();
let clipsDirectoryChecked = false;
let clipsDirectoryAvailable = false;
let clipsCheckPromise: Promise<boolean> | null = null;

// Eager sticker preloader with decoded Image retention to avoid flash/pop-in during rapid mood shifts
const preloadedStickers = new Map<string, HTMLImageElement>();
let stickersPreloaded = false;

function preloadStickersOnce(): void {
  if (stickersPreloaded || typeof Image === 'undefined') return;
  stickersPreloaded = true;
  for (const fn of Object.values(SHIRO_STICKER_FILENAMES)) {
    const url = `${AVATAR_STICKER_BASE_PATH}${fn}`;
    const img = new Image();
    img.decoding = 'async';
    img.src = url;
    if (typeof img.decode === 'function') {
      img.decode().catch(() => {});
    }
    preloadedStickers.set(url, img);
  }
}

function probeClipDirectoryOnce(): Promise<boolean> {
  if (clipsDirectoryChecked) return Promise.resolve(clipsDirectoryAvailable);
  if (clipsCheckPromise) return clipsCheckPromise;
  clipsCheckPromise = fetch('/assets/shiro_clips/idle_trickster.webp', { method: 'HEAD' })
    .then((res) => {
      const ct = (res.headers.get('content-type') || '').toLowerCase();
      const ok = res.ok && ct.includes('image/');
      clipsDirectoryAvailable = ok;
      clipsDirectoryChecked = true;
      clipExistsCache.set('/assets/shiro_clips/idle_trickster.webp', ok);
      return ok;
    })
    .catch(() => {
      clipsDirectoryAvailable = false;
      clipsDirectoryChecked = true;
      return false;
    });
  return clipsCheckPromise;
}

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
  mood,
  facet,
  size = 64,
  isTalking = false,
  isThinking = false,
  speechText = '',
  reactionClipId = '',
  reactionTriggerKey = 0,
  blipPulse: _blipPulse = 0,
  textFx,
  customPortraitUrl = null,
}) => {
  const directorRef = useRef<ShiroAvatarDirector | null>(null);
  if (!directorRef.current) {
    directorRef.current = new ShiroAvatarDirector(facet);
  }

  const [activeClipUrl, setActiveClipUrl] = useState<string | null>(null);
  const [activeReactionId, setActiveReactionId] = useState<string>('');
  const [isDozingBlink, setIsDozingBlink] = useState<boolean>(false);
  const [failedSrcs, setFailedSrcs] = useState<Record<string, boolean>>({});
  const [reactionResetTick, setReactionResetTick] = useState<number>(0);

  // Dual-layer crossfade state so expression swaps transition smoothly without unmounting <img>
  const [displayLayer, setDisplayLayer] = useState<{ front: string; back: string | null; faded: boolean }>({
    front: '',
    back: null,
    faded: true,
  });

  const blinkCountRef = useRef(0);
  const lastTriggerRef = useRef(reactionTriggerKey);
  const fadeTimerRef = useRef<number | null>(null);

  useEffect(() => {
    preloadStickersOnce();
  }, []);

  // Sync facet, talking, and one-shot reaction priority via ShiroAvatarDirector
  useEffect(() => {
    const dir = directorRef.current;
    if (!dir) return;
    const now = Date.now();
    dir.setFacet(facet, now);
    dir.setTalking(isTalking, now);
    if (reactionTriggerKey === 0) {
      lastTriggerRef.current = 0;
    } else if (reactionClipId && reactionTriggerKey !== lastTriggerRef.current) {
      lastTriggerRef.current = reactionTriggerKey;
      dir.triggerReaction(reactionClipId, now);
    }
    const snap = dir.step(now);
    setActiveReactionId(snap.activeReaction);

    let expiryTimer: number | null = null;
    if (snap.activeReaction && snap.remainingReactionMs > 0) {
      expiryTimer = window.setTimeout(() => {
        const nextSnap = dir.step(Date.now());
        setActiveReactionId(nextSnap.activeReaction);
        setReactionResetTick((t) => t + 1);
      }, snap.remainingReactionMs + 35);
    }

    const clipUrl = `/assets/shiro_clips/${snap.filename}`;
    if (customPortraitUrl) {
      setActiveClipUrl(null);
      return () => {
        if (expiryTimer !== null) window.clearTimeout(expiryTimer);
      };
    }

    if (clipsDirectoryChecked && !clipsDirectoryAvailable) {
      setActiveClipUrl(null);
      return () => {
        if (expiryTimer !== null) window.clearTimeout(expiryTimer);
      };
    }

    const cached = clipExistsCache.get(clipUrl);
    if (cached === true) {
      setActiveClipUrl(clipUrl);
      return () => {
        if (expiryTimer !== null) window.clearTimeout(expiryTimer);
      };
    }
    if (cached === false) {
      setActiveClipUrl(null);
      return () => {
        if (expiryTimer !== null) window.clearTimeout(expiryTimer);
      };
    }

    let cancelled = false;
    probeClipDirectoryOnce()
      .then((dirOk) => {
        if (cancelled) return;
        if (!dirOk) {
          setActiveClipUrl(null);
          return;
        }
        return fetch(clipUrl, { method: 'HEAD' }).then((res) => {
          const ct = (res.headers.get('content-type') || '').toLowerCase();
          const ok = res.ok && ct.includes('image/');
          clipExistsCache.set(clipUrl, ok);
          if (!cancelled) setActiveClipUrl(ok ? clipUrl : null);
        });
      })
      .catch(() => {
        clipExistsCache.set(clipUrl, false);
        if (!cancelled) setActiveClipUrl(null);
      });

    return () => {
      cancelled = true;
      if (expiryTimer !== null) window.clearTimeout(expiryTimer);
    };
  }, [facet, isTalking, reactionClipId, reactionTriggerKey, customPortraitUrl, reactionResetTick]);

  // Natural blinking / doze cycle when Shiro is idle (alternates rest <-> blink cleanly)
  useEffect(() => {
    const canBlink =
      !customPortraitUrl &&
      !activeClipUrl &&
      !isTalking &&
      !isThinking &&
      !activeReactionId &&
      (facet === 'SLEEPY_DEREDERE' || mood === 'sleepy');
    if (!canBlink) {
      setIsDozingBlink(false);
      return;
    }
    let alive = true;
    let timer: number | null = null;
    const schedule = () => {
      blinkCountRef.current += 1;
      const wait = computeBlinkIntervalMs(blinkCountRef.current * 97);
      timer = window.setTimeout(() => {
        if (!alive) return;
        setIsDozingBlink(true);
        timer = window.setTimeout(() => {
          if (!alive) return;
          setIsDozingBlink(false);
          schedule();
        }, 720);
      }, wait);
    };
    schedule();
    return () => {
      alive = false;
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [customPortraitUrl, activeClipUrl, isTalking, isThinking, activeReactionId, facet, mood]);

  const stickerFile = useMemo(
    () =>
      resolveExpressionSticker({
        facet,
        mood,
        isTalking,
        isThinking,
        isBlinking: isDozingBlink,
        activeReaction: activeReactionId,
        text: speechText,
      }),
    [facet, mood, isTalking, isThinking, isDozingBlink, activeReactionId, speechText]
  );

  const stickerUrl = `${AVATAR_STICKER_BASE_PATH}${stickerFile}`;
  const isUsingSticker = !customPortraitUrl && !activeClipUrl && !failedSrcs[stickerUrl];

  const portraitSrc = useMemo(() => {
    if (customPortraitUrl) return customPortraitUrl;
    if (activeClipUrl) return activeClipUrl;
    if (!failedSrcs[stickerUrl]) return stickerUrl;
    return DEFAULT_GOAT_PORTRAIT_URL;
  }, [customPortraitUrl, activeClipUrl, stickerUrl, failedSrcs]);

  // Trigger smooth compositor crossfade when portraitSrc changes
  useEffect(() => {
    setDisplayLayer((prev) => {
      if (!prev.front) return { front: portraitSrc, back: null, faded: true };
      if (prev.front === portraitSrc) return prev;
      return { front: portraitSrc, back: prev.front, faded: false };
    });

    if (fadeTimerRef.current !== null) {
      window.clearTimeout(fadeTimerRef.current);
    }
    const raf = window.requestAnimationFrame(() => {
      setDisplayLayer((prev) => (prev.faded ? prev : { ...prev, faded: true }));
    });
    fadeTimerRef.current = window.setTimeout(() => {
      setDisplayLayer((prev) => ({ front: prev.front, back: null, faded: true }));
    }, 240);

    return () => {
      window.cancelAnimationFrame(raf);
      if (fadeTimerRef.current !== null) {
        window.clearTimeout(fadeTimerRef.current);
        fadeTimerRef.current = null;
      }
    };
  }, [portraitSrc]);

  const isYandere = facet === 'YANDERE_BERSERK';
  const hasShake = Boolean(textFx?.shake || textFx?.glitch);
  const isAlertMood = mood === 'shocked' || mood === 'teary';

  const borderClass = isYandere
    ? 'border-red-500/70'
    : isAlertMood
      ? 'border-amber-400/75'
      : isThinking
        ? 'border-indigo-400/75'
        : isTalking
          ? 'border-zinc-500/80'
          : 'border-zinc-800';

  const motionClass = hasShake
    ? 'shiro-soft-shake'
    : isTalking
      ? 'shiro-talk-pop'
      : 'shiro-breath';

  const imgLayoutClass = isUsingSticker || Boolean(activeClipUrl)
    ? 'w-full h-full object-contain object-center p-0.5 block'
    : 'w-full h-full object-cover object-[50%_10%] block';

  const frontSrc = displayLayer.front || portraitSrc;

  return (
    <div
      data-testid="shiro-layered-avatar"
      data-facet={facet}
      data-mood={mood}
      data-sticker={isUsingSticker ? stickerFile : ''}
      data-thinking={isThinking ? '1' : '0'}
      data-talking={isTalking ? '1' : '0'}
      data-render-mode={
        customPortraitUrl ? 'custom' : activeClipUrl ? 'clip' : isUsingSticker ? 'sticker' : 'portrait'
      }
      className={`relative shrink-0 overflow-hidden rounded-2xl bg-[#18181b] border transition-colors duration-200 select-none ${borderClass} ${motionClass}`}
      style={{ width: size, height: size }}
    >
      {displayLayer.back && (
        <img
          src={displayLayer.back}
          alt=""
          aria-hidden="true"
          draggable={false}
          className={`${imgLayoutClass} absolute inset-0 transition-opacity duration-200 ease-out pointer-events-none ${
            displayLayer.faded ? 'opacity-0' : 'opacity-100'
          }`}
        />
      )}
      <img
        src={frontSrc}
        alt="Shiro"
        draggable={false}
        onError={() => {
          if (frontSrc !== DEFAULT_GOAT_PORTRAIT_URL) {
            setFailedSrcs((prev) => ({ ...prev, [frontSrc]: true }));
          }
        }}
        className={`${imgLayoutClass} relative z-[1] transition-[opacity,transform] duration-200 ease-out ${
          displayLayer.back && !displayLayer.faded ? 'opacity-0 scale-95' : 'opacity-100 scale-100'
        }`}
      />
    </div>
  );
};
