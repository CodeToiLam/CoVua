import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Chess, Color, Move, PieceSymbol, Square } from 'chess.js';
import { ChessPieceSvg } from './ChessPieces';
import { MoveClassification, PIECE_NAMES_VI } from '../../engine/chessCore';

export interface BoardArrow {
  from: Square;
  to: Square;
  color: string;
  dashed?: boolean;
}

export interface BoardCircle {
  square: Square;
  color: string;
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
  hangingSquares: Square[];
  onPlayerMove: (from: Square, to: Square, promotion?: PieceSymbol) => void;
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
  hangingSquares,
  onPlayerMove,
  overlayChildren,
}) => {
  const [selectedSq, setSelectedSq] = useState<Square | null>(null);
  const [pendingPromotion, setPendingPromotion] = useState<{ from: Square; to: Square } | null>(null);
  const [playerArrows, setPlayerArrows] = useState<BoardArrow[]>([]);
  const [playerCircles, setPlayerCircles] = useState<BoardCircle[]>([]);
  const rightDragFromRef = useRef<Square | null>(null);

  useEffect(() => {
    // Clear player right-click drawings automatically when a new move is played
    setPlayerArrows([]);
    setPlayerCircles([]);
  }, [lastMove?.from, lastMove?.to, fen]);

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

  const handleSquareClick = (sq: Square) => {
    if (playerArrows.length > 0 || playerCircles.length > 0) {
      setPlayerArrows([]);
      setPlayerCircles([]);
    }
    if (!isPlayerTurn || isThinking) {
      setSelectedSq(null);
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
      ? mate > 0
        ? 98
        : 2
      : Math.max(4, Math.min(96, 50 + (100 / Math.PI) * Math.atan(evalWhite / 2.8)));

  const bottomPct = orientation === 'w' ? whitePct : 100 - whitePct;
  const evalLabel =
    mate !== null
      ? `${mate > 0 ? '+' : '-'}M${Math.abs(mate)}`
      : `${evalWhite >= 0 ? '+' : ''}${evalWhite.toFixed(1)}`;

  const displayRows = orientation === 'w' ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];
  const displayCols = orientation === 'w' ? [0, 1, 2, 3, 4, 5, 6, 7] : [7, 6, 5, 4, 3, 2, 1, 0];

  return (
    <div className="flex items-stretch gap-2.5 w-full max-w-[630px] select-none">
      {/* Vertical Live Evaluation Bar */}
      <div
        className="w-6 sm:w-7 rounded-lg overflow-hidden bg-[#1D222D] border border-[#EDEAE4]/12 flex flex-col justify-between relative shrink-0"
        aria-label={`Đánh giá thế cờ ${evalLabel}`}
      >
        {/* Top fill */}
        <div
          className="w-full transition-all duration-300 ease-out"
          style={{
            height: `${100 - bottomPct}%`,
            backgroundColor: orientation === 'w' ? '#1E232E' : '#EFECE4',
          }}
        />
        {/* Bottom fill */}
        <div
          className="w-full transition-all duration-300 ease-out"
          style={{
            height: `${bottomPct}%`,
            backgroundColor: orientation === 'w' ? '#EFECE4' : '#1E232E',
          }}
        />
        {/* Center zero hairline */}
        <div className="absolute left-0 right-0 top-1/2 h-[1.5px] bg-[#C89B54]/80 pointer-events-none" />
        {/* Numeric eval readout */}
        <span
          className={`absolute left-0 right-0 text-center text-[9px] font-mono-num font-bold leading-none pointer-events-none ${
            bottomPct >= 50
              ? orientation === 'w'
                ? 'bottom-1.5 text-[#14171F]'
                : 'bottom-1.5 text-[#EFECE4]'
              : orientation === 'w'
                ? 'top-1.5 text-[#EFECE4]'
                : 'top-1.5 text-[#14171F]'
          }`}
        >
          {evalLabel}
        </span>
      </div>

      {/* 8x8 Interactive Chessboard */}
      <div
        data-testid="chess-board"
        onContextMenu={(e) => e.preventDefault()}
        className="relative flex-1 aspect-square rounded-xl overflow-hidden border border-[#EDEAE4]/14 shadow-[0_18px_50px_rgba(0,0,0,0.55)] bg-[#131720]"
      >
        <div className="w-full h-full grid grid-cols-8 grid-rows-8">
          {displayRows.map((rIdx, visualRow) =>
            displayCols.map((cIdx, visualCol) => {
              const sq = `${FILES[cIdx]}${RANKS[rIdx]}` as Square;
              const isLight = (rIdx + cIdx) % 2 === 0;
              const cell = board[rIdx][cIdx];
              const isSelected = selectedSq === sq;
              const isLast = lastMove && (lastMove.from === sq || lastMove.to === sq);
              const isLegalDest = legalMovesFromSelected.has(sq);
              const isCheckedKing = kingInCheckSq === sq;
              const isHanging = hangingSet.has(sq);
              const hasBadge = lastMoveBadge && lastMoveBadge.square === sq;

              let bgColor = isLight ? '#E8E0CC' : '#647868';
              if (isSelected) {
                bgColor = isLight ? '#E7C873' : '#B8953E';
              } else if (isLast) {
                bgColor = isLight ? '#DFD396' : '#8C9658';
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
                        setPlayerCircles((prev) =>
                          prev.some((c) => c.square === sq)
                            ? prev.filter((c) => c.square !== sq)
                            : [...prev, { square: sq, color: '#F59E0B' }]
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

        {/* SVG Tactical / Intent Arrows & Target Circles (Chess.com style) */}
        {(arrows.length > 0 || playerArrows.length > 0 || circles.length > 0 || playerCircles.length > 0) && (
          <svg viewBox="0 0 800 800" className="pointer-events-none absolute inset-0 w-full h-full z-20" data-testid="board-arrows-svg">
            <defs>
              {[...arrows, ...playerArrows].map((a, idx) => (
                <marker
                  key={`m-${idx}`}
                  id={`arrow-head-${idx}`}
                  markerWidth="3.8"
                  markerHeight="3.8"
                  refX="2.3"
                  refY="1.9"
                  orient="auto"
                >
                  <path d="M0,0 L3.8,1.9 L0,3.8 Z" fill={a.color} />
                </marker>
              ))}
            </defs>
            {[...circles, ...playerCircles].map((c, idx) => {
              const p = squareToCoord(c.square, orientation);
              return (
                <circle
                  key={`c-${idx}-${c.square}`}
                  cx={p.x}
                  cy={p.y}
                  r={42}
                  fill="none"
                  stroke={c.color}
                  strokeWidth={6}
                  strokeOpacity={0.82}
                />
              );
            })}
            {[...arrows, ...playerArrows].map((a, idx) => {
              const p1 = squareToCoord(a.from, orientation);
              const p2 = squareToCoord(a.to, orientation);
              const dx = p2.x - p1.x;
              const dy = p2.y - p1.y;
              const len = Math.hypot(dx, dy) || 1;
              const shrink = 18;
              const x2 = p2.x - (dx / len) * shrink;
              const y2 = p2.y - (dy / len) * shrink;
              return (
                <line
                  key={`a-${idx}-${a.from}-${a.to}`}
                  x1={p1.x}
                  y1={p1.y}
                  x2={x2}
                  y2={y2}
                  stroke={a.color}
                  strokeWidth={a.dashed ? 7.5 : 10}
                  strokeDasharray={a.dashed ? '14 10' : undefined}
                  strokeLinecap="round"
                  strokeOpacity={0.78}
                  markerEnd={`url(#arrow-head-${idx})`}
                />
              );
            })}
          </svg>
        )}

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
