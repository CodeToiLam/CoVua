import React from 'react';
import type { ShiroAvatarMood, ShiroCoachReaction } from '../engine/shiroCoachReactor';
import type { ShiroFacet } from '../engine/shiroFacetsPlan';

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
    // playful / smug default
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
    // playful smirk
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
        {/* Back silver hair silhouette */}
        <path d="M7 39 Q6 12 22 7 Q38 12 37 39 Z" fill="#CBD5E1" />
        {/* Hair ribbon / crown bow */}
        <path d="M14 11 L22 14 L15 16 Z" fill={accent} />
        <path d="M30 11 L22 14 L29 16 Z" fill={accent} />
        <circle cx="22" cy="14" r="2.2" fill={accent} stroke="#0B0E16" strokeWidth="0.9" />
        {/* Face */}
        <path d="M11.5 22 Q11.5 34.8 22 35.4 Q32.5 34.8 32.5 22 Q32.5 14.5 22 14.5 Q11.5 14.5 11.5 22 Z" fill="#FFF4EC" />
        {/* Front bangs */}
        <path d="M10.5 22 L15 16.5 L16.5 21.2 L22 15.8 L24.8 20.6 L28.5 16.8 L33.5 22.2 Q32 12 22 11 Q12 12 10.5 22 Z" fill="#E2E8F0" />
        {/* Expressive eyes & mouth */}
        {renderEyes()}
        {renderMouth()}
        {/* Side hair locks */}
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
}

export const ShiroCoachBubble: React.FC<ShiroCoachBubbleProps> = ({
  reaction,
  facet,
  streamingThought,
  idleText,
  lang,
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

  const bubbleCopy = (streamingThought && streamingThought.trim()) || reaction?.bubbleText || idleText;

  return (
    <div
      data-testid="shiro-coach-cluster"
      className="flex items-center gap-2.5 w-full min-w-0"
    >
      <ShiroAvatarSvg mood={mood} facet={facet} size={42} />

      {/* Speech Bubble with pointer tail pointing left toward Avatar */}
      <div className="relative flex-1 min-w-0">
        <span
          aria-hidden="true"
          className="absolute -left-[6px] top-1/2 -translate-y-1/2 w-3 h-3 rotate-45 bg-[#121826] border-l border-b border-[#EDEAE4]/14 rounded-[1px]"
        />
        <div
          data-testid="shiro-coach-bubble"
          className="relative z-[1] rounded-xl bg-[#121826] border border-[#EDEAE4]/14 px-3 py-2 flex items-center justify-between gap-2.5 min-h-[42px]"
        >
          <p className="text-[12px] leading-snug text-[#F6F2EA] line-clamp-2 min-w-0">
            {bubbleCopy}
          </p>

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
        </div>
      </div>
    </div>
  );
};
