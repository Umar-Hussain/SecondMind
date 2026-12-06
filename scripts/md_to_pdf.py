"""Markdown to PDF with free tools (python-markdown + headless Chrome): python scripts/md_to_pdf.py in.md [out.pdf]"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CSS = """@page{size:A4;margin:16mm 14mm}body{font:11pt/1.45 'Segoe UI',Arial,sans-serif;color:#1b1f2a}
h1{font-size:22pt;border-bottom:3px solid #e8b04b;padding-bottom:4px}h2{font-size:15pt;margin-top:22px;color:#14213d}h3{font-size:12.5pt}
table{border-collapse:collapse;width:100%;margin:8px 0;font-size:9.5pt}th,td{border:1px solid #c9cfdb;padding:4px 7px;vertical-align:top}
th{background:#f1f3f8}code{background:#f1f3f8;padding:1px 4px;border-radius:3px;font-size:9.5pt}pre{background:#f6f7fb;border:1px solid #dde1ec;padding:10px;overflow:auto;font-size:9pt}
pre code{background:none;padding:0}a{color:#1d4ed8;text-decoration:none}blockquote{border-left:4px solid #e8b04b;margin-left:0;padding-left:12px;color:#444}"""


def main() -> None:
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".pdf")
    text = src.read_text(encoding="utf-8")
    # mermaid blocks are shown as code; the architecture figure is also in the paper
    html = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
    page = f"<!doctype html><html><head><meta charset=utf-8><style>{CSS}</style></head><body>{html}</body></html>"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "doc.html"
        f.write_text(page, encoding="utf-8")
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out.resolve()}",
                        f.resolve().as_uri()], check=True, capture_output=True, timeout=120)
    print("wrote", out)


if __name__ == "__main__":
    main()
