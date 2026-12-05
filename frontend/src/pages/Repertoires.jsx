import { useEffect, useState } from "react";
import { api } from "../api.js";
import SearchBox from "../components/SearchBox.jsx";

// The user's own repertoires, laid out like Lichess's study list: a side menu, a search
// bar with sort and import buttons, and a grid of entries. Each entry shows the colour
// icon, the name, a short meta line and the first lines ("chapters") of the repertoire.
const SIDE = [
  ["all", "All repertoires"],
  ["white", "White repertoires"],
  ["black", "Black repertoires"],
  ["library", "From the library"],
  ["imported", "Imported by me"],
];

function ago(iso) {
  if (!iso) return "";
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  if (days < 1) return "today";
  if (days < 2) return "yesterday";
  if (days < 31) return `${days} days ago`;
  const months = Math.floor(days / 30);
  return months < 12 ? `${months} month${months > 1 ? "s" : ""} ago` : `${Math.floor(months / 12)} year${months >= 24 ? "s" : ""} ago`;
}

export default function Repertoires({ repertoires, reload, onOpen, goLibrary }) {
  const [showImport, setShowImport] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null); // null = no search active
  const [side, setSide] = useState("all");
  const [sort, setSort] = useState("recent");
  useEffect(() => {
    if (!query) { setResults(null); return; }
    api.get(`/repertoires?q=${encodeURIComponent(query)}`).then(setResults);
  }, [query, repertoires]);

  const shown = (results ?? repertoires)
    .filter((r) => side === "all" || (side === "library" ? r.copied_from_id : side === "imported" ? !r.copied_from_id : r.color === side))
    .slice()
    .sort((a, b) => (sort === "name" ? a.name.localeCompare(b.name) : (b.created_at || "").localeCompare(a.created_at || "")));

  async function remove(r) {
    if (window.confirm(`Delete "${r.name}"? This cannot be undone.`)) {
      await api.del(`/repertoires/${r.id}`);
      reload();
    }
  }

  return (
    <section className="studies fade-in">
      <aside className="side-menu">
        {SIDE.map(([id, label]) => (
          <button key={id} className={side === id ? "active" : ""} onClick={() => setSide(id)}>{label}</button>
        ))}
        <button onClick={goLibrary}>Opening library</button>
      </aside>
      <div className="studies-main">
        <div className="studies-bar">
          <SearchBox onSearch={setQuery} placeholder="Search my repertoires (name, opening, ECO or moves)" />
          <select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
            <option value="recent">Recently added</option>
            <option value="name">Name</option>
          </select>
          <button className="green-btn" onClick={() => setShowImport(!showImport)} aria-label="Import a repertoire" title="Import a repertoire">
            {showImport ? "✕" : "＋"}
          </button>
        </div>
        {showImport && <ImportForm onSaved={async (id) => { await reload(); setShowImport(false); onOpen(id); }} />}
        {repertoires.length === 0 && !showImport && <p className="muted pad">No repertoires yet. Import one with ＋ or add one from the library.</p>}
        {results && results.length === 0 && <p className="muted pad">Nothing matches “{query}”.</p>}
        {shown.length > 0 && (
          <div className="study-grid">
            {shown.map((r) => <StudyItem key={r.id} rep={r} onOpen={() => onOpen(r.id)} onDelete={() => remove(r)} />)}
            {!query && (
              <>
                <button className="study-add" onClick={() => setShowImport(true)}>
                  <span className="sa-plus" aria-hidden="true">＋</span>
                  <b>Import a repertoire</b>
                  <span className="muted small">PGN file, Lichess study link or typed moves</span>
                </button>
                <button className="study-add" onClick={goLibrary}>
                  <span className="sa-plus" aria-hidden="true">♞</span>
                  <b>Browse the opening library</b>
                  <span className="muted small">Ready-made repertoires to copy and practise</span>
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </section>
  );
}

function StudyItem({ rep, onOpen, onDelete }) {
  const chapters = rep.preview?.chapters || [];
  return (
    <article className="study-item" onClick={onOpen} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && onOpen()}>
      <div className="study-top">
        <span className={`study-icon ${rep.color}`} aria-hidden="true"><i /><i /><i /><i /></span>
        <div className="study-title">
          <h3>{rep.name}</h3>
          <span className="study-meta">
            🔒 {rep.color === "white" ? "White" : "Black"} · {rep.preview?.positions ?? 0} positions · {ago(rep.created_at)}
            {rep.match && <span className="tag match">{rep.match}</span>}
          </span>
        </div>
        <button className="icon study-del" title="Delete" aria-label={`Delete ${rep.name}`}
          onClick={(e) => { e.stopPropagation(); onDelete(); }}>✕</button>
      </div>
      <div className="study-cols">
        <ul className="chapters">
          {chapters.length === 0 && <li className="muted">No moves yet</li>}
          {chapters.map((c, i) => <li key={i} title={c.moves}><span className="ring" />{c.label}</li>)}
        </ul>
        <ul className="members">
          <li>{rep.copied_from_id ? "📚 library copy" : "📥 imported"}</li>
          {rep.preview?.opening && <li title={rep.preview.main_line}>♞ {rep.preview.opening.split(":")[0]}</li>}
        </ul>
      </div>
    </article>
  );
}

// Import form. The text (a PGN file, pasted moves or a Lichess study link) is sent as it is and the
// server decides what it is, so a study export that merely mentions a study link is never mistaken
// for a link. If the file does not say which side you play, the server asks and the form shows two
// buttons instead of guessing.
export function ImportForm({ onSaved, endpoint = "/repertoires", title = "Import a repertoire", withDescription = false }) {
  const [name, setName] = useState("");
  const [color, setColor] = useState("auto");
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState("");
  const [description, setDescription] = useState("");
  const [gambit, setGambit] = useState(false);
  const [issues, setIssues] = useState([]);
  const [error, setError] = useState(null);
  const [ask, setAsk] = useState(false); // the server could not tell which side the moves are for
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [done, setDone] = useState(null);

  async function readFile(file) {
    setError(null);
    if (!file) return;
    if (file.size > 8_000_000) {
      setError("That file is larger than 8 MB. A repertoire file is normally a few hundred kilobytes: split it into smaller files.");
      return;
    }
    setText(await file.text());
    setFileName(file.name);
    setAsk(false);
    setDone(null);
  }

  async function submit(side = color) {
    setError(null);
    setIssues([]);
    setDone(null);
    setBusy(true);
    try {
      const res = await api.post(endpoint, { name, color: side, intentional_gambit: gambit, description, pgn: text });
      setIssues(res.issues || []);
      if (res.needs_color) { setAsk(true); return; }
      setAsk(false);
      if (res.saved) {
        setDone(res);
        onSaved(res.id, res);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const pickSide = (side) => { setColor(side); submit(side); };

  return (
    <div className="card import">
      <h3>{title}</h3>
      <p className="muted small">
        Upload a PGN file, paste a PGN or a list of moves (like <code>1.e4 c6 2.d4 d5</code>), or paste a link to a public Lichess study.
      </p>
      <div className={`drop ${drag ? "over" : ""}`} onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); readFile(e.dataTransfer.files?.[0]); }}>
        <label className="drop-label">
          <input type="file" accept=".pgn,.txt,text/plain,application/x-chess-pgn" onChange={(e) => readFile(e.target.files?.[0])} />
          <span className="btn-like">Choose a PGN file</span> <span className="muted">or drop it here</span>
        </label>
        {fileName && <span className="drop-file">{fileName}</span>}
      </div>
      <textarea rows={6} placeholder="…or paste the moves, a PGN with variations, or a Lichess study link here"
        value={text} onChange={(e) => { setText(e.target.value); setFileName(""); setAsk(false); }} />
      <div className="form">
        <label>Name (optional)<input value={name} onChange={(e) => setName(e.target.value)} placeholder="Taken from the file if empty" /></label>
        <label>The side you play
          <select value={color} onChange={(e) => { setColor(e.target.value); setAsk(false); }} className={ask ? "need" : ""}>
            <option value="auto">Detect from the file</option>
            <option value="white">White</option>
            <option value="black">Black</option>
          </select>
        </label>
        <label className="check"><input type="checkbox" checked={gambit} onChange={(e) => setGambit(e.target.checked)} /> It is a gambit repertoire</label>
      </div>
      {withDescription && <input className="full" placeholder="Short description shown in the library" value={description} onChange={(e) => setDescription(e.target.value)} />}

      {ask && (
        <div className="ask-side" role="alert">
          <b>Which side do you play?</b>
          <span>A list of moves does not say. Choose one and it will be imported.</span>
          <div className="row">
            <button className="primary" onClick={() => pickSide("white")} disabled={busy}>I play White</button>
            <button className="primary" onClick={() => pickSide("black")} disabled={busy}>I play Black</button>
          </div>
        </div>
      )}

      <button className="primary" onClick={() => submit()} disabled={busy || !text.trim()}>{busy ? "Importing…" : "Import"}</button>
      {error && <div className="alert">{error}</div>}
      {done && <p className="ok">Imported {done.nodes} position{done.nodes === 1 ? "" : "s"} as {done.color === "white" ? "White" : "Black"}: {done.name}.</p>}
      {issues.length > 0 && !ask && (
        <details className="issues-box" open={!done}>
          <summary>{done ? `${issues.length} note${issues.length === 1 ? "" : "s"} about the file` : "What went wrong"}</summary>
          <ul className="issues">{issues.map((i, k) => <li key={k} className={i.level}>{i.location !== "file" && i.location !== "whole file" ? `${i.location}: ` : ""}{i.message}</li>)}</ul>
        </details>
      )}
    </div>
  );
}
