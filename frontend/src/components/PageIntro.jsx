import { useState } from "react";

// A short, collapsible "What is this?" box at the top of a page: one plain sentence saying what
// the page does, then the few words it uses and what they mean. It stays open the first time and
// remembers if the player closes it.
export default function PageIntro({ id, name, children, terms = [] }) {
  const key = `secondmind.intro.${id}`;
  const [open, setOpen] = useState(() => {
    // no saved choice yet: open on a computer, closed on a phone (it would push the page down)
    try { const saved = localStorage.getItem(key); return saved ? saved === "open" : window.innerWidth > 760; } catch { return true; }
  });
  const remember = (e) => {
    setOpen(e.currentTarget.open);
    try { localStorage.setItem(key, e.currentTarget.open ? "open" : "closed"); } catch { /* ignore */ }
  };
  return (
    <details className="intro" open={open} onToggle={remember}>
      <summary><span className="intro-q" aria-hidden="true">?</span> What is {name}?</summary>
      <div className="intro-body">
        <p>{children}</p>
        {terms.length > 0 && (
          <dl>
            {terms.map(([term, meaning]) => (
              <div key={term}><dt>{term}</dt><dd>{meaning}</dd></div>
            ))}
          </dl>
        )}
      </div>
    </details>
  );
}
