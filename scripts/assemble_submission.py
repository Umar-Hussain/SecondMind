"""Assemble the Assignment 4 submission folder: python scripts/assemble_submission.py <target_dir> [demo_video.mp4]

Copies every deliverable into numbered folders, converts the Markdown documents to PDF, and writes the index.
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
T = Path(sys.argv[1])
VIDEO = Path(sys.argv[2]) if len(sys.argv) > 2 else None
PY = sys.executable


def cp(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.aux", "*.log", "*.out"))
    else:
        shutil.copy2(src, dst)


def pdf(md: Path, dst_dir: Path) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    cp(md, dst_dir / md.name)
    subprocess.run([PY, str(ROOT / "scripts" / "md_to_pdf.py"), str(md), str(dst_dir / (md.stem + ".pdf"))], check=True)


if T.exists():
    shutil.rmtree(T)
d = ROOT / "docs"
# 1 written work (system demonstration paper: PDF + source)
cp(d / "paper" / "paper.pdf", T / "01_System_Demonstration_Paper" / "SecondMind_System_Demonstration_Paper.pdf")
for f in ("paper.tex", "results_macros.tex", "make_assets.py"):
    cp(d / "paper" / f, T / "01_System_Demonstration_Paper" / "source" / f)
cp(d / "paper" / "figures", T / "01_System_Demonstration_Paper" / "source" / "figures")
# 2 product evaluation report and product documents (Pure Product track evidence)
for f in ("PRODUCT_EVALUATION_REPORT.md",):
    pdf(d / f, T / "02_Product_Evaluation_Report_and_Product_Documents")
for f in ("PRD.md", "USER_GUIDE.md", "API.md"):
    pdf(d / f, T / "02_Product_Evaluation_Report_and_Product_Documents")
cp(d / "openapi.json", T / "02_Product_Evaluation_Report_and_Product_Documents" / "openapi.json")
# 3 shared documentation
pdf(ROOT / "README.md", T / "03_Shared_Documentation")
for f in ("ARCHITECTURE.md", "AI_CARD.md"):
    pdf(d / f, T / "03_Shared_Documentation")
# 4 links
(T / "04_Links").mkdir(parents=True)
(T / "04_Links" / "LINKS.md").write_text(
    "# Links\n\n- GitHub repository (public, so the instructor has access): https://github.com/Umar-Hussain/SecondMind\n"
    "- Deployed product: https://secondmind-17eh.onrender.com  (free host: the first load after idle takes about 30 seconds)\n"
    "- API documentation of the deployed product: https://secondmind-17eh.onrender.com/docs\n"
    "- CI pipeline runs: https://github.com/Umar-Hussain/SecondMind/actions\n", encoding="utf-8")
# 5 evaluation datasets and results
cp(ROOT / "eval", T / "05_AI_Evaluation_Datasets_and_Results" / "eval")
cp(ROOT / "backend" / "data" / "fixtures", T / "05_AI_Evaluation_Datasets_and_Results" / "fixtures_used_by_the_evaluation")
(T / "05_AI_Evaluation_Datasets_and_Results" / "HOW_TO_REPRODUCE.md").write_text(
    "# Reproduce the results\n\nFrom the repository root (`pip install -r requirements.txt`, Stockfish installed):\n\n```\n"
    "python eval/run_eval.py\npython eval/run_a4_eval.py\npython eval/run_injection_live.py   # needs LLM_API_KEY\n"
    "python eval/measure_deployed.py\npython eval/make_report.py\n```\n\nDatasets: `eval/datasets/`, results and CSVs: `eval/results/`, "
    "human-evaluation sheet and kappa script: `eval/human_eval/`.\n", encoding="utf-8")
# 6 investor pitch
cp(d / "pitch" / "SecondMind_Investor_Pitch.pptx", T / "06_Investor_Pitch" / "SecondMind_Investor_Pitch.pptx")
prev = d / "pitch" / "deck_preview.pdf"
if prev.exists():
    cp(prev, T / "06_Investor_Pitch" / "SecondMind_Investor_Pitch_preview.pdf")
# 7 AI tool declaration, 8 self evaluation
pdf(d / "AI_TOOL_DECLARATION.md", T / "07_AI_Tool_Declaration")
pdf(d / "SELF_EVALUATION.md", T / "08_Group_Self_Evaluation_Form")
# 9 demo video
if VIDEO and VIDEO.exists():
    cp(VIDEO, T / "09_Demo_Video" / "SecondMind_Demo_Video.mp4")
(T / "00_INDEX.md").write_text(
    "# AI-4009 Assignment 4: SecondMind (Pure Product track)\n\nUmar Hussain (23I-0701), Hamza Rizwan (23I-0564), Section B\n\n"
    "| Folder | Contents |\n|---|---|\n"
    "| 01_System_Demonstration_Paper | Paper (PDF, IEEE template, 4-6 pages) and LaTeX source with figures and the script that regenerates its numbers |\n"
    "| 02_Product_Evaluation_Report_and_Product_Documents | Product evaluation report, PRD, user guide with deployment runbook, API documentation and `openapi.json` |\n"
    "| 03_Shared_Documentation | README, architecture document, AI card |\n| 04_Links | Repository, deployed product, CI |\n"
    "| 05_AI_Evaluation_Datasets_and_Results | Datasets, results, scripts, human-evaluation sheet, how to reproduce |\n"
    "| 06_Investor_Pitch | 10 slides + Lean Canvas appendix (PPTX) |\n| 07_AI_Tool_Declaration | AI tools used and for what |\n"
    "| 08_Group_Self_Evaluation_Form | Rubric self-evaluation with evidence |\n| 09_Demo_Video | Narrated product demonstration (about 4 minutes) |\n", encoding="utf-8")
print("assembled", T)
