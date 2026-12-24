import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { ShiroAvatarMood } from '../../engine/shiroCoachReactor';
import type { ShiroFacet } from '../../engine/shiroFacetsPlan';
import {
  AVATAR_BLINK_DURATION_MS,
  AVATAR_CLIP_BASE_PATH,
  computeBlinkIntervalMs,
  ShiroAvatarDirector,
  type ShiroAvatarTextFx,
  type ShiroMouthShape,
} from '../../engine/shiroAvatarDirector';

// Module-level probe cache so missing optional .webp clips never spam network requests
const clipLoadCache = new Map<string, 'ok' | 'missing'>();

function getFacetPalette(facet: ShiroFacet, mood: ShiroAvatarMood) {
  if (facet === 'YANDERE_BERSERK' || mood === 'yandere') {
    return {
      rim: '#FB7185',
      rimGlow: 'rgba(244, 63, 94, 0.55)',
      irisTop: '#881337',
      irisMid: '#F43F5E',
      irisBot: '#FDA4AF',
      hairShadow: '#311226',
      hairMid: '#D8CBD8',
      hairLight: '#FFF1F2',
      bgTop: '#2B0A17',
      bgBot: '#0F060D',
      accent: '#FB7185',
      tie: '#E11D48',
      blush: '#F43F5E',
      frameBorder: 'rgba(251, 113, 133, 0.78)',
    };
  }
  if (facet === 'COLD_PRODIGY' || mood === 'focused') {
    return {
      rim: '#38BDF8',
      rimGlow: 'rgba(56, 189, 248, 0.5)',
      irisTop: '#0C4A6E',
      irisMid: '#0EA5E9',
      irisBot: '#BAE6FD',
      hairShadow: '#16243B',
      hairMid: '#CFDCEB',
      hairLight: '#F0F9FF',
      bgTop: '#0B1D33',
      bgBot: '#060B14',
      accent: '#38BDF8',
      tie: '#0284C7',
      blush: '#93C5FD',
      frameBorder: 'rgba(56, 189, 248, 0.72)',
    };
  }
  if (facet === 'SLEEPY_DEREDERE' || mood === 'sleepy') {
    return {
      rim: '#C084FC',
      rimGlow: 'rgba(167, 139, 250, 0.48)',
      irisTop: '#4C1D95',
      irisMid: '#8B5CF6',
      irisBot: '#E9D5FF',
      hairShadow: '#231A3A',
      hairMid: '#DDD6FE',
      hairLight: '#FAF5FF',
      bgTop: '#1D1233',
      bgBot: '#0A0714',
      accent: '#C084FC',
      tie: '#7C3AED',
      blush: '#F9A8D4',
      frameBorder: 'rgba(192, 132, 252, 0.7)',
    };
  }
  return {
    rim: '#F472B6',
    rimGlow: 'rgba(244, 114, 182, 0.52)',
    irisTop: '#831843',
    irisMid: '#EC4899',
    irisBot: '#FDE68A',
    hairShadow: '#241B31',
    hairMid: '#E2E0EC',
    hairLight: '#FFFDF7',
    bgTop: '#241226',
    bgBot: '#0D0B14',
    accent: '#F59E0B',
    tie: '#BE185D',
    blush: '#FB7185',
    frameBorder: 'rgba(244, 114, 182, 0.74)',
  };
}

export interface ShiroLayeredAvatarProps {
  mood: ShiroAvatarMood;
  facet: ShiroFacet;
  size?: number;
  isTalking?: boolean;
  reactionClipId?: string;
  reactionTriggerKey?: number;
  blipPulse?: number;
  textFx?: ShiroAvatarTextFx;
  className?: string;
}

