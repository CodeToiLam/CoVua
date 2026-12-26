import React from 'react';
import type {
  StreamerCursorEmotion,
  StreamerCursorFrame,
} from '../../engine/sigmaDriftCursor';

interface StreamerCursorOverlayProps {
  frame: StreamerCursorFrame | null;
  trail: Array<{ x: number; y: number }>;
  emotion: StreamerCursorEmotion;
}

const EMOTION_ACCENT: Record<StreamerCursorEmotion, { ring: string; glow: string; fill: string }> = {
  brilliant: { ring: '#22D3EE', glow: 'rgba(6, 182, 212, 0.85)', fill: '#ECFEFF' },
  excited: { ring: '#FBBF24', glow: 'rgba(245, 158, 11, 0.82)', fill: '#FFFBEB' },
  yandere: { ring: '#F87171', glow: 'rgba(239, 68, 68, 0.9)', fill: '#FEF2F2' },
  tense: { ring: '#FB923C', glow: 'rgba(249, 115, 22, 0.78)', fill: '#FFF7ED' },
  stuck: { ring: '#A5B4FC', glow: 'rgba(99, 102, 241, 0.76)', fill: '#EEF2FF' },
  playful: { ring: '#C4B5FD', glow: 'rgba(167, 139, 250, 0.78)', fill: '#F5F3FF' },
  cold: { ring: '#7DD3FC', glow: 'rgba(56, 189, 248, 0.72)', fill: '#F0F9FF' },
  sleepy: { ring: '#CBD5E1', glow: 'rgba(148, 163, 184, 0.62)', fill: '#F8FAFC' },
};

export const StreamerCursorOverlay: React.FC<StreamerCursorOverlayProps> = ({
  frame,
  trail,
  emotion,
}) => {
  if (!frame) return null;
  const palette = EMOTION_ACCENT[emotion] ?? EMOTION_ACCENT.playful;
  const isCircling = frame.gesture === 'circle' || frame.gesture === 'swirl';
  const isDrawing = frame.gesture === 'drawArrow';
  const isDoubleTake = frame.gesture === 'doubleTake';
  const isHeadShake = frame.gesture === 'headShake';
  const isScramble = frame.gesture === 'hoverScan';
  const isDanger = frame.gesture === 'dangerTrace';
  const isPointing =
    frame.gesture === 'point' ||
    frame.gesture === 'celebrate' ||
    frame.gesture === 'nod' ||
    isDoubleTake ||
    isScramble ||
    isDanger;
  const ringRadius = frame.clicking
    ? isDoubleTake
      ? 36
      : 28
    : isCircling
      ? 24
      : isScramble
        ? 30
        : isDrawing
          ? 18
          : isDanger
            ? 26
            : 14;

  return (
    <svg
      viewBox="0 0 800 800"
      aria-hidden="true"
      data-testid="shiro-rightclick-cursor"
      data-gesture={frame.gesture}
      data-emotion={emotion}
      className="pointer-events-none absolute inset-0 w-full h-full z-30 overflow-visible"
    >
      {/* Tapered gesture ribbon trail */}
      {trail.length > 2 &&
        trail.slice(1).map((pt, idx) => {
          const prev = trail[idx];
          const frac = (idx + 1) / trail.length;
          return (
            <line
              key={`tr-${idx}`}
              x1={prev.x.toFixed(1)}
              y1={prev.y.toFixed(1)}
              x2={pt.x.toFixed(1)}
              y2={pt.y.toFixed(1)}
              stroke={palette.ring}
              strokeWidth={isCircling || isDrawing ? 2 + frac * 5.2 : 1.4 + frac * 2.8}
              strokeLinecap="round"
              strokeOpacity={frac * (isCircling || isDrawing ? 0.62 : 0.34)}
            />
          );
        })}

      {/* Expressive double-take / danger / scramble / swirl / click ring */}
      {(frame.pressing || frame.clicking || isPointing || isHeadShake) && (
        <circle
          cx={frame.x.toFixed(1)}
          cy={frame.y.toFixed(1)}
          r={ringRadius}
          fill={frame.clicking ? (isDoubleTake ? '#EF4444' : palette.glow) : (isScramble ? '#EF4444' : 'none')}
          fillOpacity={frame.clicking ? (isDoubleTake ? 0.36 : 0.32) : (isScramble ? 0.16 : 0)}
          stroke={isDoubleTake || isDanger || isScramble ? '#EF4444' : isHeadShake ? '#F59E0B' : palette.ring}
          strokeWidth={frame.clicking || isDoubleTake || isScramble ? 4.8 : 3.2}
          strokeDasharray={isCircling ? '9 5' : (isHeadShake || isScramble) ? '4 4' : undefined}
          strokeOpacity={frame.clicking ? 0.96 : (frame.pressing || isScramble) ? 0.88 : 0.62}
        />
      )}

      {/* Rapid horizontal NO head-shake indicator */}
      {isHeadShake && (
        <g stroke="#F59E0B" strokeWidth="3.2" strokeLinecap="round" strokeOpacity="0.88">
          <line x1={frame.x - 28} y1={frame.y - 6} x2={frame.x - 16} y2={frame.y - 6} />
          <line x1={frame.x + 16} y1={frame.y - 6} x2={frame.x + 28} y2={frame.y - 6} />
        </g>
      )}

      {/* Celebratory spark burst on brilliant !! double-tap or victory swirl */}
      {(frame.gesture === 'celebrate' || frame.gesture === 'swirl') && (frame.clicking || frame.pressing) && (
        <g stroke={palette.ring} strokeWidth="3.2" strokeLinecap="round" strokeOpacity="0.95">
          <line x1={frame.x - 24} y1={frame.y - 24} x2={frame.x - 36} y2={frame.y - 36} />
          <line x1={frame.x + 24} y1={frame.y - 24} x2={frame.x + 36} y2={frame.y - 36} />
          <line x1={frame.x + 28} y1={frame.y} x2={frame.x + 42} y2={frame.y} />
          <line x1={frame.x} y1={frame.y - 28} x2={frame.x} y2={frame.y - 42} />
        </g>
      )}

      {/* Crisp tilted streamer mouse pointer with subtle contrast shadow */}
      <g
        transform={`translate(${frame.x.toFixed(1)}, ${frame.y.toFixed(1)}) rotate(${frame.tiltDeg.toFixed(1)}) scale(${
          frame.clicking ? 0.98 : frame.pressing ? 1.04 : 1.12
        })`}
        style={{ filter: 'drop-shadow(0 3px 5px rgba(0,0,0,0.62))' }}
      >
        <path
          d="M0,0 L0,36 L9.5,27 L16.5,41.5 L22.5,38.5 L15.5,24 L28,24 Z"
          fill={palette.fill}
          stroke="#09090B"
          strokeWidth="3.2"
          strokeLinejoin="round"
        />
        <path
          d="M2.5,5.5 L2.5,29 L9.8,22.2 L16,35 L18.6,33.7 L12.4,20.9 L22,20.9 Z"
          fill={frame.pressing ? palette.ring : palette.fill}
          fillOpacity={frame.pressing ? 0.35 : 0}
        />
        {/* Tiny right-click dot indicator on the pointer shoulder */}
        {frame.pressing && (
          <circle
            cx="24"
            cy="8"
            r="5.6"
            fill={palette.ring}
            stroke="#09090B"
            strokeWidth="2.2"
          />
        )}
      </g>
    </svg>
  );
};
