import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Chess, Color, Move, PieceSymbol, Square } from 'chess.js';
import { ChessPieceSvg } from './ChessPieces';
import { MoveClassification, PIECE_NAMES_VI } from '../../engine/chessCore';

export interface BoardArrow {
  from: Square;
  to: Square;
  color: string;
  dashed?: boolean;
  step?: number;
  side?: 'shiro' | 'opponent';
  label?: string;
  curveOffset?: number;
  drawProgress?: number; // 0..1 progressive reveal synchronized with cursor
}

export interface BoardCircle {
  square: Square;
  color: string;
  kind?: 'target' | 'king' | 'brilliant' | 'threat' | 'player';
  sketchProgress?: number; // 0..1 progressive lasso reveal synchronized with cursor
}

export interface QueuedPremoveItem {
  from: Square;
  to: Square;
  promotion?: PieceSymbol;
}

interface ChessBoardViewProps {
  fen: string;
  orientation: Color;
  playerColor: Color;
  isPlayerTurn: boolean;
  isThinking: boolean;
  lastMove: { from: Square; to: Square } | null;
  lastMoveBadge: { square: Square; classification: MoveClassification } | null;
  evalWhite: number;
  mate: number | null;
  arrows: BoardArrow[];
  circles?: BoardCircle[];
  intentTrigger?: string;
  hangingSquares: Square[];
  onPlayerMove: (from: Square, to: Square, promotion?: PieceSymbol) => void;
  premoveQueue?: QueuedPremoveItem[];
  onQueuePremove?: (from: Square, to: Square, promotion?: PieceSymbol) => void;
  onClearPremoves?: () => void;
  overlayChildren?: React.ReactNode;
}

const FILES = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'] as const;
const RANKS = ['8', '7', '6', '5', '4', '3', '2', '1'] as const;

function squareToCoord(sq: Square, orientation: Color): { x: number; y: number } {
  const fIdx = sq.charCodeAt(0) - 97; // 0..7
  const rIdx = 8 - parseInt(sq[1], 10); // 0..7 (rank 8 = 0)
  const col = orientation === 'w' ? fIdx : 7 - fIdx;
  const row = orientation === 'w' ? rIdx : 7 - rIdx;
  return { x: col * 100 + 50, y: row * 100 + 50 };
}

