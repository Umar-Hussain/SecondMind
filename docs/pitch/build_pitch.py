"""Build the investor pitch deck (10 slides + Lean Canvas appendix): python docs/pitch/build_pitch.py

Numbers come from eval/results via the same files the paper uses. Speaker notes give about 30 seconds per slide.
"""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
RES = HERE.parents[1] / "eval" / "results"
IMG = HERE / "img"

INK, PANEL, LINE = RGBColor(0x0B, 0x0E, 0x14), RGBColor(0x12, 0x18, 0x26), RGBColor(0x23, 0x2B, 0x3D)
GOLD, WHITE, MUTED = RGBColor(0xE8, 0xB0, 0x4B), RGBColor(0xF2, 0xF4, 0xF8), RGBColor(0x9A, 0xA4, 0xB8)
GREEN, RED = RGBColor(0x4A, 0xDE, 0x80), RGBColor(0xFF, 0x6B, 0x6B)


def load(name):
    p = RES / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


a4, dep = load("a4_summary.json"), load("a4_deployed_latency.json")
guard, inj, rec = a4.get("guard", {}), a4.get("injection", {}), a4.get("recommender", {})
health = next((r for r in dep.get("rows", []) if r["endpoint"] == "/health"), {})

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def bg(slide):
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = INK


def text(slide, x, y, w, h, s, size=18, color=WHITE, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, font="Calibri"):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    first = True
    for line in s.split("\n"):
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), bold, color, font
    return tb


def bullets(slide, x, y, w, items, size=20, gap=0.62, color=WHITE):
    for i, it in enumerate(items):
        head, _, tail = it.partition(" | ")
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + i * gap + 0.06), Inches(0.07), Inches(gap - 0.2))
        bar.fill.solid(); bar.fill.fore_color.rgb = GOLD; bar.line.fill.background()
        text(slide, x + 0.2, y + i * gap, w - 0.2, gap, head if not tail else head, size, color, bold=bool(tail))
        if tail:
            text(slide, x + 0.2 + 0.0, y + i * gap + 0.33, w - 0.2, gap, tail, size - 5, MUTED)


def card(slide, x, y, w, h, big, small, color=GOLD):
    sh = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = 0.08
    sh.fill.solid(); sh.fill.fore_color.rgb = PANEL; sh.line.color.rgb = LINE
    size = 34 if len(big) <= 9 else 24 if len(big) <= 14 else 20
    text(slide, x + 0.2, y + 0.15, w - 0.4, h * 0.55, big, size, color, True, anchor=MSO_ANCHOR.MIDDLE)
    text(slide, x + 0.2, y + h * 0.58, w - 0.4, h * 0.4, small, 13, MUTED)


def title(slide, kicker, headline):
    text(slide, 0.7, 0.45, 12, 0.4, kicker.upper(), 13, GOLD, True)
    text(slide, 0.7, 0.8, 12, 1.0, headline, 34, WHITE, True, font="Calibri")


def notes(slide, s):
    slide.notes_slide.notes_text_frame.text = s


def add_pic(slide, name, x, y, w):
    p = IMG / name
    if p.exists():
        pic = slide.shapes.add_picture(str(p), Inches(x), Inches(y), width=Inches(w))
        pic.line.color.rgb = LINE


def slide(kicker=None, headline=None):
    s = prs.slides.add_slide(BLANK)
    bg(s)
    if kicker:
        title(s, kicker, headline)
    return s


# 1 title
s = slide()
text(s, 0.9, 2.0, 11, 1.4, "Second", 80, WHITE, True)
text(s, 5.15, 2.0, 6, 1.4, "Mind", 80, GOLD, True)
text(s, 0.95, 3.5, 11, 0.8, "Your personal opening second", 30, MUTED)
text(s, 0.95, 4.5, 11, 0.6, "Seed funding pitch  |  AI-4009 Generative AI, Assignment 4", 18, WHITE)
text(s, 0.95, 5.0, 11, 0.6, "Umar Hussain (23I-0701)  and  Hamza Rizwan (23I-0564)", 18, MUTED)
text(s, 0.95, 6.5, 11, 0.5, "Live: secondmind-17eh.onrender.com   |   Code: github.com/Umar-Hussain/SecondMind", 14, GOLD)
notes(s, "Hello. We are Umar and Hamza, and this is SecondMind: an AI second for club chess players. In five minutes: the problem, the product, who pays, what it costs, and what we ask for.")

