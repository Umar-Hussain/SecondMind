import { useCallback, useEffect, useState } from "react";
import { Chess } from "chess.js";
import { api } from "../api.js";
import Board, { arrow } from "../components/Board.jsx";
import MiniBoard from "../components/MiniBoard.jsx";
import Brand from "../components/Brand.jsx";
import PageHero from "../components/PageHero.jsx";
import PageIntro from "../components/PageIntro.jsx";
import MoveFacts from "../components/MoveFacts.jsx";
import { ARROW } from "../components/arrowColors.js";
import { useOnAnalysisDone } from "../analysisJob.js";

const BADGE = { master: "master choice", engine: "engine choice", repertoire: "repertoire move" };
const KIND = { mistake: "mistake", deviation: "out of book", gambit_deviation: "gambit error", defender_trap: "trap", gambit_note: "gambit note" };

// Weak Spots (the gap between the moves you play and the moves you should play) in the same style as the Opening Trainer: a grid of cards, one per costly habit,
// each with a small board (red arrow = your move, green = the better one). Opening a card
// shows a trainer view: you try to find the better move on the board, the coach tells you
// whether it is right, and the checked explanation follows. The report is built in the
// background after every game fetch and saved, so this page opens instantly.
export default function Report({ analysis, goDeviations }) {
  const [saved, setSaved] = useState(null); // {report, leaks}
  const [open, setOpen] = useState(null); // index of the opened card
  const [error, setError] = useState(null);

  const load = useCallback(() => api.get("/report/saved").then(setSaved).catch((e) => setError(e.message)), []);
  useEffect(() => { load(); }, [load]);
  useOnAnalysisDone(() => { load(); setOpen(null); });
  // Seeing the result here clears the "ready" pill in the top bar.
  useEffect(() => { if (analysis.job?.state === "done") analysis.markSeen(); }, [analysis.job?.state]); // eslint-disable-line react-hooks/exhaustive-deps

  const job = analysis.job;
  const running = job?.state === "running";
  async function rebuild() {
    setError(null);
    try {
      await analysis.startReport();
    } catch (e) {
      setError(e.message);
    }
  }

  if (!saved) return <p className="muted">Loading…</p>;
  const report = saved.report;
  const items = report?.leaks || [];

  if (!items.length) {
    const noGames = !saved.leaks;
    return (
      <section>
        <PageHero title="Weak Spots" fen="rnbqkb1r/pppp1ppp/5n2/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3"
          arrows={[["d1", "f3", ARROW.played], ["d2", "d3", ARROW.good]]}
          text={running
            ? "Your report is being prepared in the background. You can use other pages meanwhile; it appears here when it is ready."
            : noGames
              ? "The opening moves you keep getting wrong, ranked by how much they cost you, with the move to play instead. Fetch your games first on the Game Check page: this list is then built automatically."
              : "No costly opening habits were found in your games. Well played! Fetch more games later to check again."}
          steps={[["Fetch your games", "On the Game Check page (runs in the background)."],
            ["The list builds itself", "Stockfish finds the moves that lose the most, again and again."],
            ["Learn the fix", "Each weak spot becomes a small puzzle: find the better move."]]}>
          {running && <JobBar job={job} />}
          {!running && noGames && <button className="primary big" onClick={goDeviations}>Fetch my games</button>}
          {!running && !noGames && <button className="big outline" onClick={rebuild}>Build the report again</button>}
          {error && <div className="alert">{error}</div>}
        </PageHero>
      </section>
    );
  }

  const aiItems = items.filter((x) => x.generated_by === "llm").length;
  if (open !== null && items[open]) {
    return <ReportDetail items={items} index={open} onBack={() => setOpen(null)} onIndex={setOpen} />;
  }

  return (
    <section className="report-page fade-in">
      <header className="op-head">
        <div>
          <h1 className="op-title">Weak Spots</h1>
          <p className="op-sub">
            {items.filter((x) => !x.is_gambit_note).length} weak spots · updated {ago(report.built_at)}
            {aiItems ? ` · ${aiItems} explained by AI, fact-checked` : " · explanations from checked templates"}
          </p>
        </div>
        <button onClick={rebuild} disabled={running}>{running ? `Rebuilding… ${job.percent}%` : "Rebuild"}</button>
      </header>
      <PageIntro id="weakspots" name="a weak spot"
        terms={[["Weak spot", "A position where you keep playing a move that loses ground. The list is ordered by how much each one has cost you."],
          ["Moves so far", "The moves of one of your own games that led to that position."],
          ["Your repertoire", "The moves you have decided to play. If your repertoire has a move here, it is shown next to the one you played."],
          ["Pawns", "How much the move loses. 1.0 means about one pawn of advantage."]]}>
        These are the moments in your own games where you chose a move that Stockfish and the opening books say is worse than another one.
        Open one to see the position, what you played, what your repertoire plays, and what to play instead.
      </PageIntro>
      {error && <div className="alert">{error}</div>}
      <div className="op-grid">
        {items.map((l, i) => (
          <article key={i} className="op-card rp-card" onClick={() => setOpen(i)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setOpen(i)}
            aria-label={`Open ${l.opening}`}>
            <div className="op-board" aria-hidden="true">
              <MiniBoard fen={l.position_fen} orientation={l.color} width={150}
                arrows={[arrow(l.played, ARROW.played), arrow(l.recommended, ARROW.good)].filter(Boolean)} />
            </div>
            <div className="op-info">
              <div className="op-top">
                <h3 title={l.opening}>{l.opening.split(":")[0]}</h3>
                <span className={`tag ${l.kind}`}>{KIND[l.kind] || l.kind}</span>
              </div>
              {l.is_gambit_note ? (
                <p className="op-pitch">A gambit you play. Not a mistake: the sacrificed pawn is intended.</p>
              ) : (
                <>
                  <p className="op-youplay">You play as {l.color === "white" ? "White" : "Black"} · {l.frequency} game{l.frequency === 1 ? "" : "s"} · loses {(l.eval_loss / 100).toFixed(1)} pawns</p>
                  {l.line && <p className="rp-line" title={l.line}>After <code>{l.line}</code></p>}
                  <p className="rp-moves">You played <b className="bad">{l.played_san}</b>{l.repertoire_moves?.length > 0 && <> · repertoire <b className="rep">{l.repertoire_moves[0].moves.join("/")}</b></>} · instead <b className="good">{l.recommended_san}</b></p>
                </>
              )}
              <div className="op-progress"><span className="rp-open">{l.is_gambit_note ? "Read the note" : "Try to find the better move"} <i aria-hidden="true">›</i></span></div>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

// One habit as a small puzzle: find the better move; the coach explains.
function ReportDetail({ items, index, onBack, onIndex }) {
  const item = items[index];
  const [state, setState] = useState("ask"); // ask | solved | shown
  const [fen, setFen] = useState(item.position_fen);
  const [msg, setMsg] = useState(null);
  const [bad, setBad] = useState(null);

  useEffect(() => { setState(item.recommended && !item.is_gambit_note ? "ask" : "shown"); setFen(item.position_fen); setMsg(null); setBad(null); }, [item]);

  const myColor = item.color === "white" ? "w" : "b";
  const showFen = bad ? (() => { const g = new Chess(fen); g.move({ from: bad.slice(0, 2), to: bad.slice(2, 4), promotion: bad[4] }); return g.fen(); })() : fen;

  function onMove(m) {
    if (m.reset || state !== "ask" || bad) return;
    if (m.uci === item.recommended) {
      setFen(m.fen);
      setState("solved");
      setMsg({ kind: "good", text: `Yes! ${m.san} is the move.` });
    } else {
      setBad(m.uci);
      setTimeout(() => setBad(null), 900);
      setMsg({ kind: "bad", text: m.uci === item.played ? `${m.san} is exactly the habit that costs you. Try something else.` : `${m.san} is not the move we recommend here. Try again.` });
    }
  }

  const revealed = state !== "ask";
  const arrows = revealed ? [arrow(item.played, ARROW.played), arrow(item.recommended, ARROW.good)].filter(Boolean) : [];
  return (
    <section className="course fade-in">
      <div className="course-top">
        <button className="leave" onClick={onBack}><span aria-hidden="true">‹</span> All weak spots</button>
        <div className="course-title"><b>{item.opening.split(":")[0]}</b>
          <span className="tag">{KIND[item.kind] || item.kind}</span></div>
        <div className="course-progress" aria-hidden="true"><span style={{ width: `${((index + 1) / items.length) * 100}%` }} /></div>
        <span className="course-count">{index + 1}/{items.length}</span>
      </div>
      <div className="course-body">
        <div className="course-board">
          <Board max={600} fen={showFen} orientation={item.color} explore={false} arrows={arrows}
            highlight={null} onMove={onMove} canDrag={state === "ask" ? (p) => !bad && p[0] === myColor : () => false} />
        </div>
        <aside className="course-side">
          <div className="coach-card">
            <header className="coach-head"><Brand size={26} /><span className="coach-where">Weak spot</span></header>
            <div className="coach-bubble" role="status" aria-live="polite">
              {state === "ask" ? (
                <>
                  <h2>Find the better move</h2>
                  <p>In {item.frequency} of your games you played <b>{item.played_san}</b> here, which loses about {(item.eval_loss / 100).toFixed(1)} pawns. What would you play instead?</p>
                  {item.line && <p className="coach-note">The moves so far: {item.line}</p>}
                  {msg && <p className={`coach-${msg.kind}`}>{msg.text}</p>}
                </>
              ) : (
                <>
                  {msg && <p className={`coach-${msg.kind}`}>{msg.text}</p>}
                  {!item.is_gambit_note && (
                    <MoveFacts line={item.line} played={item.played_san}
                      playedNote={`${item.frequency} game${item.frequency === 1 ? "" : "s"}, loses ${(item.eval_loss / 100).toFixed(1)} pawns each time`}
                      repertoire={item.repertoire_moves || []} note="none of your repertoires covers this position"
                      better={item.recommended_san} betterNote={item.recommended_source ? BADGE[item.recommended_source] : ""} />
                  )}
                  <p>{item.explanation}</p>
                  {item.plan && <p className="coach-note"><b>Plan:</b> {item.plan}</p>}
                  {item.memory_aid && <p className="coach-note">💡 {item.memory_aid}</p>}
                  <p className="coach-sub">{item.generated_by === "llm" ? "Written by AI; every move and source was checked." : "Written from Stockfish's numbers."}
                    {item.verified && " Checked by Stockfish."}</p>
                </>
              )}
            </div>
            <div className="coach-actions">
              {state === "ask" && <button onClick={() => { setState("shown"); setMsg(null); }}>Show me</button>}
              <button className="ghost" onClick={() => onIndex(Math.max(0, index - 1))} disabled={index === 0}>‹ Previous</button>
              <button className="primary" onClick={() => onIndex(index + 1 < items.length ? index + 1 : index)} disabled={index + 1 >= items.length}>Next habit ›</button>
            </div>
          </div>
          {item.citations?.length > 0 && (
            <div className="lines-card"><h3>Sources</h3>
              <ul className="cites">{item.citations.map((c) => <li key={c.id}>[{c.id}] {c.title}</li>)}</ul></div>
          )}
        </aside>
      </div>
    </section>
  );
}

function JobBar({ job }) {
  return (
    <div className="job-progress big" role="status" aria-live="polite">
      <div className="job-progress-top"><span>{job.message}</span><b>{job.percent}%</b></div>
      <div className="job-progress-bar"><span style={{ width: `${Math.max(3, job.percent)}%` }} /></div>
    </div>
  );
}

function ago(iso) {
  if (!iso) return "earlier";
  const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (min < 1) return "just now";
  if (min < 60) return `${min} min ago`;
  const h = Math.round(min / 60);
  return h < 24 ? `${h} h ago` : `${Math.round(h / 24)} d ago`;
}
