"""Approximate preview of the deck (PNG per slide + one PDF) drawn from the .pptx geometry with Pillow.
Used to check layout without PowerPoint:  python docs/pitch/render_preview.py <out_dir>"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Emu

SRC = Path(__file__).resolve().parent / "SecondMind_Investor_Pitch.pptx"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".")
OUT.mkdir(parents=True, exist_ok=True)
K = 96  # px per inch
FONTS = {False: r"C:\Windows\Fonts\calibri.ttf", True: r"C:\Windows\Fonts\calibrib.ttf"}


def rgb(c):
    try:
        return tuple(c.rgb)
    except Exception:
        return None


def wrap(draw, text, font, width):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


prs = Presentation(SRC)
pages = []
for i, sl in enumerate(prs.slides, 1):
    img = Image.new("RGB", (int(13.333 * K), int(7.5 * K)), (11, 14, 20))
    d = ImageDraw.Draw(img)
    for sh in sl.shapes:
        x, y, w, h = [Emu(v).inches * K for v in (sh.left, sh.top, sh.width, sh.height)]
        if sh.shape_type == 13:  # picture
            pic = Image.open(__import__("io").BytesIO(sh.image.blob)).convert("RGB")
            pic = pic.resize((int(w), int(h)))
            img.paste(pic, (int(x), int(y)))
            continue
        if sh.shape_type == 19:  # table
            tb = sh.table
            cy = y
            rh = h / len(tb.rows)
            cw = w / len(tb.columns)
            for r, row in enumerate(tb.rows):
                for c, cell in enumerate(row.cells):
                    fc = rgb(cell.fill.fore_color) if cell.fill.type else (18, 24, 38)
                    d.rectangle([x + c * cw, cy, x + (c + 1) * cw, cy + rh], fill=fc, outline=(35, 43, 61))
                    run = cell.text_frame.paragraphs[0].runs[0] if cell.text_frame.paragraphs[0].runs else None
                    if run:
                        f = ImageFont.truetype(FONTS[bool(run.font.bold)], int(run.font.size.pt * K / 72))
                        col = rgb(run.font.color) or (255, 255, 255)
                        for li, ln in enumerate(wrap(d, run.text, f, cw - 14)):
                            d.text((x + c * cw + 7, cy + 5 + li * f.size * 1.15), ln, font=f, fill=col)
                cy += rh
            continue
        if sh.shape_type == 1:  # autoshape
            try:
                fc = rgb(sh.fill.fore_color) if sh.fill.type else None
            except Exception:
                fc = None
            if fc:
                d.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=fc, outline=(35, 43, 61))
        if sh.has_text_frame and sh.text_frame.text.strip():
            ty = y
            for p in sh.text_frame.paragraphs:
                if not p.runs:
                    continue
                run = p.runs[0]
                f = ImageFont.truetype(FONTS[bool(run.font.bold)], int(run.font.size.pt * K / 72))
                col = rgb(run.font.color) or (255, 255, 255)
                for ln in wrap(d, "".join(r.text for r in p.runs), f, w - 14):
                    d.text((x + 7, ty), ln, font=f, fill=col)
                    ty += f.size * 1.2
            if ty - y > h + 8 and sh.shape_type == 17:
                d.rectangle([x, y, x + w, y + h], outline=(255, 0, 0))
                print(f"slide {i}: text overflows its box ({(ty - y) / K:.2f}in > {h / K:.2f}in): {sh.text_frame.text[:50]!r}")
    img.save(OUT / f"slide_{i:02d}.png")
    pages.append(img)
pages[0].save(OUT / "deck_preview.pdf", save_all=True, append_images=pages[1:], resolution=K)
print("rendered", len(pages), "slides to", OUT)
