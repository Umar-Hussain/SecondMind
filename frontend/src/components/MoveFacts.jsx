// The three facts that explain a mistake, in plain rows:
//   You played        the move from your game (red)
//   Your repertoire   what your own repertoire plays here (blue-grey; one row per repertoire)
//   Play instead      the better move (green)
// plus, above them, the moves of one of your real games that led to the position.
export default function MoveFacts({ line, played, playedNote, repertoire = [], better, betterNote, note }) {
  return (
    <div className="facts">
      {line && (
        <div className="facts-line">
          <span className="facts-label">Moves so far</span>
          <code>{line}</code>
        </div>
      )}
      <div className="fact bad">
        <span className="fact-label">You played</span>
        <b className="fact-move">{played}</b>
        <span className="fact-note">{playedNote}</span>
      </div>
      {repertoire.length > 0
        ? repertoire.map((r) => (
          <div className="fact rep" key={r.name}>
            <span className="fact-label">Your repertoire</span>
            <b className="fact-move">{r.moves.join(" or ")}</b>
            <span className="fact-note">in “{r.name}”</span>
          </div>
        ))
        : note && (
          <div className="fact rep">
            <span className="fact-label">Your repertoire</span>
            <b className="fact-move">–</b>
            <span className="fact-note">{note}</span>
          </div>
        )}
      {better && (
        <div className="fact good">
          <span className="fact-label">Play instead</span>
          <b className="fact-move">{better}</b>
          <span className="fact-note">{betterNote}</span>
        </div>
      )}
    </div>
  );
}
