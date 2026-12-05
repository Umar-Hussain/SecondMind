import { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import MiniBoard from "../components/MiniBoard.jsx";
import PageIntro from "../components/PageIntro.jsx";
import { ImportForm } from "./Repertoires.jsx";

// Opening Trainer: one grid with every course the player can learn, in the style of an opening
// trainer. Each card shows the board from the player's side, the colour they play, a one-line
// pitch, style chips and how many of its lines are learned. Courses are the player's own
// repertoires and the ready-made library; clicking a card opens the trainer.
const SORTS = [["progress", "Recommended"], ["name", "A to Z"], ["lines", "Most lines"], ["new", "Newest"]];
const SHOW = [["all", "All"], ["mine", "My openings"], ["library", "Library"]];

export default function Openings({ user, repertoires, reload, onOpen }) {
  const [library, setLibrary] = useState(null);
  const [query, setQuery] = useState("");
  const [show, setShow] = useState("all");
  const [side, setSide] = useState("any");
  const [sort, setSort] = useState("progress");
  const [totals, setTotals] = useState(null);
  const [importing, setImporting] = useState(false);
  const isAdmin = user.role === "admin";

  const loadLibrary = () => api.get("/library").then(setLibrary).catch(() => setLibrary([]));
  useEffect(() => { loadLibrary(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.get("/progress/lines").then(setTotals).catch(() => {}); }, [repertoires]);

  const copied = useMemo(() => new Set(repertoires.map((r) => r.copied_from_id).filter(Boolean)), [repertoires]);
  const all = useMemo(() => [
    ...repertoires.map((r) => ({ ...r, mine: true })),
    // a library course you already copied shows as your copy, not twice
    ...(library || []).filter((r) => !copied.has(r.id)).map((r) => ({ ...r, mine: false })),
  ], [repertoires, library, copied]);

  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = all
    .filter((r) => (show === "all" || (show === "mine" ? r.mine : !r.mine)) && (side === "any" || r.color === side))
    .filter((r) => words.every((w) => `${r.name} ${r.description} ${(r.tags || []).join(" ")} ${r.color} ${r.preview?.opening || ""}`.toLowerCase().includes(w)))
    .sort((a, b) => {
      if (sort === "name") return a.name.localeCompare(b.name);
      if (sort === "lines") return (b.lines_total || 0) - (a.lines_total || 0);
      if (sort === "new") return (b.created_at || "").localeCompare(a.created_at || "");
      // recommended: courses you have started come first (most learned), then the rest A to Z
      return (b.lines_learned || 0) - (a.lines_learned || 0) || a.name.localeCompare(b.name);
    });

  async function remove(r) {
    if (!window.confirm(`Delete "${r.name}"? This cannot be undone.`)) return;
    await api.del(`/repertoires/${r.id}`);
    await reload();
    loadLibrary();
  }

  return (
    <section className="openings-page fade-in">
      <header className="op-head">
        <div>
          <h1 className="op-title">Opening Trainer</h1>
          <p className="op-sub">Learn an opening line by line. Play your side's moves, the board answers back.</p>
        </div>
        <div className="op-counter" title="Lines learned across all courses">
          <small>lines learned</small>
          <b>{totals ? `${totals.lines_learned}/${totals.lines_total}` : "–"}</b>
        </div>
      </header>

      <PageIntro id="openings" name="the Opening Trainer"
        terms={[["Course", "One opening, ready to learn: the moves you play and the replies to expect. Library courses are ready-made; yours are the ones you import."],
          ["Line", "One sequence of moves from the start of the game to where the course ends. A course is made of several lines."],
          ["Learn", "Play through a line with arrows and short explanations. A finished line counts as learned."],
          ["Practice", "Play the lines you learned again, without arrows, with hints if you get stuck."]]}>
        Pick an opening and the trainer plays your opponent's moves while you play yours. Every line you finish is counted, so you always
        see how much of an opening you know.
      </PageIntro>
      <div className="op-bar">
        <div className="op-search">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></svg>
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search openings…" aria-label="Search openings" />
        </div>
        <div className="segmented">
          {SHOW.map(([id, label]) => <button key={id} className={show === id ? "on" : ""} onClick={() => setShow(id)}>{label}</button>)}
        </div>
        <div className="segmented">
          {[["any", "Both"], ["white", "White"], ["black", "Black"]].map(([id, label]) =>
            <button key={id} className={side === id ? "on" : ""} onClick={() => setSide(id)}>{label}</button>)}
        </div>
        <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
          {SORTS.map(([id, label]) => <option key={id} value={id}>Sort: {label}</option>)}
        </select>
        <button className="primary" onClick={() => setImporting(!importing)}>{importing ? "Close" : isAdmin ? "＋ Publish" : "＋ Import"}</button>
      </div>

      {importing && (
        <ImportForm endpoint={isAdmin ? "/library" : "/repertoires"} title={isAdmin ? "Publish to the library" : "Import your own repertoire"}
          withDescription={isAdmin}
          onSaved={async (id) => { await reload(); loadLibrary(); setImporting(false); onOpen(id); }} />
      )}
      {sort === "progress" && !all.some((r) => r.lines_learned) && !query && (
        <p className="muted small op-hint">Nothing learned yet, so courses stay in A to Z order. Learn one and it moves to the top.</p>
      )}

      {library === null && <p className="muted">Loading…</p>}
      {library !== null && shown.length === 0 && (
        <div className="op-empty">
          <b>No openings match.</b>
          <span className="muted">Try another word, or import your own repertoire with ＋ Import.</span>
        </div>
      )}

      <div className="op-grid">
        {shown.map((r) => <OpeningCard key={`${r.mine ? "m" : "l"}${r.id}`} rep={r} onOpen={() => onOpen(r.id)}
          onDelete={r.mine || isAdmin ? () => remove(r) : null} />)}
      </div>
    </section>
  );
}

function OpeningCard({ rep, onOpen, onDelete }) {
  const total = rep.lines_total || 0;
  const learned = rep.lines_learned || 0;
  const pct = total ? Math.round((100 * learned) / total) : 0;
  return (
    <article className="op-card" onClick={onOpen} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onOpen()} aria-label={`Open ${rep.name}`}>
      <div className="op-board" aria-hidden="true">
        <MiniBoard fen={rep.preview?.fen || "start"} orientation={rep.color} width={150} lastMove={null} />
      </div>
      <div className="op-info">
        <div className="op-top">
          <h3 title={rep.name}>{rep.name}</h3>
          <span className={`op-side ${rep.color}`}><i />{rep.color === "white" ? "White" : "Black"}</span>
        </div>
        <p className="op-youplay">You play as {rep.color === "white" ? "White" : "Black"}</p>
        <p className="op-pitch">{rep.description || (rep.preview?.opening ? `${rep.preview.opening.split(":")[0]} repertoire.` : "Your own repertoire.")}</p>
        {rep.tags?.length > 0 && (
          <ul className="op-tags">{rep.tags.map((t) => <li key={t}><i className={`tg-${t.toLowerCase()}`} />{t}</li>)}</ul>
        )}
        <div className="op-progress">
          <div className="op-prog-text"><b>{learned}/{total}</b> learned<span>{total} line{total === 1 ? "" : "s"} total</span></div>
          <div className="op-bar-track" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={learned} aria-label={`${learned} of ${total} lines learned`}>
            <span style={{ width: `${pct}%` }} />
          </div>
        </div>
      </div>
      {!rep.mine && <span className="op-lib">library</span>}
      {onDelete && <button className="icon op-del" title="Delete" aria-label={`Delete ${rep.name}`} onClick={(e) => { e.stopPropagation(); onDelete(); }}>✕</button>}
    </article>
  );
}