export const ShiroLayeredAvatar: React.FC<ShiroLayeredAvatarProps> = ({
  mood,
  facet,
  size = 48,
  isTalking = false,
  reactionClipId = '',
  reactionTriggerKey = 0,
  blipPulse = 0,
  textFx,
  className = '',
}) => {
  const directorRef = useRef<ShiroAvatarDirector | null>(null);
  if (!directorRef.current) {
    directorRef.current = new ShiroAvatarDirector(facet);
  }
  const headRef = useRef<SVGGElement | null>(null);
  const bangsRef = useRef<SVGGElement | null>(null);
  const blinkCountRef = useRef(0);
  const lastClipRef = useRef('');
  const lastReactionKeyRef = useRef(0);

  const [snapshot, setSnapshot] = useState(() => directorRef.current!.step(performance.now(), blipPulse));
  const [isBlinking, setIsBlinking] = useState(false);
  const [webpReady, setWebpReady] = useState(false);

  const palette = useMemo(() => getFacetPalette(facet, mood), [facet, mood]);
  const uid = useMemo(() => `shiro-${facet}-${Math.floor(Math.random() * 100000)}`, [facet]);

  // Keep state machine synced with facet, talk, and one-shot reactions
  useEffect(() => {
    const dir = directorRef.current!;
    const now = performance.now();
    dir.setFacet(facet, now);
    dir.setTalking(isTalking, now);
    if (reactionClipId && reactionTriggerKey !== lastReactionKeyRef.current) {
      lastReactionKeyRef.current = reactionTriggerKey;
      dir.triggerReaction(reactionClipId, now);
    }
    setSnapshot(dir.step(now, blipPulse));
  }, [facet, isTalking, reactionClipId, reactionTriggerKey, blipPulse]);

  // Natural deterministic blink cycle (3.2s - 5.5s interval, 120ms close)
  useEffect(() => {
    let blinkTimer: number | null = null;
    let reopenTimer: number | null = null;
    const schedule = () => {
      blinkCountRef.current += 1;
      const waitMs = computeBlinkIntervalMs(blinkCountRef.current * 97 + facet.length * 31);
      blinkTimer = window.setTimeout(() => {
        setIsBlinking(true);
        reopenTimer = window.setTimeout(() => {
          setIsBlinking(false);
          schedule();
        }, AVATAR_BLINK_DURATION_MS);
      }, waitMs);
    };
    schedule();
    return () => {
      if (blinkTimer !== null) window.clearTimeout(blinkTimer);
      if (reopenTimer !== null) window.clearTimeout(reopenTimer);
    };
  }, [facet]);

  // 60 FPS compositor-only PNGTuber physics (sin breathing, delayed bangs sway, squash-and-stretch)
  useEffect(() => {
    let rafId = 0;
    const reduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let lastSnapshotTick = 0;

    const tick = (ts: number) => {
      const dir = directorRef.current!;
      const snap = dir.step(ts, blipPulse);
      if (ts - lastSnapshotTick >= 80 || snap.clipId !== lastClipRef.current) {
        lastSnapshotTick = ts;
        lastClipRef.current = snap.clipId;
        setSnapshot(snap);
      }

      if (!reduced && headRef.current) {
        const tSec = ts * 0.001;
        const speed = snap.facet === 'YANDERE_BERSERK' ? 2.8 : snap.facet === 'SLEEPY_DEREDERE' ? 1.1 : 1.75;
        const amp = snap.facet === 'SLEEPY_DEREDERE' ? 1.6 : 1.25;
        const breathY = Math.sin(tSec * speed) * amp;
        const talkBounce = snap.tier === 2 ? Math.abs(Math.sin(tSec * 14.0)) * 2.1 : 0;
        const squash = snap.squashImpulse;
        const scaleX = 1 + squash * 0.09 - (talkBounce * 0.012);
        const scaleY = 1 - squash * 0.07 + (talkBounce * 0.015);
        const jumpScale = snap.activeReaction === 'react_yandere_jumpscare' ? 1.14 : 1.0;

        headRef.current.setAttribute(
          'transform',
          `translate(60 ${68 + breathY - talkBounce}) scale(${(scaleX * jumpScale).toFixed(3)} ${(scaleY * jumpScale).toFixed(3)}) translate(-60 -68)`
        );
        if (bangsRef.current) {
          const lagX = Math.sin(tSec * speed - 0.85) * 1.1;
          const lagRot = Math.cos(tSec * speed - 0.65) * 1.2;
          bangsRef.current.setAttribute('transform', `translate(${lagX.toFixed(2)} 0) rotate(${lagRot.toFixed(2)} 60 32)`);
        }
      }

      if (!reduced) {
        rafId = window.requestAnimationFrame(tick);
      }
    };

    if (!reduced) {
      rafId = window.requestAnimationFrame(tick);
    }
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [blipPulse]);

  // Dual-mode WebP clip resolution (zero broken image errors)
  const clipUrl = `${AVATAR_CLIP_BASE_PATH}${snapshot.filename}`;
  useEffect(() => {
    const cached = clipLoadCache.get(clipUrl);
    if (cached === 'ok') {
      setWebpReady(true);
      return;
    }
    if (cached === 'missing') {
      setWebpReady(false);
      return;
    }
    setWebpReady(false);
    let active = true;
    const probe = new Image();
    probe.onload = () => {
      clipLoadCache.set(clipUrl, 'ok');
      if (active) setWebpReady(true);
    };
    probe.onerror = () => {
      clipLoadCache.set(clipUrl, 'missing');
      if (active) setWebpReady(false);
    };
    probe.src = clipUrl;
    return () => {
      active = false;
    };
  }, [clipUrl]);

  const mouthShape: ShiroMouthShape = snapshot.mouthShape;
  const fxShake = Boolean(textFx?.shake || snapshot.activeReaction === 'react_time_scramble_panic');
  const fxWave = Boolean(textFx?.wave && !fxShake);
  const fxGlitch = Boolean(textFx?.glitch || snapshot.activeReaction === 'react_defeat_glitch');
  const isJumpscare = snapshot.activeReaction === 'react_yandere_jumpscare';
  const isSleepy = (facet === 'SLEEPY_DEREDERE' || mood === 'sleepy') && !isJumpscare;
  const isYandere = facet === 'YANDERE_BERSERK' || mood === 'yandere' || isJumpscare;
  const isCold = facet === 'COLD_PRODIGY' || mood === 'focused';
  const isShock = mood === 'shocked' || snapshot.activeReaction === 'react_time_scramble_panic';

  const renderEyes = () => {
    if (isBlinking && !isJumpscare && !isShock) {
      return (
        <g stroke="#110E1C" strokeWidth="2.8" strokeLinecap="round" fill="none">
          <path d="M37 64 Q45 68 52 63.5" />
          <path d="M68 63.5 Q75 68 83 64" />
          <path d="M36 63 L33 61" strokeWidth="2" />
          <path d="M84 63 L87 61" strokeWidth="2" />
        </g>
      );
    }

    const eyeH = isSleepy ? 4.8 : isCold ? 7.8 : isYandere || isShock ? 10.6 : 9.4;
    const pupilR = isJumpscare ? 1.8 : isYandere ? 2.1 : isShock ? 2.4 : 3.2;

    return (
      <g>
        {/* Sclera */}
        <path
          d={`M36 ${62 - eyeH * 0.25} Q45 ${58 - eyeH * 0.6} 53 ${62} Q45 ${64 + eyeH * 0.72} 36 ${62 - eyeH * 0.25} Z`}
          fill="#FFFDF9"
          stroke="#110E1C"
          strokeWidth="1.6"
        />
        <path
          d={`M84 ${62 - eyeH * 0.25} Q75 ${58 - eyeH * 0.6} 67 ${62} Q75 ${64 + eyeH * 0.72} 84 ${62 - eyeH * 0.25} Z`}
          fill="#FFFDF9"
          stroke="#110E1C"
          strokeWidth="1.6"
        />

        {/* Iris gradient fills */}
        <ellipse cx="45.2" cy="62.2" rx="5.1" ry={Math.max(3.6, eyeH * 0.62)} fill={`url(#${uid}-iris)`} />
        <ellipse cx="74.8" cy="62.2" rx="5.1" ry={Math.max(3.6, eyeH * 0.62)} fill={`url(#${uid}-iris)`} />

        {/* Pupil motif per facet */}
        {isCold ? (
          <>
            <polygon points="45.2,59 48,60.6 48,63.8 45.2,65.4 42.4,63.8 42.4,60.6" fill="#0B1221" />
            <polygon points="74.8,59 77.6,60.6 77.6,63.8 74.8,65.4 72,63.8 72,60.6" fill="#0B1221" />
          </>
        ) : (
          <>
            <circle cx="45.2" cy="62.2" r={pupilR} fill={isYandere ? '#2B0612' : '#120C1F'} />
            <circle cx="74.8" cy="62.2" r={pupilR} fill={isYandere ? '#2B0612' : '#120C1F'} />
          </>
        )}

        {/* Yandere glowing crimson ring */}
        {isYandere && (
          <>
            <circle cx="45.2" cy="62.2" r="4.0" fill="none" stroke="#FECDD3" strokeWidth="0.9" opacity="0.85" />
            <circle cx="74.8" cy="62.2" r="4.0" fill="none" stroke="#FECDD3" strokeWidth="0.9" opacity="0.85" />
          </>
        )}

        {/* Upper anime specular highlight + lower rim glow */}
        <circle cx="42.8" cy="59.4" r="1.9" fill="#FFFFFF" />
        <circle cx="72.4" cy="59.4" r="1.9" fill="#FFFFFF" />
        <circle cx="47.4" cy="64.8" r="0.95" fill="#FFFFFF" opacity="0.8" />
        <circle cx="77.0" cy="64.8" r="0.95" fill="#FFFFFF" opacity="0.8" />

        {/* Trickster playful star sparkle */}
        {!isYandere && !isCold && !isSleepy && (
          <>
            <path d="M45.2 65.5 L45.9 67 L47.4 67.6 L45.9 68.2 L45.2 69.6 L44.5 68.2 L43 67.6 L44.5 67 Z" fill="#FDE68A" opacity="0.9" />
            <path d="M74.8 65.5 L75.5 67 L77.0 67.6 L75.5 68.2 L74.8 69.6 L74.1 68.2 L72.6 67.6 L74.1 67 Z" fill="#FDE68A" opacity="0.9" />
          </>
        )}

        {/* Bold winged eyelashes (Katana ZERO / Femme Soule style) */}
        <path
          d={`M32.5 ${60 - eyeH * 0.15} Q44 ${52.5 - eyeH * 0.3} 54.5 60.5`}
          fill="none"
          stroke="#0B0D14"
          strokeWidth={isSleepy ? '3.4' : '3.0'}
          strokeLinecap="round"
        />
        <path
          d={`M87.5 ${60 - eyeH * 0.15} Q76 ${52.5 - eyeH * 0.3} 65.5 60.5`}
          fill="none"
          stroke="#0B0D14"
          strokeWidth={isSleepy ? '3.4' : '3.0'}
          strokeLinecap="round"
        />

        {/* Expressive eyebrows */}
        {isYandere ? (
          <>
            <path d="M35 51 L52 55.5" stroke="#1E1322" strokeWidth="2.2" strokeLinecap="round" />
            <path d="M85 51 L68 55.5" stroke="#1E1322" strokeWidth="2.2" strokeLinecap="round" />
          </>
        ) : isCold ? (
          <>
            <path d="M35 53.5 L52 54.8" stroke="#1E293B" strokeWidth="2.0" strokeLinecap="round" />
            <path d="M85 53.5 L68 54.8" stroke="#1E293B" strokeWidth="2.0" strokeLinecap="round" />
          </>
        ) : isShock ? (
          <>
            <path d="M35 52 Q44 47 52 51" fill="none" stroke="#1E1322" strokeWidth="2.0" strokeLinecap="round" />
            <path d="M85 52 Q76 47 68 51" fill="none" stroke="#1E1322" strokeWidth="2.0" strokeLinecap="round" />
          </>
        ) : (
          <>
            <path d="M36 53.5 Q44 50 51 52.8" fill="none" stroke="#2D2338" strokeWidth="1.9" strokeLinecap="round" />
            <path d="M84 53.5 Q76 50 69 52.8" fill="none" stroke="#2D2338" strokeWidth="1.9" strokeLinecap="round" />
          </>
        )}
      </g>
    );
  };

  const renderMouth = () => {
    if (mouthShape === 'open') {
      return (
        <g>
          <path
            d="M52.5 76.5 Q60 74.5 67.5 76.5 Q65.5 85.8 60 86.2 Q54.5 85.8 52.5 76.5 Z"
            fill="#5C1327"
            stroke="#110E1C"
            strokeWidth="1.8"
          />
          <ellipse cx="60" cy="82.8" rx="4.4" ry="2.4" fill="#FB7185" />
          {/* Signature tiny anime fang */}
          {!isCold && <polygon points="64.0,76.8 65.5,79.8 66.5,76.9" fill="#FFFFFF" />}
        </g>
      );
    }
    if (mouthShape === 'half') {
      return (
        <g>
          <path
            d="M54.2 77.6 Q60 76.5 65.8 77.6 Q64.2 82.0 60 82.2 Q55.8 82.0 54.2 77.6 Z"
            fill="#701A32"
            stroke="#110E1C"
            strokeWidth="1.7"
          />
          <ellipse cx="60" cy="80.6" rx="3.0" ry="1.2" fill="#FDA4AF" />
        </g>
      );
    }
    if (isYandere) {
      return (
        <g>
          <path d="M52.5 78.2 Q60 82.6 67.8 76.8" fill="none" stroke="#1E0A16" strokeWidth="2.1" strokeLinecap="round" />
          <polygon points="64.2,79.1 65.5,81.4 66.4,78.1" fill="#FFFFFF" />
        </g>
      );
    }
    if (isCold) {
      return <path d="M55.2 78.8 L64.8 78.4" fill="none" stroke="#1E293B" strokeWidth="2.0" strokeLinecap="round" />;
    }
    if (isSleepy) {
      return <ellipse cx="60" cy="78.8" rx="2.6" ry="1.9" fill="none" stroke="#332645" strokeWidth="1.7" />;
    }
    return (
      <g>
        <path d="M53.5 77.5 Q60.5 81.8 66.8 76.8" fill="none" stroke="#1E1322" strokeWidth="2.0" strokeLinecap="round" />
        <polygon points="63.3,79.0 64.4,81.1 65.3,78.1" fill="#FFFFFF" />
      </g>
    );
  };

  const animClasses = [
    fxShake ? 'shiro-avatar-shake' : '',
    fxWave ? 'shiro-avatar-wave' : '',
    fxGlitch ? 'shiro-avatar-glitch' : '',
    isJumpscare ? 'shiro-avatar-jumpscare' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div
      data-testid="shiro-coach-avatar"
      data-mood={mood}
      data-facet={facet}
      data-clip={snapshot.clipId}
      data-tier={snapshot.tier}
      data-mouth={mouthShape}
      data-mode={webpReady ? 'webp' : 'layered-svg'}
      style={{
        width: size,
        height: size,
        borderColor: palette.frameBorder,
        boxShadow: `0 0 16px ${palette.rimGlow}, inset 0 0 12px rgba(0,0,0,0.6)`,
      }}
      className={`katana-avatar-frame relative border shrink-0 overflow-hidden select-none flex items-center justify-center ${animClasses} ${className}`}
      title={`Shiro · ${facet} · ${snapshot.clipId}`}
    >
      {/* Background gradient & subtle Katana diagonal slash */}
      <div
        aria-hidden="true"
        className="absolute inset-0"
        style={{ background: `linear-gradient(160deg, ${palette.bgTop} 0%, ${palette.bgBot} 100%)` }}
      />

      {webpReady ? (
        <img
          src={clipUrl}
          alt={`Shiro ${snapshot.clipId}`}
          referrerPolicy="no-referrer"
          className="relative z-10 w-full h-full object-contain"
        />
      ) : (
        <svg
          ref={undefined}
          viewBox="0 0 120 120"
          width={size}
          height={size}
          className="relative z-10 block"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={`${uid}-iris`} x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={palette.irisTop} />
              <stop offset="55%" stopColor={palette.irisMid} />
              <stop offset="100%" stopColor={palette.irisBot} />
            </linearGradient>
            <linearGradient id={`${uid}-hair`} x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor={palette.hairLight} />
              <stop offset="65%" stopColor={palette.hairMid} />
              <stop offset="100%" stopColor={palette.hairShadow} />
            </linearGradient>
            <linearGradient id={`${uid}-skin`} x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#FFF5EE" />
              <stop offset="100%" stopColor="#F8DCCF" />
            </linearGradient>
          </defs>

          {/* Yandere speed lines when jumpscare active */}
          {isJumpscare && (
            <g stroke="#FB7185" strokeWidth="2.2" opacity="0.55">
              <line x1="0" y1="12" x2="32" y2="44" />
              <line x1="120" y1="10" x2="88" y2="44" />
              <line x1="4" y1="104" x2="34" y2="82" />
              <line x1="118" y1="108" x2="86" y2="80" />
            </g>
          )}

          <g ref={headRef}>
            {/* Layer 1: Neon rim aura behind hair */}
            <path
              d="M16 116 Q12 46 60 15 Q108 46 104 116 Z"
              fill={palette.rim}
              opacity="0.24"
              transform="scale(1.03) translate(-1.8 -1)"
            />

            {/* Layer 2: Back cascading anime hair */}
            <path
              d="M18 118 Q10 68 24 34 Q38 14 60 12 Q82 14 96 34 Q110 68 102 118 L86 116 Q92 84 88 60 L32 60 Q28 84 34 116 Z"
              fill={`url(#${uid}-hair)`}
              stroke="#0B0D14"
              strokeWidth="2.6"
              strokeLinejoin="round"
            />
            {/* Deep under-hair shadow */}
            <path d="M27 72 Q60 98 93 72 L96 116 L24 116 Z" fill={palette.hairShadow} opacity="0.65" />

            {/* Layer 3: Gothic-tactical VTuber collar & shoulders */}
            <path
              d="M22 120 Q28 96 60 94 Q92 96 98 120 Z"
              fill="#151926"
              stroke="#0B0D14"
              strokeWidth="2.6"
            />
            <path d="M40 97 L60 116 L80 97" fill="#F8FAFC" stroke="#0B0D14" strokeWidth="2.2" />
            <polygon points="60,100 66,108 60,117 54,108" fill={palette.tie} stroke="#0B0D14" strokeWidth="1.6" />
            <circle cx="60" cy="108" r="2.2" fill={palette.accent} />

            {/* Layer 4: Neck + sculpted anime jawline */}
            <path d="M51 85 L51 101 L69 101 L69 85 Z" fill="#F1D0C0" stroke="#0B0D14" strokeWidth="2.0" />
            <path d="M51 85 Q60 93 69 85 L69 91 Q60 97 51 91 Z" fill="#C9A197" opacity="0.55" />
            <path
              d="M30 56 Q30 81 60 90 Q90 81 90 56 Q90 29 60 28 Q30 29 30 56 Z"
              fill={`url(#${uid}-skin)`}
              stroke="#0B0D14"
              strokeWidth="2.6"
            />

            {/* Cheek blush + diagonal anime hatch lines */}
            <ellipse cx="39.5" cy="70.5" rx="6.5" ry="3.2" fill={palette.blush} opacity={isCold ? '0.16' : '0.36'} />
            <ellipse cx="80.5" cy="70.5" rx="6.5" ry="3.2" fill={palette.blush} opacity={isCold ? '0.16' : '0.36'} />
            {!isCold && (
              <g stroke="#FB7185" strokeWidth="0.9" opacity="0.55" strokeLinecap="round">
                <line x1="37" y1="69.5" x2="36" y2="71.8" />
                <line x1="40" y1="69.5" x2="39" y2="71.8" />
                <line x1="80" y1="69.5" x2="79" y2="71.8" />
                <line x1="83" y1="69.5" x2="82" y2="71.8" />
              </g>
            )}

            {/* Subtle nose dot */}
            <path d="M59.4 69.5 L61 72 L59.4 72.8" fill="none" stroke="#BA9288" strokeWidth="1.2" strokeLinecap="round" />

            {/* Forehead intimidation shadow for Yandere */}
            {isYandere && (
              <path
                d="M30 46 Q60 60 90 46 Q88 29 60 28 Q32 29 30 46 Z"
                fill="#1D0614"
                opacity="0.38"
              />
            )}

            {/* Layer 5: Expressive anime eyes (with 120ms blink) */}
            {renderEyes()}

            {/* Layer 6: 3-viseme mouth (closed / half / open) */}
            {renderMouth()}

            {/* Layer 7: Delayed-phase swaying front bangs & angel-ring highlight */}
            <g ref={bangsRef}>
              <path
                d="M24 58 L32 36 L40 53 L48 33 L55 52 L60 29 L67 51 L75 34 L82 54 L90 36 L97 58 Q92 22 60 16 Q28 22 24 58 Z"
                fill={`url(#${uid}-hair)`}
                stroke="#0B0D14"
                strokeWidth="2.4"
                strokeLinejoin="round"
              />
              {/* Glossy angel-ring hair specular band */}
              <path
                d="M34 34 Q48 25 60 25 Q72 25 86 34"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="3.2"
                strokeLinecap="round"
                opacity="0.72"
              />
              {/* Side framing locks */}
              <path
                d="M27 48 Q22 79 34 108 L40 100 Q31 76 34 52 Z"
                fill={`url(#${uid}-hair)`}
                stroke="#0B0D14"
                strokeWidth="2.1"
              />
              <path
                d="M93 48 Q98 79 86 108 L80 100 Q89 76 86 52 Z"
                fill={`url(#${uid}-hair)`}
                stroke="#0B0D14"
                strokeWidth="2.1"
              />
              {/* Facet-colored cyber crown/chess hairpin */}
              <polygon
                points="76,30 83,22 86,32 94,25 90,37 77,35"
                fill={palette.accent}
                stroke="#0B0D14"
                strokeWidth="1.7"
              />
              <circle cx="84.5" cy="31.5" r="2.0" fill="#FFFFFF" />
            </g>

            {/* Sleepy floating z */}
            {isSleepy && (
              <text x="90" y="27" fontSize="14" fontWeight="900" fill={palette.rim} stroke="#0B0D14" strokeWidth="0.6">
                z
              </text>
            )}
          </g>

          {/* Subtle chromatic rim frame stroke */}
          <rect
            x="1.5"
            y="1.5"
            width="117"
            height="117"
            fill="none"
            stroke={palette.rim}
            strokeWidth="1.8"
            opacity="0.35"
          />
        </svg>
      )}
    </div>
  );
};
