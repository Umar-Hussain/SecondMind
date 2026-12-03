import { useEffect, useState } from "react";
import { Chessboard } from "react-chessboard";
import { Chess } from "chess.js";
import EvalBar from "./EvalBar.jsx";

// Board colours come from the theme tokens (--board-light / --board-dark).
const LIGHT = { backgroundColor: "var(--board-light)" };
const DARK = { backgroundColor: "var(--board-dark)" };

// Interactive board. Moves are validated client-side with chess.js; the parent
// gets the attempted move. In explore mode the board also keeps its own position
// so the user can try lines without changing the parent state.
//
// A piece can be moved by dragging it OR by clicking it and then clicking the target square
// (the library itself only reports clicks, so click-to-move is done here). The selected piece
// and the squares it can go to are highlighted.
//   canDrag(piece)   limits which pieces may be moved (piece like "wN"); used by the trainers;
//   onLockedClick()  is called when the user clicks a piece while moving is not allowed.
export default function Board({ fen, orientation = "white", arrows = [], onMove, explore = true, width, highlight,
                                evaluation, max = 520, canDrag, onLockedClick }) {
  const showBar = evaluation !== undefined; // pass null while the engine is still thinking
  const [position, setPosition] = useState(fen);
  const [size, setSize] = useState(width || 440);
  const [selected, setSelected] = useState(null); // square of the piece picked up by a click

  useEffect(() => { setPosition(fen); setSelected(null); }, [fen]);
  useEffect(() => {
    if (width) return undefined;
    const fit = () => setSize(Math.max(260, Math.min(max, window.innerWidth - (showBar ? 70 : 40), window.innerHeight - 120)));
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [width, max]);

  const allowed = (pieceCode) => (canDrag ? canDrag(pieceCode) : true);

  // Plays from -> to if it is legal; returns whether it was played.
  function tryMove(from, to, piece) {
    const game = new Chess(position);
    let move = null;
    try {
      const promotion = piece && piece[1] === "P" && (to[1] === "8" || to[1] === "1") ? "q" : undefined;
      move = game.move({ from, to, promotion });
    } catch {
      return false; // illegal move: chess.js throws, the piece snaps back
    }
    if (explore) setPosition(game.fen());
    setSelected(null);
    onMove && onMove({ uci: move.from + move.to + (move.promotion || ""), san: move.san, fen: game.fen(), from: position });
    return true;
  }

  function onSquareClick(square, piece) {
    const game = new Chess(position);
    const here = game.get(square);
    const code = here ? `${here.color}${here.type.toUpperCase()}` : null;
    if (selected && selected !== square) {
      const mine = game.get(selected);
      if (mine && tryMove(selected, square, `${mine.color}${mine.type.toUpperCase()}`)) return;
    }
    if (here && here.color === game.turn()) {
      if (!allowed(code)) { onLockedClick && onLockedClick(); setSelected(null); return; }
      setSelected(selected === square ? null : square);
    } else {
      setSelected(null);
      if (here && onLockedClick && !allowed(code)) onLockedClick();
    }
  }

  const squareStyles = {};
  if (highlight) {
    squareStyles[highlight.slice(0, 2)] = { background: "rgba(var(--accent-rgb), .36)" };
    squareStyles[highlight.slice(2, 4)] = { background: "rgba(var(--accent-rgb), .36)" };
  }
  if (selected) {
    squareStyles[selected] = { background: "rgba(var(--accent-rgb), .55)" };
    try {
      for (const m of new Chess(position).moves({ square: selected, verbose: true })) {
        const capture = Boolean(m.captured);
        squareStyles[m.to] = capture
          ? { background: "radial-gradient(circle, transparent 58%, rgba(var(--accent-rgb), .6) 60%)" }
          : { background: "radial-gradient(circle, rgba(var(--accent-rgb), .6) 20%, transparent 23%)" };
      }
    } catch { /* ignore: an odd position just shows no dots */ }
  }

  return (
    <div className="board">
      <div className="board-row">
      {showBar && <EvalBar evaluation={evaluation} orientation={orientation} height={width || size} />}
      <Chessboard
        position={position}
        onPieceDrop={(from, to, piece) => tryMove(from, to, piece)}
        onSquareClick={onSquareClick}
        onPieceDragBegin={(piece, square) => setSelected(null)}
        isDraggablePiece={canDrag ? ({ piece }) => canDrag(piece) : undefined}
        boardOrientation={orientation}
        boardWidth={width || size}
        customArrows={arrows}
        customLightSquareStyle={LIGHT}
        customDarkSquareStyle={DARK}
        customSquareStyles={squareStyles}
        customBoardStyle={{ borderRadius: "6px", boxShadow: "var(--shadow-2)" }}
        animationDuration={150}
      />
      </div>
      {explore && position !== fen && (
        <button className="link" onClick={() => { setPosition(fen); onMove && onMove({ reset: true, fen }); }}>
          ↺ back to the position
        </button>
      )}
    </div>
  );
}

// "e2e4" -> ["e2", "e4", color] for react-chessboard arrows.
export function arrow(uci, color) {
  return uci ? [uci.slice(0, 2), uci.slice(2, 4), color] : null;
}
