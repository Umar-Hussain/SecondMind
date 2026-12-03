import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Chess } from "chess.js";
import { api } from "../api.js";
import Board, { arrow } from "../components/Board.jsx";
import MoveBadge, { pawns } from "../components/MoveBadge.jsx";
import Brand from "../components/Brand.jsx";
import { ARROW } from "../components/arrowColors.js";

// Opening trainer for one course (a repertoire). Full-screen like a trainer app: a "Leave"
// button and a progress bar on top, the board on the left, a coach panel on the right.
//
// A repertoire is split into LINES (every path to a position with no stored move):
//   Learn    : play through every line. The opponent's moves are played for you; on your turn the
//              board shows the move with an arrow and the coach explains it. A finished line is learned.
//   Practice : the same lines without arrows, for lines you have learned. Hints cost nothing but
//              mistakes are counted, and the lines you miss most are asked more often.
// "Edit lines" opens the repertoire editor (Workspace) for your own openings.
const PIECE = { p: "pawn", n: "knight", b: "bishop", r: "rook", q: "queen", k: "king" };

const sideName = (c) => (c === "white" ? "White" : "Black");
const mv = (u) => ({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] });

function fenAt(line, n) {
  const g = new Chess();
  line.uci.slice(0, n).forEach((u) => g.move(mv(u)));
  return g.fen();
}