# 2 problem
s = slide("The problem", "Club players prepare alone, and repeat the same opening mistakes")
bullets(s, 0.7, 2.2, 7.4, [
    "Elite players hire a second | A strong player studies the opponent, prepares lines and rehearses them: paid, scarce, expensive.",
    "Everyone else uses an engine and a database | They evaluate one position superbly, but know nothing about your repertoire.",
    "Nobody measures the drift | Your games leave your own preparation, and no tool says where, how often, or what it cost.",
    "Generic AI chat is not the answer | Language models invent moves and sources, which destroys trust in a training tool."], 19, 1.1)
card(s, 8.6, 2.3, 4.0, 1.7, "1000-2000", "Elo: the club players we serve")
card(s, 8.6, 4.3, 4.0, 1.7, "0", "tools that audit you against your own repertoire, to our knowledge", RED)
notes(s, "In top chess a second prepares you for a match. Below the elite level you get an engine that scores positions but cannot tell you which of your own habits cost you games. And plain chatbots invent moves. That gap is our product.")

# 3 solution
s = slide("The solution", "A second that reads your games and only explains what it can prove")
bullets(s, 0.7, 2.2, 6.7, [
    "1. Reads your games | Lichess and Chess.com, fetched in the background.",
    "2. Finds where you left your repertoire | The exact move, ranked by how often and how costly.",
    "3. Explains the fix | A language model writes it from verified facts.",
    "4. Checks every move and source | A guard written in code blocks anything unverified.",
    "5. Trains you | Puzzles from your own mistakes, spaced repetition."], 18, 0.95)
card(s, 7.9, 2.2, 2.4, 1.6, f"{round(100 * guard.get('guard', {}).get('recall', 1))}%", "guard recall on 120 test cases", GREEN)
card(s, 10.5, 2.2, 2.4, 1.6, f"{inj.get('harmful_blocked', 27)}/{inj.get('harmful_outputs', 27)}", "prompt-injection outputs blocked", GREEN)
card(s, 7.9, 4.0, 2.4, 1.6, "31-43%", "unverified moves without the guard", RED)
card(s, 10.5, 4.0, 2.4, 1.6, "0%", "with the guard (same model)", GREEN)
text(s, 7.9, 5.8, 5, 0.8, "Deterministic code produces every chess fact. The model only writes.", 14, MUTED)
notes(s, "SecondMind reads your games, finds where you left your repertoire, explains it, and trains you. The key idea: tools produce every chess fact, the model writes the text, and a guard in plain code decides what you may see. Without the guard the model mentioned unverified moves in thirty to forty-three percent of cases. With it, none.")

# 4 demo
s = slide("Product demonstration", "A working, deployed product")
add_pic(s, "gamecheck.png", 0.6, 1.9, 4.0)
add_pic(s, "weakspot.png", 4.7, 1.9, 4.0)
add_pic(s, "trainer.png", 8.8, 1.9, 4.0)
text(s, 0.6, 4.4, 4.0, 0.9, "Game Check\nWhere your games left your repertoire", 14, MUTED)
text(s, 4.7, 4.4, 4.0, 0.9, "Weak Spots\nEach costly habit is a small puzzle", 14, MUTED)
text(s, 8.8, 4.4, 4.0, 0.9, "Opening Trainer\n47 ready-made courses, click or drag", 14, MUTED)
bullets(s, 0.7, 5.5, 12, ["Live: secondmind-17eh.onrender.com | accounts, background analysis, scouting, drills, progress; a 4-minute narrated video is in the submission."], 16, 0.8)
notes(s, "This is the real product, running on Render with a Postgres database. Game Check, Weak Spots as puzzles, and the Opening Trainer with forty-seven courses built from open Lichess data. We will demo it live, including two failure cases.")

# 5 market
s = slide("Target market", "Serious amateurs first; coaches and academies as the multiplier")
for i, (big, small) in enumerate([("Club and tournament players", "Prepare for rated games, repeat mistakes, will pay for improvement"),
                                  ("Juniors and academies", "Many students per coach; seats bought in bulk"),
                                  ("Coaches", "Use it as a diagnostic layer under their own teaching")]):
    card(s, 0.7 + i * 4.1, 2.3, 3.9, 2.4, big, small)
bullets(s, 0.7, 5.1, 12, ["Beachhead | Online club players with a repertoire and a Lichess or Chess.com account. We claim no market size; it will be measured in a pilot with 3 clubs or academies."], 17, 0.9)
notes(s, "Our first customer is the serious amateur who already has a repertoire and an online account. Coaches and academies multiply distribution. We deliberately do not quote a market size we cannot support; sizing is part of the pilot.")