export const ChessBoardView: React.FC<ChessBoardViewProps> = ({
  fen,
  orientation,
  playerColor,
  isPlayerTurn,
  isThinking,
  lastMove,
  lastMoveBadge,
  evalWhite,
  mate,
  arrows,
  circles = [],
  intentTrigger = 'none',
  hangingSquares,
  onPlayerMove,
  premoveQueue = [],
  onQueuePremove,
  onClearPremoves,
  overlayChildren,
}) => {
  const [selectedSq, setSelectedSq] = useState<Square | null>(null);
  const [premoveSelectedSq, setPremoveSelectedSq] = useState<Square | null>(null);
  const [pendingPromotion, setPendingPromotion] = useState<{ from: Square; to: Square } | null>(null);
  const [playerArrows, setPlayerArrows] = useState<BoardArrow[]>([]);
  const [playerCircles, setPlayerCircles] = useState<BoardCircle[]>([]);
  const rightDragFromRef = useRef<Square | null>(null);
  const lastMoveSigRef = useRef<string>('');

  useEffect(() => {
    // Clear player right-click drawings only when an actual move happens (never mid-animation)
    const sig = lastMove ? `${lastMove.from}-${lastMove.to}` : '';
    if (sig && sig !== lastMoveSigRef.current) {
      lastMoveSigRef.current = sig;
      setPlayerArrows([]);
      setPlayerCircles([]);
      setPremoveSelectedSq(null);
    }
  }, [lastMove]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSelectedSq(null);
        setPremoveSelectedSq(null);
        setPlayerArrows([]);
        setPlayerCircles([]);
        onClearPremoves?.();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClearPremoves]);

  const chess = useMemo(() => new Chess(fen), [fen]);
  const board = chess.board();
  const inCheck = chess.inCheck();
  const turn = chess.turn();

  const legalMovesFromSelected = useMemo(() => {
    if (!selectedSq || !isPlayerTurn || isThinking) return new Map<Square, Move[]>();
    const moves = chess.moves({ square: selectedSq, verbose: true });
    const map = new Map<Square, Move[]>();
    for (const m of moves) {
      const existing = map.get(m.to) || [];
      existing.push(m);
      map.set(m.to, existing);
    }
    return map;
  }, [chess, selectedSq, isPlayerTurn, isThinking]);

  const kingInCheckSq = useMemo(() => {
    if (!inCheck) return null;
    for (let r = 0; r < 8; r++) {
      for (let c = 0; c < 8; c++) {
        const cell = board[r][c];
        if (cell && cell.type === 'k' && cell.color === turn) {
          return cell.square;
        }
      }
    }
    return null;
  }, [board, inCheck, turn]);

  const hangingSet = useMemo(() => new Set(hangingSquares), [hangingSquares]);

  const premoveSquares = useMemo(() => {
    const s = new Set<Square>();
    for (const pm of premoveQueue) {
      s.add(pm.from);
      s.add(pm.to);
    }
    return s;
  }, [premoveQueue]);

  const handleSquareClick = (sq: Square) => {
    if (playerArrows.length > 0 || playerCircles.length > 0) {
      setPlayerArrows([]);
      setPlayerCircles([]);
    }
    if (!isPlayerTurn || isThinking) {
      setSelectedSq(null);
      if (onQueuePremove && premoveQueue.length < 3) {
        if (premoveSelectedSq && premoveSelectedSq !== sq) {
          onQueuePremove(premoveSelectedSq, sq);
          setPremoveSelectedSq(null);
          return;
        }
        const piece = chess.get(sq);
        const queuedDest = premoveQueue.some((pm) => pm.to === sq);
        if ((piece && piece.color === playerColor) || queuedDest) {
          setPremoveSelectedSq(sq === premoveSelectedSq ? null : sq);
          return;
        }
      }
      setPremoveSelectedSq(null);
      return;
    }

    // If clicking a legal destination for the selected piece -> execute move
    const targetMoves = legalMovesFromSelected.get(sq);
    if (selectedSq && targetMoves && targetMoves.length > 0) {
      if (targetMoves.some((m) => Boolean(m.promotion))) {
        setPendingPromotion({ from: selectedSq, to: sq });
        return;
      }
      setSelectedSq(null);
      onPlayerMove(selectedSq, sq);
      return;
    }

    // Otherwise select own piece
    const piece = chess.get(sq);
    if (piece && piece.color === playerColor) {
      setSelectedSq(sq === selectedSq ? null : sq);
    } else {
      setSelectedSq(null);
    }
  };

  const handlePromotionChoice = (promo: PieceSymbol) => {
    if (!pendingPromotion) return;
    const { from, to } = pendingPromotion;
    setPendingPromotion(null);
    setSelectedSq(null);
    onPlayerMove(from, to, promo);
  };

  // Vertical Eval Bar height calculation (from bottom perspective)
  const whitePct =
    mate !== null
      ? mate === 0
        ? 50
        : mate > 0
          ? 98
          : 2
      : Math.max(4, Math.min(96, 50 + (100 / Math.PI) * Math.atan(evalWhite / 2.8)));

  const bottomPct = orientation === 'w' ? whitePct : 100 - whitePct;
  const evalLabel =
    mate !== null
      ? mate === 0
        ? '#'
        : `${mate > 0 ? '+' : '-'}M${Math.abs(mate)}`
      : `${evalWhite >= 0 ? '+' : ''}${evalWhite.toFixed(1)}`;

  const displayRows = orientation === 'w' ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];
  const displayCols = orientation === 'w' ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];

  return (
    <div className="flex items-stretch gap-3 w-full max-w-[720px] select-none">
      {/* Sleek 12px Live Evaluation Bar (SHARED_OVERLAY_UI_SPEC) */}
      <div
        className="w-3 rounded-full overflow-hidden bg-[#18181b] border border-[#27272a] flex flex-col justify-between relative shrink-0"
        aria-label={`Đánh giá thế cờ ${evalLabel}`}
        title={`Eval: ${evalLabel}`}
      >
        {/* Top fill */}
        <div
          className="w-full transition-all duration-300 ease-out"
          style={{
            height: `${100 - bottomPct}%`,
            backgroundColor: orientation === 'w' ? '#18181b' : '#e4e4e7',
          }}
        />
        {/* Bottom fill */}
        <div
          className="w-full transition-all duration-300 ease-out"
          style={{
            height: `${bottomPct}%`,
            backgroundColor: orientation === 'w' ? '#e4e4e7' : '#18181b',
          }}
        />
        {/* Center zero hairline */}
        <div className="absolute left-0 right-0 top-1/2 h-[1px] bg-[#6366f1]/70 pointer-events-none" />
      </div>

      {/* 8x8 Interactive Chessboard */}
      <div
        data-testid="chess-board"
        onContextMenu={(e) => e.preventDefault()}
        className="relative flex-1 aspect-square rounded-xl overflow-hidden border border-[#27272a] shadow-[0_12px_40px_rgba(0,0,0,0.5)] bg-[#121215]"
      >
        <div className="w-full h-full grid grid-cols-8 grid-rows-8">
          {displayRows.map((rIdx, visualRow) =>
            displayCols.map((cIdx, visualCol) => {
              const sq = `${FILES[cIdx]}${RANKS[rIdx]}` as Square;
              const isLight = (rIdx + cIdx) % 2 === 0;
              const cell = board[rIdx][cIdx];
              const isSelected = selectedSq === sq || premoveSelectedSq === sq;
              const isQueuedPremoveSq = premoveSquares.has(sq);
              const isLast = lastMove && (lastMove.from === sq || lastMove.to === sq);
              const isLegalDest = legalMovesFromSelected.has(sq);
              const isCheckedKing = kingInCheckSq === sq;
              const isHanging = hangingSet.has(sq);
              const hasBadge = lastMoveBadge && lastMoveBadge.square === sq;

              let bgColor = isLight ? '#e8e4da' : '#6f7c8a';
              if (isQueuedPremoveSq) {
                bgColor = isLight ? '#e9d5ff' : '#7e22ce';
              } else if (isSelected) {
                bgColor = isLight ? '#c7d2fe' : '#6366f1';
              } else if (isLast) {
                bgColor = isLight ? '#dde1ee' : '#8592ad';
              }

              const ariaLabel = cell
                ? `Ô ${sq} ${PIECE_NAMES_VI[cell.type]} ${cell.color === 'w' ? 'trắng' : 'đen'}`
                : `Ô trống ${sq}`;

              return (
                <button
                  key={sq}
                  type="button"
                  data-square={sq}
                  aria-label={ariaLabel}
                  onClick={() => handleSquareClick(sq)}
                  onMouseDown={(e) => {
                    if (e.button === 2) {
                      rightDragFromRef.current = sq;
                    }
                  }}
                  onMouseUp={(e) => {
                    if (e.button === 2 && rightDragFromRef.current) {
                      const fromSq = rightDragFromRef.current;
                      rightDragFromRef.current = null;
                      if (fromSq === sq) {
                        if (premoveQueue.length > 0 && isThinking && !isPlayerTurn) {
                          onClearPremoves?.();
                        }
                        setPlayerCircles((prev) =>
                          prev.some((c) => c.square === sq)
                            ? prev.filter((c) => c.square !== sq)
                            : [...prev, { square: sq, color: '#F59E0B', kind: 'player' }]
                        );
                      } else {
                        setPlayerArrows((prev) =>
                          prev.some((a) => a.from === fromSq && a.to === sq)
                            ? prev.filter((a) => !(a.from === fromSq && a.to === sq))
                            : [...prev, { from: fromSq, to: sq, color: '#F59E0B' }]
                        );
                      }
                    }
                  }}
                  className="relative w-full h-full flex items-center justify-center focus-visible:outline-2 focus-visible:outline-[#C89B54] focus-visible:z-20 cursor-pointer p-0 border-0"
                  style={{ backgroundColor: bgColor }}
                >
                  {/* Check danger radial halo */}
                  {isCheckedKing && (
                    <div
                      className="pointer-events-none absolute inset-0"
                      style={{
                        background: 'radial-gradient(circle, rgba(220,38,38,0.78) 0%, rgba(220,38,38,0.22) 68%, transparent 100%)',
                      }}
                    />
                  )}

                  {/* Hanging piece subtle corner alert */}
                  {isHanging && !isCheckedKing && (
                    <div
                      className="pointer-events-none absolute inset-[2px] rounded-sm"
                      style={{ boxShadow: 'inset 0 0 0 2px rgba(220, 38, 38, 0.55)' }}
                    />
                  )}

                  {/* Rank & File coordinates */}
                  {visualCol === 0 && (
                    <span
                      className="pointer-events-none absolute top-0.5 left-1 text-[10px] font-mono-num font-bold leading-none"
                      style={{ color: isLight ? '#5C6F60' : '#E8E0CC' }}
                    >
                      {RANKS[rIdx]}
                    </span>
                  )}
                  {visualRow === 7 && (
                    <span
                      className="pointer-events-none absolute bottom-0.5 right-1 text-[10px] font-mono-num font-bold leading-none"
                      style={{ color: isLight ? '#5C6F60' : '#E8E0CC' }}
                    >
                      {FILES[cIdx]}
                    </span>
                  )}

                  {/* Legal destination dot or capture ring */}
                  {isLegalDest && !cell && (
                    <span className="pointer-events-none w-[28%] h-[28%] rounded-full bg-[#0B0D11]/30" />
                  )}
                  {isLegalDest && cell && (
                    <span className="pointer-events-none absolute inset-[6%] rounded-full border-[4px] border-[#0B0D11]/32" />
                  )}

                  {/* Piece SVG */}
                  {cell && (
                    <div className="relative z-10 w-[86%] h-[86%] transition-transform duration-150">
                      <ChessPieceSvg type={cell.type} color={cell.color} />
                    </div>
                  )}

                  {/* Chess.com / WintrCat move classification circle badge */}
                  {hasBadge && lastMoveBadge && (
                    <span
                      className="pointer-events-none absolute -top-0.5 -right-0.5 z-20 min-w-[20px] h-[20px] px-1 rounded-full text-[10px] font-bold text-white flex items-center justify-center shadow-md border border-white/80"
                      style={{ backgroundColor: lastMoveBadge.classification.color }}
                      title={lastMoveBadge.classification.labelVi}
                    >
                      {lastMoveBadge.classification.sym}
                    </span>
                  )}
                </button>
              );
            })
          )}
        </div>

        {/* SVG Tactical / Intent Arrows & Target Circles (Streamer multi-ply style) */}
        {(arrows.length > 0 || playerArrows.length > 0 || premoveQueue.length > 0 || circles.length > 0 || playerCircles.length > 0) && (() => {
          const premoveOverlayArrows: BoardArrow[] = premoveQueue.map((pm, i) => ({
            from: pm.from,
            to: pm.to,
            color: i === 0 ? '#A855F7' : '#C084FC',
            dashed: true,
            label: premoveQueue.length > 1 ? `P${i + 1}` : undefined,
            step: i + 1,
          }));
          const allArrows = [...arrows, ...premoveOverlayArrows, ...playerArrows];
          const uniqueColors = Array.from(new Set(allArrows.map((a) => a.color)));
          const markerIdForColor = (color: string) => `arrow-head-${color.replace(/[^a-zA-Z0-9]/g, '')}`;
          return (
          <svg
            viewBox="0 0 800 800"
            className="pointer-events-none absolute inset-0 w-full h-full z-20"
            data-testid="board-arrows-svg"
            data-intent-trigger={intentTrigger}
          >
            <defs>
              {uniqueColors.map((col) => (
                <marker
                  key={col}
                  id={markerIdForColor(col)}
                  markerWidth="3.6"
                  markerHeight="3.6"
                  refX="2.3"
                  refY="1.8"
                  orient="auto"
                >
                  <path d="M0,0.15 L3.6,1.8 L0,3.45 L0.7,1.8 Z" fill={col} />
                </marker>
              ))}
            </defs>
            {[...circles, ...playerCircles].map((c, idx) => {
              const p = squareToCoord(c.square, orientation);
              const r = c.kind === 'king' ? 44 : 42;
              const circ = 2 * Math.PI * r;
              const prog = c.sketchProgress ?? 1;
              if (prog <= 0.02) return null;
              const dashOffset = circ * (1 - Math.min(1, prog));
              return (
                <g key={`c-${idx}-${c.square}`}>
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={r}
                    fill="none"
                    stroke={c.color}
                    strokeWidth={c.kind === 'brilliant' ? 6.8 : 6}
                    strokeOpacity={c.kind === 'player' ? 0.85 : 0.86}
                    strokeLinecap="round"
                    strokeDasharray={prog < 0.99 ? `${circ.toFixed(1)} ${circ.toFixed(1)}` : undefined}
                    strokeDashoffset={prog < 0.99 ? dashOffset.toFixed(1) : undefined}
                    transform={`rotate(-82 ${p.x} ${p.y})`}
                  />
                  {c.kind === 'king' && prog >= 0.98 && (
                    <circle
                      cx={p.x}
                      cy={p.y}
                      r={r + 5}
                      fill="none"
                      stroke={c.color}
                      strokeWidth={2.5}
                      strokeOpacity={0.35}
                      strokeDasharray="10 8"
                    />
                  )}
                </g>
              );
            })}
            {allArrows.map((a, idx) => {
              const prog = a.drawProgress ?? 1;
              if (prog <= 0.02) return null;
              const p1 = squareToCoord(a.from, orientation);
              const p2 = squareToCoord(a.to, orientation);
              const dx = p2.x - p1.x;
              const dy = p2.y - p1.y;
              const df = Math.abs(a.from.charCodeAt(0) - a.to.charCodeAt(0));
              const dr = Math.abs(parseInt(a.from[1], 10) - parseInt(a.to[1], 10));
              const isKnightMove = (df === 1 && dr === 2) || (df === 2 && dr === 1);
              const len = Math.hypot(dx, dy) || 1;
              const shrink = 18;
              let endX = p2.x - (dx / len) * shrink;
              let endY = p2.y - (dy / len) * shrink;
              let cx: number;
              let cy: number;
              let d: string;
              let lx: number;
              let ly: number;
              const t = Math.max(0.05, Math.min(1, prog));

              if (isKnightMove && !a.dashed && !a.curveOffset) {
                // Crisp L-bend curve matching desktop BoardCanvasOverlay knight arrows
                const cornerX = dr === 2 ? p1.x : p2.x;
                const cornerY = dr === 2 ? p2.y : p1.y;
                const v2x = p2.x - cornerX;
                const v2y = p2.y - cornerY;
                const l2 = Math.hypot(v2x, v2y) || 1;
                endX = p2.x - (v2x / l2) * shrink;
                endY = p2.y - (v2y / l2) * shrink;
                cx = cornerX;
                cy = cornerY;
                const q1x = p1.x + (cx - p1.x) * t;
                const q1y = p1.y + (cy - p1.y) * t;
                const c2x = cx + (endX - cx) * t;
                const c2y = cy + (endY - cy) * t;
                const tipX = q1x + (c2x - q1x) * t;
                const tipY = q1y + (c2y - q1y) * t;
                d = `M ${p1.x.toFixed(1)} ${p1.y.toFixed(1)} Q ${q1x.toFixed(1)} ${q1y.toFixed(1)} ${tipX.toFixed(1)} ${tipY.toFixed(1)}`;
                lx = cornerX * 0.56 + endX * 0.44;
                ly = cornerY * 0.56 + endY * 0.44;
              } else {
                const perpX = -dy / len;
                const perpY = dx / len;
                const curve = a.curveOffset ?? Math.min(18, len * 0.045);
                cx = (p1.x + endX) / 2 + perpX * curve;
                cy = (p1.y + endY) / 2 + perpY * curve;

                const q1x = p1.x + (cx - p1.x) * t;
                const q1y = p1.y + (cy - p1.y) * t;
                const c2x = cx + (endX - cx) * t;
                const c2y = cy + (endY - cy) * t;
                const tipX = q1x + (c2x - q1x) * t;
                const tipY = q1y + (c2y - q1y) * t;
                d = `M ${p1.x.toFixed(1)} ${p1.y.toFixed(1)} Q ${q1x.toFixed(1)} ${q1y.toFixed(1)} ${tipX.toFixed(1)} ${tipY.toFixed(1)}`;

                // Stagger badge positions slightly along curve so consecutive steps never overlap
                const lt = Math.min(0.72, Math.max(0.36, 0.48 + ((idx % 2) * 0.14 - 0.07)));
                lx = (1 - lt) * (1 - lt) * p1.x + 2 * (1 - lt) * lt * cx + lt * lt * endX;
                ly = (1 - lt) * (1 - lt) * p1.y + 2 * (1 - lt) * lt * cy + lt * lt * endY;
              }

              // Later plies slightly thinner so multi-ply sequences stay crisp & readable
              const stepIdx = a.step ?? 1;
              const isOpponent = a.side === 'opponent';
              const strokeW = isOpponent
                ? Math.max(5.8, 7.4 - (stepIdx - 1) * 0.35)
                : Math.max(7, 9.2 - (stepIdx - 1) * 0.4);
              const baseOpacity = Math.max(0.58, 0.9 - (stepIdx - 1) * 0.07);

              return (
                <g key={`a-${a.from}-${a.to}-${a.step ?? 'p'}-${idx}`}>
                  <path
                    d={d}
                    fill="none"
                    stroke="#09090B"
                    strokeWidth={strokeW + 2.8}
                    strokeLinecap="round"
                    strokeOpacity={a.dashed ? 0.2 : 0.32}
                  />
                  <path
                    d={d}
                    fill="none"
                    stroke={a.color}
                    strokeWidth={strokeW}
                    strokeDasharray={a.dashed ? '14 10' : undefined}
                    strokeLinecap="round"
                    strokeOpacity={baseOpacity}
                    markerEnd={`url(#${markerIdForColor(a.color)})`}
                  />
                  {a.label && prog >= 0.72 && (
                    <g transform={`translate(${lx.toFixed(1)}, ${ly.toFixed(1)})`}>
                      <circle
                        cx="0"
                        cy="0"
                        r="13"
                        fill={isOpponent ? '#181113' : '#09090B'}
                        fillOpacity="0.94"
                        stroke={a.color}
                        strokeWidth="2.6"
                      />
                      <text
                        x="0"
                        y="4.5"
                        textAnchor="middle"
                        fill="#FAFAFA"
                        fontSize="12.5"
                        fontWeight="800"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {a.label}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
          </svg>
          );
        })()}

        {/* Custom Overlay Slot (Calibration Grid / SigmaDrift Auto-Click Cursor) */}
        {overlayChildren}

        {/* Pawn Promotion Picker Overlay */}
        {pendingPromotion && (
          <div className="absolute inset-0 z-30 bg-[#0B0D11]/75 flex items-center justify-center p-4">
            <div className="bg-[#151923] border border-[#C89B54]/60 rounded-2xl p-4 shadow-2xl">
              <div className="text-xs font-semibold text-[#D6D0C4] text-center mb-3">
                Chọn quân phong cấp
              </div>
              <div className="flex items-center gap-2">
                {(['q', 'r', 'b', 'n'] as PieceSymbol[]).map((pt) => (
                  <button
                    key={pt}
                    type="button"
                    aria-label={`Phong ${PIECE_NAMES_VI[pt]}`}
                    onClick={() => handlePromotionChoice(pt)}
                    className="w-14 h-14 p-2 rounded-xl bg-[#1E2432] hover:bg-[#2A3245] border border-[#EDEAE4]/12 transition-colors cursor-pointer"
                  >
                    <ChessPieceSvg type={pt} color={playerColor} />
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
