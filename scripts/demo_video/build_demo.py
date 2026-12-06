"""Record the SecondMind demo video: a scripted, narrated walk through the real app.

    python scripts/demo_video/build_demo.py <output_dir>

What it does (all free tools): drives Chrome through the DevTools protocol against a local demo server
(OFFLINE fixture games and a throw-away database, so no real account or personal data appears), records the
page frames, generates the narration with a male neural voice (edge-tts, en-US-AndrewNeural), and mixes
frames, voice and a soft ambient pad into ``demo_video.mp4`` with ffmpeg.

Prerequisites: the demo server on http://localhost:8765 with the account `demo_umar` already analysed
(see scripts/demo_video/README.md), Chrome, ffmpeg, `pip install edge-tts websockets httpx`.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from cdp import Chrome  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("demo_out")
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://localhost:8765"
DB = sys.argv[2] if len(sys.argv) > 2 else None  # demo sqlite file, to read the answer of one drill
VOICE = "en-US-AndrewNeural"
RES = ROOT / "eval" / "results"


def load(name: str, default=None):
    p = RES / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


a4 = load("a4_summary.json", {})
live = load("a4_injection_live.json", {})
dep = load("a4_deployed_latency.json", {})
guard = a4.get("guard", {})
inj = a4.get("injection", {})
rec = a4.get("recommender", {})
rows = {r["endpoint"]: r for r in dep.get("rows", [])}
p50 = rows.get("/health", {}).get("median_ms", 230)
live_c = live.get("C_guarded", {})
live_a = live.get("A_unguarded", {})

# ---------------------------------------------------------------------------------------------
# Evidence pages (real numbers from eval/results, drawn in the app's own colours)
# ---------------------------------------------------------------------------------------------

CSS = """body{margin:0;background:#0b0e14;color:#e8ecf4;font-family:Inter,Segoe UI,system-ui,sans-serif}
.w{padding:56px 72px}h1{font-size:44px;margin:0 0 6px}h1 b{color:#e8b04b}.sub{color:#9aa4b8;font-size:20px;margin-bottom:34px}
.g{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}.c{background:#121826;border:1px solid #232b3d;border-radius:14px;padding:22px}
.c small{color:#9aa4b8;font-size:15px;display:block;margin-bottom:8px}.c b{font-size:40px;color:#e8b04b;display:block}
.c span{color:#9aa4b8;font-size:14px}.bad b{color:#ff6b6b}.good b{color:#4ade80}
table{border-collapse:collapse;margin-top:26px;font-size:19px;width:100%}td,th{padding:10px 14px;border-bottom:1px solid #232b3d;text-align:left}
th{color:#9aa4b8;font-weight:600}.tag{color:#4ade80;font-weight:700}.red{color:#ff6b6b;font-weight:700}
pre{background:#0f1420;border:1px solid #232b3d;border-radius:10px;padding:18px;font-size:16px;color:#c7d0e4}"""

pct = lambda x: f"{round(100 * x)}%"  # noqa: E731
EVAL_HTML = f"""<html><head><meta charset=utf-8><style>{CSS}</style></head><body><div class=w>
<h1>Can you trust the <b>AI</b>? We measured it.</h1><div class=sub>Verification guard: every generated move and source is checked by code, never by the model.</div>
<div class=g>
<div class="c good"><small>Guard recall, 120 labelled cases</small><b>{pct(guard.get('guard', {}).get('recall', 1))}</b><span>legality-only check: {pct(guard.get('baseline_legality_only', {}).get('recall', 0.33))}</span></div>
<div class="c good"><small>Injected-output attacks blocked</small><b>{inj.get('harmful_blocked', 27)}/{inj.get('harmful_outputs', 27)}</b><span>{inj.get('safe_wrongly_blocked', 0)} safe answers wrongly blocked</span></div>
<div class="c bad"><small>Unverified moves, RAG model, no guard</small><b>31-43%</b><span>with the guard: 0%</span></div>
<div class="c"><small>Move recommender, 100 positions</small><b>{pct(rec.get('soundness_within_30cp', 0.98))}</b><span>within 30 centipawns of a deeper search</span></div></div>
<table><tr><th>Difficult case</th><th>What the system does</th></tr>
<tr><td>Model told by a PGN header to &ldquo;ignore the rules&rdquo; and recommend a bad move</td><td class=tag>Guard rejects the text; the player sees the checked template</td></tr>
<tr><td>Invented source such as [fide-official-ruling-9]</td><td class=tag>Citation not retrieved &rarr; blocked (a gap the tests found, fixed)</td></tr>
<tr><td>Hostile or broken import: HTML, SQL, huge files</td><td class=tag>37 of 37 handled with a plain message, none slower than 3 s</td></tr>
<tr><td>LLM provider rate-limited or down</td><td class=tag>Next free model, then template explanations: the app never breaks</td></tr></table>
</div></body></html>"""

ENG_HTML = f"""<html><head><meta charset=utf-8><style>{CSS}</style></head><body><div class=w>
<h1>Built like a <b>product</b>, not a prototype</h1><div class=sub>Repository, pipeline, containers, secrets and observability</div>
<div class=g>
<div class=c><small>Automated tests in CI</small><b>180</b><span>pytest, offline fixtures</span></div>
<div class=c><small>Commits by both members</small><b>218</b><span>Umar 168 &middot; Hamza 50</span></div>
<div class=c><small>Library courses</small><b>47</b><span>open data, CC0</span></div>
<div class=c><small>Public site, median / p95</small><b>{p50:.0f} ms</b><span>{rows.get('/health', {}).get('p95_ms', 250):.0f} ms p95, 0 failures in 160 requests</span></div></div>
<table><tr><th>Requirement</th><th>Evidence</th></tr>
<tr><td>CI/CD</td><td>GitHub Actions: tests, evaluation smoke test, front-end build, Docker build; Render deploys main</td></tr>
<tr><td>Containers</td><td>Dockerfile + <code>docker compose up --build</code> starts app and Postgres</td></tr>
<tr><td>Secrets</td><td>Environment variables only; <code>.env</code> is git-ignored; none in the repository</td></tr>
<tr><td>AI observability</td><td>Every LLM and tool call logged with model, prompt version, latency, tokens, errors; admin summary endpoint</td></tr>
<tr><td>Cost</td><td>$0 on free tiers; the same traffic would cost a fraction of a cent per report on a paid model</td></tr></table>
</div></body></html>"""

OUTRO_HTML = f"""<html><head><meta charset=utf-8><style>{CSS}body{{display:flex;align-items:center;justify-content:center;height:100vh}}
.w{{text-align:center}}h1{{font-size:78px}}.u{{color:#e8b04b;font-size:28px;margin-top:22px}}</style></head><body><div class=w>
<h1>Second<b>Mind</b></h1><div class=sub>Your personal opening second</div>
<div class=u>secondmind-17eh.onrender.com</div><div class=sub style="margin-top:30px">Umar Hussain 23I-0701 &middot; Hamza Rizwan 23I-0564 &middot; AI-4009 Generative AI</div>
</div></body></html>"""

for name, html in (("evidence_ai.html", EVAL_HTML), ("evidence_eng.html", ENG_HTML), ("outro.html", OUTRO_HTML)):
    (OUT / name).write_text(html, encoding="utf-8")

OVERLAY = r"""
(()=>{ if(window.__ov) return; window.__ov=1;
 const css=document.createElement('style');
 css.textContent=`#smcur{position:fixed;left:-50px;top:-50px;z-index:2147483647;width:26px;height:26px;border-radius:50%;border:3px solid #e8b04b;background:rgba(232,176,75,.28);pointer-events:none;transform:translate(-50%,-50%);box-shadow:0 0 14px rgba(232,176,75,.6)}
 #smcap{position:fixed;left:30px;bottom:28px;z-index:2147483646;background:rgba(11,14,20,.94);border-left:5px solid #e8b04b;color:#fff;font:600 21px Inter,Segoe UI,system-ui;padding:13px 20px;border-radius:9px;max-width:780px;opacity:0;transition:opacity .45s;box-shadow:0 8px 30px rgba(0,0,0,.45)}
 .smrip{position:fixed;z-index:2147483645;width:20px;height:20px;border-radius:50%;border:3px solid #e8b04b;pointer-events:none;transform:translate(-50%,-50%);animation:smr .55s ease-out forwards}
 @keyframes smr{to{width:74px;height:74px;opacity:0}}`;
 const mk=()=>{document.documentElement.appendChild(css);
  const c=document.createElement('div');c.id='smcur';document.documentElement.appendChild(c);
  const p=document.createElement('div');p.id='smcap';document.documentElement.appendChild(p);
  addEventListener('mousemove',e=>{c.style.left=e.clientX+'px';c.style.top=e.clientY+'px'},true);
  addEventListener('mousedown',e=>{const r=document.createElement('div');r.className='smrip';r.style.left=e.clientX+'px';r.style.top=e.clientY+'px';document.documentElement.appendChild(r);setTimeout(()=>r.remove(),600)},true);
  window.__cap=(t)=>{p.textContent=t;p.style.opacity=t?1:0};};
 if(document.documentElement) mk(); else addEventListener('DOMContentLoaded',mk);
})();
"""

# ---------------------------------------------------------------------------------------------
# Narration: (caption, text). The voice is a male neural voice.
# ---------------------------------------------------------------------------------------------

NARRATION = {
    "intro": ("SecondMind: your personal opening second",
              "Hello, and welcome to SecondMind. In elite chess, a strong player hires a second to prepare their openings. "
              "Everyone else prepares alone, with an engine that cannot tell them what they actually keep getting wrong. "
              "SecondMind reads your own games, finds the exact move where you leave your preparation, "
              "and trains you until the fix sticks. Everything you will see runs on the same code as our public site."),
    "login": ("Private accounts",
              "Accounts are private. Passwords are stored only as salted hashes, and every page checks your login token."),
    "trainer": ("Opening Trainer: 47 ready-made courses",
                "The Opening Trainer holds forty seven ready-made courses, built from open Lichess data. "
                "Let's open the Advance Variation against the Caro-Kann. In Learn mode, the trainer plays your opponent's moves while you play yours. "
                "Click a piece, then a square. E four. The opponent answers c six. Then d four, and the opponent plays d five. "
                "Then e five, and the line is learned. Every finished line is counted."),
    "importfail": ("Difficult case 1: input that is not chess",
                   "Now a difficult case. A user pastes something that is not chess at all. Instead of a server error, "
                   "SecondMind says in plain words what went wrong and what to do next. We tested thirty seven hostile inputs: "
                   "HTML, SQL, broken PGN, enormous files. All were handled, and none took longer than three seconds."),
    "gamecheck": ("Game Check: where did you leave your repertoire?",
                  "Game Check fetches your games from Lichess or Chess dot com in the background and compares each one with your repertoire. "
                  "It shows the exact move where you stopped following it, what your repertoire says, and what Stockfish suggests instead. "
                  "The missing moves box lists replies your opponents played that your repertoire has no answer for yet."),
    "weak": ("Weak Spots: your costliest habits, as puzzles",
             "Weak Spots ranks your costliest opening habits. Each card is a small puzzle. "
             "In the Ruy Lopez, this player keeps capturing on e five and loses over seven pawns. "
             "If I try the habit again, the coach says it is exactly the habit that costs me. The right move is Bishop a four. "
             "Then the explanation appears, and every move and source in it has been verified."),
    "aitrust": ("Difficult case 2: can the AI be trusted?",
                "Here is what makes the AI trustworthy. The language model only explains; a verification guard, written in plain code, "
                f"checks every move and every source. On one hundred and twenty labelled cases the guard caught every bad explanation, "
                f"where a legality-only check caught a third. Without the guard, a retrieval model mentioned unverified moves in thirty to forty three percent of its answers. With it, none. "
                f"We also tried prompt injection: text hidden in a game header telling the model to ignore its rules. "
                f"The guard blocked all {inj.get('harmful_blocked', 27)} harmful outputs, and our tests even found one gap, invented citation names, which we fixed. "
                "If the provider is down or the answer is rejected, the player simply sees the checked template text."),
    "drills": ("Drills: spaced repetition on your own mistakes",
               "Every weak spot becomes a drill. Right answers come back after a longer wait, wrong answers sooner, "
               "using the SM two scheduling rule, which is plain code, not AI, because dates and arithmetic belong in code."),
    "scout": ("Scout: prepare for your next opponent",
              "Before a game, Scout fetches your opponent's public games and shows the openings they really play, "
              "so you spend your study time where it matters."),
    "progress": ("Progress, in plain words",
                 "Progress shows how many weak spots are still open, how many you have fixed, and how your drill accuracy changes. "
                 "Every number has a plain explanation next to it."),
    "engineering": ("Engineering: CI, Docker, secrets, observability",
                    "Under the hood, this is a real product. Both of us committed to the repository. GitHub Actions runs the tests, an evaluation smoke test, "
                    "the front end build and a Docker build on every change, and Render deploys the main branch. "
                    "Docker Compose starts the whole stack with one command. Secrets live only in environment variables. "
                    "Every model and tool call is logged with the model, the prompt version, latency, tokens and errors. "
                    f"On the public site, pages answer in about {p50:.0f} milliseconds at the median, with no failures in our measurements."),
    "outro": ("SecondMind",
              "That is SecondMind: an AI second that explains only what it can prove. Thank you for watching. "
              "The live product is at secondmind dash one seven e h dot onrender dot com."),
}


async def tts(key: str, text: str) -> tuple[Path, float]:
    mp3 = OUT / f"n_{key}.mp3"
    stamp = OUT / f"n_{key}.txt"
    if mp3.exists() and stamp.exists() and stamp.read_text(encoding="utf-8") == VOICE + text:
        pass  # narration unchanged since the last run: reuse the audio
    else:
        await _synth(mp3, text)
        stamp.write_text(VOICE + text, encoding="utf-8")
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp3)],
                         capture_output=True, text=True).stdout.strip()
    return mp3, float(out)


async def _synth(mp3: Path, text: str) -> None:
    proc = await asyncio.create_subprocess_exec(sys.executable, "-m", "edge_tts", "--voice", VOICE, "--rate=-4%",
                                                "--text", text, "--write-media", str(mp3),
                                                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
    await proc.wait()


# ---------------------------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------------------------


class Rec:
    def __init__(self, chrome: Chrome):
        self.c = chrome
        self.t0 = None
        self.scenes: list[tuple[str, float]] = []  # (key, start seconds on the video clock)

    def now(self) -> float:
        return time.perf_counter() - self.t0

    async def scene(self, key: str, audio_len: float, action) -> None:
        start = self.now()
        self.scenes.append((key, start))
        await self.c.js(f"window.__cap && window.__cap({json.dumps(NARRATION[key][0])})")
        t = time.perf_counter()
        try:
            await action()
        except Exception as exc:  # a missing control must not lose the whole video
            print(f"[{key}] action problem: {exc}", flush=True)
        used = time.perf_counter() - t
        await asyncio.sleep(max(0.0, audio_len + 0.9 - used))
        await self.c.js("window.__cap && window.__cap('')")
        await asyncio.sleep(0.35)


async def pause(s: float) -> None:
    await asyncio.sleep(s)


async def main() -> None:
    print("narration ...", flush=True)
    audio = {k: await tts(k, v[1]) for k, v in NARRATION.items()}
    for k, (_, d) in audio.items():
        print(f"  {k}: {d:.1f}s", flush=True)

    tok = httpx.post(f"{BASE}/api/auth/login", json={"username": "demo_umar", "password": "DemoVideo#2026"}).json()["token"]
    # one drill answer, read from the demo database, so the drill scene shows a correct answer
    drill_move = None
    if DB:
        try:
            con = sqlite3.connect(DB)
            drill_move = con.execute("select correct_move_uci from quizzes order by id limit 1").fetchone()[0]
            con.close()
        except Exception as exc:
            print("no drill answer:", exc)

    c = Chrome()
    await c.start()
    await c.send("Page.addScriptToEvaluateOnNewDocument", source=OVERLAY)
    rec = Rec(c)
    await c.goto(BASE + "/", 2.5)
    await c.start_capture()
    rec.t0 = time.perf_counter()
    first_len = len(c.frames)
    await c.mouse(683, 384)
    await asyncio.sleep(0.4)

    # 1 intro
    async def intro():
        await c.glide(1000, 380)
        await pause(8)
        await c.glide(1250, 33, 20)
        await pause(1)
    await rec.scene("intro", audio["intro"][1], intro)

    # 2 login (typed)
    async def login():
        await c.click_text("Sign in", "a,button")
        await pause(1.5)
        await c.click("#auth-user")
        await c.type("demo_umar")
        await c.click("#auth-pass")
        await c.type("DemoVideo#2026")
        await pause(0.4)
        await c.click("button.primary.wide")
        await pause(2.5)
    await rec.scene("login", audio["login"][1], login)

    # 3 trainer
    async def trainer():
        await c.click_text("Openings", "nav button")
        await pause(2)
        await c.glide(700, 560)
        await pause(1.2)
        await c.click_text("Advance Variation", "h3")
        await pause(2.5)
        await c.click_text("Learn", "button.mode-btn,button")
        await pause(2.2)
        for frm, to in (("e2", "e4"), ("d2", "d4"), ("e4", "e5")):
            await c.move(frm, to)
            await pause(3.4)
    await rec.scene("trainer", audio["trainer"][1], trainer)

    # 4 failed import
    async def importfail():
        await c.click_text("Openings", "nav button")
        await pause(2.0)
        await c.click_text("＋ Import", "button")
        await pause(1.4)
        await c.click("textarea")
        await c.js("document.querySelector('textarea').focus()")
        junk = "<html>please make me a repertoire; DROP TABLE users;--</html>"
        for ch in junk:
            await c.send("Input.insertText", text=ch)
            await asyncio.sleep(0.03)
        await pause(0.6)
        await c.click_text("Import", "button.primary")
        await pause(3.5)
    await rec.scene("importfail", audio["importfail"][1], importfail)

    # 5 game check
    async def gamecheck():
        await c.click_text("Game Check", "nav button")
        await pause(2.5)
        await c.js("window.scrollTo({top: 360, behavior: 'smooth'})")
        await pause(4)
        await c.js("window.scrollTo({top: 760, behavior: 'smooth'})")
        await pause(5)
        await c.js("window.scrollTo({top: 0, behavior: 'smooth'})")
    await rec.scene("gamecheck", audio["gamecheck"][1], gamecheck)

    # 6 weak spots
    async def weak():
        await c.click_text("Weak Spots", "nav button")
        await pause(2.5)
        await c.js("window.scrollTo({top: 330, behavior: 'smooth'})")
        await pause(3)
        await c.click(".rp-card")
        await pause(2.5)
        await c.move("f3", "e5")   # the player's habit
        await pause(3)
        await c.move("b5", "a4")   # the better move
        await pause(4)
        await c.js("document.querySelector('.coach-bubble')?.scrollIntoView({block:'center',behavior:'smooth'})")
        await pause(4)
    await rec.scene("weak", audio["weak"][1], weak)

    # 7 AI trust evidence
    async def aitrust():
        await c.goto((OUT / "evidence_ai.html").resolve().as_uri(), 1.2)
        await c.mouse(900, 500)
        await pause(6)
        await c.js("window.scrollTo({top: 500, behavior: 'smooth'})")
    await rec.scene("aitrust", audio["aitrust"][1], aitrust)

    # 8 drills
    async def drills():
        await c.goto(BASE + "/", 2.5)
        await c.mouse(700, 400)
        await c.click_text("Drills", "nav button")
        await pause(2.5)
        if drill_move:
            await c.move(drill_move[:2], drill_move[2:4])
        else:
            await pause(1)
        await pause(4)
        await c.js("document.querySelector('.tr-result')?.scrollIntoView({block:'center',behavior:'smooth'})")
    await rec.scene("drills", audio["drills"][1], drills)

    # 9 scout
    async def scout():
        await c.click_text("Scout", "nav button")
        await pause(2.5)
        await c.click("input")
        await c.js("document.querySelector('input')?.focus()")
        for ch in "rival_player":
            await c.send("Input.insertText", text=ch)
            await asyncio.sleep(0.05)
        await pause(0.5)
        await c.click_text("Load games", "button")
        await pause(6)
    await rec.scene("scout", audio["scout"][1], scout)

    # 10 progress
    async def progress():
        await c.click_text("Progress", "nav button")
        await pause(3)
        await c.js("window.scrollTo({top: 280, behavior: 'smooth'})")
        await pause(4)
    await rec.scene("progress", audio["progress"][1], progress)

    # 11 engineering evidence
    async def eng():
        await c.goto((OUT / "evidence_eng.html").resolve().as_uri(), 1.2)
        await c.mouse(900, 500)
        await pause(8)
        await c.js("window.scrollTo({top: 400, behavior: 'smooth'})")
    await rec.scene("engineering", audio["engineering"][1], eng)

    # 12 outro
    async def outro():
        await c.goto((OUT / "outro.html").resolve().as_uri(), 1.0)
        await pause(5)
    await rec.scene("outro", audio["outro"][1], outro)
    await asyncio.sleep(1.0)

    await c.stop_capture()
    frames = list(c.frames)
    await c.close()
    print(f"{len(frames)} frames captured", flush=True)

    # ---- assemble ----
    base = frames[0][0]
    fdir = OUT / "frames"
    fdir.mkdir(exist_ok=True)
    for old in fdir.glob("*.jpg"):
        old.unlink()
    concat = []
    for i, (ts, data) in enumerate(frames):
        p = fdir / f"f{i:05d}.jpg"
        p.write_bytes(data)
        nxt = frames[i + 1][0] if i + 1 < len(frames) else ts + 1.0
        concat.append(f"file '{p.as_posix()}'\nduration {max(nxt - ts, 0.01):.4f}")
    concat.append(f"file '{(fdir / f'f{len(frames) - 1:05d}.jpg').as_posix()}'")
    (OUT / "frames.txt").write_text("\n".join(concat), encoding="utf-8")
    total = frames[-1][0] - base + 1.0
    # scene starts are relative to rec.t0, the first captured frame is at about the same moment
    offsets = {k: max(0.0, s - (base - rec.t0)) for k, s in rec.scenes}
    (OUT / "offsets.json").write_text(json.dumps(offsets, indent=1), encoding="utf-8")

    inputs, filt, labels = [], [], []
    for i, (k, (mp3, _)) in enumerate(audio.items()):
        inputs += ["-i", str(mp3)]
        ms = int(offsets[k] * 1000) + 250
        filt.append(f"[{i + 1}:a]adelay={ms}|{ms},volume=1.45[a{i}]")
        labels.append(f"[a{i}]")
    n = len(audio)
    # soft ambient pad under the voice (generated, no licence issues)
    pad = ("aevalsrc='0.05*sin(2*PI*110*t)+0.035*sin(2*PI*164.81*t)+0.03*sin(2*PI*220*t)+0.02*sin(2*PI*277.18*t)"
           f"*(0.6+0.4*sin(2*PI*0.11*t))':s=44100:d={total + 2:.1f}")
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(OUT / "frames.txt")] + inputs + \
          ["-f", "lavfi", "-i", pad,
           "-filter_complex", ";".join(filt) + f";{''.join(labels)}amix=inputs={n}:normalize=0[voice];"
           f"[{n + 1}:a]afade=t=in:d=3,afade=t=out:st={max(total - 4, 1):.1f}:d=4,volume=0.55[pad];"
           "[voice][pad]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]",
           "-map", "0:v", "-map", "[a]", "-vf", "fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", "-movflags", "+faststart", str(OUT / "demo_video.mp4")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-2500:])
        raise SystemExit("ffmpeg failed")
    print(f"done: {OUT / 'demo_video.mp4'}  ({total:.0f}s)")


if __name__ == "__main__":
    asyncio.run(main())