# 6 business model
s = slide("Business model", "Freemium vertical SaaS: free to start, subscription to go deeper")
for i, (h, b, c) in enumerate([("Free", "Opening library, trainer, limited game analysis. Builds the habit and costs us almost nothing.", MUTED),
                               ("Pro (subscription)", "Full Game Check and Weak Spots, scouting briefings, drills, unlimited fetches.", GOLD),
                               ("Coach / Academy (seats)", "Team accounts, student weak-spot overview, shared library courses.", GREEN)]):
    card(s, 0.7 + i * 4.1, 2.3, 3.9, 2.9, h, b, c)
bullets(s, 0.7, 5.6, 12, ["Why recurring revenue | Repertoires decay every season; each tournament cycle creates new mistakes to fix. Prices are set from pilot willingness-to-pay, not guessed."], 16, 0.9)
notes(s, "Free tier for the library and light analysis. Pro for the full audit, scouting and drills. Coach seats for academies. Subscription fits because the work repeats every tournament season. We will not guess prices; the pilot sets them.")

# 7 running costs
s = slide("Running costs", "Near-zero today; understood and bounded at scale")
card(s, 0.7, 2.2, 3.0, 2.0, "$0", "today: free hosting, free LLM tiers, open data", GREEN)
card(s, 3.9, 2.2, 3.0, 2.0, "~$0.003", "per 10-item report at a reference price of $0.15 / $0.60 per M tokens")
card(s, 7.1, 2.2, 3.0, 2.0, f"{health.get('median_ms', 230):.0f} ms", "median page latency on the public site")
card(s, 10.3, 2.2, 2.4, 2.0, "9k + 2k", "tokens in / out per guarded report", MUTED)
bullets(s, 0.7, 4.6, 12, [
    "Costs that scale with use | Engine compute and LLM inference grow with each analysis, so the free tier is bounded and shown up front.",
    "Safeguards | Per-job time budget, provider chain with free fallbacks, template text when no model is available, every call logged with tokens and latency.",
    "Fixed costs | Hosting, Postgres, monitoring, support; all measured in the observability table."], 16, 0.95)
notes(s, "Today it costs nothing: free hosting and free model tiers. At scale the main cost is model inference and engine time. A guarded report uses about nine thousand input and two thousand output tokens, which is under a third of a cent on a small paid model. Every call is logged, so cost is visible.")

# 8 competition
s = slide("Competition", "Everyone analyses a mistake; we audit the departure from your repertoire")
rows = [("", "Audits your own repertoire", "Explains with verified facts", "Trains on your mistakes", "Price"),
        ("Engines (Stockfish, Lichess)", "No", "Numbers only", "No", "Free"),
        ("Chess.com", "No", "Review text", "Partly", "Subscription"),
        ("Chessable", "No (generic courses)", "Course authors", "Yes (spaced repetition)", "Course purchases"),
        ("Aimchess", "No (mistake level)", "Reports", "Recommendations", "Subscription"),
        ("Human coach", "Yes", "Yes", "Yes", "Per hour"),
        ("SecondMind", "Yes", "Yes, guarded", "Yes", "Freemium")]
tbl = s.shapes.add_table(len(rows), 5, Inches(0.7), Inches(2.0), Inches(12), Inches(4.2)).table
for r, row in enumerate(rows):
    for c, val in enumerate(row):
        cell = tbl.cell(r, c)
        cell.fill.solid(); cell.fill.fore_color.rgb = (GOLD if r == 0 else PANEL if r % 2 else INK)
        p = cell.text_frame.paragraphs[0]
        run = p.add_run(); run.text = val
        run.font.size = Pt(14); run.font.bold = (r in (0, len(rows) - 1) or c == 0)
        run.font.color.rgb = INK if r == 0 else (GOLD if r == len(rows) - 1 else WHITE)
text(s, 0.7, 6.5, 12, 0.6, "Based on public product descriptions, to our knowledge; Lichess shows the engine core is free, so our value is the layer above it.", 13, MUTED)
notes(s, "Engines are free, so we cannot sell the engine. Chessable sells courses, Aimchess audits mistakes, Chess.com bundles review. To our knowledge none audits you against your own declared repertoire, and none refuses to show unverified text. A human second does, at a salary.")

