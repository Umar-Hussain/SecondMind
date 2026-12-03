import { useCallback, useEffect, useState } from "react";
import { api, getToken, setToken } from "./api.js";
import { useAnalysisJob } from "./analysisJob.js";
import { useScrolled } from "./components/motion.jsx";
import Brand from "./components/Brand.jsx";
import Auth from "./pages/Auth.jsx";
import Landing from "./pages/Landing.jsx";
import Openings from "./pages/Openings.jsx";
import Course from "./pages/Course.jsx";
import Workspace from "./pages/Workspace.jsx";
import Deviations from "./pages/Deviations.jsx";
import Report from "./pages/Report.jsx";
import Scout from "./pages/Scout.jsx";
import Train from "./pages/Train.jsx";
import Progress from "./pages/Progress.jsx";
import Profile from "./pages/Profile.jsx";
import Users from "./pages/Users.jsx";

const PAGES = [
  ["repertoires", "Openings"],
  ["deviations", "Deviations"],
  ["report", "Gap report"],
  ["scout", "Prepare"],
  ["train", "Train"],
  ["progress", "Progress"],
];

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(Boolean(getToken()));
  const [page, setPage] = useState("repertoires");
  const [openRep, setOpenRep] = useState(null); // course id shown in the trainer
  const [editRep, setEditRep] = useState(null); // repertoire id shown in the editor (workspace)
  const [repertoires, setRepertoires] = useState([]);
  const [authMode, setAuthMode] = useState(null); // null = landing page, else "login" / "signup"
  const [menu, setMenu] = useState(false);
  const analysis = useAnalysisJob(user); // background game fetch, survives page changes
  const scrolled = useScrolled(); // top bar gets a solid background once the page scrolls

  // Restore the session from the stored token.
  useEffect(() => {
    if (!getToken()) return;
    api.get("/auth/me").then(setUser).catch(() => setToken(null)).finally(() => setChecking(false));
  }, []);
  useEffect(() => {
    const onLogout = () => { setUser(null); setOpenRep(null); setEditRep(null); };
    window.addEventListener("secondmind:logout", onLogout);
    return () => window.removeEventListener("secondmind:logout", onLogout);
  }, []);

  const reloadReps = useCallback(async () => {
    if (user) setRepertoires(await api.get("/repertoires"));
  }, [user]);
  useEffect(() => { reloadReps().catch(() => {}); }, [reloadReps]);

  function logout() {
    setToken(null);
    setUser(null);
    setOpenRep(null);
    setMenu(false);
  }

  function toggleTheme() {
    const light = document.documentElement.dataset.theme !== "light";
    if (light) document.documentElement.dataset.theme = "light";
    else delete document.documentElement.dataset.theme;
    try { localStorage.setItem("secondmind.theme", light ? "light" : "dark"); } catch { /* ignore */ }
  }

  function go(id) {
    setPage(id);
    setOpenRep(null);
    setEditRep(null);
    setMenu(false);
  }

  if (checking) return <div className="center muted">Loading…</div>;
  if (!user) {
    if (!authMode) return <Landing onAuth={setAuthMode} />;
    return <Auth key={authMode} initialMode={authMode} onBack={() => setAuthMode(null)}
      onLogin={(u) => { setUser(u); setPage("repertoires"); setAuthMode(null); }} />;
  }

  return (
    <div className="app">
      <header className={`topbar ${scrolled ? "scrolled" : ""}`}>
        <button className="brand-btn" onClick={() => go("repertoires")}><Brand /></button>
        <nav className={menu ? "open" : ""}>
          {[...PAGES, ...(user.role === "admin" ? [["users", "Users"]] : [])].map(([id, label]) => (
            <button key={id} className={page === id && !openRep && !editRep ? "active" : ""} onClick={() => go(id)}>{label}</button>
          ))}
          {/* phones: the username button is hidden, so Profile lives in the menu */}
          <button className={`nav-only-mobile ${page === "profile" ? "active" : ""}`} onClick={() => go("profile")}>Profile</button>
        </nav>
        <div className="topbar-right">
          <JobPill analysis={analysis} onOpen={() => { analysis.markSeen(); go(analysis.job?.kind === "report" ? "report" : "deviations"); }} />
          <button className={`user-btn ${page === "profile" ? "active" : ""}`} onClick={() => go("profile")}>
            {user.display_name || user.username}
            {user.role === "admin" && <span className="tag library">admin</span>}
          </button>
          <button className="ghost" title="Light / dark theme" onClick={toggleTheme}>◐</button>
          <button className="ghost" onClick={logout}>Log out</button>
          <button className="hamburger" onClick={() => setMenu(!menu)} aria-label="Menu">☰</button>
        </div>
      </header>
      <main>
        {editRep ? (
          <Workspace repId={editRep} user={user} onBack={() => { setEditRep(null); reloadReps(); }}
            onOpen={(id) => { reloadReps(); setEditRep(null); setOpenRep(id); }} />
        ) : openRep ? (
          <Course repId={openRep} user={user} onBack={() => { setOpenRep(null); reloadReps(); }}
            onEdit={(id) => setEditRep(id)} onOpen={(id) => { reloadReps(); setOpenRep(id); }} />
        ) : (
          <>
            {page === "repertoires" && <Openings user={user} repertoires={repertoires} reload={reloadReps} onOpen={setOpenRep} />}
            {page === "deviations" && <Deviations user={user} setUser={setUser} onOpen={setOpenRep} goLibrary={() => go("repertoires")} analysis={analysis} />}
            {page === "report" && <Report user={user} analysis={analysis} goDeviations={() => go("deviations")} />}
            {page === "scout" && <Scout user={user} />}
            {page === "train" && <Train user={user} goDeviations={() => go("deviations")} />}
            {page === "progress" && <Progress user={user} />}
            {page === "profile" && <Profile user={user} setUser={setUser} analysis={analysis} />}
            {page === "users" && user.role === "admin" && <Users />}
          </>
        )}
      </main>
    </div>
  );
}

// Top-bar status of the background game fetch: a progress bar while it runs, then a
// "games ready" button until the user opens the result.
function JobPill({ analysis, onOpen }) {
  const { job, seen } = analysis;
  if (!job) return null;
  if (job.state === "running") {
    return (
      <button className="job-pill running" onClick={onOpen} title={job.message}>
        <span className="job-spin" aria-hidden="true" />
        <span className="job-text">{job.percent}%</span>
        <span className="job-bar"><span style={{ width: `${job.percent}%` }} /></span>
      </button>
    );
  }
  if (seen) return null;
  return job.state === "done"
    ? <button className="job-pill done" onClick={onOpen}>{job.kind === "report" ? "✓ Report ready" : "✓ Games ready"}</button>
    : <button className="job-pill error" onClick={onOpen} title={job.error}>Fetch failed</button>;
}