export default function Course({ repId, user, onBack, onEdit, onOpen }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [mode, setMode] = useState("intro"); // intro | learn | practice
  const [lineId, setLineId] = useState(null);
  const [ply, setPly] = useState(0);
  const [bad, setBad] = useState(null);
  const [hint, setHint] = useState(0); // practice: 0 none, 1 which piece, 2 the move
  const [coach, setCoach] = useState(null); // {kind, text, prompt, badge}
  const [mistakes, setMistakes] = useState(0);
  const [done, setDone] = useState(false);
  const [flipped, setFlipped] = useState(false);
  const mistakesRef = useRef(0);
  mistakesRef.current = mistakes;

  const load = useCallback(() => api.get(`/repertoires/${repId}/lines`).then(setData).catch((e) => setError(e.message)), [repId]);
  useEffect(() => { setMode("intro"); setLineId(null); setData(null); load(); }, [load]);

  const lines = data?.lines || [];
  const line = lines.find((l) => l.id === lineId) || null;
  const color = data?.color || "white";
  const myParity = color === "white" ? 0 : 1;
  const userTurn = Boolean(line) && ply < line.uci.length && ply % 2 === myParity;
  const expected = line && ply < line.uci.length ? line.uci[ply] : null;
  const learnedCount = data?.learned || 0;
  const total = data?.total || 0;
  const editable = data && (!data.is_library || user.role === "admin");

  const fen = useMemo(() => (line ? fenAt(line, ply) : new Chess().fen()), [line, ply]);
  const shownFen = useMemo(() => {
    if (!bad) return fen;
    const g = new Chess(fen);
    g.move(mv(bad.uci));
    return g.fen();
  }, [fen, bad]);

  function opponentText(l, i) {
    return `${sideName(color === "white" ? "black" : "white")} plays ${l.san[i]}.${l.notes?.[i] ? ` ${l.notes[i]}` : ""}`;
  }
  function promptFor(l, i, m) {
    if (i >= l.uci.length || i % 2 !== myParity) return null;
    return m === "learn" ? `Your move: play ${l.san[i]}.` : "Your move. What does your repertoire play here?";
  }

  const startLine = useCallback((l, m) => {
    setMode(m);
    setLineId(l.id);
    setPly(0);
    setBad(null);
    setHint(0);
    setMistakes(0);
    setDone(false);
    setCoach({ kind: "info", text: l.label ? `${l.label}.` : "", prompt: promptFor(l, 0, m), note: m === "learn" && l.notes?.[0] ? l.notes[0] : null });
  }, [myParity, color]); // eslint-disable-line react-hooks/exhaustive-deps

  // The opponent's moves are played for you; when the line ends it is recorded.
  useEffect(() => {
    if (!line || mode === "intro" || bad || done) return undefined;
    if (ply >= line.uci.length) {
      setDone(true);
      const learned = mode === "learn" || mistakesRef.current === 0 || line.learned;
      api.post(`/repertoires/${repId}/lines/${line.id}`, { learned, mistakes: mistakesRef.current })
        .then(() => load()).catch(() => {});
      setCoach({ kind: "done", text: mode === "learn" ? "Line learned!" : mistakesRef.current ? `Line done with ${mistakesRef.current} mistake${mistakesRef.current === 1 ? "" : "s"}.` : "Perfect! No mistakes.",
        note: line.san.map((s, i) => (i % 2 === 0 ? `${i / 2 + 1}.${s}` : s)).join(" ") });
      return undefined;
    }
    if (userTurn) return undefined;
    const t = setTimeout(() => {
      setPly((p) => p + 1);
      setCoach({ kind: "info", text: opponentText(line, ply), prompt: promptFor(line, ply + 1, mode) });
    }, ply === 0 ? 450 : 700);
    return () => clearTimeout(t);
  }, [line, mode, ply, bad, done, userTurn]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => setHint(0), [ply, lineId]);

  function onMove(m) {
    if (m.reset || !userTurn || bad || done) return;
    if (m.uci === expected) {
      setPly(ply + 1);
      setHint(0);
      setCoach({ kind: "good", text: `${m.san} is right.`, note: line.notes?.[ply] || null,
        badge: { kind: "book", symbol: "📖", label: "Book move" } });
    } else {
      setMistakes((n) => n + 1);
      setBad({ uci: m.uci, san: m.san });
      setTimeout(() => setBad(null), 900);
      setCoach({ kind: "bad", uci: m.uci, text: mode === "learn" ? `Not this one. Follow the green arrow: ${line.san[ply]}.` : `${m.san} is not in your repertoire here. Try again.`,
        prompt: null });
      api.get(`/annotate?fen=${encodeURIComponent(fen)}&move=${m.uci}`).then((a) => setCoach((c) => (c?.uci === m.uci
        ? { ...c, badge: a, text: mode === "learn" ? c.text : a.loss_cp <= 30
          ? `${m.san} is a fine move, but it is not in your repertoire. Try again.`
          : `${m.san} costs ${pawns(a.loss_cp).replace("+", "")} pawns and is not in your repertoire. Try again.` } : c))).catch(() => {});
    }
  }

  function showHint() {
    if (!expected) return;
    const piece = new Chess(fen).move(mv(expected)).piece;
    if (hint === 0) {
      setHint(1);
      setCoach((c) => ({ ...c, kind: "hint", text: `Hint: move your ${PIECE[piece]}.`, badge: null, note: null }));
    } else {
      setHint(2);
      setCoach((c) => ({ ...c, kind: "hint", text: `The move is ${line.san[ply]}.`, badge: null, note: null }));
    }
  }

  const nextUnlearned = (after) => {
    const idx = after ? lines.findIndex((l) => l.id === after.id) : -1;
    return [...lines.slice(idx + 1), ...lines.slice(0, idx + 1)].find((l) => !l.learned && l.id !== after?.id) || null;
  };
  function learn(from) {
    const next = nextUnlearned(from) || (from ? null : lines[0]);
    if (next) startLine(next, "learn");
    else setCoach({ kind: "done", text: "Every line is learned. Switch to Practice to test yourself.", prompt: null });
  }
  function practice(from) {
    const pool = lines.filter((l) => l.learned && l.id !== from?.id);
    const bag = pool.length ? pool : lines.filter((l) => l.learned);
    if (!bag.length) return;
    // lines you miss more often are asked more often
    const weights = bag.map((l) => 1 + l.mistakes);
    let r = Math.random() * weights.reduce((a, b) => a + b, 0);
    const pick = bag.find((_, i) => (r -= weights[i]) <= 0) || bag[0];
    startLine(pick, "practice");
  }
  async function addToMine() {
    try {
      const copy = await api.post(`/library/${repId}/copy`, { name: data.name });
      onOpen(copy.id);
    } catch (e) {
      setError(e.message);
    }
  }

  if (error && !data) return <div className="alert">{error}</div>;
  if (!data) return <p className="muted">Loading…</p>;

  const myColor = color === "white" ? "w" : "b";
  const arrows = line && userTurn && !bad && !done && (mode === "learn" || hint === 2) ? [arrow(expected, ARROW.good)] : [];
  const highlight = bad ? bad.uci : line && userTurn && mode === "practice" && hint === 1 && expected ? expected.slice(0, 2).repeat(2) : line && ply > 0 ? line.uci[ply - 1] : null;
  const pct = total ? Math.round((100 * learnedCount) / total) : 0;
  const learnedLines = lines.filter((l) => l.learned).length;

  return (
    <section className="course fade-in">
      <div className="course-top">
        <button className="leave" onClick={onBack}><span aria-hidden="true">‹</span> Leave</button>
        <div className="course-title">
          <span className="ct-book" aria-hidden="true">📖</span>
          <b>{data.name}</b>
          <span className={`op-side ${color}`}><i />{sideName(color)}</span>
        </div>
        <div className="course-progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={learnedCount}
          aria-label={`${learnedCount} of ${total} lines learned`}>
          <span style={{ width: `${pct}%` }} />
        </div>
        <span className="course-count">{learnedCount}/{total}</span>
      </div>

      <div className="course-body">
        <div className="course-board">
          <Board max={600} fen={shownFen} orientation={flipped ? (color === "white" ? "black" : "white") : color} explore={false}
            highlight={highlight} arrows={arrows} onMove={onMove}
            canDrag={line && mode !== "intro" ? (p) => userTurn && !bad && !done && p[0] === myColor : () => false}
            onLockedClick={mode === "intro" || !line ? () => learn(null) : undefined} />
          <div className="course-board-bar">
            {line ? (
              <div className="course-moves" aria-label="Moves so far">
                {line.san.slice(0, ply).map((s, i) => (
                  <span key={i} className={i === ply - 1 ? "cur" : ""}>{i % 2 === 0 && <em>{i / 2 + 1}.</em>}{s}</span>
                ))}
                {ply === 0 && <span className="muted">Start of the line</span>}
              </div>
            ) : <span className="muted small">{data.total} lines in this course</span>}
            <button className="ghost" onClick={() => setFlipped(!flipped)} title="Flip board" aria-label="Flip board">⇅</button>
          </div>
        </div>

        <aside className="course-side">
          <div className="coach-card">
            <header className="coach-head">
              <Brand size={26} />
              <span className="coach-where">{mode === "intro" ? "Introduction" : mode === "learn" ? "Learn" : "Practice"}
                {line && <em>line {lines.findIndex((l) => l.id === line.id) + 1} of {total}</em>}</span>
            </header>

            <div className="coach-bubble" role="status" aria-live="polite">
              {mode === "intro" || !coach ? (
                <>
                  <h2>Welcome to the {data.name} course</h2>
                  <p>{data.description || `Learn the lines of your ${data.name} repertoire one by one.`}</p>
                  <p className="coach-sub">You play <b>{sideName(color)}</b>. {total} line{total === 1 ? "" : "s"} to learn.
                    {learnedCount ? ` You already know ${learnedCount}.` : ""}</p>
                  <p className="coach-prompt">Press Learn to start, or just click a piece on the board.</p>
                </>
              ) : (
                <>
                  {coach.badge && <p className="coach-badge"><MoveBadge a={coach.badge} withLabel /></p>}
                  {coach.kind === "done" && <h2>{coach.text}</h2>}
                  {coach.kind !== "done" && coach.text && <p className={`coach-${coach.kind}`}>{coach.text}</p>}
                  {coach.note && <p className="coach-note">{coach.note}</p>}
                  {coach.prompt && <p className="coach-prompt">{coach.prompt}</p>}
                  {coach.kind === "info" && line && ply === 0 && !coach.prompt && <p className="muted">Watch the first move…</p>}
                </>
              )}
            </div>

            {mode === "intro" || !line || done ? (
              <div className="coach-modes">
                {done && (
                  <button className="primary big" onClick={() => (mode === "learn" ? learn(line) : practice(line))}>
                    {mode === "learn" ? "Next line ➜" : "Another line ➜"}
                  </button>
                )}
                <button className={`mode-btn learn ${mode === "learn" && !done ? "on" : ""}`} onClick={() => learn(null)}
                  disabled={!lines.length}>
                  <b>Learn</b><span>Play through every line</span><em>{learnedCount}<small>/{total}</small></em>
                </button>
                <button className="mode-btn" onClick={() => practice(null)} disabled={!learnedLines}>
                  <b>Practice</b><span>{learnedLines ? "Test the lines you learned" : "Learn some lines first"}</span>
                  <em>{learnedLines}<small>/{total}</small></em>
                </button>
                {data.is_library && user.role !== "admin" && (
                  <button className="mode-btn" onClick={addToMine}><b>Add to my openings</b><span>Make an editable copy</span></button>
                )}
                {editable && (
                  <button className="mode-btn" onClick={() => onEdit(repId)}><b>Edit lines</b><span>Explore the tree, add and remove moves</span></button>
                )}
              </div>
            ) : (
              <div className="coach-actions">
                {mode === "practice" && (
                  <button onClick={showHint} disabled={!userTurn || bad || hint === 2}>{hint === 0 ? "Hint" : "Show the move"}</button>
                )}
                <button className="ghost" onClick={() => startLine(line, mode)}>Restart line</button>
                <button className="ghost" onClick={() => { setMode("intro"); setLineId(null); setCoach(null); }}>Stop</button>
                <span className="mistake-count" title="Mistakes in this line">{mistakes} mistake{mistakes === 1 ? "" : "s"}</span>
              </div>
            )}
          </div>

          <div className="lines-card">
            <h3>Lines <span className="muted small">{learnedCount} of {total} learned</span></h3>
            <ol className="lines-list">
              {lines.map((l, i) => (
                <li key={l.id}>
                  <button className={`${l.id === lineId ? "on" : ""} ${l.learned ? "ok" : ""}`} onClick={() => startLine(l, l.learned && mode === "practice" ? "practice" : "learn")}
                    title={l.san.join(" ")}>
                    <span className="ln-num">{i + 1}</span>
                    <span className="ln-main"><b>{l.label}</b><small>{l.san.slice(0, 8).map((s, k) => (k % 2 === 0 ? `${k / 2 + 1}.${s}` : s)).join(" ")}{l.san.length > 8 ? " …" : ""}</small></span>
                    <span className="ln-state" aria-label={l.learned ? "learned" : "not learned"}>{l.learned ? "✓" : ""}</span>
                  </button>
                </li>
              ))}
              {lines.length === 0 && <li className="muted small pad">No lines yet. Use Edit lines to add moves.</li>}
            </ol>
          </div>
        </aside>
      </div>
    </section>
  );
}