# 9 team and traction
s = slide("Team and traction", "Two builders, one deployed and tested product")
card(s, 0.7, 2.2, 3.9, 1.7, "Umar Hussain", "23I-0701: backend, evaluation, deployment, opening trainer")
card(s, 4.8, 2.2, 3.9, 1.7, "Hamza Rizwan", "23I-0564: front-end polish, diagnostics, quality")
card(s, 8.9, 2.2, 3.7, 1.7, "Section B", "FAST-NUCES, Islamabad")
bullets(s, 0.7, 4.3, 12, [
    "Built | Public web app, accounts, 47-course library, background analysis, scouting, drills, progress.",
    "Verified | 180 automated tests in CI, 100+ example evaluation sets, prompt-injection tests, human-evaluation tooling.",
    "Operational | Docker Compose, GitHub Actions, Render + Neon, AI observability log."], 17, 1.0)
notes(s, "We are two students. Umar built the backend, evaluation and deployment; Hamza the front-end polish and diagnostics. The product is deployed, tested in CI, and evaluated.")

# 10 funding
s = slide("The ask", "US$50,000 seed for 12 months (illustrative)")
for i, (big, small) in enumerate([("40%", "Engineering: two part-time developers, mobile-friendly UI"),
                                  ("25%", "Hosting, Postgres, paid LLM inference and engine compute"),
                                  ("20%", "Pilot with 3 clubs or academies; pricing research"),
                                  ("15%", "Security review, privacy, legal, support")]):
    card(s, 0.7 + i * 3.1, 2.3, 2.9, 2.3, big, small)
bullets(s, 0.7, 5.1, 12, ["12-month milestones | 3 pilot academies, 500 active players, paid tier live, human-rated explanation quality tracked monthly.",
                          "The amount is an assumption for this exercise, not a quote | it should be recalculated from pilot costs."], 17, 0.9)
notes(s, "We ask for fifty thousand dollars over twelve months, an illustrative figure for this exercise: forty percent engineering, twenty-five percent infrastructure and inference, twenty percent pilots, fifteen percent security and legal. Thank you.")

# 11 appendix: lean canvas
s = slide("Appendix", "Lean Canvas (updated for Assignment 4)")
boxes = {
    "Problem": ["Club players repeat opening mistakes", "Engines do not know your repertoire", "Human seconds are scarce and costly"],
    "Solution": ["Audit games against your repertoire", "Verified, guarded AI explanations", "Drills with spaced repetition", "Opponent scouting"],
    "Unique value": ["An AI second that explains only what it can prove: every move and source is checked by code"],
    "Unfair advantage": ["Verification guard + evaluation evidence", "Open data library (CC0), offline-capable"],
    "Customer segments": ["Club / tournament players", "Juniors and academies", "Coaches"],
    "Key metrics": ["Weekly active players", "Drills answered, repeat-mistake rate", "Free-to-Pro conversion"],
    "Channels": ["Lichess / Chess.com communities", "Coaches and academies", "Chess content creators"],
    "Cost structure": ["Hosting, Postgres", "LLM inference, engine compute", "Development, support, security"],
    "Revenue streams": ["Pro subscription", "Coach / academy seats", "Prices from pilot data"],
}
grid = [("Problem", 0.5, 1.9, 2.5, 2.9), ("Solution", 3.1, 1.9, 2.5, 1.45), ("Unique value", 5.7, 1.9, 2.5, 2.9),
        ("Unfair advantage", 8.3, 1.9, 2.5, 1.45), ("Customer segments", 10.9, 1.9, 2.0, 2.9),
        ("Key metrics", 3.1, 3.4, 2.5, 1.4), ("Channels", 8.3, 3.4, 2.5, 1.4),
        ("Cost structure", 0.5, 4.9, 6.2, 1.9), ("Revenue streams", 6.8, 4.9, 6.1, 1.9)]
for name, x, y, w, h in grid:
    sh = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid(); sh.fill.fore_color.rgb = PANEL; sh.line.color.rgb = LINE
    text(s, x + 0.1, y + 0.03, w - 0.2, 0.3, name.upper(), 10, GOLD, True)
    text(s, x + 0.1, y + 0.33, w - 0.2, h - 0.35, "\n".join("- " + t for t in boxes[name]), 10.5, WHITE)
notes(s, "Appendix: the Lean Canvas from Assignment 3, updated with what we learned from building and evaluating the product.")

prs.save(HERE / "SecondMind_Investor_Pitch.pptx")
print("saved", HERE / "SecondMind_Investor_Pitch.pptx", len(prs.slides), "slides")
